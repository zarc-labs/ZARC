# SPDX-License-Identifier: MIT
import shutil
import socket
import unittest
from engineering.simulation.reference_socket_campaign import LocalRoutes, run_socket_campaign
from engineering.simulation.reference_topology import fingerprint
from engineering.simulation.reference_vehicle_demo import run_demo
from engineering.simulation.cosim_master import GraphMaster


@unittest.skipUnless(hasattr(socket, "AF_UNIX"), "local Unix sockets unavailable")
class ReferenceSocketTests(unittest.TestCase):
    def test_incomplete_and_duplicate_transfers(self):
        with LocalRoutes() as routes:
            link = next(iter(routes.links))
            self.assertEqual(routes(link, 0, 3), 3)
            with self.assertRaises(ValueError):
                routes(link, 0, 3)
            with self.assertRaises(ValueError):
                routes.report()
        self.assertEqual(routes.pairs, {})

    @unittest.skipUnless(shutil.which("cc"), "host compiler unavailable")
    def test_compiled_host_delivered_every_route(self):
        result = run_socket_campaign()
        record = result["record"]
        report = record["delivery"]
        self.assertEqual(report["connection_deliveries"], 42 * 24)
        with LocalRoutes() as routes:
            self.assertEqual(report["hop_deliveries"], 24 * sum(len(r["networks"]) for r in routes.links.values()))
        self.assertEqual(report["records_sha256"], fingerprint(report["records"]))
        self.assertEqual(record["host_run"]["record"]["comparison"], "MATCH")
        self.assertEqual(record["wire_execution"], "NOT RUN")
        self.assertEqual(result["record_sha256"], fingerprint(record))

    def test_transport_failure_invalidates_master(self):
        from engineering.simulation.reference_vehicle_demo import build_demo
        _, _, campaign, _, models = build_demo()
        def fail(*args):
            raise RuntimeError("delivery failed")
        master = GraphMaster(campaign["graph"], models, transport=fail)
        master.start()
        with self.assertRaises(RuntimeError):
            master.step(campaign["stimuli"][0])
        self.assertEqual(master.state, "INVALID")
        with self.assertRaises(ValueError):
            master.report()
