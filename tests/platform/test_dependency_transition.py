# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest
from engineering.local_exchange.serialization import sha256_object
from engineering.platform.dependency_transition import dependency_transition


class DependencyTransitionTests(unittest.TestCase):
    def setUp(self):
        dep = {"version": "1", "owner": "platform", "critical": True,
               "support": "ENDED", "evidence_sha256": "a"*64}
        config = {"owner": "integration", "depends_on": [], "providers": ["DEP-001"],
                  "maintenance": "Maintain deployed fixtures", "verification": ["test-1"]}
        self.inventory = {"schema": "zarc.dependency-transition-inventory/1",
                          "dependencies": {"DEP-001": dep, "DEP-002": {**dep, "support": "SUPPORTED"}},
                          "configurations": {"base": config,
                              "derived": {**config, "depends_on": ["base"], "providers": []},
                              "independent": {**config, "providers": ["DEP-002"]}}}
        self.notice = {"schema": "zarc.dependency-discontinuation/1", "dependency": "DEP-001",
                       "version": "1", "event": "SUPPORT_ENDED", "effective": "2026-01-01",
                       "decision_due": "2026-01-31", "owner": "platform", "source_sha256": "b"*64}
        plan = {"alternative": "DEP-002", "migration_path": "Replace selected provider in fixture",
                "verification": ["test-1"], "customer_responsibility": "Review migration window",
                "residual_risk": "Independent verification remains open",
                "feasibility_sha256": "c"*64, "owner": "integration"}
        self.plans = {"base": deepcopy(plan), "derived": deepcopy(plan)}

    def evaluate(self, **kwargs):
        args = {"expected_inventory_sha256": sha256_object(self.inventory),
                "expected_notice_sha256": sha256_object(self.notice),
                "expected_plans_sha256": sha256_object(self.plans), "as_of": "2026-01-15"}
        return dependency_transition(self.inventory, self.notice, self.plans, **{**args, **kwargs})

    def test_direct_and_transitive_impact(self):
        result = self.evaluate()
        self.assertEqual(result, self.evaluate())
        report = result["record"]
        self.assertEqual(report["decision"], "REVIEW_CANDIDATE")
        self.assertEqual([r["configuration"] for r in report["affected_configurations"]], ["base", "derived"])
        self.assertTrue(report["affected_configurations"][0]["direct"])
        self.assertEqual(report["affected_configurations"][1]["affected_dependencies"], ["base"])
        self.assertEqual(report["unaffected_configurations"], ["independent"])
        self.assertFalse(report["release_approved"])

    def test_missing_and_incomplete_plan(self):
        self.plans.pop("derived")
        self.plans["base"].update(alternative=None, feasibility_sha256=None, verification=[],
                                  customer_responsibility=None)
        report = self.evaluate(as_of="2026-02-01")["record"]
        self.assertEqual(report["decision"], "HOLD")
        self.assertEqual(set(report["affected_configurations"][0]["reasons"]),
                         {"DECISION_OVERDUE", "ALTERNATIVE_UNAVAILABLE", "FEASIBILITY_UNVERIFIED",
                          "REVERIFICATION_INCOMPLETE", "CUSTOMER_RESPONSIBILITY_UNRESOLVED"})
        self.assertIn("MISSING_TRANSITION_PLAN", report["affected_configurations"][1]["reasons"])

    def test_invalid_fingerprint_and_cycle(self):
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.evaluate(expected_notice_sha256="0"*64)
        self.inventory["configurations"]["base"]["depends_on"] = ["derived"]
        with self.assertRaisesRegex(ValueError, "cyclic"):
            self.evaluate()

    def test_unavailable_alternative_and_unexpected_plan(self):
        self.inventory["dependencies"]["DEP-002"]["support"] = "UNKNOWN"
        self.assertEqual(self.evaluate()["record"]["decision"], "HOLD")
        self.plans["independent"] = self.plans["base"]
        with self.assertRaisesRegex(ValueError, "unexpected"):
            self.evaluate()

if __name__ == "__main__":
    unittest.main()
