# SPDX-License-Identifier: MIT
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from engineering.tooling.dependencies.report_python_import_usage import report

class Distribution:
    def __init__(self, name):
        self.metadata = {"Name": name}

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
