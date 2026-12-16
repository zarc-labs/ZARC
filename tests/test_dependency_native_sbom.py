# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.tooling.dependencies.export_native_workspace_sbom import components

class DependencyNativeSbomTests(unittest.TestCase):
    def test_checkout_and_installed_package(self):
        items = components("zephyr\tv4.2.0\t" + "a" * 40 + "\noptional\tmain\tUNCLONED\n",
                           "demo\t1.0\tamd64\tinstalled\nold\t1\tamd64\tconfig-files\n")
        self.assertEqual({row["name"] for row in items}, {"zephyr", "demo"})
        self.assertTrue(any(row.get("purl", "").startswith("pkg:deb/ubuntu/") for row in items))

    def test_invalid_commit(self):
        with self.assertRaises(ValueError):
            components("zephyr\tv4.2.0\tmain\n", "")

if __name__ == "__main__":
    unittest.main()
