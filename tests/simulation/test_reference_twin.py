# SPDX-License-Identifier: Apache-2.0
from base64 import b64decode
from copy import deepcopy
import json
from pathlib import Path
import shutil
import struct
import tempfile
import unittest

from engineering.simulation.reference_host_campaign import run_host_campaign
from engineering.simulation.reference_topology import fingerprint
from engineering.simulation.reference_twin import make_scene, export, POSITIONS


@unittest.skipUnless(shutil.which("cc"), "host compiler unavailable")
class ReferenceTwinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = run_host_campaign()
        cls.pin = cls.evidence["record_sha256"]

    def test_exact_scene_and_animation_values(self):
        scene = make_scene(self.evidence, self.pin)
        self.assertEqual(scene, make_scene(self.evidence, self.pin))
        self.assertEqual(scene["asset"]["version"], "2.0")
        self.assertEqual({n["extras"]["ecu_role"] for n in scene["nodes"] if "extras" in n}, set(POSITIONS))
        extras = scene["extras"]
        self.assertEqual(extras["frames"], self.evidence["record"]["host_graph"]["record"]["graph_run"]["record"]["frames"])
        self.assertEqual(extras["evidence_sha256"], self.pin)
        self.assertFalse(extras["reverse_authority"])
        self.assertEqual(extras["mode"], "RECORDED_REPLAY")
        raw = b64decode(scene["buffers"][0]["uri"].split(",",1)[1])
        self.assertEqual(len(raw), scene["buffers"][0]["byteLength"])
        anim = scene["animations"][0]
        for channel in anim["channels"]:
            sampler = anim["samplers"][channel["sampler"]]
            acc = scene["accessors"][sampler["output"]]
            view = scene["bufferViews"][acc["bufferView"]]
            self.assertEqual(acc["count"], 24)
            self.assertEqual(view["byteLength"], 24*3*4)
            values = struct.unpack_from("<"+"f"*72, raw, view["byteOffset"])
            if channel["target"]["path"] == "scale":
                node = scene["nodes"][channel["target"]["node"]]
                field = "lamp" if node["name"].startswith("Headlamp") else "brake_lamp"
                self.assertEqual([v > .01 for v in values[::3]], [bool(f["outputs"]["observer"][field]) for f in extras["frames"]])

    def test_wrong_pin_and_resealed_false_frame(self):
        with self.assertRaises(ValueError):
            make_scene(self.evidence, "0"*64)
        altered = deepcopy(self.evidence)
        host = altered["record"]["host_graph"]
        graph = host["record"]["graph_run"]
        graph["record"]["frames"][0]["outputs"]["observer"]["lamp"] = 1
        for env in (graph, host, altered):
            env["record_sha256"] = fingerprint(env["record"])
        with self.assertRaisesRegex(ValueError, "frame mismatch"):
            make_scene(altered, altered["record_sha256"])

    def test_unsupported_claim_refused(self):
        altered = deepcopy(self.evidence)
        altered["record"]["target_emulator_execution"] = "PASS"
        altered["record_sha256"] = fingerprint(altered["record"])
        with self.assertRaises(ValueError):
            make_scene(altered, altered["record_sha256"])

    def test_resealed_false_configuration_refused(self):
        altered = deepcopy(self.evidence)
        host = altered["record"]["host_graph"]
        host["record"]["configuration"]["provider_count"] = 2
        for env in (host, altered):
            env["record_sha256"] = fingerprint(env["record"])
        with self.assertRaisesRegex(ValueError, "topology or artifact"):
            make_scene(altered, altered["record_sha256"])

    def test_export_exclusive_and_reproducible(self):
        with tempfile.TemporaryDirectory() as folder:
            evidence = Path(folder)/"evidence.json"
            evidence.write_text(json.dumps(self.evidence))
            output = Path(folder)/"scene.gltf"
            scene = export(evidence,self.pin,output)
            self.assertEqual(json.loads(output.read_text()),scene)
            with self.assertRaises(FileExistsError):
                export(evidence,self.pin,output)

if __name__ == "__main__":
    unittest.main()
