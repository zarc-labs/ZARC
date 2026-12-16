# SPDX-License-Identifier: Apache-2.0
import unittest
from threading import Thread
from urllib.request import urlopen
from urllib.error import HTTPError
from xml.etree import ElementTree as ET
from engineering.simulation.reference_live_scene import project_scene
from engineering.simulation.reference_vehicle_demo import run_demo
from engineering.simulation.reference_studio import StudioRun, make_server


class LiveSceneTests(unittest.TestCase):
    def test_project_all_roles_and_observed_lamps(self):
        frames = run_demo()["record"]["graph_run"]["record"]["frames"]
        for f in frames:
            svg = project_scene(f)
            root = ET.fromstring(svg)
            self.assertEqual(len([n for n in root.iter() if "data-role" in n.attrib]), 21)
            self.assertEqual(len(root.findall("{*}polygon")), 90)
            o = f["outputs"]["observer"]
            self.assertEqual("#fff4b0" in svg, bool(o["lamp"]))
            self.assertEqual("#fb5757" in svg, bool(o["brake_lamp"]))
        self.assertNotEqual(project_scene(frames[0]),project_scene(frames[6]))

    def test_read_only_scene_endpoint(self):
        session = StudioRun()
        session._state = "RUNNING"
        session._observe(run_demo()["record"]["graph_run"]["record"]["frames"][0])
        server = make_server(session)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with urlopen(base+"/scene/0",timeout=3) as r:
                self.assertEqual(r.headers.get_content_type(), "image/svg+xml")
                self.assertIn(b'data-role="sensor"', r.read())
            for path in ("/scene/1","/scene/-1","/scene/00000"):
                with self.assertRaises(HTTPError) as err:
                    urlopen(base+path,timeout=3)
                self.assertEqual(err.exception.code,404)
            with urlopen(base,timeout=3) as r:
                self.assertIn(b'id="scene3d"',r.read())
        finally:
            server.shutdown(); server.server_close(); thread.join()


class InteractiveReferenceVehicleTests(unittest.TestCase):
    def test_geometry_inventory_and_observation_bindings(self):
        from engineering.simulation.reference_vehicle_view import geometry_profiles
        from engineering.simulation.reference_twin import POSITIONS
        first, extended = geometry_profiles()
        parts = first["components"]
        self.assertEqual(len(parts), 30)
        self.assertEqual(len({part["id"] for part in parts}), 30)
        self.assertEqual({part["role"] for part in parts if part["id"].startswith("ecu:")},
                         set(POSITIONS))
        self.assertEqual([part["id"] for part in parts],
                         [part["id"] for part in extended["components"]])
        self.assertNotEqual(parts[0]["size"], extended["components"][0]["size"])
        lamps = [part for part in parts if part["id"].startswith(("headlamp:", "brakelamp:"))]
        self.assertEqual({(part["role"], part["output_field"]) for part in lamps},
                         {("observer", "lamp"), ("observer", "brake_lamp")})

    def test_comparison_uses_captured_inventory_without_upgrading_evidence(self):
        from copy import deepcopy
        from engineering.simulation.reference_vehicle_view import view_payload
        expected = run_demo()["record"]["graph_run"]["record"]["frames"]
        self.assertEqual(view_payload([], expected)["comparisons"], [])
        changed = deepcopy(expected[1])
        changed["outputs"]["observer"]["lamp"] ^= 1
        view = view_payload([expected[0], changed], expected)
        self.assertEqual([row["result"] for row in view["comparisons"]], ["MATCH", "MISMATCH"])
        self.assertEqual(view["comparisons"][1]["expected_outputs"], expected[1]["outputs"])
        self.assertFalse(view["reverse_authority"])
        self.assertEqual(view["fidelity"]["acceptance"], "NOT RUN")
        self.assertEqual(view["fidelity"]["geometry"], "ILLUSTRATIVE_NOT_CAD")
        absent = deepcopy(expected[0])
        absent["sequence"] = len(expected)
        self.assertEqual(view_payload([absent], expected)["comparisons"][0]["result"], "UNAVAILABLE")

    def test_interactive_page_and_local_dependency(self):
        import json
        session = StudioRun()
        session._state = "RUNNING"
        session._observe(run_demo()["record"]["graph_run"]["record"]["frames"][0])
        server = make_server(session)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with urlopen(base + "/state", timeout=3) as response:
                state = json.load(response)
            self.assertEqual(len(state["vehicle_view"]["comparisons"]), 1)
            self.assertEqual(state["quality"], "PROVISIONAL_HOST_FIXTURE")
            self.assertIsNone(state["evidence_sha256"])
            with urlopen(base + "/", timeout=3) as response:
                page = response.read()
                self.assertIn("script-src 'self'", response.headers["Content-Security-Policy"])
            for token in (b'id="vehicleCanvas"', b'id="vehicleYaw"', b'id="vehiclePitch"',
                          b'id="vehicleZoom"', b'id="vehicleComponent"', b'id="vehicleComparison"',
                          b'/vendor/three.min.js', b'Raycaster', b'LIVE_HOST_PROVISIONAL',
                          b'RECORDED_HOST_MATCHED', b'id="scene3d"'):
                self.assertIn(token, page)
            with urlopen(base + "/vendor/three.min.js", timeout=3) as response:
                self.assertEqual(response.headers.get_content_type(), "application/javascript")
                self.assertGreater(len(response.read()), 1000)
        finally:
            server.shutdown(); server.server_close(); thread.join()

    def test_interactive_browser_when_provisioned(self):
        import shutil
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("optional Playwright unavailable")
        executable = shutil.which("chromium")
        if not executable:
            self.skipTest("optional Chromium unavailable")
        session = StudioRun()
        session._state = "RUNNING"
        for frame in run_demo()["record"]["graph_run"]["record"]["frames"][:2]:
            session._observe(frame)
        server = make_server(session)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=executable, headless=True,
                    args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader",
                          "--enable-unsafe-swiftshader"])
                try:
                    page = browser.new_page()
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(f"http://127.0.0.1:{server.server_port}/")
                    page.wait_for_selector('#vehicleCanvas[data-rendered-sequence="1"]')
                    self.assertIn("LIVE_HOST_PROVISIONAL", page.locator("#vehicleMode").inner_text())
                    page.locator("#slider").fill("0")
                    page.wait_for_selector('#vehicleCanvas[data-rendered-sequence="0"]')
                    self.assertIn("CAPTURED_UNVERIFIED", page.locator("#vehicleMode").inner_text())
                    page.locator("#vehicleComponent").select_option("ecu:brake")
                    self.assertEqual(page.locator("#role").input_value(), "brake")
                    self.assertIn('"role": "brake"', page.locator("#vehicleComparison").inner_text())
                    page.locator("#role").select_option("sensor")
                    self.assertEqual(page.locator("#vehicleComponent").input_value(), "ecu:sensor")
                    page.locator("#vehicleModel").select_option("extended")
                    page.locator("#vehicleYaw").fill("-30")
                    page.locator("#vehicleZoom").fill("1.5")
                    self.assertTrue(page.locator("#vehicleCanvas").is_visible())
                    self.assertEqual(errors, [])
                    page.evaluate("document.getElementById('vehicleCanvas').dispatchEvent(new Event('webglcontextlost', {cancelable:true}))")
                    self.assertTrue(page.locator("#vehiclePlan").is_visible())
                    page.locator('#vehiclePlan [data-component="ecu:brake"]').dispatch_event("click")
                    self.assertEqual(page.locator("#role").input_value(), "brake")
                finally:
                    browser.close()
        finally:
            server.shutdown(); server.server_close(); thread.join()


class ReferenceVehicleInterchangeTests(unittest.TestCase):
    def test_geometry_round_trip_and_refusal(self):
        from copy import deepcopy
        from engineering.simulation.reference_vehicle_view import geometry_profiles, geometry_document, validate_geometry
        document = geometry_document(geometry_profiles()[0])
        self.assertEqual(validate_geometry(document), document["model"])
        for key, value in (("role", "sensor"), ("size", [1, 0, 1]),
                           ("center", [0, float("nan"), 0])):
            wrong = deepcopy(document)
            wrong["model"]["components"][0][key] = value
            with self.assertRaises(ValueError):
                validate_geometry(wrong)

    def test_motion_uses_observations_and_actual_frame_times(self):
        from engineering.simulation.reference_vehicle_view import fixture_motion
        frames = run_demo()["record"]["graph_run"]["record"]["frames"]
        self.assertEqual(fixture_motion([]), [])
        motion = fixture_motion(frames)
        self.assertEqual(len(motion), len(frames))
        self.assertEqual(motion[0]["displacement"], 0)
        self.assertTrue(all(b["displacement"] >= a["displacement"] for a, b in zip(motion, motion[1:])))
        self.assertEqual([m["obstacle_input"] for m in motion], [f["inputs"]["adas"]["obstacle"] for f in frames])

    def test_verified_recording_and_separate_read_routes(self):
        import json
        import shutil
        import tempfile
        from pathlib import Path
        from engineering.simulation.reference_host_campaign import run_host_campaign
        if not shutil.which("cc"):
            self.skipTest("host compiler unavailable")
        report = run_host_campaign()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "host.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaises(ValueError):
                StudioRun.from_recording(path, "0" * 64)
            recorded = StudioRun.from_recording(path, report["record_sha256"])
            self.assertEqual(recorded.snapshot()["state"], "COMPLETED")
            self.assertEqual(recorded.snapshot()["transport_mode"], "RECORDED_HOST_EVIDENCE")
            live = StudioRun()
            server = make_server(live, recording=recorded)
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urlopen(base + "/state", timeout=3) as response:
                    self.assertEqual(json.load(response)["frames"], [])
                with urlopen(base + "/recorded/state", timeout=3) as response:
                    state = json.load(response)
                    self.assertEqual(state["evidence_sha256"], report["record_sha256"])
                    self.assertEqual(len(state["frames"]), 24)
                with self.assertRaises(HTTPError) as pending:
                    urlopen(base + "/communication", timeout=3)
                self.assertEqual(pending.exception.code, 409)
                with urlopen(base + "/recorded/communication", timeout=3) as response:
                    communication = json.load(response)["report"]
                self.assertEqual(communication["host_evidence_sha256"], report["record_sha256"])
                self.assertEqual(communication["source"], "NO_DATAGRAM_TRANSCRIPT")
                self.assertEqual(communication["provider_campaign"], "NOT RUN")
                self.assertTrue(communication["observations"])
                self.assertTrue(all(row["verification"] == "RECORDED_LOGICAL_INPUT_ONLY"
                                    for row in communication["observations"]))
                with urlopen(base + "/recorded/geometry/reference", timeout=3) as response:
                    self.assertEqual(json.load(response)["schema"], "zarc.vehicle-box-geometry/1")
            finally:
                server.shutdown(); server.server_close(); thread.join()


class MappedMeshInterchangeTests(unittest.TestCase):
    def test_round_trip_and_actual_mesh(self):
        from copy import deepcopy
        from engineering.simulation.reference_vehicle_view import geometry_profiles, configured_profiles
        from engineering.simulation.reference_vehicle_geometry import export_geometry, import_geometry
        baseline = geometry_profiles()[0]
        for fmt in ("gltf", "glb"):
            self.assertEqual(import_geometry(export_geometry(baseline, fmt), fmt, baseline), baseline)
        profile = deepcopy(baseline)
        profile["components"][0]["mesh"] = {"positions": [[0, 0, 0], [.5, 0, 0], [0, .5, 0]],
                                            "indices": [0, 1, 2]}
        for fmt in ("gltf", "glb"):
            restored = import_geometry(export_geometry(profile, fmt), fmt, baseline)
            self.assertEqual(restored, profile)
        self.assertEqual(configured_profiles(geometry_profiles(), profile)[0], profile)

    def test_external_resource_and_mapping_rejected(self):
        import json
        from engineering.simulation.reference_vehicle_view import geometry_profiles
        from engineering.simulation.reference_vehicle_geometry import export_geometry, import_geometry
        baseline = geometry_profiles()[0]
        data = json.loads(export_geometry(baseline))
        data["buffers"][0]["uri"] = "external.bin"
        with self.assertRaises(ValueError):
            import_geometry(json.dumps(data).encode(), "gltf", baseline)
        data = json.loads(export_geometry(baseline))
        data["nodes"][0]["extras"]["component_id"] = "unknown"
        with self.assertRaises(ValueError):
            import_geometry(json.dumps(data).encode(), "gltf", baseline)
        with self.assertRaises(ValueError):
            import_geometry(export_geometry(baseline, "glb")[:-1], "glb", baseline)

    def test_http_geometry_formats(self):
        from engineering.simulation.reference_vehicle_view import geometry_profiles
        from engineering.simulation.reference_vehicle_geometry import import_geometry
        server = make_server(StudioRun())
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            profile = geometry_profiles()[0]
            for fmt, kind in (("gltf", "model/gltf+json"), ("glb", "model/gltf-binary")):
                with urlopen(base + "/geometry/reference." + fmt, timeout=3) as response:
                    self.assertEqual(response.headers.get_content_type(), kind)
                    self.assertEqual(import_geometry(response.read(), fmt, profile), profile)
        finally:
            server.shutdown(); server.server_close(); thread.join()


class NativeSharedViewerTests(unittest.TestCase):
    def test_native_provider_reuses_verifier_and_real_sequence_inventory(self):
        from unittest.mock import patch
        from engineering.simulation.reference_native_view import NativeRecordingProvider
        from tests.simulation.test_vehicle_scene import fixture
        data = fixture()
        data.update(integrity="PASS", mode="RECORDED_REPLAY")
        # A mocked verifier and synthetic fixture test adapter logic only.
        with patch("engineering.simulation.reference_native_view.presentation", return_value=data) as verify:
            provider = NativeRecordingProvider("fixture", data["manifest_sha256"], "revised", "first")
        verify.assert_called_once()
        state = provider.snapshot()
        self.assertEqual([frame["sequence"] for frame in state["frames"]], [0, 1, 2])
        self.assertEqual([f["outputs"]["body"]["duty"] for f in state["frames"]], [0, 25, 0])
        self.assertEqual(state["frames"][1]["outputs"]["sensor"]["clock_domain"], "sensor.device-uptime")
        self.assertIn("not synchronized", state["time_basis"])
        self.assertEqual(state["vehicle_view"]["source"], "VERIFIED_NATIVE_RECORDING")
        self.assertEqual(state["vehicle_view"]["motion"], [])
        self.assertTrue(all(c["result"] == "MATCH" for c in state["vehicle_view"]["comparisons"]))
        self.assertEqual(state["acceptance"], "NOT RUN")
        self.assertFalse(state["reverse_authority"])
        server = make_server(StudioRun(), native_provider=provider)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            import json
            base = f"http://127.0.0.1:{server.server_port}"
            with urlopen(base + "/native/state", timeout=3) as response:
                self.assertTrue(json.load(response)["native_available"])
            with urlopen(base + "/native/geometry/native-reference.glb", timeout=3) as response:
                self.assertEqual(response.read()[:4], b"glTF")
            for path, code in (("/native/scene/0", 404), ("/native/communication", 409)):
                with self.assertRaises(HTTPError) as error:
                    urlopen(base + path, timeout=3)
                self.assertEqual(error.exception.code, code)
        finally:
            server.shutdown(); server.server_close(); thread.join()


class PinnedVehicleContextTests(unittest.TestCase):
    def test_exact_join_and_field_comparison(self):
        from copy import deepcopy
        from engineering.simulation.reference_view_context import validate_context, attach_context
        session = StudioRun()
        session._state = "RUNNING"
        frame = run_demo()["record"]["graph_run"]["record"]["frames"][0]
        session._observe(frame)
        original = session.snapshot()
        env = {"position_m": [10, 0, 10], "heading_deg": 90, "metres_per_scene_unit": 1,
               "objects": [{"id": "marker", "kind": "obstacle", "position_m": [10, .5, 15], "size_m": [1, 1, 1]}]}
        reference = {"schema": "zarc.vehicle-view-context/1", "sources": {"host": {
            "provider": "HOST_FIXTURE_OBSERVATIONS", "time_basis": "logical ms", "frames": [{
                "sequence": 0, "end_ms": frame["end_ms"], "environment": env,
                "expected_outputs": {"observer": {"lamp": frame["outputs"]["observer"]["lamp"]},
                                     "sensor": {"valid": not bool(frame["outputs"]["sensor"]["valid"])}}}]}}}
        pin = {"document": validate_context(reference), "sha256": "a" * 64}
        result = attach_context(original, "host", pin)
        view = result["vehicle_view"]
        self.assertAlmostEqual(view["spatial_context"][0]["objects"][0]["center"][0], 5)
        self.assertAlmostEqual(view["spatial_context"][0]["objects"][0]["center"][2], 0)
        self.assertEqual(view["external_comparisons"][0]["roles"]["observer"]["result"], "MATCH")
        self.assertEqual(view["external_comparisons"][0]["roles"]["sensor"]["result"], "MISMATCH")
        self.assertEqual(result["frames"], original["frames"])
        self.assertEqual(view["comparisons"], original["vehicle_view"]["comparisons"])
        self.assertNotIn("context", original["vehicle_view"])
        self.assertIs(attach_context(original, "recorded", pin), original)
        wrong = deepcopy(pin)
        wrong["document"]["sources"]["host"]["frames"][0]["end_ms"] += 1
        mismatch = attach_context(original, "host", wrong)["vehicle_view"]
        self.assertEqual(mismatch["spatial_context"], [])
        self.assertEqual(mismatch["external_comparisons"][0]["result"], "TIME_MISMATCH")
        wrong = deepcopy(pin)
        wrong["document"]["sources"]["host"]["time_basis"] = "unrelated clock"
        self.assertEqual(attach_context(original, "host", wrong)["vehicle_view"]["context"]["status"], "BASIS_MISMATCH")

    def test_pinned_load_and_http_context(self):
        from hashlib import sha256
        from pathlib import Path
        import json
        import tempfile
        from engineering.simulation.reference_view_context import load_context
        session = StudioRun()
        session._state = "RUNNING"
        frame = run_demo()["record"]["graph_run"]["record"]["frames"][0]
        session._observe(frame)
        document = {"schema": "zarc.vehicle-view-context/1", "sources": {"host": {
            "provider": "HOST_FIXTURE_OBSERVATIONS", "time_basis": "logical ms", "frames": [{
                "sequence": 0, "end_ms": frame["end_ms"],
                "expected_outputs": {"observer": {"missing": 1}}}]}}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "context.json"
            raw = json.dumps(document).encode()
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                load_context(path, "0" * 64)
            pin = load_context(path, sha256(raw).hexdigest())
            server = make_server(session, view_context=pin)
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urlopen(base + "/state", timeout=3) as response:
                    state = json.load(response)
                    self.assertEqual(state["vehicle_view"]["external_comparisons"][0]["result"], "UNAVAILABLE")
                    self.assertEqual(state["acceptance"], "NOT RUN")
                with urlopen(base, timeout=3) as response:
                    self.assertIn(b'id="vehicleEnvironment"', response.read())
            finally:
                server.shutdown(); server.server_close(); thread.join()

if __name__ == "__main__":
    unittest.main()
