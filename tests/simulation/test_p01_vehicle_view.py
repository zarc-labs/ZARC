"""Native P01 observation adapter regressions (fixture records, not native execution)."""
# SPDX-License-Identifier: MIT
import json
from pathlib import Path
from copy import deepcopy
import tempfile
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from engineering.simulation.p01_vehicle_view import P01NativeView
from engineering.simulation.reference_studio import StudioRun, make_server


class P01NativeViewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.guest = self.directory / "hpc.log"
        self.trace = self.directory / "grants.jsonl"
        self.provider = P01NativeView(self.directory, self.guest)

    def start_capture(self):
        for role in ("front", "rear", "body", "power"):
            (self.directory / (role + ".uart")).write_text(
                "ZARC-P01-NET " + role + " READY runtime=1\n", encoding="utf-8")
        self.guest.write_text("ZARC-P01-HPC READY runtime=1 zones=2\n", encoding="utf-8")

    def append(self, path, text):
        with path.open("a", encoding="utf-8") as file:
            file.write(text)

    def grant(self, step, front, rear, *, write_trace=True):
        samples = []
        for role, output, seq in (("front", front, step * 3), ("rear", rear, step * 5)):
            self.append(self.directory / (role + ".uart"),
                        f"ZARC-P01-PLANT {role} adc=42 demand=1 output={output} seq={seq}\n")
            samples.append({"role": role, "adc": 42, "demand": 1, "output": output,
                            "seq": seq, "voltage_uv": 2100})
        bits = front | (rear << 1)
        self.append(self.guest, f"ZARC-P01-GRANT step={step} logical_ms={step*1000} "
                    f"front={step*3} rear={step*5} bits={bits}\n")
        row = {"step": step, "logical_ms": step * 1000, "hpc_ack": True,
               "samples": samples, "next_voltage_uv": {"front": 2100, "rear": 2100}}
        if write_trace:
            self.append(self.trace, json.dumps(row) + "\n")
        return row

    def test_waiting_missing_and_partial_lines(self):
        self.assertEqual(self.provider.snapshot()["quality"], "WAITING")
        self.start_capture()
        row = self.grant(1, 1, 0, write_trace=False)
        self.append(self.trace, json.dumps(row))
        self.assertEqual(self.provider.snapshot()["frames"], [])
        self.append(self.trace, "\n")
        self.assertEqual(len(self.provider.snapshot()["frames"]), 1)

    def test_live_follow_and_source_scope(self):
        self.start_capture()
        self.grant(1, 1, 0)
        first = self.provider.snapshot()
        self.assertEqual(first["quality"], "NATIVE_CAPTURE_MATCHED")
        self.grant(2, 0, 1)
        state = self.provider.snapshot()
        self.assertEqual(state["frames"][0], first["frames"][0])
        self.assertEqual([frame["end_ms"] for frame in state["frames"]], [1000, 2000])
        self.assertEqual([frame["outputs"]["front"]["output"] for frame in state["frames"]], [1, 0])
        self.assertEqual([frame["outputs"]["rear"]["output"] for frame in state["frames"]], [0, 1])
        self.assertEqual(state["frames"][-1]["outputs"]["hpc"]["bits"], 2)
        self.assertEqual(state["frames"][0]["outputs"]["body"], {})
        self.assertEqual(state["frames"][0]["inputs"]["front"]["model_adc_input_uv"], 2100)
        self.assertEqual(state["vehicle_view"]["motion"], [])
        self.assertTrue(all(node["boot_marker_observed"] for node in state["delivery"]["capture_nodes"].values()))
        self.assertEqual(state["vehicle_view"]["source"], "P01_NATIVE_CAPTURE_OBSERVATIONS")
        self.assertEqual(state["vehicle_view"]["fidelity"]["liveness"], "NOT_ESTABLISHED")
        self.assertIsNone(state["evidence_sha256"])
        self.assertEqual(state["acceptance"], "NOT RUN")
        self.assertFalse(state["reverse_authority"])
        parts = state["vehicle_view"]["models"][0]["components"]
        self.assertEqual({p["role"] for p in parts if p["id"].startswith("ecu:")},
                         {"front", "rear", "body", "power", "hpc"})
        self.assertEqual({(p["role"], p["output_field"]) for p in parts if p["id"].startswith("actuator:")},
                         {("front", "output"), ("rear", "output")})

    def test_diagnostics_retain_faults_without_claiming_health(self):
        self.start_capture()
        self.grant(1, 1, 0)
        self.append(self.directory / "front.uart",
                    "ZARC-P01-LIFE front HOLD reason=2\n"
                    "ZARC-P01-DIAG front kind=0 code=100 value=2 tick=35 epoch=1\n"
                    "ZARC-P01-NET front FAIL dispatch\n")
        state = self.provider.snapshot()
        self.assertEqual(state["quality"], "INVALID_OR_UNAVAILABLE")
        self.assertEqual(state["frames"], [])
        diag = state["diagnostics"]
        self.assertEqual(diag["health"], "NOT ASSERTED")
        self.assertEqual(diag["cross_clock_order"], "NOT ASSERTED")
        events = diag["nodes"]["front"]["events"]
        self.assertEqual([x["kind"] for x in events],
                         ["BOOT_MARKER", "LIFECYCLE", "FAULT", "FAILURE_MARKER"])
        self.assertEqual(events[2]["clock_domain"], "front.device-tick")
        self.assertEqual(events[2]["code"], 100)

    def test_matched_native_edge_endpoint_observations(self):
        self.start_capture()
        self.grant(1, 1, 0)
        for zone, edge, received in (("front", "body", 3), ("rear", "power", 5)):
            self.append(self.directory / (edge + ".uart"),
                        f"ZARC-P01-CAN-TX {edge} epoch=1 seq=7 demand=1\n")
            self.append(self.directory / (zone + ".uart"),
                        f"ZARC-P01-CAN-RX {zone} epoch=1 tx_seq=7 rx_seq={received} demand=1\n")
        state = self.provider.snapshot()
        self.assertEqual(state["quality"], "NATIVE_CAPTURE_MATCHED")
        self.assertEqual(state["frames"][0]["outputs"]["body"]["tx_seq"], 7)
        self.assertEqual(state["frames"][0]["outputs"]["power"]["matched_zone_rx_seq"], 5)
        self.assertEqual(len(state["communication"]["report"]["observations"]), 2)
        self.assertEqual(state["wire_execution"], "NOT RUN")
        path = self.directory / "power.uart"
        path.write_text(path.read_text().replace("demand=1", "demand=0"))
        self.assertEqual(self.provider.snapshot()["quality"], "INVALID_OR_UNAVAILABLE")

    def test_declared_network_membership_not_wire_evidence(self):
        state = self.provider.snapshot()
        networks = {n["id"]: n for n in state["topology"]["networks"]}
        self.assertEqual(networks["frontbus"]["members"], ["front", "body"])
        self.assertEqual(networks["rearbus"]["members"], ["rear", "power"])
        self.assertEqual(networks["p01switch"]["members"], ["front", "rear", "hpc"])
        self.assertEqual(state["wire_execution"], "NOT RUN")
        self.assertIsNone(state["communication"])

    def test_geometry_configuration_and_roundtrip(self):
        from engineering.simulation.p01_vehicle_view import p01_geometry
        from engineering.simulation.reference_vehicle_geometry import export_geometry, import_geometry
        reference, extended = p01_geometry()
        self.assertNotEqual(reference["components"][0]["size"], extended["components"][0]["size"])
        custom = deepcopy(extended)
        custom["id"] = "custom-p01"
        custom["components"][0]["color"] = "#123456"
        restored = import_geometry(export_geometry(custom, "glb"), "glb", reference)
        self.assertEqual(custom, restored)
        provider = P01NativeView(self.directory, self.guest, geometry=restored)
        self.assertEqual(provider.snapshot()["vehicle_view"]["models"][-1], custom)

    def test_disagreeing_native_observations_invalidate(self):
        self.start_capture()
        row = self.grant(1, 1, 0)
        row["samples"][0]["output"] = 0
        self.trace.write_text(json.dumps(row) + "\n", encoding="utf-8")
        state = self.provider.snapshot()
        self.assertEqual(state["quality"], "INVALID_OR_UNAVAILABLE")
        self.assertEqual(state["frames"], [])

    def test_wrong_hpc_marker_and_missing_boot_inventory(self):
        self.start_capture()
        self.grant(1, 1, 0)
        original = self.guest.read_text(encoding="utf-8")
        self.guest.write_text(original.replace("bits=1", "bits=2"), encoding="utf-8")
        self.assertEqual(self.provider.snapshot()["frames"], [])
        self.guest.write_text(original, encoding="utf-8")
        self.assertEqual(len(self.provider.snapshot()["frames"]), 1)
        (self.directory / "power.uart").unlink()
        self.assertEqual(self.provider.snapshot()["frames"], [])

    def test_repeated_sequence_and_native_failure_invalidate(self):
        self.start_capture()
        self.grant(1, 1, 0)
        p = self.directory / "front.uart"
        self.append(p, "ZARC-P01-PLANT front adc=42 demand=1 output=1 seq=3\n")
        self.assertEqual(self.provider.snapshot()["quality"], "INVALID_OR_UNAVAILABLE")
        self.start_capture()
        self.append(self.guest, "ZARC-P01-HPC FAIL clock_fault=1\n")
        self.assertEqual(self.provider.snapshot()["frames"], [])

    def test_read_only_source_routes(self):
        self.start_capture()
        self.grant(1, 1, 0)
        server = make_server(StudioRun(), p01_provider=self.provider)
        thread = Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        with urlopen(base + "/state", timeout=3) as response:
            state = json.load(response)
            self.assertTrue(state["p01_available"])
            self.assertEqual(state["vehicle_view"]["source"], "HOST_FIXTURE_OBSERVATIONS")
        with urlopen(base + "/p01/state", timeout=3) as response:
            state = json.load(response)
            self.assertEqual(state["route_prefix"], "/p01")
            self.assertEqual(len(state["frames"]), 1)
        with urlopen(base + "/p01/geometry/p01-native", timeout=3) as response:
            self.assertEqual(json.load(response)["model"]["id"], "p01-native")
        with urlopen(base, timeout=3) as response:
            page = response.read()
            self.assertIn(b'value="/p01"', page)
            self.assertIn(b'P01_NATIVE_CAPTURE_OBSERVATIONS', page)
        with self.assertRaises(HTTPError) as error:
            urlopen(Request(base + "/p01/state", data=b"{}", method="POST"), timeout=3)
        self.assertEqual(error.exception.code, 405)

    def test_browser_follow_when_provisioned(self):
        import shutil
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("optional Playwright unavailable")
        executable = shutil.which("chromium")
        if not executable:
            self.skipTest("optional Chromium unavailable")
        self.start_capture()
        self.grant(1, 1, 0)
        server = make_server(StudioRun(), p01_provider=self.provider)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=executable, headless=True,
                    args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader",
                          "--enable-unsafe-swiftshader"])
                try:
                    page = browser.new_page()
                    page.goto(f"http://127.0.0.1:{server.server_port}/")
                    page.locator("#observationSource").select_option("/p01")
                    page.wait_for_selector('#vehicleCanvas[data-rendered-sequence="1"]')
                    page.locator("#vehicleComponent").select_option("actuator:front")
                    self.assertIn('"observed_value": 1', page.locator("#vehicleComponentDetail").inner_text())
                    self.grant(2, 0, 1)
                    page.wait_for_selector('#vehicleCanvas[data-rendered-sequence="2"]')
                    self.assertIn('"observed_value": 0', page.locator("#vehicleComponentDetail").inner_text())
                    self.assertIn("producer liveness unverified", page.locator("#vehicleMode").inner_text())
                    self.append(self.guest, "ZARC-P01-HPC FAIL test\n")
                    page.wait_for_function("document.getElementById('vehicleCanvas').hidden")
                finally:
                    browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
