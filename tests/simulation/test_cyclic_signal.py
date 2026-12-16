# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.simulation.cyclic_signal import CyclicProfile, CyclicSignal
from engineering.simulation.transport_freshness import Clock, MAX_NS


class CyclicSignalTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock("bench", 1)
        self.profile = CyclicProfile("speed", "v1", self.clock, 100, 100, 20, 60, 5)
        self.signal = CyclicSignal(self.profile)

    def tx(self, seq, now, uncertainty=0):
        return self.signal.admit_transmit(seq, clock=self.clock, now_ns=now,
                                          uncertainty_ns=uncertainty)

    def rx(self, seq, now, quality="VALID", value=7, uncertainty=0):
        return self.signal.receive(seq, clock=self.clock, now_ns=now,
                                   uncertainty_ns=uncertainty, quality=quality, value=value)

    def snapshot(self, now, uncertainty=0):
        return self.signal.snapshot(clock=self.clock, now_ns=now, uncertainty_ns=uncertainty)

    def test_nominal_and_boundary(self):
        self.assertEqual(self.tx(0, 100)["status"], "ADMITTED")
        self.assertEqual(self.rx(0, 160)["status"], "RECEIVED")
        self.assertEqual(self.snapshot(199)["value"], 7)
        self.assertIsNone(self.snapshot(200)["value"])
        self.assertEqual(self.snapshot(200)["quality"], "UNAVAILABLE")
        self.assertEqual(self.tx(1, 220)["status"], "ADMITTED")
        self.assertEqual(self.rx(1, 260, value=-5)["status"], "RECEIVED")
        self.assertEqual(self.snapshot(261)["value"], -5)
        self.assertFalse(self.snapshot(261)["control_authority"])

    def test_early_late_and_no_catchup(self):
        self.assertEqual(self.tx(0, 99)["status"], "REFUSED_EARLY_OR_UNCERTAIN")
        self.assertEqual(self.tx(0, 100)["status"], "ADMITTED")
        self.assertEqual(self.tx(0, 101)["status"], "REFUSED_DUPLICATE_OR_REORDERED")
        self.assertEqual(self.tx(1, 221), {"status": "REFUSED_LATE_OR_UNCERTAIN", "missed_slots": 1})
        self.assertEqual(self.tx(1, 222)["status"], "REFUSED_DUPLICATE_OR_REORDERED")
        self.assertEqual(self.tx(4, 500), {"status": "ADMITTED", "missed_slots": 2})
        self.assertEqual(self.rx(0, 99)["status"], "REFUSED_EARLY_OR_UNCERTAIN")
        self.assertEqual(self.rx(0, 161), {"status": "REFUSED_LATE_OR_UNCERTAIN", "missed_slots": 1})
        self.assertIsNone(self.snapshot(162)["value"])
        self.assertEqual(self.rx(3, 410)["missed_slots"], 2)

    def test_uncertainty_and_unavailable(self):
        self.assertEqual(self.tx(0, 100, 1)["status"], "REFUSED_EARLY_OR_UNCERTAIN")
        self.assertEqual(self.tx(0, 119, 2)["status"], "REFUSED_LATE_OR_UNCERTAIN")
        self.assertEqual(self.rx(0, 159, uncertainty=2)["status"], "REFUSED_LATE_OR_UNCERTAIN")
        self.assertIsNone(self.snapshot(160)["value"])
        self.assertEqual(self.rx(1, 201, quality="UNAVAILABLE", value=None)["status"], "RECEIVED")
        self.assertEqual(self.snapshot(202)["quality"], "UNAVAILABLE")
        self.assertEqual(self.rx(2, 310)["status"], "RECEIVED")
        self.assertIsNone(self.snapshot(398, 2)["value"])

    def test_duplicate_and_reordered(self):
        self.rx(0, 105)
        self.assertEqual(self.rx(0, 106, value=9)["status"], "REFUSED_DUPLICATE")
        self.assertIsNone(self.snapshot(107)["value"])
        self.rx(1, 205)
        self.assertEqual(self.rx(0, 206)["status"], "REFUSED_REORDERED")
        self.assertEqual(self.snapshot(207)["value"], 7)

    def test_invalid_inputs_and_restart(self):
        with self.assertRaises(ValueError):
            self.signal.admit_transmit(0, clock=Clock("bench", 2), now_ns=100)
        with self.assertRaises(ValueError):
            self.rx(0, 100, value=True)
        with self.assertRaises(ValueError):
            self.rx(0, 100, quality="INVALID", value=0)
        with self.assertRaises(ValueError):
            self.tx(0, 100, 6)
        with self.assertRaises(ValueError):
            self.tx(MAX_NS, 100)
        self.rx(0, 110)
        self.snapshot(120)
        with self.assertRaises(ValueError):
            self.rx(1, 119)
        restarted = CyclicSignal(CyclicProfile("speed", "v1", Clock("bench", 2), 0, 100, 20, 60, 5))
        self.assertIsNone(restarted.snapshot(clock=Clock("bench", 2), now_ns=0)["value"])

    def test_invalid_profile(self):
        with self.assertRaises(ValueError):
            CyclicProfile("speed", "v1", self.clock, 100, 100, 60, 20, 5)
        with self.assertRaises(ValueError):
            CyclicProfile("speed", "v1", self.clock, MAX_NS, 100, 20, 60, 5)
        with self.assertRaises(ValueError):
            CyclicProfile("speed", "v1", self.clock, 100, 100, 20, 60, 21)

if __name__ == "__main__":
    unittest.main()
