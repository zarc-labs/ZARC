# SPDX-License-Identifier: Apache-2.0
import sys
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

    def test_allocated_frame_inventory_bounds(self):
        # Identifiers 0..61 with at most 62 entries is this repository's own admitted
        # LIN identifier set (lin.protected_identifier); 62 and 63 are outside it.
        for ages in ({}, 'not-a-dict', [(1, 10)], {62: 10}, {63: 10}, {-1: 10},
                     {61: 10, 62: 10}, {1: 0}, {1: -1}, {1: 2**63}, {1: 1.0}, {1: True},
                     {'1': 10}, {True: 10}, dict.fromkeys(range(63), 10)):
            with self.subTest(ages=ages), self.assertRaises(ValueError):
                Monitor(ages)
        Monitor({0: 1, 61: 2**63 - 1})
        Monitor(dict.fromkeys(range(62), 10))

    def test_observe_refuses_unallocated_or_impossible_results(self):
        m = Monitor({3: 10})
        m.observe(SlotResult(1, 3, SlotStatus.RECEIVED, b'x'), 2)
        for result, tick in (
                (SlotResult(3, 4, SlotStatus.RECEIVED, b'x'), 3),       # frame not allocated
                (SlotResult(4, 3, SlotStatus.RECEIVED, b'x'), 3),       # starts after the tick
                (SlotResult(1, 3, SlotStatus.RECEIVED, b'x'), 3),       # start_ns goes backwards
                (SlotResult(2, 3, SlotStatus.RECEIVED, b''), 3),        # empty received payload
                (SlotResult(2, 3, SlotStatus.RECEIVED, b'x' * 9), 3),   # longer than one frame
                (SlotResult(2, 3, SlotStatus.RECEIVED, 'x'), 3),        # payload must be bytes
                (SlotResult(2, 3, 'received', b'x'), 3),                # status must be SlotStatus
                (SlotResult('2', 3, SlotStatus.RECEIVED, b'x'), 3),
                (SlotResult(2, '3', SlotStatus.RECEIVED, b'x'), 3),
                ('not-a-slot', 3),
                (SlotResult(2, 3, SlotStatus.RECEIVED, b'x'), 1),
                (SlotResult(2, 3, SlotStatus.RECEIVED, b'x'), '3')):
            with self.subTest(result=result, tick=tick), self.assertRaises(ValueError):
                m.observe(result, tick)
        # A no-response slot is a legal observation and clears the last good value.
        m.observe(SlotResult(2, 3, SlotStatus.NO_RESPONSE, None), 3)
        self.assertIsNone(m.status(3, 3))
        m.observe(SlotResult(4, 3, SlotStatus.INVALID_RESPONSE, None), 5)
        with self.assertRaises(ValueError):
            m.observe(SlotResult(4, 3, SlotStatus.NO_RESPONSE, None), 6)

    def test_status_and_sleep_bound_the_logical_clock(self):
        m = Monitor({1: 10, 2: 10})
        m.observe(SlotResult(1, 1, SlotStatus.RECEIVED, b'x'), 2)
        with self.assertRaises(ValueError):
            m.status(9, 3)
        with self.assertRaises(ValueError):
            m.status(1, 1)
        m.sleep(4)
        with self.assertRaises(ValueError):
            m.observe(SlotResult(5, 1, SlotStatus.RECEIVED, b'x'), 5)
        self.assertIsNone(m.status(1, 5))
        m.wake(6)
        self.assertIsNone(m.status(1, 6))
        with self.assertRaises(ValueError):
            m.observe(SlotResult(5, 1, SlotStatus.RECEIVED, b'x'), 6)
        m.observe(SlotResult(6, 1, SlotStatus.RECEIVED, b'x'), 7)
        self.assertEqual(m.status(1, 15), b'x')
        self.assertIsNone(m.status(1, 16))


    @unittest.skipIf(sys.platform == 'win32', 'POSIX termios required')
    def test_native_serial_response_and_stale_slot_refusal(self):
        import os
        import tty
        from engineering.simulation.lin import FrameProfile, ChecksumMode
        from engineering.simulation.lin_peer_quality import capture

        if not hasattr(os, 'openpty'):
            self.skipTest('POSIX PTY required')
        m = Monitor({1: 10})
        profile = FrameProfile(1, 1, ChecksumMode.ENHANCED)
        master, slave = os.openpty()
        try:
            tty.setraw(slave)
            os.set_blocking(slave, False)
            os.write(master, bytes.fromhex('c10539'))
            self.assertEqual(capture(slave, profile, start_ns=1, tick=2, monitor=m), b'\x05')
            self.assertEqual(m.status(1, 3), b'\x05')
            with self.assertRaises(ValueError):
                m.observe(SlotResult(1, 1, SlotStatus.RECEIVED, b'x'), 4)
            os.write(master, bytes.fromhex('c10538'))
            with self.assertRaises(ValueError):
                capture(slave, profile, start_ns=5, tick=6, monitor=m)
            self.assertIsNone(m.status(1, 6))
            m.sleep(7)
            m.wake(8)
            with self.assertRaises(ValueError):
                m.observe(SlotResult(5, 1, SlotStatus.RECEIVED, b'x'), 8)
            os.write(master, bytes.fromhex('c10539'))
            self.assertEqual(capture(slave, profile, start_ns=8, tick=9, monitor=m), b'\x05')
            with self.assertRaises(TimeoutError):
                capture(slave, profile, start_ns=10, tick=11, monitor=m, timeout=.03)
            self.assertIsNone(m.status(1, 11))
        finally:
            os.close(slave)
            os.close(master)

if __name__ == "__main__":
    unittest.main()
