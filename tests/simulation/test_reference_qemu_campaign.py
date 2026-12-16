# SPDX-License-Identifier: Apache-2.0
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engineering.simulation.reference_qemu_campaign import command, validate_result, run_qemu_campaign, MARKER
from engineering.simulation.reference_target_campaign import build_targets


class QemuHarnessTests(unittest.TestCase):
    def test_fixed_isolated_commands(self):
        arm = command("arm-m3", "/qemu", "/image.elf")
        m4 = command("arm-m4", "/qemu", "/image.elf")
        rv = command("riscv32", "/qemu", "/image.elf")
        self.assertIn("lm3s6965evb", arm)
        self.assertIn("mps2-an386", m4)
        self.assertIn("virt", rv)
        self.assertIn("-bios", rv)
        for argv in (arm, m4, rv):
            self.assertEqual(argv[-2:], ["-kernel", "/image.elf"])
            self.assertEqual(argv[argv.index("-nic")+1], "none")
            self.assertEqual(argv[argv.index("-monitor")+1], "none")
        with self.assertRaises(ValueError):
            command("unknown", "/qemu", "/image.elf")

    def test_exact_result_required(self):
        self.assertEqual(validate_result(0, MARKER, b"")["vectors_checked"], 504)
        for code, out, err in ((1, MARKER, b""), (0,b"",b""), (0, MARKER+MARKER,b""),
                               (0,b"ZARC TARGET VECTOR MATCH 503\n",b""), (0,MARKER,b"x"*65537)):
            with self.subTest(code=code, out=out), self.assertRaises(ValueError):
                validate_result(code, out, err)

    def test_missing_tool_fails_before_build(self):
        with tempfile.TemporaryDirectory() as temp, patch("engineering.simulation.reference_qemu_campaign.shutil.which", return_value=None):
            output=Path(temp)/"run"
            with self.assertRaisesRegex(RuntimeError,"emulator unavailable"):
                run_qemu_campaign(output,{"arm-m3":"a"*64,"arm-m4":"a"*64,"riscv32":"b"*64})
            self.assertFalse(output.exists())

    def test_digest_inventory_required(self):
        with self.assertRaises(ValueError):
            run_qemu_campaign("unused",{"arm-m3":"a"*64})

    @unittest.skipUnless(all(shutil.which(x) for x in ("clang","ld.lld","cc")),"target build tools unavailable")
    def test_build_semihost_images(self):
        with tempfile.TemporaryDirectory() as temp:
            output=Path(temp)/"images"
            record=build_targets(output,qemu=True)["record"]
            self.assertTrue(record["qemu_semihosting"])
            self.assertEqual(record["vector_count"],504)
            self.assertEqual(record["target_execution"],"NOT RUN")
            for name in ("arm-m3","arm-m4","riscv32"):
                # The firmware emits the count from the generated vector inventory at
                # runtime. Only the text prefix is a literal in the built image.
                self.assertIn(b"ZARC TARGET VECTOR MATCH ",(output/(name+".elf")).read_bytes())

if __name__ == "__main__":
    unittest.main()
