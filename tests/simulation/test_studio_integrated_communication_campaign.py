# SPDX-License-Identifier: MIT
import unittest
from unittest.mock import patch

from engineering.simulation.communication_console import observations
from engineering.simulation.reference_studio import StudioRun
from engineering.simulation.studio_communication import (
    gateway_paths, integrated_campaign, selected_protocols, REQUIRED_SUPPLEMENTAL)


class IntegratedCommunicationCampaignTests(unittest.TestCase):
    def test_graph_regression_requires_socket_transport(self):
        with self.assertRaises(ValueError):
            StudioRun(communication_profile="graph-regression")
        self.assertEqual(selected_protocols("graph-regression"), selected_protocols("regression"))

    def test_missing_evidence_never_passes(self):
        results = {name: {"record": {"status": "COMPLETED", "scope": "TEST_DOUBLE"}}
                   for name in selected_protocols("graph-regression")}
        report = integrated_campaign("graph-regression", results, {}, True, None, list(observations()), [])
        self.assertEqual(report["status"], "INCOMPLETE")
        states = {row["id"]: row["status"] for row in report["checks"]}
        self.assertEqual(states["loss-expiry-recovery"], "COMPLETED")
        self.assertEqual(states["virtual-graph"], "FAILED_OR_UNAVAILABLE")
        for key in REQUIRED_SUPPLEMENTAL:
            self.assertEqual(states["supplemental:" + key], "FAILED_OR_UNAVAILABLE")

    def test_separate_regression_requires_all_providers_and_loss_check(self):
        results = {name: {"record": {"status": "COMPLETED", "scope": "TEST_DOUBLE"}}
                   for name in selected_protocols("regression")}
        self.assertEqual(integrated_campaign("regression", results, {}, False, None,
                                             list(observations()), [])["status"], "COMPLETED")
        del results["canxl"]
        self.assertEqual(integrated_campaign("regression", results, {}, False, None,
                                             list(observations()), [])["status"], "INCOMPLETE")

    def test_gateway_path_orders_hops_and_refuses_inconsistent_evidence(self):
        row = {"sequence": 0, "route": "a-b", "source": "a", "signal": "sample",
               "destination": "b", "destination_signal": "sample", "value": 7,
               "gateways": ["gateway"], "declared_protocol": "canfd",
               "actual_transport": "LINUX_VCAN_FD", "verification": "MATCHED_VIRTUAL_GRAPH_PAYLOAD"}
        records = [dict(row, hop=1, network="second"), dict(row, hop=0, network="first")]
        path, = gateway_paths(records)
        self.assertEqual([x["network"] for x in path["hops"]], ["first", "second"])
        self.assertEqual(path["declared_gateways"], ["gateway"])
        with self.assertRaises(ValueError):
            gateway_paths([dict(records[0], value=8), records[1]])
        with self.assertRaises(ValueError):
            gateway_paths([records[0]])

if __name__ == "__main__":
    unittest.main()
