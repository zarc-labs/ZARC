# SPDX-License-Identifier: Apache-2.0
import tempfile
import unittest
from pathlib import Path
from engineering.platform.dependency_inventory import inspect_installed


class DependencyInventoryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def add(self, folder, name, version):
        target = self.root / (folder + ".dist-info")
        target.mkdir()
        (target / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\nRequires-Dist: other>=1\n", encoding="utf-8")

    def inspect(self, expected):
        return inspect_installed(expected, search_paths=[str(self.root)])

    def test_actual_metadata_discovery_and_determinism(self):
        self.add("foo_bar-1.0", "Foo-Bar", "1.0")
        result = self.inspect({"Foo_Bar": "1.0"})
        self.assertEqual(result, self.inspect({"foo-bar": "1.0"}))
        self.assertEqual(result["selected_pin_check"], "PASS")
        self.assertEqual(result["distributions"][0]["requires_dist"], ["other>=1"])
        self.assertEqual(result["artifact_integrity"], "NOT RUN")

    def test_missing_and_version_mismatch(self):
        self.add("foo-1", "foo", "1")
        result = self.inspect({"foo": "2", "bar": "1"})
        self.assertEqual(result["selected_pin_check"], "HOLD")
        self.assertEqual([r["status"] for r in result["distributions"]], ["MISSING", "VERSION_MISMATCH"])

    def test_ambiguous_distribution(self):
        self.add("foo-1", "foo", "1")
        self.add("foo-2", "foo", "2")
        self.assertEqual(self.inspect({"foo": "1"})["distributions"][0]["status"], "AMBIGUOUS")

    def test_invalid_pins(self):
        for pins in ({}, {"a b": "1"}, {"a": None}, {"A": "1", "a": "1"}):
            with self.subTest(pins=pins), self.assertRaises(ValueError):
                self.inspect(pins)

if __name__ == "__main__":
    unittest.main()
