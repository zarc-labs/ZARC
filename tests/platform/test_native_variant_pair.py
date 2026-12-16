# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.platform.native_variant import generate_devicetree_overlay, generate_kconfig_fragment
from engineering.platform.native_variant_pair import review_variant_pair
from engineering.platform.variant_resolution import LAYERS, SCHEMA


class NativeVariantPairTests(unittest.TestCase):
    def setUp(self):
        layers = {name: {"revision": "r1", "fields": {}} for name in LAYERS}
        layers["features"]["fields"] = {"logging": True}
        layers["product_policy"]["fields"] = {"limit": 10}
        layers["board_wiring"]["fields"] = {"pin": 4}
        layers["kconfig"]["fields"] = {"logging": True, "limit": 10}
        layers["devicetree"]["fields"] = {"pin": 4}
        self.first = {"schema": SCHEMA, "variant": "a", "layers": layers}
        self.second = deepcopy(self.first)
        self.second["variant"] = "b"
        for layer in ("product_policy", "kconfig"):
            self.second["layers"][layer]["fields"]["limit"] = 20
        self.kwargs = {"expected_changed_keys": ["limit"],
                       "kconfig_allocation": {"logging": "CONFIG_LOG", "limit": "CONFIG_LIMIT"},
                       "overlay_allocation": {"pin": {"node": "fixture", "property": "pin"}},
                       "header_allocation": {"pin": "DT_N_S_fixture_P_pin"}}
        self.artifacts = self.make_artifacts()

    def make_artifacts(self):
        artifacts = {}
        for doc in (self.first, self.second):
            config = generate_kconfig_fragment(doc, allocation=self.kwargs["kconfig_allocation"])["fragment"]
            overlay = generate_devicetree_overlay(doc, allocation=self.kwargs["overlay_allocation"])["overlay"]
            pin = doc["layers"]["devicetree"]["fields"]["pin"]
            artifacts[doc["variant"]] = {"kconfig_fragment": config, "devicetree_overlay": overlay,
                                          "dot_config": config + b"# resolved fixture\n",
                                          "devicetree_header": f"#define DT_N_S_fixture_P_pin {pin}\n".encode()}
        return artifacts

    def review(self, **kwargs):
        return review_variant_pair(self.first, self.second, **(self.kwargs | {"artifacts": self.artifacts} | kwargs))

    def test_selected_policy_delta_matches_native_artifact_sets(self):
        before = deepcopy(self.artifacts)
        report = self.review()
        self.assertEqual(report, self.review())
        self.assertEqual(report["changed_keys"], ["limit"])
        self.assertEqual(report["selected_artifact_consistency"], "MATCH")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["build_provenance"], "NOT RUN")
        self.assertEqual(report["generic_source_equivalence"], "NOT RUN")
        a, b = (report["variants"][key]["artifacts_sha256"] for key in ("a", "b"))
        self.assertNotEqual(a["kconfig_fragment"], b["kconfig_fragment"])
        self.assertEqual(a["devicetree_overlay"], b["devicetree_overlay"])
        self.assertEqual(a["devicetree_header"], b["devicetree_header"])
        self.assertEqual(self.artifacts, before)

    def test_unallocated_deltas_and_ownership_changes_refused(self):
        for layer in ("board_wiring", "devicetree"):
            self.second["layers"][layer]["fields"]["pin"] = 5
        with self.assertRaisesRegex(ValueError, "actual selection delta"):
            self.review(artifacts=self.make_artifacts())
        self.second = deepcopy(self.first)
        self.second["variant"] = "b"
        del self.second["layers"]["product_policy"]["fields"]["limit"]
        self.second["layers"]["calibration"]["fields"]["limit"] = 20
        self.second["layers"]["kconfig"]["fields"]["limit"] = 20
        with self.assertRaisesRegex(ValueError, "ownership"):
            self.review()

    def test_wrong_expected_delta_or_variant_identity_refused(self):
        for expected in ([], ["limit", "limit"], ["unknown"], ["pin"], [True]):
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                self.review(expected_changed_keys=expected)
        self.second["variant"] = "a"
        with self.assertRaisesRegex(ValueError, "variant identity"):
            self.review()

    def test_generated_inputs_must_match_exact_bytes(self):
        for name in ("kconfig_fragment", "devicetree_overlay"):
            artifacts = deepcopy(self.artifacts)
            artifacts["b"][name] += b"\n"
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "generated input bytes differ"):
                self.review(artifacts=artifacts)

    def test_observed_outputs_must_match_selected_configuration(self):
        artifacts = deepcopy(self.artifacts)
        artifacts["b"]["dot_config"] = artifacts["a"]["dot_config"]
        with self.assertRaisesRegex(ValueError, "kconfig.limit"):
            self.review(artifacts=artifacts)
        artifacts = deepcopy(self.artifacts)
        artifacts["b"]["devicetree_header"] = b"#define DT_N_S_fixture_P_pin 5\n"
        with self.assertRaisesRegex(ValueError, "devicetree.pin"):
            self.review(artifacts=artifacts)

    def test_missing_extra_or_nonbyte_artifacts_refused(self):
        for artifacts in ({"a": self.artifacts["a"]},
                          self.artifacts | {"c": self.artifacts["a"]}):
            with self.assertRaisesRegex(ValueError, "incomplete variant artifact inventory"):
                self.review(artifacts=artifacts)
        for value in (None, "not bytes", bytearray(b"data")):
            artifacts = deepcopy(self.artifacts)
            artifacts["a"]["dot_config"] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "invalid artifact inventory"):
                self.review(artifacts=artifacts)

if __name__ == "__main__":
    unittest.main()
