# SPDX-License-Identifier: Apache-2.0
"""Golden advisory-output boundaries; a consumer decision is never a physical state."""
from copy import deepcopy
import unittest

from engineering.platform.advisory_output_provenance import assess_advisory_output

POLICY = {"schema": "zarc.advisory-output-policy/1", "policy_ref": "policy-a",
          "model_id": "linear", "model_sha256": "a" * 64, "runtime": "reference/1",
          "min_confidence": 0.5, "max_age_ms": 10, "advisory_semantics": "ADVISORY",
          "expected_restart_epoch": 1}


def output(**kwargs):
    return dict({"schema": "zarc.advisory-output/1", "advisory_ref": "adv-1",
                 "provider_ref": "provider-a", "model_id": "linear", "model_sha256": "a" * 64,
                 "created_at": 95, "expires_at": 105, "confidence": 0.9,
                 "uncertainty_metric": "sigma", "input_sha256": "b" * 64,
                 "semantics": "ADVISORY", "restart_epoch": 1}, **kwargs)


def allocations():
    return [{"schema": "zarc.runtime-allocation/1", "allocation_ref": "alloc-local",
             "kind": "LOCAL_RUNTIME", "runtime": "reference/1", "budget_cpu_ns": 1000},
            {"schema": "zarc.runtime-allocation/1", "allocation_ref": "alloc-host",
             "kind": "EXTERNAL_HOST", "runtime": "host-runner", "budget_cpu_ns": 5000}]


class AdvisoryOutputProvenanceTests(unittest.TestCase):
    def assess(self, record=None, policy=None, rows=None, now_ms=100):
        return assess_advisory_output(record if record is not None else output(),
                                      policy=policy or POLICY, now_ms=now_ms,
                                      allocations=rows if rows is not None else allocations())

    def test_golden_usable_output_is_advisory_and_authority_free(self):
        original = deepcopy((POLICY, output(), allocations()))
        report = self.assess()
        self.assertEqual(report["consumer_decision"], "USABLE")
        self.assertEqual(report["unusable_reasons"], [])
        self.assertEqual(report["semantics"], "ADVISORY")
        self.assertEqual(report["allocations_recorded_separately"], True)
        self.assertEqual(sorted(report["allocations"]), ["EXTERNAL_HOST", "LOCAL_RUNTIME"])
        self.assertFalse(report["confirmed_physical_state"])
        self.assertFalse(report["execution_authority"])
        self.assertFalse(report["acceptance_authority"])
        self.assertFalse(report["physical_authority"])
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["independent_review"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual((POLICY, output(), allocations()), original)

    def test_golden_unusable_boundaries_are_each_reported(self):
        cases = (({"provider_ref": ""}, "MISSING_IDENTITY"),
                 ({"model_sha256": "short"}, "MISSING_MODEL_IDENTITY"),
                 ({"model_sha256": "c" * 64}, "VERSION_MISMATCH"),
                 ({"model_id": "other"}, "VERSION_MISMATCH"),
                 ({"confidence": 0.1}, "LOW_CONFIDENCE"),
                 ({"confidence": True}, "INVALID_CONFIDENCE"),
                 ({"uncertainty_metric": ""}, "MISSING_UNCERTAINTY_METRIC"),
                 ({"expires_at": 90}, "EXPIRED"),
                 ({"created_at": 50}, "STALE"),
                 ({"created_at": 101}, "INVALID_TIME"),
                 ({"semantics": "CONFIRMED_STATE"}, "NON_ADVISORY_SEMANTICS"),
                 ({"restart_epoch": 2}, "PROVIDER_RESTART"),
                 ({"restart_epoch": True}, "INVALID_RESTART_EPOCH"))
        for change, reason in cases:
            with self.subTest(reason=reason, change=change):
                report = self.assess(record=output(**change))
                self.assertEqual(report["consumer_decision"], "UNUSABLE")
                self.assertIn(reason, report["unusable_reasons"])
                self.assertFalse(report["confirmed_physical_state"])
                self.assertFalse(report["physical_authority"])

    def test_boundary_reasons_accumulate_without_granting_anything(self):
        report = self.assess(record=output(confidence=0.1, expires_at=90, restart_epoch=7))
        self.assertEqual(sorted(report["unusable_reasons"]),
                         ["EXPIRED", "LOW_CONFIDENCE", "PROVIDER_RESTART"])
        for key in ("execution_authority", "acceptance_authority", "physical_authority",
                    "deployment_authority"):
            self.assertFalse(report[key])

    def test_allocation_and_policy_malformation_refused(self):
        for rows in ([allocations()[0]], allocations() + [allocations()[0]],
                     [dict(allocations()[0], kind="BOTH")], []):
            with self.subTest(rows=len(rows)), self.assertRaises(ValueError):
                self.assess(rows=rows)
        for change in ({"min_confidence": 2}, {"max_age_ms": -1},
                       {"advisory_semantics": "CONFIRMED"}, {"expected_restart_epoch": True}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.assess(policy=dict(POLICY, **change))
        with self.assertRaises(ValueError):
            self.assess(now_ms=True)
        with self.assertRaises(ValueError):
            self.assess(record=dict(output(), schema="other"))


if __name__ == "__main__":
    unittest.main()
