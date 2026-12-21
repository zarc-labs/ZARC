# SPDX-License-Identifier: Apache-2.0
"""Pinning tests for the bounded data-disposition reference (ZARC-ASR-027).

Fail-then-pass evidence: authored before the module exists, so the first run
fails with ModuleNotFoundError. Every fixture is a benign in-repo synthetic
case for replacement or decommissioning. No fixture grants authority; the
module records unavailable hardware disposition methods as OPEN, never as
completed, and never asserts a physical secure-erase.
"""
import unittest

from engineering.services.data_disposition import DataDisposition, DispositionRejection


class DataDispositionTests(unittest.TestCase):
    def build(self):
        return DataDisposition(owner="security-owner",
                               methods=("delete", "retain", "authorized_transfer",
                                        "revoke_identity", "hardware_secure_erase"),
                               hardware_methods=("hardware_secure_erase",),
                               regions=("region-a", "region-b"))

    def item(self, **overrides):
        base = {"item_id": "item-1", "item_kind": "retained_data",
                "classification": "RESTRICTED", "region": "region-a"}
        base.update(overrides)
        return base

    def test_disposition_completed_for_software_method(self):
        ledger = self.build()
        result = ledger.dispose(self.item(), method="delete", actor="security-owner",
                                policy_ref="policy-delete-v1")
        self.assertEqual(result["state"], "COMPLETED")
        self.assertEqual(result["method"], "delete")
        self.assertFalse(result["authority_granted"])
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_unapproved_method_refused(self):
        ledger = self.build()
        with self.assertRaises(DispositionRejection):
            ledger.dispose(self.item(), method="shred", actor="security-owner",
                           policy_ref="policy-delete-v1")

    def test_missing_policy_ref_refused(self):
        ledger = self.build()
        with self.assertRaises(DispositionRejection):
            ledger.dispose(self.item(), method="delete", actor="security-owner",
                           policy_ref="")

    def test_unavailable_hardware_method_recorded_open(self):
        ledger = self.build()
        result = ledger.dispose(self.item(item_kind="credential", classification="SECRET"),
                                method="hardware_secure_erase", actor="security-owner",
                                policy_ref="policy-erase-v1", hardware_available=False)
        self.assertEqual(result["state"], "OPEN")
        self.assertEqual(result["reason"], "HARDWARE_METHOD_UNAVAILABLE")

    def test_available_hardware_method_completed(self):
        ledger = self.build()
        result = ledger.dispose(self.item(item_kind="credential", classification="SECRET"),
                                method="hardware_secure_erase", actor="security-owner",
                                policy_ref="policy-erase-v1", hardware_available=True)
        self.assertEqual(result["state"], "COMPLETED")

    def test_secret_requires_owner(self):
        ledger = self.build()
        with self.assertRaises(DispositionRejection):
            ledger.dispose(self.item(item_kind="credential", classification="SECRET"),
                           method="delete", actor="intruder", policy_ref="policy-delete-v1")

    def test_identity_binding_revoke_by_owner(self):
        ledger = self.build()
        result = ledger.dispose(self.item(item_kind="identity_binding", classification="SECRET"),
                                method="revoke_identity", actor="security-owner",
                                policy_ref="policy-revoke-v1")
        self.assertEqual(result["state"], "COMPLETED")
        self.assertEqual(result["method"], "revoke_identity")

    def test_unknown_region_refused(self):
        ledger = self.build()
        with self.assertRaises(DispositionRejection):
            ledger.dispose(self.item(region="region-z"), method="delete",
                           actor="security-owner", policy_ref="policy-delete-v1")

    def test_traceable_disposition_and_counts(self):
        ledger = self.build()
        ledger.dispose(self.item(), method="delete", actor="security-owner",
                       policy_ref="policy-delete-v1")
        ledger.dispose(self.item(item_id="item-2", item_kind="credential", classification="SECRET"),
                       method="hardware_secure_erase", actor="security-owner",
                       policy_ref="policy-erase-v1", hardware_available=False)
        report = ledger.report()
        self.assertEqual(report["dispositions"], 2)
        self.assertEqual(report["completed"], 1)
        self.assertEqual(report["open"], 1)
        self.assertFalse(report["authority_granted"])


if __name__ == "__main__":
    unittest.main()
