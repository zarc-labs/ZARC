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
