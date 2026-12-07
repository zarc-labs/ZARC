# SPDX-License-Identifier: MIT
import unittest

from engineering.simulation.communication_canopen import Monitor, decode


class CANopenTests(unittest.TestCase):
    def test_bootup_operational_expiry_recovery(self):
        monitor = Monitor({1: 100, 2: 100})
        self.assertEqual(monitor.status(1, 0).state, 'UNAVAILABLE')
        self.assertEqual(monitor.observe(0x701, b'\x00', 1).generation, 1)
        self.assertEqual(monitor.observe(0x701, b'\x05', 2).state, 'OPERATIONAL')
        self.assertEqual(monitor.status(1, 101).state, 'OPERATIONAL')
        self.assertEqual(monitor.status(1, 102).state, 'UNAVAILABLE')
        self.assertEqual(monitor.status(2, 102).state, 'UNAVAILABLE')
        self.assertEqual(monitor.observe(0x701, b'\x00', 103).generation, 2)
        self.assertEqual(monitor.observe(0x701, b'\x7f', 104).state, 'PRE_OPERATIONAL')

    def test_invalid_and_stale(self):
        for identifier, payload in ((0x700, b'\x05'), (0x780, b'\x05'),
                                     (0x701, b'\x85'), (0x701, b'xx')):
            with self.assertRaises(ValueError):
                decode(identifier, payload)
        monitor = Monitor({1: 10})
        monitor.observe(0x701, b'\x05', 1)
        for args in ((0x701, b'\x04', 1), (0x702, b'\x04', 2)):
            with self.assertRaises(ValueError):
                monitor.observe(*args)
        self.assertEqual(monitor.status(1, 2).state, 'OPERATIONAL')
