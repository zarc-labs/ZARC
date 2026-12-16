"""Campaign regression tests over generated captures and mocked upstream verification."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation import diagnostic_campaign as campaign
from engineering.simulation.provider import ROLES, VARIANTS, RenodeArtifactProvider
from tests.simulation import test_diagnostic_session as sessions


class CampaignTests(unittest.TestCase):
    def setUp(self):
        fixture = sessions.DiagnosticSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.topology, self.coverage = fixture.topology, fixture.coverage
        self.configuration_pin = sha256_object({"topology": self.topology, "coverage": self.coverage})
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bundle = self.root / "bundle"
        self.pin, self.source = "b" * 64, "a" * 40
        self.policy = {"grants": {"alice": ["body", "gateway"]}, "max_sessions": 2,
                       "idle_ms": 10, "lifetime_ms": 25}
        self.data = {"schema": "zarc.vehicle-presentation/1", "source_commit": self.source,
                     "manifest_sha256": self.pin, "environment": "SIL", "integrity": "PASS",
                     "mode": "RECORDED_REPLAY", "conformance": "C0", "acceptance": "NOT RUN",
                     "scenario": "DEMO-LIGHT-001", "variants": {}}
        for variant, duty in VARIANTS.items():
            runs = {}
            for run, folder in campaign.RUNS.items():
                target = self.bundle / variant / folder
                target.mkdir(parents=True)
                for role in ROLES:
                    lines = [f"ZARC-VEH READY {role}"]
                    if role == "gateway":
                        lines.append("ZARC-VEH REJECT gateway malformed")
                    for i, button in enumerate((0, 1, 0)):
                        value = duty if button and role == "body" else 0
                        lines.append(f"ZARC-VEH {role} {i} {i+1} {button} {value}")
                    lines.append(f"ZARC-VEH DONE {role}")
                    (target / f"{role}.uart").write_text("\n".join(lines) + "\n")
                runs[run] = RenodeArtifactProvider().observe(target, variant)["nodes"]
            self.data["variants"][variant] = {"runs": runs}
        # Do not claim that upstream verification or native scene generation ran.
        self._loader_patcher = patch.object(campaign, "load_presentation", side_effect=lambda *a: deepcopy(self.data))
        self._generator_patcher = patch.object(campaign, "create_scene", side_effect=self.scene)
        self.loader = self._loader_patcher.start()
        self.addCleanup(self._loader_patcher.stop)
        self.generator = self._generator_patcher.start()
        self.addCleanup(self._generator_patcher.stop)

    def scene(self, data, variant, run):
        extra = {"schema": "zarc.vehicle-scene/1", "scenario": data["scenario"],
                 "variant": variant, "run": run, "source_commit": self.source,
                 "manifest_sha256": self.pin, "environment": "SIL", "mode": "RECORDED_REPLAY",
                 "conformance": "C0", "acceptance": "NOT RUN", "reverse_authority": False}
        rows = []
        for role, node in data["variants"][variant]["runs"][run].items():
            for event in node["events"]:
                common = dict(role=role, sequence=event["sequence"], device_uptime_ms=event["device_uptime_ms"],
                              capture_sha256=node["sha256"], clock_domain=role + ".device-uptime",
                              freshness="HISTORICAL", **{k: extra[k] for k in ("variant", "run", "source_commit",
                              "manifest_sha256", "environment", "mode", "acceptance", "reverse_authority")})
                rows.append(dict(common, identifier="Zarc.Bench.Button", value=event["button"], datatype="boolean", unit=None))
                if role == "body":
                    rows.append(dict(common, identifier="Zarc.Bench.PwmDutyCommand", value=event["duty"], datatype="uint8", unit="percent"))
        extra["observations"] = rows
        return {"asset": {"version": "2.0"}, "extras": extra}

    def build(self, **kw):
        args = dict(bundle=self.bundle, manifest_pin=self.pin, source_commit=self.source,
                    topology=self.topology, coverage=self.coverage, configuration_pin=self.configuration_pin,
                    policy=self.policy, principal="alice", roles=["body", "gateway"])
        args.update(kw)
        return campaign.build(**args)

    def test_four_case_deterministic_campaign(self):
        result = self.build()
        self.assertEqual(result, self.build(roles=["gateway", "body"]))
        self.assertEqual(len(result["record"]["cases"]), 4)
        self.assertEqual(result["record"]["audit_clock"], "FIXED_LOGICAL_BATCH")
        for item in result["record"]["cases"]:
            report = item["dashboard"]
            data = campaign.dashboard.project(report, report["record_sha256"])
            self.assertEqual(set(data["roles"]), {"body", "gateway"})
            self.assertEqual(data["roles"]["body"]["observations"][1]["duty_command_percent"], VARIANTS[item["variant"]])
            self.assertEqual(len(item["scene_link"]["record"]["matched"]), 9)
        self.assertEqual(result["record"]["acceptance"], "NOT RUN")

    def test_pin_scope_and_authority_refusals(self):
        for args in ({"configuration_pin": "0" * 64}, {"source_commit": "c" * 40},
                     {"manifest_pin": "0" * 64}, {"roles": ["sensor"]}):
            with self.assertRaises(ValueError):
                self.build(**args)

    def test_capture_changes_refused(self):
        path = self.bundle / "revised" / "b" / "body.uart"
        path.write_text("changed")
        with self.assertRaises(ValueError):
            self.build()

    def test_upstream_change_refused(self):
        changed = deepcopy(self.data)
        changed["source_commit"] = "c" * 40
        self.loader.side_effect = [deepcopy(self.data), changed]
        with self.assertRaisesRegex(ValueError, "envelope changed"):
            self.build()

    def test_scene_source_mismatch_refused(self):
        def wrong_scene(*args):
            scene = self.scene(*args)
            scene["extras"]["source_commit"] = "c" * 40
            return scene
        self.generator.side_effect = wrong_scene
        with self.assertRaisesRegex(ValueError, "scene provenance mismatch"):
            self.build()

    def test_export_and_no_overwrite(self):
        result = self.build(roles=["body"])
        out = self.root / "report"
        with self.assertRaises(ValueError):
            campaign.write(out, result, "0" * 64)
        self.assertFalse(out.exists())
        campaign.write(out, result, result["record_sha256"])
        self.assertEqual(json.loads((out / "campaign.json").read_text()), result)
        self.assertEqual(len(list(out.rglob("index.html"))), 5)
        self.assertEqual(len(list(out.rglob("scene-link.json"))), 4)
        with self.assertRaises(FileExistsError):
            campaign.write(out, result, result["record_sha256"])


@unittest.skipUnless((Path(__file__).resolve().parents[2] / "simulation/vehicle/scenario.json").is_file(),
                     "requires full repository and H0 fixture")
class VerifiedBundleIntegrationTests(unittest.TestCase):
    def test_actual_envelope_verifier_and_scene_generator(self):
        # Same development-only synthetic envelope shape as test_verification_package.
        import subprocess
        import sys
        from engineering.local_exchange.serialization import sha256_file, write_json
        from engineering.simulation.telemetry import events
        from engineering.simulation.verification_package import build as build_bundle
        from tests.simulation.test_provider import synthetic
        repo = Path(__file__).resolve().parents[2]
        scenario = repo / "simulation/vehicle/scenario.json"
        topology = json.loads((scenario.parent / "topology-reference.json").read_text())
        coverage = json.loads((scenario.parent / "coverage-matrix.json").read_text())
        config = sha256_object({"topology": topology, "coverage": coverage})
        with TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run([sys.executable, "-m", "engineering.local_exchange", "demo",
                            "--out", str(root / "h0"), "--created", "2026-01-01T00:00:00Z"],
                           cwd=repo, check=True, stdout=subprocess.DEVNULL)
            evidence = root / "captures"
            for variant, duty in VARIANTS.items():
                target = evidence / variant
                # Model a live subscription before creating the synthetic capture.
                subscription = events(target / "a/body.uart", True, variant=variant)
                for run in ("a", "b"):
                    (target / run).mkdir(parents=True)
                    for role in ROLES:
                        (target / run / f"{role}.uart").write_bytes(synthetic(role, duty))
                rows = list(subscription)
                self.assertEqual({row["mode"] for row in rows}, {"LIVE_CAPTURE"})
                (target / "live.sse").write_text("".join("data: " + json.dumps(row) + "\n\n" for row in rows)
                                                 + "event: done\ndata: {}\n\n")
                (target / "elfs").mkdir()
                (target / "models").mkdir()
                for role in ROLES:
                    (target / "elfs" / f"{role}.elf").write_bytes((role + (str(duty) if role == "body" else "")).encode())
                for model in ("board", "soc", "common"):
                    (target / "models" / f"{model}.repl").write_text(model)
                (target / "west-checkouts.tsv").write_text("synthetic unit test")
                (target / "robot.xml").write_text("<robot><suite><test name='Run A Native Four Node Scenario'>"
                                                  "<status status='PASS'/></test><test name='Run B Native Four Node Scenario'>"
                                                  "<status status='PASS'/></test></suite></robot>")
                write_json(target / "provenance.json", {"source_commit": "a" * 40, "variant": variant,
                    "renode_version": "1.17.1", "zephyr_version": "4.2.0", "sdk_version": "0.17.2",
                    "models": {m: sha256_file(target / "models" / f"{m}.repl") for m in ("board", "soc", "common")},
                    "elfs": {r: sha256_file(target / "elfs" / f"{r}.elf") for r in ROLES},
                    "scenario_sha256": sha256_file(scenario),
                    "workspace_sha256": sha256_file(target / "west-checkouts.tsv"),
                    "robot_sha256": sha256_file(target / "robot.xml")})
            bundle = root / "bundle"
            pin = build_bundle(root / "h0/package", evidence, scenario, bundle)
            policy = {"grants": {"local": ["body"]}, "max_sessions": 1, "idle_ms": 10, "lifetime_ms": 25}
            args = (bundle, pin, "a" * 40, topology, coverage, config, policy, "local", ["body"])
            first = campaign.build(*args)
            self.assertEqual(first, campaign.build(*args))
            campaign.write(root / "report", first, first["record_sha256"])
            self.assertEqual(len(first["record"]["cases"]), 4)
            (bundle / "revised/elfs/body.elf").write_bytes(b"altered")
            with self.assertRaises(ValueError):
                campaign.build(*args)

if __name__ == "__main__":
    unittest.main()
