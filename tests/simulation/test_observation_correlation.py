# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.observation_correlation import compare_observations


class ObservationCorrelationTests(unittest.TestCase):
    def setUp(self):
        common = {"scenario": "bench", "source_commit": "a"*40,
                  "stimulus_sha256": "b"*64, "oracle_sha256": "c"*64}
        self.plan = {"schema": "zarc.correlation-plan/1", **common, "review_sha256": "d"*64,
                     "observables": {"marker": {"kind": "exact", "unit": "state", "tolerance": 0, "sample_count": 1},
                                     "count": {"kind": "integer", "unit": "counts", "tolerance": 5, "sample_count": 2}}}
        self.virtual = {"schema": "zarc.correlation-observations/1", **common, "environment": "SIL",
                        "provider": "virtual", "configuration_sha256": "e"*64, "artifact_sha256": "f"*64,
                        "instrument_sha256": None, "calibration_sha256": None,
                        "samples": [{"observable": "marker", "sequence": 0, "value": True, "uncertainty": 0, "quality": "VALID"},
                                    {"observable": "count", "sequence": 0, "value": 20, "uncertainty": 1, "quality": "VALID"},
                                    {"observable": "count", "sequence": 1, "value": 30, "uncertainty": 1, "quality": "VALID"}]}
        self.reference = deepcopy(self.virtual)
        self.reference.update(environment="PHYSICAL", provider="instrument-fixture",
                              instrument_sha256="1"*64, calibration_sha256="2"*64)

    def compare(self, **changes):
        args = {"expected_plan_sha256": sha256_object(self.plan),
                "expected_virtual_sha256": sha256_object(self.virtual),
                "expected_reference_sha256": sha256_object(self.reference)}
        return compare_observations(self.plan, self.virtual, self.reference, **{**args, **changes})

    def test_conservative_matching_and_provenance_limit(self):
        self.reference["samples"][1]["value"] = 23
        report = self.compare()
        self.assertEqual(report["counts"]["MATCH"], 3)
        self.assertEqual(report["comparison_result"], "MATCH")
        self.assertEqual(report["physical_provenance"], "NOT VERIFIED")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_inconclusive_mismatch_and_missing(self):
        self.reference["samples"][0]["value"] = 1  # not bool
        self.reference["samples"][1]["value"] = 24
        self.reference["samples"].pop()
        report = self.compare()
        self.assertEqual(report["counts"], {"MATCH": 0, "MISMATCH": 1, "INCONCLUSIVE": 1, "UNAVAILABLE": 1})
        self.assertEqual(report["comparison_result"], "HOLD")
        self.reference["samples"][1]["value"] = 28
        self.assertEqual(self.compare()["counts"]["MISMATCH"], 2)

    def test_pin_scope_and_calibration_refusals(self):
        with self.assertRaisesRegex(ValueError, "identity"):
            self.compare(expected_plan_sha256="0"*64)
        self.reference["calibration_sha256"] = None
        with self.assertRaisesRegex(ValueError, "calibration"):
            self.compare()
        self.reference["calibration_sha256"] = "2"*64
        self.reference["stimulus_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "scope"):
            self.compare()

    def test_duplicate_and_invalid_unavailable_refusal(self):
        self.reference["samples"].append(deepcopy(self.reference["samples"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.compare()
        self.reference["samples"].pop()
        self.reference["samples"][0]["quality"] = "UNAVAILABLE"
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.compare()

if __name__ == "__main__":
    unittest.main()
