"""Exercise native generation against the real checked-out portable core."""
# SPDX-License-Identifier: MIT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from engineering.simulation import portable_topology_build as build

ROOT = Path(__file__).resolve().parents[2]
REVISION = "a" * 40


def topology(revision=REVISION):
    return {"schema": build.SCHEMA, "source_commit": revision, "architecture": "zonal", "kind": "EV",
            "nodes": [{"id": "a", "enabled": True}, {"id": "b", "enabled": True}],
            "services": [{"id": "sensor", "ecu": "a", "requires": []},
                         {"id": "control", "ecu": "b", "requires": ["sensor"]}],
            "links": [{"from": "a", "to": "b", "kind": "network"}]}


class BuildTests(unittest.TestCase):
    def test_graph_and_masks(self):
        value = topology()
        selected = build.plan(value, REVISION)
        self.assertEqual(selected["expected_start"], "READY")
        self.assertEqual(selected["services"][0]["dependency_mask"], 2)
        value["links"] = []
        self.assertEqual(build.plan(value, REVISION)["expected_start"], "UNAVAILABLE")
        value["services"][0]["requires"] = ["control"]
        with self.assertRaises(ValueError):
            build.plan(value, REVISION)

    def test_wrong_revision_and_unknown_host(self):
        value = topology()
        with self.assertRaises(ValueError):
            build.plan(value, "b" * 40)
        value["services"][0]["ecu"] = "missing"
        with self.assertRaises(ValueError):
            build.plan(value, REVISION)

    @unittest.skipUnless(shutil.which("cc"), "C compiler unavailable")
    def test_actual_portable_core_build(self):
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for connected in (True, False):
                value = topology(revision)
                if not connected:
                    value["links"] = []
                project = directory / "project.json"
                raw = json.dumps(value).encode()
                project.write_bytes(raw)
                pin = hashlib.sha256(raw).hexdigest()
                report = build.execute(ROOT, revision, project, pin, directory / str(connected))
                self.assertEqual(report["native_execution"], "PASS_SCOPED")
                self.assertEqual(report["observed"]["ready"], connected)
                self.assertEqual(report["acceptance"], "NOT RUN")
                with self.assertRaises(ValueError):
                    build.read_pinned(project, "b" * 64)


if __name__ == "__main__":
    unittest.main()
