# SPDX-License-Identifier: MIT
import unittest

from engineering.simulation.reference_vehicle_demo import build_demo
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
