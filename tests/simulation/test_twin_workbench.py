"""Functional twin export checks with optional independent glTF geometry reader."""
# SPDX-License-Identifier: Apache-2.0
import base64
import io
import json
import shutil
import struct
import unittest
from engineering.simulation.closed_loop_scenario import SCHEMA
from engineering.simulation.twin_workbench import functional_scene

SCENARIO = {"schema": SCHEMA, "seed": 42, "steps": 4, "initial_speed_mm_s": 1000,
            "targets_mm_s": [3000, 3000, 3000, 0], "sensor_unavailable_steps": [1]}
CHECKS = [{"sequence": 3, "id": "Zarc.Bench.PlantPosition", "unit": "mm", "min": 490, "max": 490}]


@unittest.skipUnless(shutil.which("g++"), "C++ compiler unavailable")
class TwinWorkbenchTests(unittest.TestCase):
    def test_animation_from_matched_trace(self):
        scene, campaign = functional_scene(SCENARIO, CHECKS)
        self.assertEqual(scene["extras"]["campaign_sha256"], campaign["record_sha256"])
        self.assertFalse(scene["extras"]["reverse_authority"])
        self.assertEqual(scene["extras"]["mode"], "FUNCTIONAL_SIMULATION")
        sampler = scene["animations"][0]["samplers"][0]
        accessor = scene["accessors"][sampler["output"]]
        view = scene["bufferViews"][accessor["bufferView"]]
        data = base64.b64decode(scene["buffers"][0]["uri"].split(",",1)[1])
        values = struct.unpack_from("<"+"f"*15, data, view["byteOffset"])
        self.assertEqual(accessor["count"], 5)
        self.assertAlmostEqual(values[-3], .49, places=6)
        self.assertEqual(scene["extras"]["portable_verdict"], "PASS")

    def test_independent_geometry_reader(self):
        try:
            import trimesh
        except ImportError:
            self.skipTest("optional trimesh reader unavailable")
        scene, _ = functional_scene(SCENARIO, CHECKS)
        loaded = trimesh.load(io.BytesIO(json.dumps(scene).encode()), file_type="gltf", force="scene")
        self.assertEqual(len(loaded.geometry), 3)
        self.assertGreater(len(loaded.graph.nodes), 6)


if __name__ == "__main__":
    unittest.main()
