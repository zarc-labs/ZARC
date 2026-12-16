"""Local dashboard integration and disclosure checks over generated captures."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation import diagnostic_dashboard as dashboard
from tests.simulation import test_diagnostic_session as sessions


class DashboardTests(unittest.TestCase):
    def setUp(self):
        fixture = sessions.DiagnosticSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.api = fixture.api

    def test_scoped_replay_and_event_projection(self):
        result = dashboard.build(self.api, "alice", ["body", "gateway"])
        data = dashboard.project(result, result["record_sha256"])
        self.assertEqual(set(data["roles"]), {"body", "gateway"})
        self.assertEqual([x["duty_command_percent"] for x in data["roles"]["body"]["observations"]], [0, 50, 0])
        self.assertEqual(data["roles"]["gateway"]["events"][0]["event"], "FIXTURE_MALFORMED_INPUT_REJECTED")
        self.assertEqual(data["roles"]["body"]["availability"]["current_health"], "UNKNOWN")

    def test_authorization_and_invalid_inventory(self):
        for roles in (["body", "sensor"], ["body", "body"], [], ["unknown"]):
            with self.assertRaises(ValueError):
                dashboard.build(self.api, "alice", roles)
        self.api.open("alice", "body")
        self.api.open("alice", "gateway")

    def test_tamper_and_resealed_projection_disagreement(self):
        result = dashboard.build(self.api, "alice", ["body"])
        pin = result["record_sha256"]
        modified = deepcopy(result)
        item = modified["record"]["roles"][0]
        item["record"]["outputs"][1]["payload"][1]["duty_command_percent"] = 100
        item["record_sha256"] = sha256_object(item["record"])
        modified["record_sha256"] = sha256_object(modified["record"])
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            dashboard.project(modified, pin)
        with self.assertRaisesRegex(ValueError, "evidence disagree"):
            dashboard.project(modified, modified["record_sha256"])

    def test_render_and_write_once(self):
        result = dashboard.build(self.api, "bob", ["sensor"])
        pin = result["record_sha256"]
        html = dashboard.render(result, pin)
        self.assertIn("No live connection or control", html)
        self.assertIn("script-src 'sha256-", html)
        self.assertNotIn("FIXTURE_MALFORMED_INPUT_REJECTED", html)
        self.assertEqual(html, dashboard.render(result, pin))
        self.assertIn("RECORDED REPLAY", html)
        self.assertIn("Acceptance NOT RUN", html)
        self.assertIn("ECU clocks are not synchronized", html)
        self.assertEqual(set(dashboard.project(result, pin)["roles"]), {"sensor"})
        with TemporaryDirectory() as directory:
            output = Path(directory) / "dashboard"
            dashboard.write(output, result, pin)
            self.assertEqual(json.loads((output / "report.json").read_text()), result)
            self.assertEqual((output / "index.html").read_text(encoding="utf-8"), html)
            with self.assertRaises(FileExistsError):
                dashboard.write(output, result, pin)

    def scene_fixture(self, result):
        # Authored metadata fixture matching vehicle_scene.py; no geometry claim.
        scope = dashboard.project(result, result["record_sha256"])
        extra = {"schema": "zarc.vehicle-scene/1", "scenario": scope["scope"]["scenario"],
                 "variant": scope["scope"]["variant"], "run": "first", "source_commit": "a" * 40,
                 "manifest_sha256": "b" * 64, "environment": "SIL", "mode": "RECORDED_REPLAY",
                 "conformance": "C0", "acceptance": "NOT RUN", "reverse_authority": False}
        rows = []
        for role, item in scope["roles"].items():
            for obs in item["observations"]:
                common = dict(role=role, sequence=obs["logical_sequence"],
                              device_uptime_ms=obs["monotonic_timestamp_ms"],
                              capture_sha256=obs["capture_sha256"], clock_domain=role + ".device-uptime",
                              freshness="HISTORICAL", **{k: extra[k] for k in ("variant", "run", "source_commit",
                              "manifest_sha256", "environment", "mode", "acceptance", "reverse_authority")})
                rows.append(dict(common, identifier="Zarc.Bench.Button", value=obs["button"], datatype="boolean", unit=None))
                if role == "body":
                    rows.append(dict(common, identifier="Zarc.Bench.PwmDutyCommand",
                                     value=obs["duty_command_percent"], datatype="uint8", unit="percent"))
        extra["observations"] = rows
        return {"asset": {"version": "2.0"}, "extras": extra}

    def test_scene_link_scope_and_capture_identity(self):
        result = dashboard.build(self.api, "alice", ["body"])
        scene = self.scene_fixture(result)
        pin = sha256_object(scene)
        scene["extras"]["observations"].append({"role": "sensor", "private": "NOT EXPORTED"})
        with self.assertRaisesRegex(ValueError, "scene digest mismatch"):
            dashboard.link_scene(result, result["record_sha256"], scene, pin)
        pin = sha256_object(scene)
        linked = dashboard.link_scene(result, result["record_sha256"], scene, pin)
        self.assertEqual(len(linked["record"]["matched"]), 6)
        self.assertNotIn("NOT EXPORTED", json.dumps(linked))
        self.assertEqual(linked["record_sha256"], sha256_object(linked["record"]))
        scene["extras"]["observations"][0]["capture_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "scene observation mismatch"):
            dashboard.link_scene(result, result["record_sha256"], scene, sha256_object(scene))

    def test_scene_link_refusal_and_export(self):
        result = dashboard.build(self.api, "alice", ["gateway"])
        pin = result["record_sha256"]
        scene = self.scene_fixture(result)
        scene["extras"]["reverse_authority"] = True
        with self.assertRaisesRegex(ValueError, "scene scope mismatch"):
            dashboard.link_scene(result, pin, scene, sha256_object(scene))
        scene["extras"]["reverse_authority"] = False
        with TemporaryDirectory() as directory:
            output = Path(directory) / "dashboard"
            with self.assertRaises(ValueError):
                dashboard.write(output, result, pin, scene)
            self.assertFalse(output.exists())
            dashboard.write(output, result, pin, scene, sha256_object(scene))
            linked = json.loads((output / "scene-link.json").read_text())
            self.assertEqual(len(linked["record"]["matched"]), 3)

if __name__ == "__main__":
    unittest.main()
