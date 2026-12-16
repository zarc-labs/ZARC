# SPDX-License-Identifier: Apache-2.0
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from engineering.tooling.dependencies.lock_python_report import lock, materialize_missing

class DependencyPythonLockTests(unittest.TestCase):
    def report(self):
        return {"version": "1", "install": [{"metadata": {"name": "Demo_Pkg", "version": "1.2"},
                "download_info": {"url": "https://example.invalid/demo.whl",
                                  "archive_info": {"hashes": {"sha256": "a" * 64}}},
                "is_direct": False, "is_yanked": False}]}

    def test_pinned_wheel(self):
        self.assertIn("demo-pkg==1.2 --hash=sha256:" + "a" * 64, lock(self.report()))

    def test_refuse_untrusted_or_unhashed_entry(self):
        for url in ("http://example.invalid/demo.whl", "https://example.invalid/demo.tar.gz"):
            report = self.report()
            report["install"][0]["download_info"]["url"] = url
            with self.assertRaises(ValueError):
                lock(report)
        report = self.report()
        report["install"][0]["download_info"]["archive_info"]["hashes"].clear()
        with self.assertRaises(ValueError):
            lock(report)

    def test_refuse_yanked_and_direct(self):
        for key in ("is_yanked", "is_direct"):
            report = self.report()
            report["install"][0][key] = True
            with self.assertRaises(ValueError):
                lock(report)

    def test_missing_hash_requires_explicit_materialization(self):
        report = self.report()
        report["install"][0]["download_info"]["archive_info"] = {}
        with self.assertRaises(ValueError):
            lock(report)
        with TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                materialize_missing(report["install"][0], directory)
            with patch("engineering.tooling.dependencies.lock_python_report.materialize_missing", return_value="b" * 64):
                self.assertIn("demo-pkg==1.2 --hash=sha256:" + "b" * 64,
                              lock(report, materialize_dir=directory))

if __name__ == "__main__":
    unittest.main()
