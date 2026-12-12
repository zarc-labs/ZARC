# SPDX-License-Identifier: MIT
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from threading import Barrier
from run import ARTIFACTS, capture, marker, run_roles, verify_identity


class BootEvidenceTests(unittest.TestCase):
    def test_parallel_roles_preserve_order_and_distinct_directories(self):
        roles = ["body", "power", "safety"]
        barrier = Barrier(len(roles), timeout=5)

        def fake_role(root, workspace, sdk, destination, role, commit):
            barrier.wait()
            self.assertEqual(destination, Path("out") / role)
            self.assertEqual(commit, "fixture")
            return {"role": role, "status": "FAIL" if role == "power" else "PASS_SCOPED"}

        with patch("run.run_role", side_effect=fake_role):
            results = run_roles(Path("repo"), Path("workspace"), Path("sdk"),
                                Path("out"), roles, "fixture", 3)
        self.assertEqual([item["role"] for item in results], roles)
        self.assertEqual(results[1]["status"], "FAIL")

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
