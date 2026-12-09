"""Regression tests for the host workflow labelling of the VHL orchestrator."""
# SPDX-License-Identifier: MIT
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "src/engineering/tooling/simulation/vhl_orchestrator.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def lab_with_firmware(payload):
    directory = tempfile.TemporaryDirectory()
    root = Path(directory.name)
    inventory = root / "inventory.json"
    inventory.write_text(json.dumps({"instances": [
        {"id": "ECU-X-001", "role": "test", "processor": "Cortex-M7"}]}), encoding="utf-8")
    staged = root / "firmware"
    staged.mkdir()
    (staged / "ecu-x-001.bin").write_bytes(payload)
    return directory, load("vhl_orchestrator_probe"), inventory, staged


class OrchestratorTests(unittest.TestCase):
    def test_placeholder_images_are_rejected_and_nothing_boots(self):
        holder, tools, inventory, staged = lab_with_firmware(b"ZARC firmware placeholder text")
        with holder:
            lab = tools.VirtualHardwareLab(inventory)
            self.assertEqual(lab.stage_firmware(staged), {"ECU-X-001": False})
            self.assertEqual(lab.boot_all(), {"ECU-X-001": "NOT_RUN"})
            report = lab.report()
            self.assertEqual(report["native_binaries_executed"], 0)
            self.assertEqual(report["ecus"]["ECU-X-001"]["staging_status"], "NOT_STAGED")
            self.assertEqual(report["operational_criteria_met"], "0/6")
            self.assertEqual(report["virtual_execution"], "NOT RUN")
            self.assertFalse(report["binary_identity_verified"])
            self.assertEqual(report["acceptance"], "NOT RUN")
            self.assertEqual(report["full_virtual_acceptance"], "BLOCKED")

    def test_loadable_image_hashes_without_claiming_execution(self):
        holder, tools, inventory, staged = lab_with_firmware(b"\x7fELF" + b"\x00" * 64)
        with holder:
            lab = tools.VirtualHardwareLab(inventory)
            self.assertEqual(lab.stage_firmware(staged), {"ECU-X-001": True})
            report = lab.report()
            self.assertEqual(len(report["ecus"]["ECU-X-001"]["staged_sha256"]), 64)
            self.assertEqual(report["ecus"]["ECU-X-001"]["boot_status"], "NOT_RUN")
            self.assertFalse(lab.criteria()["verdict_emitted"])

    def test_unsupported_stage_extension_is_refused(self):
        holder, tools, inventory, staged = lab_with_firmware(b"\x7fELF" + b"\x00" * 64)
        with holder:
            lab = tools.VirtualHardwareLab(inventory)
            ecu = lab.ecus["ECU-X-001"]
            unknown = staged / "ecu-x-001.oxf"
            unknown.write_bytes(b"\x7fELF" + b"\x00" * 64)
            with self.assertRaisesRegex(ValueError, "no image signature defined"):
                ecu.stage(unknown)
            self.assertEqual(ecu.staging_status, "NOT_STAGED")
            self.assertEqual(lab.stage_firmware(staged), {"ECU-X-001": True})

    def test_shipped_run_produces_no_acceptance(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "src/engineering/tooling/simulation/vhl_orchestrator.py")],
            capture_output=True, text=True, check=False, cwd=ROOT)
        # Nothing executed on a target, so the run may not exit as a success.
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("ECUs booted: 0/6 (6 reported NOT_RUN", result.stdout)
        report = json.loads((ROOT / "build/vhl-evidence.json").read_text(encoding="utf-8"))
        self.assertEqual(report["schema"], "zarc.vhl-evidence/2")
        self.assertEqual(report["native_binaries_executed"], 0)
        self.assertEqual(report["product_acceptance"], "NOT RUN")
        self.assertNotIn("6/6", result.stdout)


if __name__ == "__main__":
    unittest.main()
