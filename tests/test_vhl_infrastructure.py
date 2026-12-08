"""Tests for virtual hardware lab infrastructure tools."""
# SPDX-License-Identifier: MIT
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.verify_binary_identity import verify_identity
from tools.validate_vhl_inventory import validate_hardware, validate_ecus, validate_networks


class BinaryIdentityTests(unittest.TestCase):
    def test_empty_manifest_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "manifest.json"
            report = root / "report.json"
            manifest.write_text(json.dumps({"artifacts": []}), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "tools.verify_binary_identity",
                 "--manifest", str(manifest), "--out", str(report)],
                capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 1)
            report_data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(report_data["artifacts_checked"], 0)
            self.assertFalse(report_data["all_pass"])

    def test_matching_hashes_pass(self):
        passed, message = verify_identity("abc123", "abc123", "abc123")
        self.assertTrue(passed)
        self.assertIn("identical", message)

    def test_mismatched_virtual_fails(self):
        passed, message = verify_identity("abc123", "def456", "abc123")
        self.assertFalse(passed)
        self.assertIn("virtual", message)

    def test_mismatched_physical_fails(self):
        passed, message = verify_identity("abc123", "abc123", "def456")
        self.assertFalse(passed)
        self.assertIn("physical", message)


class InventoryValidationTests(unittest.TestCase):
    def test_valid_hardware_passes(self):
        hardware = {
            "counts": {"hardware_groups": 2, "established": 1, "not_established": 1},
            "hardware_groups": [
                {"id": "HG-001", "status": "ESTABLISHED"},
                {"id": "HG-002", "status": "NOT ESTABLISHED"}
            ]
        }
        errors = validate_hardware(hardware)
        self.assertEqual(len(errors), 0)

    def test_hardware_count_mismatch_fails(self):
        hardware = {
            "counts": {"hardware_groups": 3, "established": 0},
            "hardware_groups": [
                {"id": "HG-001", "status": "NOT ESTABLISHED"},
                {"id": "HG-002", "status": "NOT ESTABLISHED"}
            ]
        }
        errors = validate_hardware(hardware)
        self.assertGreater(len(errors), 0)

    def test_valid_ecus_passes(self):
        ecus = {
            "counts": {"total": 2, "firmware_built": 1},
            "instances": [
                {"id": "ECU-001", "firmware_artifact": "BUILT"},
                {"id": "ECU-002", "firmware_artifact": "NOT BUILT"}
            ]
        }
        errors = validate_ecus(ecus)
        self.assertEqual(len(errors), 0)

    def test_ecu_count_mismatch_fails(self):
        ecus = {
            "counts": {"total": 3, "firmware_built": 0},
            "instances": [
                {"id": "ECU-001", "firmware_artifact": "NOT BUILT"}
            ]
        }
        errors = validate_ecus(ecus)
        self.assertGreater(len(errors), 0)

    def test_valid_networks_passes(self):
        networks = {
            "summary": {"total": 2, "established": 1},
            "networks": [
                {"id": "NET-001", "status": "ESTABLISHED", "connected_ecus": ["A", "B"]},
                {"id": "NET-002", "status": "NOT ESTABLISHED"}
            ]
        }
        errors = validate_networks(networks)
        self.assertEqual(len(errors), 0)


    def test_missing_firmware_status_fails(self):
        self.assertTrue(validate_ecus({"counts": {"total": 1, "firmware_built": 0},
                                        "instances": [{"id": "A"}]}))

    def test_duplicate_network_fails(self):
        self.assertTrue(validate_networks({"summary": {"total": 2, "established": 0},
                                           "networks": [{"id": "A"}, {"id": "A"}]}))

    def test_disconnected_established_network_fails(self):
        self.assertTrue(validate_networks({"summary": {"total": 1, "established": 1},
                                           "networks": [{"id": "A", "status": "ESTABLISHED"}]}))


class ScenarioSchemaTests(unittest.TestCase):
    def test_scenario_template_valid(self):
        scenario_path = Path("simulation/virtual-lab/scenarios/scn-func-001-body-switch-pwm.json")
        if scenario_path.exists():
            scenario = json.loads(scenario_path.read_text(encoding="utf-8"))
            self.assertIn("id", scenario)
            self.assertIn("name", scenario)
            self.assertIn("category", scenario)
            self.assertIn("requirements", scenario)
            self.assertRegex(scenario["id"], r"^SCN-[A-Z]+-\d{3}$")


if __name__ == "__main__":
    unittest.main()
