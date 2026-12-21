# SPDX-License-Identifier: Apache-2.0
"""Declared clock quality gates the freshness verdict of the input-quality assessment."""
from copy import deepcopy
import unittest

from engineering.platform.inference_clock_binding import assess_with_declared_clock

POLICY = {"temperature": {"source": "fixture-sensor", "unit": "degC",
                          "preprocessing_sha256": "a" * 64, "max_age_ms": 20,
                          "minimum": -40, "maximum": 100}}
OBSERVATIONS = {"temperature": {"source": "fixture-sensor", "unit": "degC",
                                "preprocessing_sha256": "a" * 64, "timestamp_ms": 80,
                                "quality": "VALID", "value": 20}}


def clock(state="SYNCHRONIZED", **kwargs):
    return dict({"schema": "zarc.input-clock-declaration/1", "clock_ref": "clock-a",
                 "source": "fixture-clock", "synchronization_state": state,
                 "trust_anchor": "b" * 64, "max_age_ms": 30}, **kwargs)


class InferenceClockBindingTests(unittest.TestCase):
    def test_synchronized_clock_reports_the_underlying_assessment(self):
        original = deepcopy((POLICY, OBSERVATIONS))
        report = assess_with_declared_clock(POLICY, OBSERVATIONS, clock=clock(), now_ms=100)
        self.assertEqual(report["quality"], "VALID")
        self.assertEqual(report["features"][0]["age_ms"], 20)
        self.assertEqual(report["clock_quality"], "DECLARED_SYNCHRONIZED")
        self.assertEqual(report["source_authentication"], "NOT VERIFIED")
        self.assertEqual(report["inference_execution"], "NOT RUN")
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual((POLICY, OBSERVATIONS), original)

    def test_unsynchronized_and_unavailable_clock_withhold_freshness(self):
        for state in ("UNSYNCHRONIZED", "UNAVAILABLE"):
            with self.subTest(state=state):
                report = assess_with_declared_clock(POLICY, OBSERVATIONS, clock=clock(state), now_ms=100)
                self.assertEqual(report["quality"], "UNAVAILABLE")
                self.assertEqual(report["features"][0]["reasons"], ["CLOCK_QUALITY_UNAVAILABLE"])
                self.assertIsNone(report["features"][0]["age_ms"])
                self.assertEqual(report["clock_quality"], "DECLARED_" + state)
                self.assertFalse(report["deployment_authority"])

    def test_invalid_clock_declaration_refused(self):
        for change in ({"synchronization_state": "TRUSTED"}, {"clock_ref": ""},
                       {"trust_anchor": "short"}, {"max_age_ms": -1}, {"schema": "other"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                assess_with_declared_clock(POLICY, OBSERVATIONS, clock=clock(**change), now_ms=100)
        with self.assertRaises(ValueError):
            assess_with_declared_clock(POLICY, OBSERVATIONS, clock=clock(), now_ms=True)


if __name__ == "__main__":
    unittest.main()
