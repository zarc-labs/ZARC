"""Selected P01 project contract tests."""
# SPDX-License-Identifier: MIT
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from engineering.simulation import p01_project as project

ROOT = Path(__file__).resolve().parents[2]
REVISION = "a" * 40


class NativeProjectTests(unittest.TestCase):
    def test_roundtrip(self):
        p = project.create(ROOT, REVISION, "Demo")
        self.assertEqual(len(p["nodes"]), 5)
        self.assertEqual(len(p["networks"]), 3)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "project.json"
            path.write_text(json.dumps(p))
            self.assertEqual(project.read(path, ROOT, REVISION), p)
            with self.assertRaises(ValueError):
                project.read(path, ROOT, "b" * 40)

    def test_topology_and_firmware_refused(self):
        p = project.create(ROOT, REVISION, "Demo")
        for field in ("nodes", "networks"):
            changed = deepcopy(p)
            changed[field].pop()
            with self.assertRaises(ValueError):
                project.validate(changed, ROOT, REVISION)

    def test_inline_scenario_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "scenario.json"
            plan = {"schema": "zarc.p01-demand/1", "demands": [{"front": 1, "rear": 0}]}
            path.write_text(json.dumps(plan))
            p = project.create(ROOT, REVISION, "Demo", path)
            self.assertEqual(p["scenario"], plan)
            p["scenario"]["demands"][0]["front"] = True
            with self.assertRaises(ValueError):
                project.validate(p, ROOT, REVISION)


if __name__ == "__main__":
    unittest.main()
