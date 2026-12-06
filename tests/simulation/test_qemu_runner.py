"""Host subprocess fixture checks; these do not execute QEMU or firmware."""
# SPDX-License-Identifier: MIT
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch
from simulation.providers.qemu import run as runner


LINES = [f"ZARC-QEMU {v} {i} {b} {d if b else 0}"
         for v, d in enumerate((50, 25)) for i, b in enumerate((0, 1, 0))]


class QemuRunnerTests(unittest.TestCase):
    def test_commands(self):
        arm = runner.command("qemu", "app.elf")
        self.assertIn("lm3s6965evb", arm)
        rv = runner.command("qemu", "app.elf", "qemu_riscv32")
        self.assertEqual(rv, ["qemu", "-cpu", "rv32", "-machine", "virt", "-bios", "none",
                              "-m", "256", "-nographic", "-monitor", "none", "-serial", "stdio",
                              "-kernel", "app.elf"])
        with self.assertRaises(ValueError):
            runner.command("qemu", "app.elf", "unknown")

    def launch_fixture(self, directory, body):
        binary = directory / "fixture"
        binary.write_text(f"#!{sys.executable}\n" + body, encoding="utf-8")
        binary.chmod(0o700)
        return binary, directory / "app.elf", directory / "uart.txt"

    def test_valid_subprocess_capture(self):
        with TemporaryDirectory() as d:
            lines = LINES + ["ZARC-QEMU STACK UNUSED 256", "ZARC-QEMU DONE"]
            args = self.launch_fixture(Path(d), f"import sys\nassert sys.argv[1:3] == ['-cpu', 'rv32']\nprint({chr(10).join(lines)!r}, flush=True)\n")
            runner.run(*args, board="qemu_riscv32")
            self.assertEqual(args[-1].read_text().splitlines(), lines)

    def test_missing_and_invalid_markers(self):
        cases = [(LINES + ["ZARC-QEMU DONE"], "stack marker mismatch"),
                 (LINES[:1] + ["ZARC-QEMU STACK UNUSED 3"], "invalid QEMU stack"),
                 (["ZARC-QEMU 0 0 1 50"], "logical oracle mismatch"),
                 (LINES, "completion marker missing")]
        for lines, reason in cases:
            with self.subTest(reason=reason), TemporaryDirectory() as d:
                args = self.launch_fixture(Path(d), f"print({chr(10).join(lines)!r}, flush=True)\n")
                with self.assertRaisesRegex(ValueError, reason):
                    runner.run(*args)

    def test_capture_bound(self):
        with TemporaryDirectory() as d:
            args = self.launch_fixture(Path(d), "print('noise\\n' * 10000, flush=True)\n")
            with patch.object(runner, "MAX_CAPTURE", 4096), self.assertRaisesRegex(ValueError, "capture limit"):
                runner.run(*args)
            self.assertLessEqual(args[-1].stat().st_size, 4096)
