# SPDX-License-Identifier: Apache-2.0
"""Pinning tests for the bounded external-monitor status reference (ZARC-ASR-013).

Fail-then-pass evidence: authored before the module exists, so the first run
fails with ModuleNotFoundError. Every fixture is a benign in-repo synthetic
case. The reference reports valid status for allocated external safety monitors
(PMIC, clock, voltage, thermal) while explicitly preserving, never replacing,
their independent hardware protection. Reviewed ownership and approved bench
fixtures remain external obligations.
"""
import unittest

from engineering.platform.external_monitor_status import (
    ExternalMonitorStatus, MonitorStatusRejection)


class ExternalMonitorStatusTests(unittest.TestCase):
    def build(self):
        return ExternalMonitorStatus(
            owner="safety-owner",
            monitors={
                "pmic-1": {"kind": "pmic", "owner": "safety-owner"},
                "clock-1": {"kind": "clock", "owner": "safety-owner"},
                "thermal-1": {"kind": "thermal", "owner": "thermal-owner"},
            })

    def test_reports_valid_status_preserving_protection(self):
        monitors = self.build()
        result = monitors.report_status("pmic-1", status="VALID", actor="safety-owner")
        self.assertEqual(result["status"], "VALID")
        self.assertEqual(result["hardware_protection"], "PRESERVED_NOT_REPLACED")
        self.assertFalse(result["authority_granted"])

    def test_status_by_reviewed_owner_only(self):
        monitors = self.build()
        with self.assertRaises(MonitorStatusRejection):
            monitors.report_status("thermal-1", status="VALID", actor="safety-owner")

    def test_thermal_owner_can_report(self):
        monitors = self.build()
        result = monitors.report_status("thermal-1", status="VALID", actor="thermal-owner")
        self.assertEqual(result["status"], "VALID")

    def test_unknown_monitor_refused(self):
        monitors = self.build()
        with self.assertRaises(MonitorStatusRejection):
            monitors.report_status("pmic-9", status="VALID", actor="safety-owner")

    def test_unknown_status_refused(self):
        monitors = self.build()
        with self.assertRaises(MonitorStatusRejection):
            monitors.report_status("pmic-1", status="MAYBE", actor="safety-owner")

    def test_software_never_assumes_hardware_protection(self):
        monitors = self.build()
        with self.assertRaises(MonitorStatusRejection):
            monitors.assume_protection("pmic-1", actor="safety-owner")

    def test_unavailable_status_recorded(self):
        monitors = self.build()
        result = monitors.report_status("clock-1", status="UNAVAILABLE", actor="safety-owner")
        self.assertEqual(result["status"], "UNAVAILABLE")

    def test_summary_counts_and_no_authority(self):
        monitors = self.build()
        monitors.report_status("pmic-1", status="VALID", actor="safety-owner")
        monitors.report_status("clock-1", status="UNAVAILABLE", actor="safety-owner")
        summary = monitors.report_summary()
        self.assertEqual(summary["reported"], 2)
        self.assertFalse(summary["authority_granted"])
        self.assertEqual(summary["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
