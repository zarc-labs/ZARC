"""Optional real SDK fixture tests; CARLA network is never contacted implicitly."""
# SPDX-License-Identifier: Apache-2.0
import shutil
import unittest
from engineering.simulation.native_networks import (
    _pkg_available, observe_carla, run_systemc, run_ns3, run_omnet,
)


class NativeNetworkTests(unittest.TestCase):
    def test_invalid_carla_port(self):
        for port in (0, 65536, True):
            with self.assertRaises(ValueError):
                observe_carla(port)

    @unittest.skipUnless(_pkg_available(("systemc",)), "SystemC SDK unavailable")
    def test_systemc(self):
        self.assertEqual(run_systemc()["record"]["result"]["annotated_delay_ns"], 10)

    @unittest.skipUnless(_pkg_available(("ns3-core", "ns3-network")), "ns-3 SDK unavailable")
    def test_ns3(self):
        self.assertEqual(run_ns3()["record"]["result"]["packet_bytes"], 16)

    @unittest.skipUnless(all(shutil.which(n) for n in ("opp_makemake", "opp_run", "make")), "OMNeT++ SDK unavailable")
    def test_omnet(self):
        self.assertEqual(run_omnet()["record"]["result"]["event_time_ms"], 1)


if __name__ == "__main__":
    unittest.main()
