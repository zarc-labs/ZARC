# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.interference_allocation import review_interference


def policy():
    return {"schema": "zarc.interference-policy/1", "policy_ref": "interference-policy-1",
            "criticality_order": ["QM", "ASIL_B"], "required_coverage": ["QM", "ASIL_B"],
            "max_partitions": 8}


def partition(ref, criticality, **allocations):
    return {"partition_ref": ref, "criticality": criticality, "allocations": allocations}


def allocation(mode="EXCLUSIVE", budget=1024, deadline_ms=None):
    return {"mode": mode, "budget": budget, "deadline_ms": deadline_ms}


class InterferenceAllocationTests(unittest.TestCase):
    def review(self, partitions, bound=None, bound_policy=None):
        return review_interference(partitions, policy=policy() if bound_policy is None else bound_policy,
                                   now_ms=1000 if bound is None else bound)

    def clean(self):
        return [partition("safety", "ASIL_B", memory=allocation(), timing=allocation(deadline_ms=10)),
                partition("comfort", "QM", memory=allocation(mode="SHARED", budget=512),
                          timing=allocation(mode="SHARED", budget=256, deadline_ms=50),
                          power=allocation(mode="ARBITRATED", budget=1, deadline_ms=5))]

    def test_clean_allocation_never_claims_freedom_from_interference(self):
        report = self.review(self.clean())
        self.assertEqual(report["state"], "ALLOCATED_NO_INTERFERENCE")
        self.assertEqual(report["findings"], [])
        self.assertFalse(report["freedom_from_interference_demonstrated"])
        self.assertEqual(report["independent_analysis"], "NOT RUN")
        self.assertEqual(report["on_target_measurement"], "NOT RUN")
        self.assertFalse(report["physical_authority"])
        self.assertFalse(report["execution_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_exclusive_conflict_is_detected_and_is_the_discriminator(self):
        conflicting = self.clean() + [partition("diag", "QM",
                                                memory=allocation(budget=256))]
        report = self.review(conflicting)
        self.assertEqual(report["state"], "INTERFERENCE_DETECTED")
        self.assertIn(["EXCLUSIVE_CONFLICT", "memory"], report["finding_kinds"])
        relaxed = [entry if entry["partition_ref"] != "safety" else
                   dict(entry, allocations={"memory": allocation(mode="SHARED", budget=1024),
                                            "timing": entry["allocations"]["timing"]})
                   for entry in conflicting]
        self.assertNotIn(["EXCLUSIVE_CONFLICT", "memory"], self.review(relaxed)["finding_kinds"])

    def test_timing_inversion_and_shared_power_without_arbitration(self):
        inverted = self.clean() + [partition("diagnostic", "QM",
                                             timing=allocation(mode="SHARED", budget=256,
                                                               deadline_ms=1))]
        self.assertIn(["TIMING_INVERSION", "timing"], self.review(inverted)["finding_kinds"])
        unarbitrated = self.clean() + [partition("diagnostic", "QM",
                                                 power=allocation(mode="SHARED", budget=1,
                                                                  deadline_ms=5))]
        report = self.review(unarbitrated)
        self.assertEqual(report["state"], "ARBITRATION_UNDECLARED")
        undeclared = self.clean() + [partition("diagnostic", "QM",
                                               timing=allocation(mode="SHARED", budget=256))]
        self.assertIn(["SHARED_TIMING_UNDECLARED", "timing"],
                      self.review(undeclared)["finding_kinds"])

    def test_coverage_gap_is_reported(self):
        report = self.review(self.clean()[:1])
        self.assertEqual(report["state"], "COVERAGE_INCOMPLETE")
        self.assertEqual(report["missing_criticality"], ["QM"])

    def test_invalid_policy_and_partitions(self):
        for row in (dict(partition("p", "ASIL_B"), schema="other"),
                    dict(partition("p", "QM"), criticality="ASIL_Z"),
                    dict(partition("p", "QM"), allocations={}),
                    partition("p", "QM", memory={"mode": "EXCLUSIVE", "budget": -1}),
                    partition("p", "QM", memory={"mode": "SHARED", "budget": 1,
                                                 "deadline_ms": True}),
                    partition("p", "QM", cache=allocation()),
                    partition("p", "QM", memory=allocation(budget=1.0))):
            with self.subTest(row=sorted(row)), self.assertRaises(ValueError):
                self.review([row])
        with self.assertRaises(ValueError):
            self.review(self.clean() + self.clean())
        with self.assertRaises(ValueError):
            self.review(self.clean(), bound=-1)
        with self.assertRaises(ValueError):
            self.review(self.clean(), bound_policy=dict(policy(), criticality_order=["QM", "QM"]))


if __name__ == "__main__":
    unittest.main()
