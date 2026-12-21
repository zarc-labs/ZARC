# SPDX-License-Identifier: Apache-2.0
"""Pinning tests for the bounded silicon-diagnostic reporting reference (ZARC-ASR-012).

Fail-then-pass evidence: authored before the module exists, so the first run
fails with ModuleNotFoundError. Every fixture is a benign in-repo synthetic
case. The reference reports validity, readiness and allocated escalation for
declared diagnostic mechanisms bound to approved vendor facilities; it performs
no real ECC, self-test or fault collection and grants no authority. Vendor
assumption qualification and approved bench fixtures remain external obligations.
"""
import unittest

from engineering.platform.silicon_diagnostics import SiliconDiagnostics, DiagnosticRejection


class SiliconDiagnosticsTests(unittest.TestCase):
    def build(self):
        return SiliconDiagnostics(
            vendor_facilities=("vendor-a", "vendor-b"),
            mechanisms={
                "ecc-check": {"kind": "ecc", "vendor_facility": "vendor-a",
                              "escalation_target": "safety-owner"},
                "built-in-self-test": {"kind": "hardware_self_test", "vendor_facility": "vendor-b",
                                       "escalation_target": "safety-owner"},
            })

    def test_reports_valid_status(self):
        diag = self.build()
        result = diag.report("ecc-check", status="VALID")
        self.assertEqual(result["status"], "VALID")
        self.assertFalse(result["authority_granted"])

    def test_readiness_requires_valid_status(self):
        diag = self.build()
        self.assertEqual(diag.readiness("ecc-check"), "NOT_REPORTED")
        diag.report("ecc-check", status="VALID")
        self.assertEqual(diag.readiness("ecc-check"), "READY")

    def test_invalid_status_not_ready(self):
        diag = self.build()
        diag.report("ecc-check", status="INVALID")
        self.assertEqual(diag.readiness("ecc-check"), "NOT_READY")

    def test_escalation_on_invalid(self):
        diag = self.build()
        diag.report("ecc-check", status="INVALID")
        result = diag.escalate("ecc-check", actor="safety-owner")
        self.assertEqual(result["state"], "ESCALATED")
        self.assertEqual(result["escalation_target"], "safety-owner")

    def test_escalation_refused_when_not_invalid(self):
        diag = self.build()
        diag.report("ecc-check", status="VALID")
        with self.assertRaises(DiagnosticRejection):
            diag.escalate("ecc-check", actor="safety-owner")

    def test_undeclared_mechanism_refused(self):
        diag = self.build()
        with self.assertRaises(DiagnosticRejection):
            diag.report("unknown-mech", status="VALID")

    def test_unapproved_vendor_facility_refused(self):
        with self.assertRaises(DiagnosticRejection):
            SiliconDiagnostics(vendor_facilities=("vendor-a",),
                               mechanisms={"m": {"kind": "ecc", "vendor_facility": "vendor-x",
                                                 "escalation_target": "safety-owner"}})

    def test_unknown_status_refused(self):
        diag = self.build()
        with self.assertRaises(DiagnosticRejection):
            diag.report("ecc-check", status="MAYBE")

    def test_summary_counts_and_no_authority(self):
        diag = self.build()
        diag.report("ecc-check", status="VALID")
        diag.report("built-in-self-test", status="INVALID")
        summary = diag.report_summary()
        self.assertEqual(summary["reported"], 2)
        self.assertEqual(summary["ready"], 1)
        self.assertFalse(summary["authority_granted"])
        self.assertEqual(summary["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
