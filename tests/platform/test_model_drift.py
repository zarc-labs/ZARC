"""Exercise the selected bounded observation-only monitoring candidate."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.platform.model_drift import summarize_drift


class ModelDriftTests(unittest.TestCase):
    def setUp(self):
        self.policy = {"model_sha256": "a" * 64, "feature": "fixture",
                       "unit": "count", "reference_mean": 10, "max_mean_shift": 2,
                       "min_samples": 2, "max_samples": 3, "max_age_ms": 10}

    def samples(self, values):
        return [{"model_sha256": "a" * 64, "feature": "fixture", "unit": "count",
                 "timestamp_ms": 90 + index, "quality": "VALID", "value": value}
                for index, value in enumerate(values)]

    def test_exact_limit_and_distribution_shift(self):
        samples = self.samples([11, 13])
        original = deepcopy(samples)
        report = summarize_drift(self.policy, samples, now_ms=100)
        self.assertEqual(report["state"], "WITHIN_DECLARED_LIMIT")
        self.assertEqual(report["mean_delta_numerator"], 4)
        self.assertEqual(report["mean_delta_denominator"], 2)
        self.assertEqual(samples, original)
        shifted = summarize_drift(self.policy, self.samples([13, 14]), now_ms=100)
        self.assertEqual(shifted["state"], "DEVIATION")
        self.assertFalse(shifted["deployment_authority"])
        self.assertEqual(shifted["acceptance"], "NOT RUN")

    def test_insufficient_invalid_and_stale_samples(self):
        self.assertEqual(summarize_drift(self.policy, self.samples([10]), now_ms=100)["state"],
                         "UNAVAILABLE")
        for change in ({"quality": "UNAVAILABLE"}, {"value": True}, {"timestamp_ms": 89}):
            samples = self.samples([10, 10])
            samples[0].update(change)
            report = summarize_drift(self.policy, samples, now_ms=100)
            self.assertEqual(report["state"], "UNAVAILABLE")
            self.assertEqual(report["unavailable_samples"], 1)

    def test_inventory_identity_and_clock_refusals(self):
        with self.assertRaises(ValueError):
            summarize_drift(self.policy, self.samples([10, 10, 10, 10]), now_ms=100)
        for change in ({"model_sha256": "b" * 64}, {"timestamp_ms": 91},
                       {"timestamp_ms": 101}, {"unit": "other"}):
            samples = self.samples([10, 10])
            samples[0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                summarize_drift(self.policy, samples, now_ms=100)
        with self.assertRaises(ValueError):
            summarize_drift(dict(self.policy, max_samples=257), [], now_ms=100)

if __name__ == "__main__":
    unittest.main()
