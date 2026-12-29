# SPDX-License-Identifier: Apache-2.0
"""Hold the runtime `#include` direction census to the ARC-006 layer model [Z1-009].

docs/architecture/package-layering.md section 3.1 recorded -- still true at the base of this
change -- that "No gate in this checkout parses `#include` directives in `src/runtime/`".
These tests are the gate that closes that claim: the real tree must satisfy the declared
model, and the census must refuse the three ways a layering rule decays silently -- a new
forbidden reach, a stale exception, and an exception whose count grew.
"""
import json
from pathlib import Path
import tempfile
import unittest

from engineering.tooling.architecture import runtime_include_direction as census

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "docs" / "architecture" / "runtime-include-layers.json"
MODEL = json.loads(MODEL_PATH.read_text(encoding="utf-8"))


def _model_with(**changes):
    model = json.loads(json.dumps(MODEL))
    model.update(changes)
    return model


class ModelContractTests(unittest.TestCase):
    def test_model_schema_and_authority_are_stated(self):
        self.assertEqual(MODEL["schema"], census.SCHEMA)
        self.assertEqual(MODEL["runtime_root"], "src/runtime")
        self.assertTrue(MODEL["authority"], "the layer model must name the documents it follows")

    def test_every_layer_names_a_reason_per_forbidden_class(self):
        for layer in MODEL["layers"]:
            for kind in layer["forbidden"]:
                self.assertIn(kind, layer["forbidden_reason"],
                              f"{layer['name']} forbids {kind} without saying why")

    def test_classify_follows_the_documented_spellings(self):
        self.assertEqual(census.classify("zephyr/kernel.h"), "zephyr")
        self.assertEqual(census.classify("openssl/evp.h"), "vendor_sdk")
        self.assertEqual(census.classify("silkit/services/flexray/all.hpp"), "vendor_sdk")
        self.assertEqual(census.classify("zarc/core.h"), "contract_api")
        self.assertEqual(census.classify("sys/socket.h"), "posix_host")
        self.assertEqual(census.classify("stdint.h"), "c_standard")
        self.assertEqual(census.classify("stdatomic.h"), "c_standard",
                         "C11 7.3.2 is a standard header; spelling it tree_local makes a "
                         "delivered contract header look like an undeclared local reach")
        self.assertEqual(census.classify("../tests/test_check.h"), "parent_escape")

    def test_layer_assignment_prefers_the_specific_root_and_the_name_override(self):
        self.assertEqual(census.layer_for("src/runtime/core/src/core.c", MODEL), "portable-domain")
        self.assertEqual(census.layer_for("src/runtime/core/include/zarc/core.h", MODEL),
                         "contract-api")
        self.assertEqual(
            census.layer_for("src/runtime/core/include/zarc/zephyr_gpio_provider.h", MODEL),
            "platform-integration",
            "the Zephyr-facing headers are platform integration, not portable contract API")


class RealTreeTests(unittest.TestCase):
    def test_the_declared_model_covers_every_runtime_source(self):
        result = census.evaluate(MODEL, ROOT / "src" / "runtime")
        self.assertEqual(result["unmodelled"], [],
                         "a source file outside every declared layer makes the census lie")

    def test_the_shipped_tree_passes_the_census(self):
        result = census.evaluate(MODEL, ROOT / "src" / "runtime")
        self.assertEqual(result["violations"], [], json.dumps(result["violations"], indent=2))
        self.assertEqual(result["divergences"], [], json.dumps(result["divergences"], indent=2))

    def test_the_portable_body_and_public_headers_carry_no_undeclared_platform_reach(self):
        # The measured numbers behind the claim in package-layering.md section 3.1.
        layers = census.scan(MODEL, ROOT / "src" / "runtime")["layers"]
        self.assertNotIn("zephyr", layers["portable-domain"])
        self.assertNotIn("zephyr", layers["contract-api"])
        self.assertNotIn("tree_local", layers["contract-api"])

    def test_the_vendor_reach_that_exists_is_the_declared_openssl_target(self):
        declared = {(e["file"], e["include"]) for e in MODEL["exceptions"]}
        self.assertEqual(declared, {
            ("src/runtime/core/src/native_trust_openssl.c", "openssl/crypto.h"),
            ("src/runtime/core/src/native_trust_openssl.c", "openssl/evp.h"),
            ("src/runtime/core/tests/test_core.c", "zephyr/sys/printk.h"),
        }, "the reviewed exceptions are the whole story; add one only with a reason and evidence")


class RefusalTests(unittest.TestCase):
    """The census must fail, not merely report, when the tree moves away from the model."""

    def _tree(self, files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        for rel, body in files.items():
            path = base / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        return base

    def test_a_new_zephyr_include_in_the_portable_body_is_refused(self):
        base = self._tree({"src/runtime/core/src/new_unit.c":
                           '#include "zarc/core.h"\n#include <zephyr/kernel.h>\n'})
        model = _model_with(exceptions=[])
        result = census.evaluate(model, base / "src" / "runtime", base)
        self.assertEqual([v["class"] for v in result["violations"]], ["zephyr"])
        self.assertEqual(result["violations"][0]["file"], "src/runtime/core/src/new_unit.c")
        self.assertEqual(census.payload(model, result, 1)["verdict"], "FAIL")

    def test_a_public_header_reaching_the_implementation_tree_is_refused(self):
        base = self._tree({"src/runtime/core/include/zarc/core.h": '#include "../src/core.c"\n'})
        model = _model_with(exceptions=[])
        result = census.evaluate(model, base / "src" / "runtime", base)
        self.assertEqual({v["class"] for v in result["violations"]}, {"parent_escape"})

    def test_a_stale_exception_is_refused(self):
        base = self._tree({"src/runtime/core/src/core.c": '#include "zarc/core.h"\n'})
        model = _model_with(exceptions=[{
            "file": "src/runtime/core/src/removed.c", "class": "vendor_sdk",
            "include": "openssl/evp.h", "count": 1, "reason": "gone", "evidence": "none"}])
        result = census.evaluate(model, base / "src" / "runtime", base)
        self.assertEqual([d["state"] for d in result["divergences"]].count("stale exception"), 1)

    def test_an_exception_whose_count_grew_is_refused(self):
        base = self._tree({"src/runtime/core/src/core.c":
                           '#include <openssl/evp.h>\n#include <openssl/evp.h>\n'})
        model = _model_with(exceptions=[{
            "file": "src/runtime/core/src/core.c", "class": "vendor_sdk",
            "include": "openssl/evp.h", "count": 1, "reason": "one declared edge",
            "evidence": "package-scope.md"}])
        result = census.evaluate(model, base / "src" / "runtime", base)
        states = [d["state"] for d in result["divergences"]]
        self.assertIn("exception count drift", states)
        self.assertEqual(len(result["violations"]), 2,
                         "the undeclared extra must stay a violation, not be absorbed")

    def test_a_source_file_outside_every_layer_is_refused(self):
        base = self._tree({"src/runtime/core/unmodelled/new.c": '#include <zephyr/kernel.h>\n'})
        result = census.evaluate(MODEL, base / "src" / "runtime", base)
        self.assertEqual(result["unmodelled"], ["src/runtime/core/unmodelled/new.c"])

    def test_a_layer_that_matches_no_file_is_refused(self):
        base = self._tree({"src/runtime/core/src/core.c": '#include "zarc/core.h"\n'})
        result = census.evaluate(MODEL, base / "src" / "runtime", base)
        states = [d["state"] for d in result["divergences"]]
        self.assertIn("layer matches no file", states)


if __name__ == "__main__":
    unittest.main()
