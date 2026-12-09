# SPDX-License-Identifier: MIT
"""Tests for protocol validation report generator."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(__file__))
from protocol_validation_report import build_report, PROTOCOL_REGISTRY


class FakeResult:
    """Minimal unittest result stand-in for report generation."""
    def __init__(self, tests_run=89, failures=None, errors=None):
        self.testsRun = tests_run
        self.failures = failures or []
        self.errors = errors or []

    class _FakeTestList:
        def __init__(self, n):
            self._n = n
        class __class__:
            __mro__ = []

    @property
    def testsRun(self):
        return self._tests_run

    @testsRun.setter
    def testsRun(self, value):
        self._tests_run = value


class ReportGeneratorTests(unittest.TestCase):
    def test_registry_has_all_nine_protocols(self):
        self.assertEqual(len(PROTOCOL_REGISTRY), 9)
        expected = {
            "CAN/CAN FD", "CANopen", "CAN XL", "FlexRay", "ISO-TP",
            "J1939", "ISOBUS", "TAPRIO/TSN", "Ethernet/SOME/IP",
        }
        self.assertEqual(set(PROTOCOL_REGISTRY.keys()), expected)

    def test_each_protocol_has_required_fields(self):
        for name, info in PROTOCOL_REGISTRY.items():
            for field in ("test_class", "model", "specification", "validates"):
                self.assertIn(field, info, f"{name} missing {field}")
            self.assertIsInstance(info["validates"], list)
            self.assertGreater(len(info["validates"]), 0)

    def test_build_report_all_passing(self):
        result = FakeResult(tests_run=89)
        report = build_report(result, 5.0)
        self.assertEqual(report["summary"]["total_tests"], 89)
        self.assertEqual(report["summary"]["passed"], 89)
        self.assertEqual(report["summary"]["pass_rate_pct"], 100.0)
        self.assertEqual(report["summary"]["protocols_passing"], 9)
        self.assertEqual(report["scope"], "MODEL_ONLY")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_build_report_with_failures(self):
        result = FakeResult(
            tests_run=89,
            failures=[("CANopenProtocolValidation.test_x", "assertion error")],
        )
        report = build_report(result, 5.0)
        self.assertEqual(report["summary"]["failed"], 1)
        self.assertEqual(report["protocols"]["CANopen"]["status"], "FAIL")
        self.assertEqual(report["protocols"]["CAN/CAN FD"]["status"], "PASS")

    def test_report_schema_and_timing(self):
        result = FakeResult(tests_run=89)
        report = build_report(result, 10.0)
        self.assertEqual(report["schema"], "zarc.protocol-validation-report/1")
        self.assertIn("generated_utc", report)
        self.assertEqual(report["timing_measurements"]["suite_execution_ms"], 10.0)
        self.assertEqual(report["timing_measurements"]["per_test_avg_ms"], round(10.0 / 89, 3))

    def test_report_json_serializable(self):
        result = FakeResult(tests_run=89)
        report = build_report(result, 5.0)
        serialized = json.dumps(report, indent=2)
        deserialized = json.loads(serialized)
        self.assertEqual(deserialized["summary"]["total_tests"], 89)


if __name__ == "__main__":
    unittest.main()
