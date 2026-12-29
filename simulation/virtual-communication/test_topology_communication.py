"""Selected topology, real ZARC core and actual local TCP relay regression."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import topology_communication as demo


def fixture(commit):
    return {"schema": "zarc.studio-portable-topology/1", "source_commit": commit,
            "architecture": "zonal", "kind": "EV",
            "nodes": [{"id": name, "enabled": True} for name in ("front", "gateway", "rear")],
            "services": [{"id": "front-sensor", "ecu": "front", "requires": []},
                         {"id": "gateway-service", "ecu": "gateway", "requires": ["front-sensor"]},
                         {"id": "rear-display", "ecu": "rear", "requires": ["gateway-service"]}],
            "links": [{"from": "front", "to": "gateway", "kind": "network"},
                      {"from": "gateway", "to": "rear", "kind": "network"}]}


class TopologyCommunicationTest(unittest.TestCase):
    def test_only_defined_elf_functions_count(self):
        table = """
          1: 00000000 0 FUNC GLOBAL DEFAULT UND zarc_start
          2: 00000100 12 FUNC GLOBAL DEFAULT 3 zarc_compose
          3: 00000110 4 OBJECT GLOBAL DEFAULT 3 zarc_stop
        """
        self.assertEqual(demo.defined_functions(table), {"zarc_compose"})

    def test_graph_refusals(self):
        commit = "a" * 40
        value = fixture(commit)
        enabled, _, routes = demo.topology(value, commit)
        self.assertEqual(len(enabled), 3)
        self.assertEqual(routes["front", "rear"], ["front", "gateway", "rear"])
        value["links"].pop()
        with self.assertRaisesRegex(ValueError, "disconnected"):
            demo.topology(value, commit)
        value = fixture(commit)
        value["services"][0]["requires"] = ["rear-display"]
        with self.assertRaisesRegex(ValueError, "cycle"):
            demo.topology(value, commit)

    def test_every_directed_pair_uses_native_core(self):
        source = Path(os.environ.get("ZARC_DEMO_SOURCE", Path(__file__).resolve().parents[2]))
        commit = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "topology.json"
            raw = json.dumps(fixture(commit)).encode()
            path.write_bytes(raw)
            report = demo.run(source, path, hashlib.sha256(raw).hexdigest(), root / "run")
            self.assertEqual(len(report["host_images"]), 3)
            self.assertEqual(len(report["records"]), 6)
            self.assertEqual(len({(r["source"], r["destination"]) for r in report["records"]}), 6)
            self.assertTrue(any(len(r["path"]) == 3 for r in report["records"]))
            self.assertEqual(report["target_communication"], "NOT RUN")
            with self.assertRaisesRegex(ValueError, "digest"):
                demo.run(source, path, "0" * 64, root / "refused")


if __name__ == "__main__":
    unittest.main()
