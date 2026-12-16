"""Candidate demonstration checks; not requirement acceptance."""
# SPDX-License-Identifier: Apache-2.0
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from engineering.local_exchange.json_schema import validate
from engineering.local_exchange.one_to_many import (
    CHECKS, FIXTURES, PROFILES, _observe, _profiles, run_demo, verify_record,
)


class OneToManyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workspace = FIXTURES / "supplier-workspace"
        cls.case = FIXTURES / "cases" / "H0-03.json"
        cls.result = run_demo(cls.workspace, PROFILES, cls.case)
        cls.summary = cls.result["evidence"]["record"]
        cls.recipients = {r["record"]["recipient_id"]: r for r in cls.summary["recipient_records"]}

    def test_matched_reference_and_actual_operation_counts(self):
        self.assertTrue(self.summary["equivalent_to_full_reference"])
        self.assertEqual(self.summary["executed_checks"],
                         {"baseline": 6, "full_recheck": 6, "selected_recheck": 3, "retained": 3})
        self.assertEqual(self.result["benchmark"]["cost_savings"], "NOT MEASURED")

    def test_recipient_specific_limit_regression_and_boundary(self):
        for recipient, expected in (("OEM-A", "PASS"), ("OEM-B", "FAIL"), ("OEM-C", "PASS")):
            record = self.recipients[recipient]["record"]
            charge, efficiency = record["checks"]
            self.assertEqual(charge["baseline"]["record"]["result"], "PASS")
            self.assertEqual(charge["baseline"]["record"]["observed"], 250)
            self.assertEqual(charge["observation"]["record"]["observed"], 275)
            self.assertEqual(charge["observation"]["record"]["result"], expected)
            self.assertEqual(charge["action"], "REEXECUTE")
            self.assertEqual(efficiency["action"], "RETAIN_SYNTHETIC_OBSERVATION")
            self.assertEqual(efficiency["observation"], efficiency["baseline"])
            self.assertEqual(efficiency["observation"]["record"]["revision"], "rev-1")
            self.assertEqual(efficiency["active_revision"], "rev-2")
            self.assertTrue(all(c["matches_full_reference"] for c in record["checks"]))

    def test_h0_scope_and_independent_decision_are_preserved(self):
        impact = self.summary["h0_impact"]
        self.assertEqual(impact["invalidated_evidence"], ["EVD-CHARGE-001"])
        self.assertEqual(impact["preserved_evidence"], ["EVD-THERM-001"])
        self.assertEqual(impact["held_evidence"], ["EVD-COMMS-001"])
        self.assertEqual(impact["unresolved_requirements"], ["REQ-COMMS-001", "REQ-DIAG-001"])
        self.assertFalse(self.summary["supplier_evidence_cross_configuration_reuse_authorized"])
        self.assertEqual(self.summary["acceptance"], "NOT RUN")
        self.assertEqual(self.summary["conformance"], "C0")
        for envelope in self.recipients.values():
            self.assertEqual(envelope["record"]["recipient_decision"], "NOT_RECORDED")

    def test_digest_and_disclosure(self):
        self.assertTrue(verify_record(self.result["evidence"]))
        for envelope in self.recipients.values():
            self.assertTrue(verify_record(envelope))
            encoded = json.dumps(envelope)
            self.assertNotIn("supplier_cost", encoded)
            self.assertNotIn("412.5", encoded)
            for check in envelope["record"]["checks"]:
                self.assertTrue(verify_record(check["baseline"]))
                self.assertTrue(verify_record(check["observation"]))
        modified = json.loads(json.dumps(self.recipients["OEM-B"]))
        modified["record"]["checks"][0]["observation"]["record"]["result"] = "PASS"
        self.assertFalse(verify_record(modified))

    def test_published_delivery_schema_admits_recipient_records_and_refuses_zero_limit(self):
        schema_path = (Path(__file__).resolve().parents[2] / "interfaces" / "schemas"
                       / "engineering-exchange" / "delivery.json")
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        for recipient, envelope in self.recipients.items():
            delivery = {
                "schema": "synthetic.one-to-many-delivery/1",
                "required_capabilities": [
                    "declared-limit-check", "sha256-pin", "scoped-synthetic-observation",
                ],
                "record_envelope": envelope,
            }
            with self.subTest(recipient=recipient):
                self.assertEqual(validate(delivery, schema), [])
                modified = json.loads(json.dumps(delivery))
                modified["record_envelope"]["record"]["checks"][0]["observation"]["record"]["limit"] = 0
                self.assertIn("not above exclusive minimum", " ".join(validate(modified, schema)))

    def test_reproducibility_and_read_only_source(self):
        self.assertTrue(self.summary["source_unchanged"])
        self.assertEqual(self.summary["network_attempts"], 0)
        again = run_demo(self.workspace, PROFILES, self.case)
        self.assertEqual(again["evidence"], self.result["evidence"])

    def test_tampered_supplier_pin_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "workspace"
            shutil.copytree(self.workspace, workspace)
            path = workspace / "inventory.rev2.json"
            path.write_bytes(path.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "source validation failed"):
                run_demo(workspace, PROFILES, self.case)

    def test_unavailable_unknown_and_wrong_unit_fail_closed(self):
        spec = CHECKS[0]
        profile = {"configuration_id": "CFG-X", "max_charge_current_a": 300}
        key = spec[1]
        fact = {"authority_kind": "source", "unit": "A", "value_type": "number", "value": 250}
        for facts in ({}, {key: {**fact, "unit": "V"}},
                      {key: {**fact, "optional_status": "unknown"}},
                      {key: {**fact, "authority_kind": "derived"}},
                      {key: {**fact, "value": True}}):
            with self.subTest(facts=facts):
                self.assertEqual(_observe(spec, facts, profile, "rev-2")["result"], "UNRESOLVED")

    def test_duplicate_profile_refused(self):
        document = json.loads(PROFILES.read_text(encoding="utf-8"))
        document["profiles"][1]["recipient_id"] = document["profiles"][0]["recipient_id"]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            _profiles(document)


if __name__ == "__main__":
    unittest.main()
