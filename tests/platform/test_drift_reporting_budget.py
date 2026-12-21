# SPDX-License-Identifier: Apache-2.0
"""Drift replay inside an allocated reporting delay and retention/processing budget."""
from copy import deepcopy
import unittest

from engineering.platform.drift_reporting_budget import replay_distribution_change

MODEL_SHA = "a" * 64
POLICY = {"model_sha256": MODEL_SHA, "feature": "fixture", "unit": "count",
          "reference_mean": 10, "max_mean_shift": 2, "min_samples": 2,
          "max_samples": 3, "max_age_ms": 10}


def samples(values):
    return [{"model_sha256": MODEL_SHA, "feature": "fixture", "unit": "count",
             "timestamp_ms": 90 + index, "quality": "VALID", "value": value}
            for index, value in enumerate(values)]


class DriftReportingBudgetTests(unittest.TestCase):
    def setUp(self):
        self.budget = {"schema": "zarc.drift-reporting-budget-allocation/1",
                       "budget_ref": "budget-a", "max_reporting_delay_ms": 10,
                       "max_retained_samples": 3, "max_processed_samples": 3,
                       "approval_record_sha256": "b" * 64}

    def replay(self, values, budget=None, now_ms=100):
        return replay_distribution_change(POLICY, samples(values),
                                          budget=budget or self.budget, now_ms=now_ms)

    def test_benign_replay_reported_within_allocated_delay(self):
        original = deepcopy((POLICY, self.budget))
        report = self.replay([11, 13])
        self.assertEqual(report["drift_state"], "WITHIN_DECLARED_LIMIT")
        self.assertEqual(report["state"], "WITHIN_DECLARED_LIMIT")
        self.assertEqual(report["reporting_delay_ms"], 9)
        self.assertEqual(report["mean_delta_numerator"], 4)
        self.assertEqual(report["samples_retained"], False)
        self.assertEqual(report["model_modified"], False)
        self.assertEqual(report["source_authentication"], "NOT VERIFIED")
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual((POLICY, self.budget), original)

    def test_configured_deviation_is_reported(self):
        shifted = self.replay([13, 14])
        self.assertEqual(shifted["drift_state"], "DEVIATION")
        self.assertEqual(shifted["state"], "DEVIATION_REPORTED_WITHIN_BOUND")
        self.assertEqual(shifted["mean_delta_numerator"], 7)

    def test_reporting_delay_beyond_allocation_and_unavailable_replay(self):
        late = self.replay([11, 13], budget=dict(self.budget, max_reporting_delay_ms=5))
        self.assertEqual(late["state"], "REPORTING_DELAY_EXCEEDED")
        self.assertGreater(late["reporting_delay_ms"], 5)
        stale_rows = [dict(row, timestamp_ms=84 + index)
                      for index, row in enumerate(samples([11, 13]))]
        stale = replay_distribution_change(POLICY, stale_rows,
                                           budget=dict(self.budget, max_reporting_delay_ms=20),
                                           now_ms=100)
        self.assertEqual(stale["drift_state"], "UNAVAILABLE")
        self.assertEqual(stale["state"], "UNAVAILABLE")
        self.assertEqual(stale["unavailable_samples"], 2)

    def test_retention_and_processing_bounds_refused(self):
        with self.assertRaises(ValueError):
            self.replay([11, 13, 10], budget=dict(self.budget, max_retained_samples=2))
        with self.assertRaises(ValueError):
            self.replay([11, 13], budget=dict(self.budget, max_processed_samples=1))
        for change in ({"max_reporting_delay_ms": -1}, {"approval_record_sha256": "short"},
                       {"budget_ref": ""}, {"schema": "other"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.replay([11, 13], budget=dict(self.budget, **change))
        with self.assertRaises(ValueError):
            self.replay([11, 13], now_ms=True)


if __name__ == "__main__":
    unittest.main()
