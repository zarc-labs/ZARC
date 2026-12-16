# SPDX-License-Identifier: Apache-2.0
import importlib.metadata as md
import unittest
from unittest.mock import patch
from engineering.tooling.dependencies.export_python_sbom import export

class Distribution:
    def __init__(self, name, version, requirements=()):
        self.metadata = {"Name": name}
        self.version = version
        self.requires = requirements

class DependencySbomTests(unittest.TestCase):
    def test_inventory(self):
        with patch.object(md, "distributions", return_value=[Distribution("Foo_bar", "1.2")]):
            result = export()
        self.assertEqual(result["components"][0]["purl"], "pkg:pypi/foo-bar@1.2")
        self.assertEqual(result["bomFormat"], "CycloneDX")

    def test_duplicate_identity_refused(self):
        with patch.object(md, "distributions", return_value=[Distribution("A_B", "1"), Distribution("a-b", "2")]):
            with self.assertRaises(ValueError):
                export()

if __name__ == "__main__":
    unittest.main()
