"""Selected P01 project contract tests."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from engineering.simulation.p01_build_inventory import build_inventory
from engineering.simulation.lockstep_native_campaign import digest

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

    def test_exact_project_build_inventory_and_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            for folder, paths in build_inventory().items():
                evidence = source / "build" / folder
                evidence.mkdir(parents=True)
                (evidence / "source-commit.txt").write_text(REVISION)
                rows = []
                for relative in sorted(paths):
                    path = source / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    raw = relative.encode()
                    path.write_bytes(raw)
                    rows.append(digest(raw) + "  " + relative)
                (evidence / "images.sha256").write_text("\n".join(rows) + "\n")
            selected = project.create(ROOT, REVISION, "Build inspection")
            with patch("engineering.simulation.lockstep_native_campaign.check_source"):
                result = project.inspect_build(selected, source, REVISION)
                self.assertEqual(len(result["nodes"]), 5)
                self.assertEqual(result["build_inventory"], "MATCH_SCOPED")
                self.assertEqual(result["acceptance"], "NOT RUN")
                self.assertEqual(result["nodes"][0]["artifacts"]["firmware"]["sha256"],
                                 digest(selected["nodes"][0]["firmware"].encode()))
                (source / selected["nodes"][0]["firmware"]).write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "native image digest mismatch"):
                    project.inspect_build(selected, source, REVISION)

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
