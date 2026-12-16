"""Binary asset roundtrip and optional independent asset readers."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import io
import shutil
import unittest

from engineering.simulation.closed_loop_scenario import SCHEMA
from engineering.simulation.interchange import inspect_gltf
from engineering.simulation.twin_assets import build_binary_twin, to_glb, validate_usda
from engineering.simulation.twin_workbench import functional_scene

SCENARIO = {"schema": SCHEMA, "seed": 42, "steps": 4, "initial_speed_mm_s": 1000,
            "targets_mm_s": [3000, 3000, 3000, 0], "sensor_unavailable_steps": [1]}
CHECKS = [{"sequence": 3, "id": "Zarc.Bench.PlantPosition", "unit": "mm", "min": 490, "max": 490}]


@unittest.skipUnless(shutil.which("g++"), "C++ compiler unavailable")
class TwinAssetsTests(unittest.TestCase):
    def test_binary_export(self):
        blob, campaign, manifest = build_binary_twin(SCENARIO, CHECKS)
        self.assertEqual(inspect_gltf(blob)["format"], "GLB")
        self.assertEqual(hashlib.sha256(blob).hexdigest(), manifest["glb_sha256"])
        self.assertEqual(campaign["record_sha256"], manifest["campaign_sha256"])
        self.assertEqual(manifest["acceptance"], "NOT RUN")

    def test_independent_glb_reader(self):
        try:
            import trimesh
        except ImportError:
            self.skipTest("trimesh unavailable")
        blob, _, _ = build_binary_twin(SCENARIO, CHECKS)
        scene = trimesh.load(io.BytesIO(blob), file_type="glb", force="scene")
        self.assertEqual(len(scene.geometry), 3)

    def test_invalid_buffer_refusal(self):
        scene, _ = functional_scene(SCENARIO, CHECKS)
        scene["buffers"][0]["byteLength"] += 1
        with self.assertRaises(ValueError):
            to_glb(scene)

    def test_usda_digest_refusal(self):
        with self.assertRaises(ValueError):
            validate_usda("#usda 1.0\n", "0"*64)

    def test_upstream_usda_parser(self):
        try:
            from pxr import Usd
            if Usd is None:
                self.fail("OpenUSD import returned no module")
        except ImportError:
            self.skipTest("OpenUSD Python bindings unavailable")
        _, campaign, _ = build_binary_twin(SCENARIO, CHECKS)
        asset = campaign["usda"]
        report = validate_usda(asset, hashlib.sha256(asset.encode()).hexdigest())
        self.assertEqual(report["samples"], 4)
        self.assertEqual(report["last_time_code"], 400)


if __name__ == "__main__":
    unittest.main()
