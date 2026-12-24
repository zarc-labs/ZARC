"""Regression tests for the host workflow labelling of the VHL orchestrator."""
# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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

    def test_native_dispatch_is_explicit_and_never_falls_back_to_host(self):
        tools = load("vhl_orchestrator_probe")
        args = ["--source", "/source", "--commit", "a" * 40, "--output", "/result",
                "--second-output", "/repeat"]
        with patch("engineering.simulation.p01_demo.main", return_value=1) as native, \
                patch.object(tools, "host_main", return_value=1) as host:
            self.assertEqual(tools.main(["native-p01", *args]), 1)
            native.assert_called_once_with(args)
            host.assert_not_called()
            self.assertEqual(tools.main(["wrong-mode"]), 2)
            host.assert_not_called()
            self.assertEqual(tools.main(["host"]), 1)
            host.assert_called_once_with()

    def test_failed_restaging_clears_previous_image_identity(self):
        holder, tools, inventory, staged = lab_with_firmware(b"\x7fELF" + b"\x00" * 64)
        with holder:
            lab = tools.VirtualHardwareLab(inventory)
            self.assertEqual(lab.stage_firmware(staged), {"ECU-X-001": True})
            (staged / "ecu-x-001.bin").write_bytes(b"not firmware")
            self.assertEqual(lab.stage_firmware(staged), {"ECU-X-001": False})
            record = lab.report()["ecus"]["ECU-X-001"]
            self.assertEqual(record["staging_status"], "NOT_STAGED")
            self.assertIsNone(record["staged_sha256"])
            self.assertIsNone(record["staged_path"])
            self.assertFalse(lab.criteria()["firmware_staged"])
            self.assertFalse(lab.criteria()["firmware_identity_recorded"])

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


    def run_host(self, *extra):
        return subprocess.run(
            [sys.executable, str(ROOT / "src/engineering/tooling/simulation/vhl_orchestrator.py"),
             "host", *extra], capture_output=True, text=True, check=False, cwd=ROOT)

    def checkout_writes(self):
        status = subprocess.run(["git", "status", "--porcelain"], capture_output=True,
                                text=True, check=False, cwd=ROOT).stdout.splitlines()
        evidence = ROOT / "build/vhl-evidence.json"
        return status, (evidence.read_bytes() if evidence.exists() else None)

    def test_dry_run_writes_nothing_and_leaves_the_checkout_unchanged(self):
        before = self.checkout_writes()
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_host("--dry-run", "--out", tmp)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("DRY RUN (nothing written)", result.stdout)
            # The exit code cannot report success: no target software executed.
            self.assertEqual(list(Path(tmp).rglob("*")), [])
        self.assertEqual(self.checkout_writes(), before,
                         "a dry run must not mutate the revision under review")

    def test_out_relocates_evidence_into_a_per_run_namespace(self):
        before = self.checkout_writes()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for _ in range(2):
                result = self.run_host("--out", str(root))
                self.assertEqual(result.returncode, 1, result.stderr)
            written = sorted(root.glob("*/vhl-evidence.json"))
            self.assertEqual(len(written), 2, "two runs must not share one namespace")
            for path in written:
                report = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(report["schema"], "zarc.vhl-evidence/2")
                self.assertEqual(report["run_id"], path.parent.name)
                self.assertFalse(report["dry_run"])
                self.assertEqual(report["virtual_execution"], "NOT RUN")
                self.assertEqual(Path(report["evidence_path"]), path)
            self.assertEqual(self.checkout_writes(), before,
                             "an --out run must not write inside the checkout")

    def test_unknown_host_option_is_refused_without_running(self):
        before = self.checkout_writes()
        result = self.run_host("--nonsense")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown host options: --nonsense", result.stderr)
        self.assertEqual(self.checkout_writes(), before)


if __name__ == "__main__":
    unittest.main()
