# SPDX-License-Identifier: MIT
from pathlib import Path
import tempfile
import unittest
from run import ARTIFACTS, capture, marker, verify_identity


class BootEvidenceTests(unittest.TestCase):
    def test_exact_native_record(self):
        good = b"*** Booting Zephyr ***\r\nZARC-VHL BOOT PASS role=power codec=1 runtime=1 timer=1\r\n"
        self.assertTrue(marker("power", good))
        self.assertFalse(marker("body", good))
        self.assertFalse(marker("power", good + good))
        self.assertFalse(marker("power", good + b"ZARC-VHL BOOT FAIL role=power\n"))
        self.assertFalse(marker("power", b"ZARC-VHL BOOT PASS role=power codec=1 runtime=0 timer=1\n"))

    def test_immutable_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for name in ARTIFACTS:
                (directory / name).write_bytes(name.encode())
            original = capture(directory)
            verify_identity(original, directory)
            (directory / "zephyr.elf").write_bytes(b"replacement")
            with self.assertRaises(ValueError):
                verify_identity(original, directory)
            (directory / "zephyr.elf").unlink()
            with self.assertRaises(ValueError):
                capture(directory)

    def test_additional_binary_changes_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for name in ARTIFACTS:
                (directory / name).write_bytes(name.encode())
            original = capture(directory)
            (directory / "zephyr.bin").write_bytes(b"new")
            with self.assertRaises(ValueError):
                verify_identity(original, directory)


if __name__ == "__main__":
    unittest.main()
