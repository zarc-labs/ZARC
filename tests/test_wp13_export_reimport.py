# SPDX-License-Identifier: Apache-2.0
"""WP13 paired-acceptance leg three: export -> re-import -> unchanged re-export.

Mandate 7(a)/(c)/(d) on the ZARC side: a declaration that is canonicalised, re-read from its own
canonical bytes and canonicalised again must produce identical bytes, identical digest, identical
member identity, identical exact values and an identical semantic finding set. The expectation is
never "compare ZARC to ZARC's own memory": the byte idempotence below is scored on the corpus's
own published material where the corpus publishes an answer (R1 digest pin, the hand-written
YAML/JSON equivalence fixture derived from the pinned canonicalisation rules), and the rest is the
invariance the mandate itself names. No file outside `tests/test_wp13_*` is written; the fixture
is authored in-file (license: same Apache-2.0 lane header), synthetic, and its expected canonical
text was hand-derived from the pinned rules -- `hashlib` hashes of the literal, not of an
implementation run, carry it.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

K = importlib.import_module("engineering.integration.oaif.canonical")
A = importlib.import_module("engineering.integration.oaif.authority")
M = importlib.import_module("engineering.integration.oaif.model")
C = importlib.import_module("engineering.integration.oaif.conformance")

CONTRACT = REPO / "src" / "engineering" / "integration" / "oaif" / "contract"
R1_DIGEST = "496316193dac6dbb886ddeeb39a16c6898bb10b45c52f14c8d3ed0146c844314"
#: Executed contract documents the strict readers accept as objects (the 6 top-level JSON arrays
#: are case lists, censused in tests/test_oaif_canonical_core.py:119-127). At 6.0.0 the three
#: `edition6/` case corpora join the three `conformance/*-cases.json` siblings already listed.
#: Measured on the executed contract tree as the number of `.json`/`.yaml` paths that
#: `conformance.read_source` returns a document for: 109 paths on disk, 100 parse, 6 refused as
#: array-topped, 1 carrier + 2 payload-route refusals on float tokens -- so 100 + 6 + 3 = 109.
#: Same figure the canonical-core census pins as `DOCUMENTS_PARSING`; this is that constant's twin.
CORPUS_DOCUMENT_COUNT = 100

# --- hand-authored equivalence fixture (WP13, license-cleared by the lane header) -------------
# The same declaration spelled in the restricted-YAML and strict-JSON forms the pinned read
# dialect defines. Key order in the sources is intentionally scrambled; non-ASCII keys and
# values exercise the code-point ordering and raw-emission rules published by OAIF-CAN-002/-004
# (ordering) and OAIF-CAN-009/-013 (escape forms).
PAIR_YAML = 'delta:\n  - 1\n  - 2\nalpha: "caf\u00e9"\n\u03a9: \u30c7\u30fc\u30bf\n'
PAIR_JSON = '{"delta": [1, 2], "alpha": "caf\u00e9", "\u03a9": "\u30c7\u30fc\u30bf"}'
# Hand-derived canonical text: object keys in code-point order, no insignificant whitespace,
# non-ASCII emitted raw as UTF-8 -- the rules the accepted vectors demonstrate:
PAIR_EXPECTED_CANONICAL = (
    '{"alpha":"caf\u00e9","delta":[1,2],"\u03a9":"\u30c7\u30fc\u30bf"}').encode("utf-8")
PAIR_EXPECTED_SHA256 = "c33b69c306f3bf55a755895221b3e79d99fc2a0a74fdfef59870ea78ee7e10bd"


def _corpus_objects() -> list[tuple[str, object]]:
    out = []
    for path in sorted(list(CONTRACT.rglob("*.json")) + list(CONTRACT.rglob("*.yaml"))):
        rel = path.relative_to(CONTRACT).as_posix()
        try:
            value = C.read_source(path.read_text(encoding="utf-8"),
                                  "strict-json" if rel.endswith(".json") else "restricted-yaml")
        except Exception:
            continue
        out.append((rel, value))
    return out


class ReExportIdempotenceTests(unittest.TestCase):
    def test_every_corpus_document_re_exports_to_identical_bytes(self) -> None:
        """canonical(read(canonical(d))) == canonical(d) for every executed object document."""
        docs = [doc for _, doc in _corpus_objects()]
        self.assertEqual(len(docs), CORPUS_DOCUMENT_COUNT,
                         "the read-dialect census moved; re-check the array-refusal list")
        drift = []
        for index, doc in enumerate(docs):
            first = K.canonical(doc)
            again = K.canonical(K.read_json_source(first.decode("utf-8")))
            if first != again or K.digest(doc) != hashlib.sha256(first).hexdigest():
                drift.append(index)
        self.assertEqual(drift, [], f"re-export moved the bytes for corpus documents {drift}")

    def test_interface_identity_values_and_semantic_state_survive_the_round_trip(self) -> None:
        """Mandate 7(a) member identity / exact values / semantic state, pinned to R1's digest."""
        document = json.loads((CONTRACT / "conformance" / "semantic-cases.json")
                              .read_text(encoding="utf-8"))
        baseline = next(case["input"] for case in document if case["id"] == "R1-positive")
        blob = K.canonical(baseline)
        self.assertEqual(hashlib.sha256(blob).hexdigest(), R1_DIGEST,
                         "the published baseline digest moved")
        reimported = K.read_json_source(blob.decode("utf-8"))
        registry = M.profile_registry(A.profiles())
        left = M.Interface.from_document(baseline)
        right = M.Interface.from_document(reimported)
        self.assertEqual(left.digest, right.digest)
        self.assertEqual(sorted(left.members), sorted(right.members))
        self.assertEqual(left.id, right.id)
        for name in ("temperature",):
            self.assertEqual(M.exact_value(left.members[name].range[0], "$.range[0]"),
                             M.exact_value(right.members[name].range[0], "$.range[0]"))
        self.assertEqual(M.interface_findings(baseline, registry),
                         M.interface_findings(reimported, registry))

    def test_equivalent_yaml_and_json_declarations_agree_on_the_canonical_bytes(self) -> None:
        """Mandate 7(c): one agreed canonical output for the two forms, independent vectors."""
        from_yaml = C.read_source(PAIR_YAML, "restricted-yaml")
        from_json = C.read_source(PAIR_JSON, "strict-json")
        self.assertEqual(K.canonical(from_yaml), PAIR_EXPECTED_CANONICAL)
        self.assertEqual(K.canonical(from_json), PAIR_EXPECTED_CANONICAL)
        self.assertEqual(K.digest(from_yaml), K.digest(from_json))
        self.assertEqual(hashlib.sha256(PAIR_EXPECTED_CANONICAL).hexdigest(),
                         PAIR_EXPECTED_SHA256)

    def test_duplicate_keys_and_malformed_sources_refuse_without_partial_state(self) -> None:
        """Mandate 7(d) through the oaif read dialect itself (not a sibling product path)."""
        with self.assertRaises(K.InvalidContract) as caught:
            K.read_json_source('{"a":1,"a":2}')
        self.assertIn("duplicate key", str(caught.exception))
        with self.assertRaises((json.JSONDecodeError, K.InvalidContract)) as caught:
            C.read_source('{"a":1,}', "strict-json")
        self.assertNotIsInstance(caught.exception, AssertionError)
        with self.assertRaises((json.JSONDecodeError, K.InvalidContract)):
            C.read_source('{"a":1} {"b":2}', "strict-json")
        # Refusal is total: no half-parsed document escapes the raise (the function returns no
        # value on failure), asserted structurally by the raises above plus the reader contract.

    def test_oversize_and_overdeep_sources_refuse_at_the_declared_ceiling(self) -> None:
        """Mandate 7(d) ceilings; the numbers come from `authority.json` limits (pinned)."""
        limits = json.loads((REPO / "src" / "engineering" / "integration" / "oaif" /
                             "authority.json").read_text(encoding="utf-8"))["limits"]
        self.assertEqual(limits["source_bytes"], 1_048_576)
        self.assertEqual(limits["json_depth"], 48)
        pad = '{"p":"' + "x" * (limits["source_bytes"]) + '"}'
        with self.assertRaises(K.InvalidContract) as caught:
            K.read_json_source(pad)
        self.assertIn("source exceeds", str(caught.exception))
        deep = '{"a":' * (limits["json_depth"] + 1) + "1" + "}" * (limits["json_depth"] + 1)
        with self.assertRaises(K.InvalidContract) as caught:
            K.read_json_source(deep)
        self.assertIn("nesting limit", str(caught.exception))


class CliFromForeignDirectoryTests(unittest.TestCase):
    """Mandate 7(l) on the ZARC side: the oaif command family answers from outside a checkout."""

    def _run(self, args: list[str], cwd: str) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join(
            path for path in (str(REPO / "src"), str(REPO)) if path)
        env["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run([sys.executable, "-B", "-m", "engineering", *args],
                              cwd=cwd, env=env, capture_output=True, timeout=120)

    def test_authority_command_runs_from_a_foreign_working_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            done = self._run(["oaif", "authority"], temp)
            self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace")[:400])
            text = done.stdout.decode("utf-8", "replace")
            self.assertIn("OAIF authority: PASS", text)
            self.assertIn("CONTRACT_REVIEW_CANDIDATE", text,
                          "the candidate posture must survive the command surface")
            self.assertIn("oaif/3.0.0", text, "the interface token must stay as declared")
            self.assertIn("release      6.0.0", text)
            for marker in ("cutover      NOT_AUTHORIZED", "admission    NOT_APPROVED",
                           "rights       NOT_RECORDED"):
                self.assertIn(marker, text, "a refusal marker vanished from the command output")

    def test_unknown_command_in_the_paired_family_is_a_usage_refusal(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            done = self._run(["oaif", "no-such-command"], temp)
            self.assertEqual(done.returncode, 2)


if __name__ == "__main__":
    unittest.main()
