# SPDX-License-Identifier: Apache-2.0
import tempfile
import os
import unittest
from pathlib import Path

from engineering.tooling.verification.compare_release_artifacts import compare


def _host_allows_symlinks():
    # Windows refuses unprivileged symlink creation, which blocks building the
    # fixture rather than exercising the refusal. The guard stays inert where
    # link creation works, so the product check still runs on CI.
    with tempfile.TemporaryDirectory() as folder:
        probe = Path(folder) / "probe"
        probe.write_text("x")
        try:
            (Path(folder) / "link").symlink_to(probe)
        except (OSError, NotImplementedError):
            return False
    return True


HOST_ALLOWS_SYMLINKS = _host_allows_symlinks()


class ReleaseComparisonTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.left = Path(self.temp.name) / "left"
        self.right = Path(self.temp.name) / "right"
        for root in (self.left, self.right):
            (root / "bin").mkdir(parents=True)
            (root / "bin/app").write_bytes(b"abc")

    def compare(self, paths=None, source="a" * 40, config="b" * 64):
        return compare(self.left, self.right, ["bin/app"] if paths is None else paths, source, config)

    def test_equal_bytes(self):
        result = self.compare()
        self.assertEqual(result["verdict"], "MATCH")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["artifacts"][0]["left"]["sha256"],
                         "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        self.assertEqual(result, self.compare())

    def test_same_size_difference(self):
        (self.right / "bin/app").write_bytes(b"abd")
        result = self.compare()
        self.assertEqual(result["verdict"], "HOLD")
        self.assertEqual(result["artifacts"][0]["state"], "DIFFERENT")

    @unittest.skipIf(os.name == "nt", "POSIX execute permission not meaningful on Windows")
    def test_identical_bytes_with_different_execute_modes_hold(self):
        (self.left / "bin/app").chmod(0o644)
        (self.right / "bin/app").chmod(0o755)
        result = self.compare()
        self.assertEqual(result["verdict"], "HOLD")
        self.assertEqual(result["artifacts"][0]["state"], "DIFFERENT")
        self.assertFalse(result["artifacts"][0]["left"]["executable"])
        self.assertTrue(result["artifacts"][0]["right"]["executable"])
        (self.left / "bin/app").chmod(0o744)
        result = self.compare()
        self.assertEqual(result["verdict"], "HOLD")
        self.assertEqual(result["artifacts"][0]["left"]["execute_mode"], "100")
        self.assertEqual(result["artifacts"][0]["right"]["execute_mode"], "111")
        self.assertTrue(result["artifacts"][0]["left"]["executable"])
        self.assertTrue(result["artifacts"][0]["right"]["executable"])
        (self.left / "bin/app").chmod(0o755)
        self.assertEqual(self.compare()["verdict"], "MATCH")

    def test_missing_and_unexpected(self):
        (self.right / "bin/app").unlink()
        (self.left / "extra").write_bytes(b"")
        (self.right / "extra").write_bytes(b"")
        result = self.compare()
        self.assertEqual(result["verdict"], "HOLD")
        self.assertEqual([row["state"] for row in result["artifacts"]], ["MISSING", "UNEXPECTED"])

    def test_invalid_paths(self):
        for paths in ([], ["../app"], ["/app"], ["bin//app"], ["bin/./app"],
                      ["bin/app", "bin/app"], ["bin/app", "BIN/APP"], ["C:/app"], [None]):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                self.compare(paths)

    def test_identity_validation(self):
        for source, config in (("main", "b" * 64), ("a" * 40, "unknown")):
            with self.assertRaises(ValueError):
                self.compare(source=source, config=config)

    def test_same_root_refused(self):
        with self.assertRaises(ValueError):
            compare(self.left, self.left, ["bin/app"], "a" * 40, "b" * 64)

    @unittest.skipUnless(HOST_ALLOWS_SYMLINKS, "host refuses unprivileged symlink creation")
    def test_symlink_refused(self):
        (self.right / "link").symlink_to(self.right / "bin/app")
        with self.assertRaises(ValueError):
            self.compare()


if __name__ == "__main__":
    unittest.main()
