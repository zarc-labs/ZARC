# SPDX-License-Identifier: Apache-2.0
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.local_exchange.serialization import sha256_file, write_json
from engineering.simulation.verification_package import build, verify
from engineering.simulation.vehicle_presentation import export, presentation, render
from engineering.simulation.vehicle_scene import export as export_scene
from engineering.simulation.provider import ROLES, VARIANTS
from tests.simulation.test_provider import synthetic
from engineering.simulation.telemetry import events

class BundleTests(unittest.TestCase):
    def test_synthetic_artifact_envelope_and_negative_cases(self):
        # This is a unit test with synthetic bytes, not a simulator execution.
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            subprocess.run([sys.executable,"-m","engineering.local_exchange","demo",
                "--out",str(root/"h0"),"--created","2026-01-01T00:00:00Z"],
                check=True,stdout=subprocess.DEVNULL)
            scenario=Path(__file__).resolve().parents[2] / "simulation/vehicle/scenario.json"
            evidence=root/"captures"
            for variant,duty in VARIANTS.items():
                target=evidence/variant
                # Model a live subscription before creating the synthetic capture.
                subscription=events(target/"a/body.uart",True,variant=variant)
                for run in ("a","b"):
                    (target/run).mkdir(parents=True)
                    for role in ROLES: (target/run/f"{role}.uart").write_bytes(synthetic(role,duty))
                rows=list(subscription)
                self.assertEqual({row["mode"] for row in rows},{"LIVE_CAPTURE"})
                (target/"live.sse").write_text("".join("data: "+json.dumps(row)+"\n\n" for row in rows)+"event: done\ndata: {}\n\n")
                (target/"elfs").mkdir()
                (target/"models").mkdir()
                for role in ROLES:
                    (target/"elfs"/f"{role}.elf").write_bytes((role+(str(duty) if role=="body" else "")).encode())
                for model in ("board","soc","common"):
                    (target/"models"/f"{model}.repl").write_text(model)
                (target/"west-checkouts.tsv").write_text("synthetic unit test")
                (target/"robot.xml").write_text("<robot><suite><test name='Run A Native Four Node Scenario'><status status='PASS'/></test><test name='Run B Native Four Node Scenario'><status status='PASS'/></test></suite></robot>")
                write_json(target/"provenance.json",{"source_commit":"a"*40,"variant":variant,
                    "renode_version":"1.17.1","zephyr_version":"4.2.0","sdk_version":"0.17.2",
                    "models":{m:sha256_file(target/"models"/f"{m}.repl") for m in ("board","soc","common")},
                    "elfs":{r:sha256_file(target/"elfs"/f"{r}.elf") for r in ROLES},
                    "scenario_sha256":sha256_file(scenario),
                    "workspace_sha256":sha256_file(target/"west-checkouts.tsv"),
                    "robot_sha256":sha256_file(target/"robot.xml")})
            out=root/"bundle"
            digest=build(root/"h0/package",evidence,scenario,out)
            self.assertEqual(verify(out,digest)["verdict"],"PASS")
            manifest=json.loads((out/"manifest.json").read_text(encoding="utf-8"))
            fidelity=manifest["fidelity"]
            self.assertEqual(fidelity["measurable_differences"]["body_image_differs_between_variants"],True)
            self.assertEqual(fidelity["measurable_differences"]["unchanged_image_hashes"],["sensor","gateway","observer"])
            self.assertIn("replay_comparison",fidelity["measurable_differences"])
            self.assertEqual(fidelity["unavailable_coverage"]["independent_tool_reproduction"],"NOT RUN")
            self.assertEqual(fidelity["unavailable_coverage"]["physical_correlation"],"NOT RUN")
            self.assertEqual(fidelity["unavailable_coverage"]["producer_authentication"],"NOT ASSERTED")
            self.assertEqual(fidelity["preserved_identity"]["provider_version"]["renode"],"1.17.1")
            self.assertEqual(fidelity["preserved_identity"]["scenario_sha256"],sha256_file(scenario))
            data = presentation(out, digest)
            self.assertEqual(data["mode"], "RECORDED_REPLAY")
            self.assertEqual(data["acceptance"], "NOT RUN")
            self.assertEqual(data["variants"]["baseline"]["runs"]["first"]["body"]["events"][1]["duty"], 50)
            self.assertEqual(data["variants"]["revised"]["runs"]["second"]["body"]["events"][1]["duty"], 25)
            self.assertEqual(data["impact"]["unchanged_image_hashes"], ["sensor", "gateway", "observer"])
            output = root / "presentation.html"
            export(out, digest, output)
            self.assertEqual(output.read_text(encoding="utf-8"), render(data))
            self.assertIn("Product acceptance: NOT RUN", output.read_text(encoding="utf-8"))
            self.assertIn("No physical power or savings claim", output.read_text(encoding="utf-8"))
            scene = root / "vehicle.gltf"
            export_scene(out, digest, "revised", "first", scene)
            asset = json.loads(scene.read_text())
            self.assertEqual(asset["extras"]["manifest_sha256"], digest)
            self.assertEqual(asset["extras"]["source_commit"], "a"*40)
            self.assertEqual(asset["extras"]["environment"], "SIL")
            self.assertEqual(asset["extras"]["acceptance"], "NOT RUN")
            self.assertEqual(len(asset["extras"]["observations"]), 18)
            with self.assertRaises(FileExistsError):
                export_scene(out, digest, "revised", "first", scene)
            with self.assertRaises(ValueError):
                export_scene(out, "0"*64, "baseline", "first", root / "wrong-digest.gltf")
            self.assertFalse((root / "wrong-digest.gltf").exists())
            with self.assertRaises(FileExistsError): export(out, digest, output)
            with self.assertRaises(ValueError): presentation(out, "0"*64)
            with self.assertRaises(ValueError): verify(out,"0"*64)
            with self.assertRaises(ValueError): build(root/"h0/package",evidence,scenario,out)
            (out/"revised/elfs/body.elf").write_bytes(b"altered")
            with self.assertRaises(ValueError): verify(out,digest)
            with self.assertRaises(ValueError): export(out, digest, root / "invalid.html")
            self.assertFalse((root / "invalid.html").exists())
            with self.assertRaises(ValueError):
                export_scene(out, digest, "baseline", "first", root / "tampered.gltf")
            self.assertFalse((root / "tampered.gltf").exists())

if __name__ == "__main__":
    unittest.main()
