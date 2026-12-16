# SPDX-License-Identifier: Apache-2.0
"""B09 explicit evidence-reuse contracts for reusable engineering artifacts (ZARC-EVD-002)."""
import copy
import unittest

from engineering.local_exchange.artifact_reuse import (
    assess_reuse,
    validate_reuse_contract,
    validate_reuse_request,
)

CONTRACT = {
    "schema": "zarc.evidence-reuse-contract/1",
    "contract_id": "ERC-CHARGE-001",
    "evidence_id": "EVD-CHARGE-001",
    "supplier": "SUP-ALPHA",
    "recipient": "RCV-OMEGA",
    "scope": {
        "configuration_ids": ["CFG-H0-001"],
        "profiles": ["H0"],
        "requirement_ids": ["REQ-CHARGE-001"],
    },
    "validity": {"valid_from": "2026-12-01T00:00:00Z", "valid_until": "2027-06-01T00:00:00Z"},
    "invalidation_triggers": ["TRG-REVISION-CHANGE", "TRG-FIELD-DEFECT"],
}

REQUEST = {
    "schema": "zarc.evidence-reuse-request/1",
    "request_id": "ERR-001",
    "evidence_id": "EVD-CHARGE-001",
    "recipient": "RCV-OMEGA",
    "configuration_id": "CFG-H0-001",
    "profile": "H0",
    "requirement_ids": ["REQ-CHARGE-001"],
    "invalidated": False,
    "triggered": [],
    "as_utc": "2026-12-17T00:00:00Z",
}


class ReuseContractTests(unittest.TestCase):
    def test_contract_and_request_validate(self):
        self.assertEqual(validate_reuse_contract(CONTRACT)["contract_id"], "ERC-CHARGE-001")
        self.assertEqual(validate_reuse_request(REQUEST)["request_id"], "ERR-001")

    def test_contract_without_explicit_triggers_is_refused(self):
        broken = copy.deepcopy(CONTRACT)
        broken["invalidation_triggers"] = []
        with self.assertRaisesRegex(ValueError, "triggers"):
            validate_reuse_contract(broken)

    def test_inverted_validity_window_is_refused(self):
        broken = copy.deepcopy(CONTRACT)
        broken["validity"] = {"valid_from": "2027-01-01T00:00:00Z",
                              "valid_until": "2026-01-01T00:00:00Z"}
        with self.assertRaisesRegex(ValueError, "inverted"):
            validate_reuse_contract(broken)

    def test_supplier_and_recipient_must_be_distinct(self):
        broken = copy.deepcopy(CONTRACT)
        broken["recipient"] = broken["supplier"]
        with self.assertRaises(ValueError):
            validate_reuse_contract(broken)

    def test_matching_request_is_reused_with_a_bound_decision(self):
        decision = assess_reuse(CONTRACT, REQUEST)
        self.assertEqual(decision["decision"], "REUSED")
        self.assertEqual(decision["reasons"], [])
        self.assertEqual(len(decision["contract_sha256"]), 64)
        self.assertFalse(decision["cross_configuration_reuse_authorized"])

    def test_cross_configuration_reuse_is_always_refused(self):
        request = dict(REQUEST, configuration_id="CFG-RCV-700")
        decision = assess_reuse(CONTRACT, request)
        self.assertEqual(decision["decision"], "REFUSED")
        self.assertIn("CONFIGURATION_OUT_OF_SCOPE", decision["reasons"])

    def test_identity_recipient_and_scope_mismatches_are_named(self):
        request = dict(REQUEST, evidence_id="EVD-THERM-001", recipient="RCV-OTHER",
                       profile="P-INTEROP", requirement_ids=["REQ-THERM-001"])
        decision = assess_reuse(CONTRACT, request)
        self.assertEqual(decision["decision"], "REFUSED")
        for reason in ("IDENTITY_MISMATCH", "RECIPIENT_MISMATCH",
                       "PROFILE_OUT_OF_SCOPE", "REQUIREMENTS_OUT_OF_SCOPE:REQ-THERM-001"):
            self.assertIn(reason, decision["reasons"])

    def test_invalidated_and_out_of_window_reuse_is_refused(self):
        invalidated = assess_reuse(CONTRACT, dict(REQUEST, invalidated=True))
        self.assertIn("EVIDENCE_INVALIDATED", invalidated["reasons"])
        expired = assess_reuse(CONTRACT, dict(REQUEST, as_utc="2027-07-01T00:00:00Z"))
        self.assertIn("OUTSIDE_VALIDITY_WINDOW", expired["reasons"])

    def test_fired_invalidation_trigger_blocks_reuse(self):
        decision = assess_reuse(CONTRACT, dict(REQUEST, triggered=["TRG-FIELD-DEFECT"]))
        self.assertEqual(decision["decision"], "REFUSED")
        self.assertIn("INVALIDATION_TRIGGER_FIRED:TRG-FIELD-DEFECT", decision["reasons"])


if __name__ == "__main__":
    unittest.main()