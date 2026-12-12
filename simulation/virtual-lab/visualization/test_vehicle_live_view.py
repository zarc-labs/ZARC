# SPDX-License-Identifier: MIT
"""Checks for the live 3D view derived from a running virtual vehicle trace.

The fixture is a real reference-model trajectory, not a hand-authored shape:
the plant, auxiliary and network observations come from VehicleLab, so a model
field rename fails here instead of silently blanking the display.
"""
from copy import deepcopy
from http.client import HTTPConnection
import json
from pathlib import Path
import sys
import tempfile
from threading import Thread
import unittest

HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[3]
MODELS = ROOT / "simulation/virtual-lab/models/vehicle-plant"
for entry in (HERE, MODELS):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from p01_auxiliary import OUTPUTS, SWITCHES, WINDOWS  # noqa: E402
from p01_closed_loop import Profile, read_json  # noqa: E402
from p01_power import PowerSpec, Request  # noqa: E402
from p01_vehicle_lab import VehicleLab  # noqa: E402
from p01_vehicle_networks import LIN  # noqa: E402
from vehicle_live_view import LiveView, ViewError, events, signals  # noqa: E402
from vehicle_studio import make_server, snapshot, trace_inventory, TraceProvider  # noqa: E402

ROLES = ("body", "power", "safety")
PAGE = HERE / "vehicle-live-3d.html"


def trajectory():
    """Six logical grants covering OFF, wake, motion, brake, and link loss."""
    lab = VehicleLab(Profile.from_mapping(read_json(MODELS / "p01-profile.json")),
                     PowerSpec(startup_ticks=1))
    rows = []

    def advance(request, window=0, brake=0, availability=None):
        result = lab.advance(Request(request), {"brake": brake} if brake else {},
                             dict({key: 0 for key in OUTPUTS}, window_fl=window),
                             dict.fromkeys(SWITCHES, False),
                             dict.fromkeys(WINDOWS, False),
                             synchronized=True, availability=availability)
        rows.append(result)
        return result

    advance("OFF")
    advance("WAKE")
    advance("WAKE", window=1000)
    advance("WAKE", window=1000, brake=1000)
    advance("WAKE", window=1000)
    advance("WAKE", window=1000, availability={LIN: False})
    return rows


def display(model, grant):
    """The AVAILABLE snapshot shape that vehicle_studio.snapshot returns."""
    return {"scope": "NATIVE_ROLE_AND_REFERENCE_MODEL_OBSERVATIONS", "capture": "AVAILABLE",
            "last_grant": grant, "native_roles": {
                role: {"mode": "READY", "request": False, "eligible": True,
                       "accepted": True,
                       "metrics": {"role": role, "sequence": grant, "uptime_ms": 10,
                                   "elapsed_cycles": 5, "stack_free_bytes": 100}}
                for role in ROLES},
            "model": model, "full_virtual_acceptance": "BLOCKED"}


def trace_file(directory, rows):
    path = Path(directory) / "vehicle.jsonl"
    lines = []
    for index, model in enumerate(rows, 1):
        lines.append(json.dumps({
            "grant": index, "native_samples": {},
            "native_status": {role: [role, index, 1, 0, 1, 1] for role in ROLES},
            "native_metrics": {role: {"role": role, "sequence": index, "uptime_ms": 10,
                                      "elapsed_cycles": 5, "stack_free_bytes": 100}
                               for role in ROLES},
            "model_demand_admitted": True, "model": model}))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def fetch(port, path, headers=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", path, headers=headers or {})
        response = connection.getresponse()
        return response.status, response.getheader("Content-Type"), response.read()
    finally:
        connection.close()


class SignalTests(unittest.TestCase):
    def setUp(self):
        self.rows = trajectory()

    def test_absent_capture_is_not_an_error(self):
        for capture in ("MISSING", "WAITING", "INVALID_RECORD", "INVALID_SIZE"):
            result = signals({"capture": capture, "model": None, "last_grant": None})
            self.assertFalse(result["available"])
            self.assertEqual(result["capture"], capture)
            self.assertEqual(result["scope"], "MODEL_ONLY")
            self.assertEqual(result["acceptance"], "NOT RUN")

    def test_model_scope_and_grant_are_enforced(self):
        good = display(self.rows[-1], 6)
        self.assertEqual(signals(good)["grant"], 6)
        wrong_scope = deepcopy(good)
        wrong_scope["model"]["scope"] = "SIMULATION_ONLY"
        with self.assertRaises(ViewError):
            signals(wrong_scope)
        wrong_grant = deepcopy(good)
        wrong_grant["last_grant"] = 5
        with self.assertRaises(ViewError):
            signals(wrong_grant)
        missing_link = deepcopy(good)
        del missing_link["model"]["networks"]["availability"][LIN]
        with self.assertRaises(ViewError):
            signals(missing_link)
        bad_boolean = deepcopy(good)
        bad_boolean["model"]["vehicle"]["plant"]["traction_admitted"] = 0
        with self.assertRaises(ViewError):
            signals(bad_boolean)
        bad_range = deepcopy(good)
        bad_range["model"]["vehicle"]["plant"]["soc_permille"] = 1001
        with self.assertRaises(ViewError):
            signals(bad_range)

    def test_live_values_are_the_model_values(self):
        result = signals(display(self.rows[-1], 6))
        vehicle = result["vehicle"]
        self.assertEqual(vehicle["mode"], "ACTIVE")
        self.assertTrue(vehicle["ready"])
        self.assertTrue(vehicle["auxiliary_powered"])
        self.assertFalse(vehicle["traction_admitted"])
        self.assertEqual(vehicle["speed_mm_s"], 0)
        self.assertGreater(vehicle["terminal_mv"], 11000)
        self.assertEqual(result["windows"]["window_fl"], 320)
        self.assertEqual(set(result["links"]), {"NET-CANFD-001", "NET-CANFD-002",
                                               "NET-ETH-001", "NET-FR-001", LIN})
        self.assertFalse(result["links"][LIN])
        self.assertEqual(result["lin_status"], "no_response")
        self.assertEqual(set(result["roles"]), set(ROLES))
        self.assertEqual(result["roles"]["body"]["mode"], "READY")
        self.assertEqual(result["scope"], "MODEL_ONLY")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_events_follow_the_model_changes(self):
        records = [signals(display(row, index))
                   for index, row in enumerate(self.rows, 1)]
        self.assertEqual([entry["kind"] for entry in events(records[0], None)], ["capture"])
        self.assertEqual([entry["text"] for entry in events(records[2], records[1])],
                         ["grant 3: supply available",
                          "grant 3: window_fl 0 -> 80 permille"])
        self.assertEqual([entry["text"] for entry in events(records[3], records[2])],
                         ["grant 4: brake applied (1000 permille)",
                          "grant 4: window_fl 80 -> 160 permille"])
        self.assertEqual([entry["text"] for entry in events(records[5], records[4])],
                         ["grant 6: brake released",
                          "grant 6: window_fl 240 -> 320 permille",
                          "grant 6: NET-LIN-001 down"])
        self.assertEqual(events(records[2], records[2]), [])

    def test_traction_and_supply_events_are_ordered(self):
        current = signals(display(self.rows[-1], 6))
        previous = deepcopy(current)
        current["vehicle"]["traction_admitted"] = True
        previous["supply_available"] = True
        current["supply_available"] = False
        kinds = [entry["kind"] for entry in events(current, previous)]
        self.assertEqual(kinds, ["traction", "supply"])
        self.assertEqual([entry["text"] for entry in events(current, previous)],
                         ["grant 6: traction admitted", "grant 6: supply lost"])

    def test_live_view_reports_each_grant_once(self):
        view = LiveView()
        first = view.observe(display(self.rows[2], 3))
        self.assertEqual(len(first["events"]), 1)
        again = view.observe(display(self.rows[2], 3))
        self.assertEqual(again["events"], first["events"])
        moved = view.observe(display(self.rows[3], 4))
        self.assertEqual(len(moved["events"]), 2)
        lost = view.observe({"capture": "MISSING", "model": None, "last_grant": None})
        self.assertFalse(lost["signals"]["available"])
        self.assertEqual(lost["events"], [])
        recovered = view.observe(display(self.rows[3], 4))
        self.assertEqual([entry["kind"] for entry in recovered["events"]], ["capture"])

    def test_malformed_actuator_refuses_display_and_resets_history(self):
        view = LiveView()
        good = display(self.rows[3], 4)
        view.observe(good)
        for malformed in (None, {}, {"position": True}):
            bad = deepcopy(good)
            bad["model"]["vehicle"]["actuators"]["drive"] = malformed
            with self.assertRaises(ViewError):
                signals(bad)
            result = view.observe(bad)
            self.assertEqual(result["signals"], {"available": False,
                "capture": "INVALID_RECORD", "scope": "MODEL_ONLY",
                "acceptance": "NOT RUN"})
            self.assertEqual(result["events"], [])
            self.assertEqual([entry["kind"] for entry in view.observe(good)["events"]],
                             ["capture"])

    def test_additional_unselected_temperature_is_ignored(self):
        good = display(self.rows[-1], 6)
        expected = signals(good)
        added = deepcopy(good)
        added["model"]["vehicle"]["auxiliary_plant"]["temperature_dc"]["future"] = None
        self.assertEqual(signals(added), expected)

    def test_trace_snapshot_matches_the_derivation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = trace_file(directory, self.rows)
            result = signals(snapshot(path))
            self.assertEqual(result["grant"], 6)
            self.assertEqual(result["windows"]["window_fl"], 320)


class RouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.holder = tempfile.TemporaryDirectory()
        cls.trace = trace_file(cls.holder.name, trajectory())
        cls.server = make_server(cls.trace, 0)
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        cls.holder.cleanup()

    def test_live_page_is_served_with_its_channel(self):
        status, kind, body = fetch(self.port, "/live")
        self.assertEqual(status, 200)
        self.assertIn("text/html", kind)
        text = body.decode("utf-8")
        self.assertIn("/api/live", text)
        self.assertIn("/vendor/three.min.js", text)
        self.assertIn("MODEL_ONLY", text)
        self.assertIn("NOT RUN", text)
        self.assertIn('id="live-canvas"', text)

    def test_three_is_served_from_the_vendored_copy(self):
        status, kind, body = fetch(self.port, "/vendor/three.min.js")
        self.assertEqual(status, 200)
        self.assertIn("javascript", kind)
        self.assertEqual(body, (ROOT / "website/vendor/three.min.js").read_bytes())
        status, _, license_text = fetch(self.port, "/vendor/three-license.txt")
        self.assertEqual(status, 200)
        self.assertIn(b"MIT License", license_text)
        self.assertEqual(fetch(self.port, "/vendor/other.js")[0], 404)
        self.assertEqual(fetch(self.port, "/vendor/../pyproject.toml")[0], 404)

    def test_live_api_returns_signals_and_events(self):
        status, kind, body = fetch(self.port, "/api/live")
        self.assertEqual(status, 200)
        self.assertIn("application/json", kind)
        payload = json.loads(body)
        self.assertTrue(payload["signals"]["available"])
        self.assertEqual(payload["signals"]["grant"], 6)
        self.assertEqual(payload["signals"]["scope"], "MODEL_ONLY")
        self.assertEqual([entry["kind"] for entry in payload["events"]], ["capture"])

    def test_existing_table_view_and_state_survive(self):
        status, kind, _ = fetch(self.port, "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", kind)
        status, _, body = fetch(self.port, "/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["capture"], "AVAILABLE")

    def test_only_the_loopback_host_is_answered(self):
        self.assertEqual(fetch(self.port, "/", {"Host": "example.com"})[0], 403)
        self.assertEqual(fetch(self.port, "/unknown")[0], 404)


class PageContractTests(unittest.TestCase):
    def test_page_reacts_to_each_declared_signal(self):
        text = PAGE.read_text(encoding="utf-8")
        for token in ("speed_mm_s", "windows[name]", "lights[name]", "brake_permille",
                      "traction_admitted", "auxiliary_powered", "supply_available",
                      "soc_permille", "links[link]", "roles"):
            self.assertIn(token, text)
        self.assertNotIn("http://", text)
        self.assertNotIn("https://", text)
        self.assertIn("prefers-reduced-motion", text)
        self.assertIn('id="raw"', text)
        self.assertIn("JSON.stringify", text)

    def test_canvas_cannot_feed_its_own_height(self):
        # A canvas sized from clientHeight, inside a container sized from the
        # canvas, grows without bound and renders nothing legible.
        text = PAGE.read_text(encoding="utf-8")
        self.assertIn("#live-canvas{position:absolute;inset:0", text)
        self.assertIn("stage.clientHeight", text)
        self.assertNotIn("canvas.clientHeight", text)

    def test_hidden_overlays_stay_hidden(self):
        # A display rule on the same element defeats the hidden attribute.
        text = PAGE.read_text(encoding="utf-8")
        self.assertIn(".fallback[hidden]{display:none}", text)
        self.assertIn("#live-canvas[hidden]{display:none}", text)


class SharedTwinProviderTests(unittest.TestCase):
    def test_inventory_and_shared_observations(self):
        with tempfile.TemporaryDirectory() as directory:
            path = trace_file(directory, trajectory())
            records = trace_inventory(path)
            self.assertEqual([row["grant"] for row in records], list(range(1, 7)))
            from engineering.simulation.reference_vehicle_view import trace_view_payload
            state = trace_view_payload(records, "AVAILABLE")
            self.assertEqual([f["sequence"] for f in state["frames"]], list(range(1, 7)))
            self.assertEqual(state["frames"][-1]["outputs"]["auxiliary"]["window_fl"], 320)
            self.assertEqual(state["frames"][-1]["outputs"]["networks"][LIN], False)
            self.assertEqual(state["components"]["body"]["source"], "RETAINED_NATIVE_UART_RECORD")
            self.assertEqual(state["vehicle_view"]["source"], "VIRTUAL_LAB_TRACE_OBSERVATIONS")
            self.assertEqual(state["vehicle_view"]["comparisons"], [])
            self.assertFalse(state["reverse_authority"])
            self.assertIsNone(state["evidence_sha256"])
            self.assertEqual(state["acceptance"], "NOT RUN")
            with path.open("ab") as out:
                out.write(b'{"partial":')
            self.assertEqual(len(trace_inventory(path)), 6)

    def test_invalid_inventory_refused_not_stale(self):
        with tempfile.TemporaryDirectory() as directory:
            path = trace_file(directory, trajectory())
            provider = TraceProvider(path)
            self.assertEqual(len(provider.snapshot()["frames"]), 6)
            first = path.read_bytes().splitlines()[0]
            with path.open("ab") as out:
                out.write(first + b"\n")
            self.assertEqual(provider.snapshot()["frames"], [])
            self.assertEqual(provider.snapshot()["quality"], "INVALID_OR_UNAVAILABLE")

    def test_shared_studio_trace_route(self):
        from engineering.simulation.reference_studio import StudioRun, make_server as shared_server
        with tempfile.TemporaryDirectory() as directory:
            provider = TraceProvider(trace_file(directory, trajectory()))
            server = shared_server(StudioRun(), 0, trace_provider=provider)
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                port = server.server_port
                status, _, data = fetch(port, "/trace/state")
                self.assertEqual(status, 200)
                state = json.loads(data)
                self.assertTrue(state["trace_available"])
                self.assertEqual(state["route_prefix"], "/trace")
                self.assertEqual(state["frames"][-1]["sequence"], 6)
                self.assertEqual(fetch(port, "/trace/scene/0")[0], 404)
                self.assertEqual(fetch(port, "/trace/geometry/trace-reference")[0], 200)
                self.assertIn(b"Virtual-lab retained observations", fetch(port, "/")[2])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(5)


if __name__ == "__main__":
    unittest.main()
