"""Synthetic maintenance measurement regressions; no physical qualification."""
# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.services.maintenance_turnaround import STAGES, _digest, evaluate

REV = "a" * 40


class MaintenanceTurnaroundTests(unittest.TestCase):
    def setUp(self):
        self.plan = {"scenario": "benign-fixture", "target": "ecu-fixture",
                     "clock": "observer-clock", "observer": "observer",
                     "roles": {s: s + "-owner" for s in STAGES},
                     "budgets_ns": {s: 10 for s in STAGES},
                     "total_budget_ns": 30, "source_commit": REV}
        self.obs = [{"stage": s, "timestamp_ns": t, "target": self.plan["target"],
                     "clock": self.plan["clock"], "observer": self.plan["observer"],
                     "actor": self.plan["roles"].get(s, "observer"),
                     "result": "OBSERVED", "evidence_sha256": str(i + 1) * 64}
                    for i, (s, t) in enumerate(zip(("start",) + STAGES, (100, 110, 120, 130)))]

    def run_report(self, obs=None, plan=None, pin=None):
        p = self.plan if plan is None else plan
        return evaluate(p, self.obs if obs is None else obs,
                        expected_plan_sha256=_digest(p) if pin is None else pin,
                        source_commit=REV)

    def test_exact_budget_and_deterministic_digest(self):
        result = self.run_report()
        self.assertEqual(result["measurement_state"], "WITHIN_BUDGET")
        self.assertEqual(result["restoration_elapsed_ns"], 30)
        self.assertEqual([r["elapsed_ns"] for r in result["rows"]], [10, 10, 10])
        self.assertEqual(result, self.run_report())
        self.assertEqual(result["report_sha256"],
                         _digest({k: v for k, v in result.items() if k != "report_sha256"}))
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["physical_qualification"], "NOT RUN")

    def test_phase_and_total_budget_exceeded(self):
        obs = copy.deepcopy(self.obs)
        obs[1]["timestamp_ns"] += 1
        self.assertEqual(self.run_report(obs)["measurement_state"], "BUDGET_EXCEEDED")
        plan = copy.deepcopy(self.plan)
        plan["total_budget_ns"] = 29
        self.assertEqual(self.run_report(plan=plan)["measurement_state"], "BUDGET_EXCEEDED")

    def test_incomplete_and_unavailable_never_restore(self):
        report = self.run_report(self.obs[:2])
        self.assertEqual(report["measurement_state"], "INCOMPLETE")
        self.assertIsNone(report["restoration_elapsed_ns"])
        obs = copy.deepcopy(self.obs[:3])
        obs[-1]["result"] = "UNAVAILABLE"
        report = self.run_report(obs)
        self.assertEqual(report["measurement_state"], "UNAVAILABLE")
        self.assertIsNone(report["restoration_elapsed_ns"])
        self.assertEqual(report["rows"][1]["budget_state"], "NOT MEASURED")
        self.assertEqual(report["rows"][2]["result"], "NOT RUN")
        with self.assertRaises(ValueError):
            self.run_report(obs + self.obs[3:])

    def test_refuses_wrong_identity_order_role_and_clock(self):
        for index, field, value in ((1, "target", "wrong"), (1, "clock", "wrong"),
                                    (1, "actor", "observer"), (1, "observer", "wrong"),
                                    (2, "timestamp_ns", 99), (1, "timestamp_ns", True),
                                    (2, "stage", "restoration"), (1, "evidence_sha256", "bad"),
                                    (1, "result", "APPROVED")):
            obs = copy.deepcopy(self.obs)
            obs[index][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.run_report(obs)
        with self.assertRaises(ValueError):
            self.run_report(pin="b" * 64)

    def test_rejects_bad_plan(self):
        for field, value in (("source_commit", "b" * 40), ("total_budget_ns", 0),
                             ("roles", {s: "observer" for s in STAGES}),
                             ("budgets_ns", {s: True for s in STAGES})):
            plan = copy.deepcopy(self.plan)
            plan[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.run_report(plan=plan)

if __name__ == "__main__":
    unittest.main()
