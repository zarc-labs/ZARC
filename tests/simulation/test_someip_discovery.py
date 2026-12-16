# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.service_someip import sd_entry, sd_packet
from engineering.simulation.someip_discovery import Discovery


class DiscoveryTests(unittest.TestCase):
    def test_expiry_withdrawal_and_recovery(self):
        d = Discovery()
        offer = sd_packet(1, sd_entry(1, 1, 2, True), 30000)
        self.assertFalse(d.status(0).available)
        self.assertEqual(d.offer(offer, 1).generation, 1)
        self.assertEqual(d.status(1000).port, 30000)
        self.assertFalse(d.status(1001).available)
        self.assertEqual(d.offer(offer, 1002).generation, 2)
        stop = sd_packet(2, sd_entry(1, 0, 2))
        self.assertFalse(d.offer(stop, 1003).available)
        self.assertEqual(d.offer(offer, 1004).generation, 3)
        self.assertFalse(d.disconnect(1005).available)
        with self.assertRaises(ValueError):
            d.offer(sd_packet(3, sd_entry(1, 1, 3, True), 30000), 1006)
        self.assertFalse(d.status(1006).available)

if __name__ == "__main__":
    unittest.main()
