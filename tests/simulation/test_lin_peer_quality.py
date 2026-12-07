# SPDX-License-Identifier: MIT
import unittest
from engineering.simulation.lin import SlotResult, SlotStatus
from engineering.simulation.lin_peer_quality import Monitor


class LinMonitorTests(unittest.TestCase):
    def test_slot_quality(self):
        m = Monitor({1: 10, 2: 10})
        m.observe(SlotResult(0, 1, SlotStatus.RECEIVED, b'x'), 1)
        m.observe(SlotResult(1, 2, SlotStatus.RECEIVED, b'y'), 2)
        self.assertEqual(m.status(1, 9), b'x')
        self.assertIsNone(m.status(1, 10))
        self.assertEqual(m.status(2, 10), b'y')
        m.observe(SlotResult(10, 2, SlotStatus.NO_RESPONSE, None), 10)
        self.assertIsNone(m.status(2, 10))
        m.observe(SlotResult(10, 1, SlotStatus.RECEIVED, b'z'), 11)
        m.sleep(12)
        self.assertIsNone(m.status(1, 12))
        m.wake(13)
        self.assertIsNone(m.status(1, 13))
        m.observe(SlotResult(13, 1, SlotStatus.RECEIVED, b'a'), 14)
        self.assertEqual(m.status(1, 14), b'a')
