"""Exercise candidate observation quality without granting inference authority."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.platform.inference_input_quality import assess_inputs


class InferenceInputQualityTests(unittest.TestCase):
    def setUp(self):
        self.policy = {"temperature": {"source": "fixture-sensor", "unit": "degC",
                                       "preprocessing_sha256": "a" * 64, "max_age_ms": 20,
                                       "minimum": -40, "maximum": 100}}
        self.samples = {"temperature": {"source": "fixture-sensor", "unit": "degC",
                                        "preprocessing_sha256": "a" * 64, "timestamp_ms": 80,
                                        "quality": "VALID", "value": 20}}

    def assess(self, samples):
        return assess_inputs(self.policy, samples, now_ms=100)

    def test_exact_freshness_boundary_and_provenance(self):
        before = deepcopy(self.samples)
        report = self.assess(self.samples)
        self.assertEqual(self.samples, before)
        self.assertEqual(report["quality"], "VALID")
        row = report["features"][0]
        self.assertEqual(row["declared_source"], "fixture-sensor")
        self.assertEqual(row["unit"], "degC")
        self.assertEqual(row["preprocessing_sha256"], "a" * 64)
        self.assertEqual(row["age_ms"], 20)
        self.assertEqual(report["source_authentication"], "NOT VERIFIED")
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["inference_execution"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_missing_stale_and_out_of_scope_inputs_unavailable(self):
        missing = self.assess({})
        self.assertEqual(missing["features"][0]["reasons"], ["MISSING"])
        for changes, reason in (
                ({"timestamp_ms": 79}, "STALE"),
                ({"timestamp_ms": 101}, "INVALID_TIME"),
                ({"timestamp_ms": True}, "INVALID_TIME"),
                ({"value": 101}, "OUT_OF_SCOPE"),
                ({"value": float("nan")}, "INVALID_VALUE"),
                ({"value": True}, "INVALID_VALUE"),
                ({"preprocessing_sha256": "b" * 64}, "PREPROCESSING_MISMATCH"),
                ({"unit": "degF"}, "UNIT_MISMATCH"),
                ({"source": "other"}, "SOURCE_MISMATCH"),
                ({"quality": "UNAVAILABLE"}, "SOURCE_QUALITY_UNAVAILABLE")):
            with self.subTest(reason=reason):
                sample = deepcopy(self.samples)
                sample["temperature"].update(changes)
                report = self.assess(sample)
                self.assertEqual(report["quality"], "UNAVAILABLE")
                self.assertIn(reason, report["features"][0]["reasons"])
                self.assertFalse(report["deployment_authority"])

    def test_invalid_policy_and_inventory_refused(self):
        for changes in ({"max_age_ms": -1}, {"minimum": 101},
                        {"maximum": float("inf")}, {"preprocessing_sha256": "bad"}):
            policy = deepcopy(self.policy)
            policy["temperature"].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                assess_inputs(policy, self.samples, now_ms=100)
        with self.assertRaises(ValueError):
            self.assess(dict(self.samples, unknown={}))
        with self.assertRaises(ValueError):
            assess_inputs(self.policy, self.samples, now_ms=True)


if __name__ == "__main__":
    unittest.main()
