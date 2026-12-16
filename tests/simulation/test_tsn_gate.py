# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.tsn_gate import Entry, GateSchedule


class GateTests(unittest.TestCase):
    def test_boundaries(self):
        g = GateSchedule((Entry(1, 1000), Entry(2, 1000)),
                         classes=2, base_ns=100, rate_bps=10**9)
        self.assertEqual(g.admit(0, 99, 100, synchronized=True), 'NOT_STARTED')
        self.assertEqual(g.admit(0, 300, 100, synchronized=True), 'ADMITTED')
        self.assertEqual(g.admit(0, 301, 100, synchronized=True), 'INSUFFICIENT_WINDOW')
        self.assertEqual(g.admit(0, 1100, 100, synchronized=True), 'GATE_CLOSED')
        self.assertEqual(g.admit(1, 1100, 100, synchronized=True), 'ADMITTED')
        self.assertEqual(g.admit(0, 2100, 100, synchronized=True), 'ADMITTED')
        self.assertEqual(g.admit(0, 2100, 100, synchronized=False), 'SYNC_UNAVAILABLE')
        with self.assertRaises(ValueError):
            g.admit(2, 2100, 100, synchronized=True)
        with self.assertRaises(ValueError):
            GateSchedule((Entry(4, 1),), classes=2, base_ns=0, rate_bps=1)

if __name__ == "__main__":
    unittest.main()
