"""B07 regression tests for the candidate peripheral model inventory. The
inventory is bookkeeping: these tests pin it to the directory tree that
actually exists and refuse any entry that overstates execution or physical
equivalence."""
# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS_ROOT = ROOT / "simulation" / "peripheral-models"
INVENTORY_PATH = MODELS_ROOT / "inventory.json"

SCHEMA = "zarc.peripheral-model-inventory/1"
ALLOWED_BUILD_SYSTEMS = ("zephyr-cmake", "python-runner")
ALLOWED_TEST_RIGS = ("twister", "robot", "host-cc", "host-c-unit",
                     "python-host-parser")


class PeripheralModelInventoryTests(unittest.TestCase):
    def setUp(self):
        self.inventory = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))

    def test_schema_and_global_honesty_flags(self):
        self.assertEqual(self.inventory["schema"], SCHEMA)
        self.assertIs(self.inventory["physical_equivalence"], False)
        self.assertEqual(self.inventory["status"], "CANDIDATE")

    def test_inventory_matches_the_directory_tree_exactly(self):
        declared = {entry["path"] for entry in self.inventory["entries"]}
        actual = {path.name for path in MODELS_ROOT.iterdir() if path.is_dir()}
        self.assertEqual(declared, actual,
                         "inventory must list every model directory and nothing else")
        ids = [entry["path"] for entry in self.inventory["entries"]]
        self.assertEqual(len(ids), len(set(ids)), "duplicate inventory entry")

    def test_every_entry_names_files_that_exist(self):
        for entry in self.inventory["entries"]:
            with self.subTest(path=entry["path"]):
                base = MODELS_ROOT / entry["path"]
                self.assertTrue(base.is_dir())
                if entry["readme"]:
                    self.assertTrue((base / "README.md").is_file())
                for name in entry["host_test_files"]:
                    self.assertTrue((base / name).is_file(),
                                    f"{entry['path']}: missing {name}")
                if entry["build_system"] == "zephyr-cmake":
                    self.assertTrue((base / "CMakeLists.txt").is_file())

    def test_execution_targets_and_rigs_use_known_vocabulary(self):
        for entry in self.inventory["entries"]:
            with self.subTest(path=entry["path"]):
                self.assertIn(entry["build_system"], ALLOWED_BUILD_SYSTEMS)
                self.assertIn(entry["test_rig"], ALLOWED_TEST_RIGS)
                self.assertIsInstance(entry["execution_targets"], list)
                self.assertIsInstance(entry["emulator_required"], bool)

    def test_no_entry_claims_execution_or_physical_admission(self):
        for entry in self.inventory["entries"]:
            with self.subTest(path=entry["path"]):
                self.assertEqual(entry["execution_status"], "NOT_RUN",
                                 "B07 host runs no emulator; nothing may claim a run")
                self.assertNotIn("PASS", str(entry).upper().replace("PASSER", ""))

    def test_emulator_dependent_entries_name_the_missing_surface(self):
        for entry in self.inventory["entries"]:
            if not entry["emulator_required"]:
                continue
            with self.subTest(path=entry["path"]):
                self.assertEqual(entry["execution_status"], "NOT_RUN")
                text = json.dumps(entry).lower()
                joined = " ".join(t.lower() for t in entry["execution_targets"])
                self.assertTrue(("qemu" in joined or "renode" in joined
                                 or "emulator" in text),
                                "emulator-dependent entry must name its surface")


if __name__ == "__main__":
    unittest.main()