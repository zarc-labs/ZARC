"""Exercise multi-ECU planning and actual native host composition."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from engineering.simulation import distributed_topology_build as build

ROOT = Path(__file__).resolve().parents[2]


def topology(revision):
    return {"schema": "zarc.studio-portable-topology/1", "source_commit": revision,
            "architecture": "distributed", "kind": "EV",
            "nodes": [{"id": name, "enabled": True} for name in ("front", "rear", "empty")],
            "services": [{"id": "s%d" % i, "ecu": "front" if i < 6 else "rear",
                          "requires": [] if i in (0, 6) else ["s%d" % (i-1)]} for i in range(12)],
            "links": [{"from": "front", "to": "rear", "kind": "network"}]}


class DistributedBuildTests(unittest.TestCase):
    def test_partition_and_refusal(self):
        rev = "a" * 40
        value = topology(rev)
        plan = build.plan(value, rev)
        self.assertEqual(sum(len(n["services"]) for n in plan["nodes"]), 12)
        self.assertEqual([n["expected_start"] for n in plan["nodes"]], ["EMPTY", "READY", "READY"])
        value["services"][6]["requires"] = ["s5"]
        plan = build.plan(value, rev)
        self.assertEqual(plan["nodes"][2]["expected_start"], "UNAVAILABLE")
        self.assertEqual(plan["nodes"][2]["external_dependencies"][0]["state"], "UNBOUND")
        for s in value["services"]:
            s["ecu"] = "front"
        with self.assertRaises(ValueError):
            build.plan(value, rev)

    @unittest.skipUnless(shutil.which("cc"), "C compiler required")
    def test_actual_per_ecu_native_host(self):
        rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            value = topology(rev)
            value["services"][6]["requires"] = ["s5"]
            raw = json.dumps(value).encode()
            project = directory / "project.json"
            project.write_bytes(raw)
            report = build.execute(ROOT, rev, project, hashlib.sha256(raw).hexdigest(), directory / "output")
            self.assertEqual(report["native_host_execution"], "PASS_SCOPED")
            self.assertEqual(report["tool_sha256"], {"host_cc": report["compiler_sha256"]})
            self.assertEqual([n["observed"]["start"] for n in report["nodes"]], ["EMPTY", "READY", "UNAVAILABLE"])
            self.assertTrue(all(n["firmware"] == "GENERATED_NOT_BUILT" for n in report["nodes"]))
            self.assertEqual(report["deployment"], "NOT RUN")
            self.assertEqual(report["target_emulation"], "NOT RUN")
            progress_path = directory / "output/build-progress.json"
            progress = json.loads(progress_path.read_bytes())
            self.assertEqual(progress["phase"], "VERIFYING")
            self.assertEqual(progress["mode"], "HOST_COMPOSITION")
            self.assertEqual(progress["sequence"], 11)
            self.assertEqual(progress["total_nodes"], len(report["nodes"]))
            self.assertEqual(progress["completed"], [{"id": n["id"], "firmware": n["firmware"],
                                                      "start": n["observed"]["start"]} for n in report["nodes"]])
            self.assertEqual(report["progress_sha256"], hashlib.sha256(progress_path.read_bytes()).hexdigest())
            with self.assertRaises(ValueError):
                build.execute(ROOT, rev, project, hashlib.sha256(raw).hexdigest(), directory / "refused", renode=True)
            self.assertFalse((directory / "refused").exists())


if __name__ == "__main__":
    unittest.main()
