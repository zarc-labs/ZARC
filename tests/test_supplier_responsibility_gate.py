# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.tooling.governance.supplier_responsibility_gate import digest, reconcile


class SupplierResponsibilityGateTests(unittest.TestCase):
    def setUp(self):
        self.dep = {"version": "1.2", "artifact_sha256": "a" * 64}
        self.inventory = {"schema": "zarc.supplier-dependency-inventory/1",
                          "supplier": "fixture", "configuration": "config",
                          "dependencies": {"dep-a": dict(self.dep)}}
        self.row = {**self.dep, "maintenance_owner": "supplier", "change_impact_owner": "integrator",
                    "escalation_owner": "program", "maintenance_scope": "upstream fixes",
                    "impact_scope": "configuration review", "approval": {
                        "reviewer": "owner", "decision": "APPROVED", "record_sha256": "b" * 64}}
        self.allocation = {"schema": "zarc.supplier-responsibilities/1", "supplier": "fixture",
                           "configuration": "config", "responsibilities": {"dep-a": self.row}}

    def check(self):
        self.allocation["inventory_sha256"] = digest(self.inventory)
        return reconcile(self.inventory, self.allocation, inventory_sha256=digest(self.inventory),
                         allocation_sha256=digest(self.allocation))

    def test_complete_records_not_acceptance(self):
        result = self.check()
        self.assertEqual(result["development_verdict"], "RECORDS_COMPLETE")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["approval_authenticity"], "NOT VERIFIED")

    def test_missing_dependency_assignment_holds(self):
        self.inventory["dependencies"]["dep-b"] = dict(self.dep)
        result = self.check()
        self.assertEqual(result["development_verdict"], "HOLD")
        self.assertEqual(result["rows"][1]["reasons"], ["RESPONSIBILITY_MISSING"])

    def test_missing_owner_scope_and_approval_hold(self):
        self.row.update(maintenance_owner=None, impact_scope=None, approval=None)
        self.assertEqual(self.check()["rows"][0]["reasons"],
                         ["MAINTENANCE_OWNER_MISSING", "IMPACT_SCOPE_MISSING", "APPROVAL_MISSING"])

    def test_rejected_or_pending_approval_holds(self):
        for state in ("REJECTED", "PENDING"):
            with self.subTest(state=state):
                self.row["approval"]["decision"] = state
                self.assertEqual(self.check()["development_verdict"], "HOLD")

    def test_changed_dependency_identity_refused(self):
        self.row["version"] = "2"
        with self.assertRaises(ValueError):
            self.check()

    def test_wrong_supplier_and_extra_assignment_refused(self):
        self.allocation["supplier"] = "other"
        with self.assertRaises(ValueError):
            self.check()
        self.allocation["supplier"] = "fixture"
        self.allocation["responsibilities"]["unknown"] = dict(self.row)
        with self.assertRaises(ValueError):
            self.check()

    def test_modified_pinned_record_refused(self):
        self.check()
        expected = digest(self.allocation)
        self.row["impact_scope"] = "changed"
        with self.assertRaises(ValueError):
            reconcile(self.inventory, self.allocation, inventory_sha256=digest(self.inventory),
                      allocation_sha256=expected)

if __name__ == "__main__":
    unittest.main()
