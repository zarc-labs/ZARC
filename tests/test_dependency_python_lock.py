# SPDX-License-Identifier: MIT
import unittest
from tools.lock_python_report import lock

class DependencyPythonLockTests(unittest.TestCase):
    def report(self):
        return {"version": "1", "install": [{"metadata": {"name": "Demo_Pkg", "version": "1.2"},
                "download_info": {"url": "https://files.pythonhosted.org/demo.whl",
                                  "archive_info": {"hashes": {"sha256": "a" * 64}}},
                "is_direct": False, "is_yanked": False}]}

    def test_pinned_wheel(self):
        self.assertIn("demo-pkg==1.2 --hash=sha256:" + "a" * 64, lock(self.report()))

    def test_refuse_untrusted_or_unhashed_entry(self):
        for url in ("http://files.pythonhosted.org/demo.whl", "https://files.pythonhosted.org/demo.tar.gz", "https://example.invalid/demo.whl"):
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
