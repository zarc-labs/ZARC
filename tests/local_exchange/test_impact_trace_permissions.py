# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.local_exchange.cases import load_case
from engineering.local_exchange.change_impact import assess_impact
from engineering.local_exchange.model import load_workspace
from engineering.local_exchange.permissions import ViewPermissionError, build_view, check_permission_case
from engineering.local_exchange.trace import build_trace
from tests.local_exchange.helpers import CASES, WORKSPACE


class ImpactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workspace = load_workspace(WORKSPACE)
        cls.case = load_case(CASES / "H0-03.json")
        cls.result = assess_impact(cls.workspace, cls.case)

    def test_impact_matches_oracle(self):
        self.assertEqual(self.result["verdict"], "PASS", self.result["oracle_differences"])
        self.assertTrue(self.result["oracle_match"])
        self.assertTrue(self.result["declaration_matches"])

    def test_affected_unaffected_unresolved_sets(self):
        self.assertEqual(self.result["affected_requirements"], ["REQ-CHARGE-001"])
        self.assertEqual(self.result["unaffected_requirements"], ["REQ-THERM-001"])
        self.assertEqual(self.result["unresolved_requirements"], ["REQ-COMMS-001", "REQ-DIAG-001"])

    def test_evidence_states_preserve_identity_and_source_verdict(self):
        source_records = {
            item["evidence_id"]: item
            for _, data in self.workspace.role("evidence")
            for item in data.get("evidence", [])
        }
        states = {item["evidence_id"]: item for item in self.result["evidence"]}
        self.assertEqual(states["EVD-CHARGE-001"]["state"], "INVALIDATED")
        self.assertEqual(states["EVD-THERM-001"]["state"], "RETAINED")
        self.assertEqual(states["EVD-COMMS-001"]["state"], "HELD")
        for item in states.values():
            record = source_records.get(item["evidence_id"])
            self.assertEqual(
                item["source_verdict"],
                record["source_verdict"] if record else None,
                f"source_verdict must be carried through from the evidence record for {item['evidence_id']}",
            )
            self.assertTrue(item["identity_preserved"])
            self.assertEqual(len(item["artifact_sha256"]), 64)

    def test_unresolved_claims_block_the_gate(self):
        self.assertEqual(self.result["acceptance_gate"], "BLOCKED")
        self.assertFalse(self.result["regression_selection"]["reduction_allowed"])
        self.assertEqual(
            self.result["regression_selection"]["unresolved"],
            ["VER-COMMS-001", "VER-DIAG-001"],
        )

    def test_no_recipient_acceptance_is_recorded(self):
        self.assertTrue(
            all(item["recipient_decision"] == "NOT_RECORDED" for item in self.result["decisions"])
        )


    def test_shared_evidence_invalidation_is_order_independent(self):
        workspace = copy.deepcopy(self.workspace)
        rows = workspace.one("verification")["verifications"]
        thermal = next(row for row in rows if row["verification_id"] == "VER-THERM-001")
        thermal["evidence_ids"].append("EVD-CHARGE-001")
        first = assess_impact(workspace)
        rows.reverse()
        second = assess_impact(workspace)
        self.assertEqual(first["evidence"], second["evidence"])
        self.assertIn("EVD-CHARGE-001", first["invalidated_evidence"])
        self.assertNotIn("EVD-CHARGE-001", first["preserved_evidence"])

    def test_unknown_dependency_and_missing_verification_hold(self):
        workspace = copy.deepcopy(self.workspace)
        rows = workspace.one("verification")["verifications"]
        thermal = next(row for row in rows if row["verification_id"] == "VER-THERM-001")
        thermal["depends_on"] = ["ITM-MISSING.unknown"]
        result = assess_impact(workspace)
        self.assertIn("REQ-THERM-001", result["unresolved_requirements"])
        self.assertIn("EVD-THERM-001", result["held_evidence"])
        workspace = copy.deepcopy(self.workspace)
        requirement = next(row for row in workspace.one("requirements")["requirements"]
                           if row["requirement_id"] == "REQ-THERM-001")
        requirement["verification_ids"].append("VER-MISSING")
        self.assertIn("REQ-THERM-001", assess_impact(workspace)["unresolved_requirements"])

    def test_nonpassing_evidence_is_not_retained(self):
        workspace = copy.deepcopy(self.workspace)
        item = next(row for row in workspace.one("evidence")["evidence"]
                    if row["evidence_id"] == "EVD-THERM-001")
        item["result_state"] = "FAIL"
        result = assess_impact(workspace)
        self.assertIn("EVD-THERM-001", result["held_evidence"])
        self.assertFalse(result["regression_selection"]["reduction_allowed"])


class PermissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workspace = load_workspace(WORKSPACE)
        cls.case = load_case(CASES / "H0-04.json")
        cls.internal, cls.internal_audit = build_view(cls.workspace, "internal-review")
        cls.supplier, cls.supplier_audit = build_view(cls.workspace, "supplier-export")

    def test_internal_view_contains_restricted_field(self):
        fields = {f"{fact['subject_id']}.{fact['attribute']}" for fact in self.internal["facts"]}
        self.assertIn("ITM-VCU-001.supplier_cost", fields)
        self.assertEqual(self.internal["denied_count"], 0)

    def test_supplier_view_denies_restricted_field_without_value(self):
        fields = {f"{fact['subject_id']}.{fact['attribute']}" for fact in self.supplier["facts"]}
        self.assertNotIn("ITM-VCU-001.supplier_cost", fields)
        self.assertEqual(self.supplier["denied_count"], 1)
        self.assertNotIn('"value":412.5', str(self.supplier))
        reasons = {item["reason"] for item in self.supplier_audit["denials"]}
        self.assertIn("SENSITIVITY_NOT_PERMITTED", reasons)
        self.assertTrue(all(item["value_disclosed"] is False for item in self.supplier_audit["denials"]))

    def test_permission_case_passes(self):
        result = check_permission_case(
            self.internal,
            self.supplier,
            self.supplier_audit,
            self.case,
        )
        self.assertEqual(result["verdict"], "PASS", result["checks"])


class ProtectedClassificationTests(unittest.TestCase):
    """ZARC-ASR-029: protected secrets and device authority are excluded for every role."""

    @classmethod
    def setUpClass(cls):
        cls.workspace = load_workspace(WORKSPACE)

    def protected_workspace(self, protection, attribute="supplier_cost", subject="ITM-VCU-001"):
        workspace = copy.deepcopy(self.workspace)
        permissions = workspace.one("permissions")
        permissions["protected_fields"] = [
            {"subject_id": subject, "attribute": attribute, "protection": protection}
        ]
        return workspace

    def test_protected_secret_is_denied_even_for_an_allowlisted_sensitivity(self):
        workspace = self.protected_workspace("SECRET")
        view, audit = build_view(workspace, "internal-review")
        fields = {f"{fact['subject_id']}.{fact['attribute']}" for fact in view["facts"]}
        self.assertNotIn("ITM-VCU-001.supplier_cost", fields)
        self.assertEqual(view["denied_count"], 1)
        self.assertEqual(view["denied_reason_codes"], ["PROTECTED_SECRET"])
        self.assertEqual([item["reason"] for item in audit["denials"]], ["PROTECTED_SECRET"])
        self.assertTrue(all(item["value_disclosed"] is False for item in audit["denials"]))
        self.assertNotIn('"value":412.5', str(view) + str(audit))

    def test_device_authority_is_excluded_for_every_role(self):
        for role in ("internal-review", "supplier-export"):
            with self.subTest(role=role):
                workspace = self.protected_workspace("DEVICE_AUTHORITY")
                view, audit = build_view(workspace, role)
                self.assertEqual(view["denied_reason_codes"], ["DEVICE_AUTHORITY_EXCLUDED"])
                fields = {f"{fact['subject_id']}.{fact['attribute']}" for fact in view["facts"]}
                self.assertNotIn("ITM-VCU-001.supplier_cost", fields)
                self.assertTrue(all(item["value_disclosed"] is False for item in audit["denials"]))

    def test_unallowlisted_sensitivity_still_reports_its_own_reason(self):
        workspace = self.protected_workspace("SECRET", attribute="not_a_field")
        view, audit = build_view(workspace, "supplier-export")
        self.assertEqual(view["denied_reason_codes"], ["SENSITIVITY_NOT_PERMITTED"])
        self.assertEqual(view["denied_count"], 1)

    def test_malformed_protection_entries_are_refused(self):
        for entries in (
            [{"subject_id": "ITM-VCU-001", "attribute": "supplier_cost", "protection": "PUBLIC"}],
            [{"subject_id": "ITM-VCU-001", "attribute": "supplier_cost"}],
            [{"subject_id": "ITM-VCU-001", "attribute": "supplier_cost", "protection": "SECRET",
              "extra": 1}],
            "SECRET",
            [None],
        ):
            with self.subTest(entries=entries):
                workspace = copy.deepcopy(self.workspace)
                workspace.one("permissions")["protected_fields"] = entries
                with self.assertRaises(ViewPermissionError):
                    build_view(workspace, "internal-review")


class TraceabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = build_trace(load_workspace(WORKSPACE))

    def test_closure_is_blocked_by_unresolved_claims(self):
        self.assertEqual(self.result["closure"], "BLOCKED")
        self.assertEqual(self.result["acceptance_state"], "NOT RUN")
        self.assertEqual(self.result["counts"]["requirements"], 4)
        self.assertEqual(self.result["counts"]["unresolved"], 2)

    def test_unresolved_requirements_are_expected(self):
        unresolved = {
            row["requirement_id"] for row in self.result["requirements"] if row["status"] == "UNRESOLVED"
        }
        self.assertEqual(unresolved, {"REQ-COMMS-001", "REQ-DIAG-001"})

    def test_no_orphan_records(self):
        self.assertEqual(self.result["orphans"], {"designs": [], "verifications": [], "evidence": []})

    def test_c0_declaration_asserts_no_claim(self):
        self.assertEqual(self.result["conformance"]["level"], "C0")
        self.assertFalse(self.result["conformance"]["claims_evidence"])


if __name__ == "__main__":
    unittest.main()
