# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from engineering.tooling.dependencies.report_python_import_usage import report

class Distribution:
    def __init__(self, name, version=None):
        self.metadata = {"Name": name}
        if version is not None:
            self.metadata["Version"] = version

class DependencyImportUsageTests(unittest.TestCase):
    def test_direct_and_unobserved(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "example.py").write_text("import demo.submodule\nfrom . import local\n", encoding="utf-8")
            with patch("engineering.tooling.dependencies.report_python_import_usage.md.packages_distributions", return_value={"demo": ["Demo"]}), patch("engineering.tooling.dependencies.report_python_import_usage.md.distributions", return_value=[Distribution("Demo"), Distribution("CLI")]):
                result = report([root])
            self.assertIn("Demo", result["observed"])
            self.assertEqual(result["review_candidates"], ["CLI"])
            self.assertEqual(result["environment"]["distributions"], {"CLI": "NOT RECORDED", "Demo": "NOT RECORDED"})

    def test_empty_tree_refused(self):
        with TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            report([Path(tmp)])

    def test_normalized_distribution_identity(self):
        module = "engineering.tooling.dependencies.report_python_import_usage.md"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "example.py").write_text("import demo\n", encoding="utf-8")
            with patch(module + ".packages_distributions", return_value={"demo": ["demo_pkg"]}), patch(
                    module + ".distributions", return_value=[Distribution("Demo-Pkg", "1"), Distribution("demo.pkg", "1"), Distribution("CLI", "2")]):
                result = report([root])
            self.assertEqual(set(result["observed"]), {"Demo-Pkg"})
            self.assertEqual(result["review_candidates"], ["CLI"])
            self.assertEqual(result["environment"]["distributions"], {"CLI": "2", "Demo-Pkg": "1"})
            with patch(module + ".distributions", return_value=[Distribution("Demo-Pkg", "1"), Distribution("demo_pkg", "2")]):
                with self.assertRaisesRegex(ValueError, "conflicting installed versions"):
                    report([root])
            with patch(module + ".packages_distributions", return_value={"demo": ["Missing"]}), patch(
                    module + ".distributions", return_value=[Distribution("Demo-Pkg", "1")]):
                with self.assertRaisesRegex(ValueError, "import owner absent"):
                    report([root])

if __name__ == "__main__":
    unittest.main()
