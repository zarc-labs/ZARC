# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.simulation.reference_vehicle_demo import build_demo, run_demo
from engineering.simulation.reference_topology import fingerprint
from engineering.simulation.studio_communication import build_report, provider_assessment
from engineering.simulation.reference_studio import StudioRun


class StudioCommunicationTests(unittest.TestCase):
    def setUp(self):
        self.topology, _, campaign, _, _ = build_demo()
        self.components = campaign["graph"]["components"]

    def test_no_transcript_no_bus_claim(self):
        result = build_report(self.topology, self.components, [], None, None, "host-only")
        report = result["report"]
        self.assertEqual(result["sha256"], fingerprint(report))
        self.assertEqual(report["observations"], [])
        self.assertIsNone(report["functional_reference"])
        self.assertEqual(report["wire_execution"], "NOT RUN")
        self.assertTrue(all(p["protocol_provider_execution"] == "NOT RUN"
                            for p in report["providers"]))

    def test_explicit_functional_scope_and_loss(self):
        report = build_report(self.topology, self.components, [], None, None,
                              "functional-reference")["report"]
        phases = {r["phase"]: r for r in report["functional_reference"]}
        self.assertGreater(phases["link-loss"]["snapshot"]["links"]["canfd"]["invalidated"], 0)
        self.assertGreater(phases["expiry"]["snapshot"]["links"]["ethernet"]["expired"], 0)
        self.assertEqual(report["cross_clock_synchronization"], "NOT ASSERTED")
        self.assertEqual(report["observations"], [])

    def test_invalid_selection_or_incomplete_evidence(self):
        with self.assertRaises(ValueError):
            StudioRun(communication_profile="unsupported")
        with self.assertRaises(ValueError):
            provider_assessment(self.topology, "unknown")
        with self.assertRaises(ValueError):
            build_report(self.topology, self.components, [], {}, None, "host-only")
        self.assertIsNone(StudioRun().snapshot()["communication"])

    def test_selected_model_campaign_and_database_validation(self):
        from engineering.simulation.studio_communication import execute_providers, database_mapping
        for protocol in ("lin", "flexray", "tsn", "ethernet"):
            result = execute_providers(protocol)[protocol]
            self.assertEqual(result["record"]["status"], "COMPLETED")
            self.assertEqual(result["sha256"], fingerprint(result["record"]))
        db = {"schema": "zarc.studio-signal-database/1",
              "signals": [{"source": "sensor", "signal": "speed", "label": "Vehicle speed"}]}
        self.assertEqual(database_mapping(db, self.components)[("sensor", "speed")], "Vehicle speed")
        db["signals"][0]["signal"] = "unallocated"
        with self.assertRaises(ValueError):
            database_mapping(db, self.components)

    def test_failed_provider_does_not_claim_success(self):
        from unittest.mock import patch
        from engineering.simulation.studio_communication import execute_providers
        with patch("engineering.simulation.communication_canxl.exchange_virtual", side_effect=RuntimeError("unavailable")):
            result = execute_providers("canxl")["canxl"]["record"]
        self.assertEqual(result["status"], "FAILED_OR_UNAVAILABLE")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_invalid_evidence_precedes_fixture_execution(self):
        from unittest.mock import patch
        with patch("engineering.simulation.studio_communication.execute_providers") as execute:
            with self.assertRaises(ValueError):
                build_report(self.topology, self.components, [], {}, None, "can")
            with self.assertRaises(ValueError):
                build_report(self.topology, self.components, [], None, None, "can",
                             recorded=True, host_digest="a" * 64)
            with self.assertRaises(ValueError):
                build_report(self.topology, self.components, [{"sequence": 0}],
                             None, None, "can")
            with self.assertRaises(ValueError):
                build_report(self.topology, self.components, [], None, None, "graph-virtual",
                             virtual_graph=True, host_digest="a" * 64)
            with self.assertRaises(ValueError):
                build_report(self.topology, self.components, [], None, None, "can",
                             supplemental={"dbc": {"record": {}, "sha256": "0" * 64}})
            execute.assert_not_called()

    def test_recorded_projection_is_bound_to_host_evidence(self):
        frames = run_demo()["record"]["graph_run"]["record"]["frames"]
        result = build_report(self.topology, self.components, frames, None, None,
                              "host-only", recorded=True, host_digest="a" * 64)
        report = result["report"]
        self.assertEqual(report["host_evidence_sha256"], "a" * 64)
        self.assertEqual(result["sha256"], fingerprint(report))
        self.assertEqual(report["provider_campaign"], "NOT RUN")
        self.assertTrue(report["observations"])
        self.assertTrue(all(row["actual_transport"] == "NOT OBSERVED"
                            and row["verification"] == "RECORDED_LOGICAL_INPUT_ONLY"
                            for row in report["observations"]))

    def test_unserializable_fixture_result_is_not_completed(self):
        from unittest.mock import patch
        from engineering.simulation.studio_communication import execute_providers
        with patch("engineering.simulation.studio_communication.model_probe", return_value={1, 2}):
            result = execute_providers("lin")["lin"]
        self.assertEqual(result["record"]["status"], "FAILED_OR_UNAVAILABLE")
        self.assertEqual(result["sha256"], fingerprint(result["record"]))

    def test_unavailable_communication_routes_return_conflict(self):
        from threading import Thread
        from types import SimpleNamespace
        from urllib.error import HTTPError
        from urllib.request import urlopen
        from engineering.simulation.reference_studio import make_server
        trace = SimpleNamespace(snapshot=lambda: {"state": "FOLLOWING_TRACE"})
        server = make_server(StudioRun(), trace_provider=trace)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            for path in ("/communication", "/trace/communication"):
                with self.assertRaises(HTTPError) as pending:
                    urlopen(base + path, timeout=3)
                self.assertEqual(pending.exception.code, 409)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

if __name__ == "__main__":
    unittest.main()
