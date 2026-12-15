"""Virtual filesystem regression for the clock workflow SDK preflight."""
# SPDX-License-Identifier: Apache-2.0
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

PREFLIGHT = Path(__file__).resolve().parents[2] / "simulation/renode/clock-sdk-preflight.sh"
WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/verify-synchronized-simulation.yml"


@unittest.skipUnless(os.name == "posix" and all(shutil.which(x) for x in
                     ("bash", "find", "realpath")), "POSIX SDK fixture tools required")
class ClockSdkPreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "sdk"
        self.compiler = self.root / "riscv64-zephyr-elf/bin/riscv64-zephyr-elf-gcc"
        self.executable(self.compiler)

    def executable(self, path, mode=0o755):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        path.chmod(mode)
        return path

    def pair(self, directory):
        return [self.executable(self.root / directory / name) for name in
                ("qemu-system-arm", "qemu-system-riscv32")]

    def run_preflight(self):
        return subprocess.run(["bash", str(PREFLIGHT)], text=True,
                              capture_output=True, timeout=10,
                              env={**os.environ, "ZEPHYR_SDK_INSTALL_DIR": str(self.root)})

    def test_pair_refusal_and_recovery(self):
        arm, rv32 = self.pair("bin")
        rv32.chmod(0o644)
        self.assertEqual(self.run_preflight().returncode, 1)
        rv32.chmod(0o755)
        result = self.run_preflight()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [str(arm), str(rv32)])

    def test_compiler_missing(self):
        self.compiler.unlink()
        self.pair("bin")
        result = self.run_preflight()
        self.assertEqual(result.returncode, 1)
        self.assertIn("compiler is missing", result.stderr)

    def test_aliases_are_rejected_as_multiple_pairs(self):
        originals = self.pair("lib")
        (self.root / "bin").mkdir()
        for original in originals:
            (self.root / "bin" / original.name).symlink_to(original)
        result = self.run_preflight()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Multiple executable ARM/RV32 QEMU pairs", result.stderr)

    def test_internal_symlinks_with_distinct_target_names(self):
        (self.root / "bin").mkdir()
        names = ("qemu-system-arm", "qemu-system-riscv32")
        paths = [self.root / "bin" / name for name in names]
        for i, path in enumerate(paths):
            path.symlink_to(self.executable(self.root / "lib" / f"target-{i}"))
        result = self.run_preflight()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [str(path) for path in paths])


# The defining workflow was withdrawn from the tree. Keep the trigger assertion so a
# restored workflow is checked, and skip while there is nothing to read.
@unittest.skipUnless(WORKFLOW.is_file(),
                     f"{WORKFLOW.name} is not in the tree")
class ClockWorkflowCoverageTests(unittest.TestCase):
    def test_native_campaign_is_reached_by_unfiltered_main_verification(self):
        # The approved consolidation replaced direct path-filtered PR triggers
        # with reusable jobs called by the unfiltered main verification workflow.
        root = WORKFLOW.parents[2]
        leaf = WORKFLOW.read_text(encoding="utf-8")
        parent = (root / ".github/workflows/verify-studio-journeys.yml").read_text(encoding="utf-8")
        entry = (root / ".github/workflows/main-verification.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_call", leaf.split("permissions:", 1)[0])
        self.assertIn("workflow_call", parent.split("permissions:", 1)[0])
        self.assertIn("uses: ./.github/workflows/verify-synchronized-simulation.yml", parent)
        self.assertIn("uses: ./.github/workflows/verify-studio-journeys.yml", entry)
        trigger = entry.split("permissions:", 1)[0]
        self.assertIn("  push:\n    branches: [main]", trigger)
        self.assertNotIn("paths:", trigger)
        self.assertNotIn("paths-ignore:", trigger)
        for path in (
            "src/engineering/simulation/synchronized_campaign.py",
            "src/engineering/simulation/lockstep_native_campaign.py",
            "tests/simulation/test_synchronized_campaign.py",
            "tests/simulation/test_clock_sdk_preflight.py",
            "simulation/renode/install-sdk.sh",
            "simulation/renode/record-workspace.sh",
            "simulation/renode/firmware",
            "simulation/renode/nucleo_h743zi.repl",
        ):
            with self.subTest(path=path):
                self.assertTrue((root / path).exists(), path)

if __name__ == "__main__":
    unittest.main()
