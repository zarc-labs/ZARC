# SPDX-License-Identifier: MIT
import os
import struct
from time import monotonic
import unittest

from engineering.simulation.communication_uart import exchange, receive


@unittest.skipUnless(hasattr(os, 'openpty'), 'POSIX PTY required')
class UARTTests(unittest.TestCase):
    def test_exchange(self):
        result = exchange()
        self.assertTrue(result['ok'])
        self.assertEqual(result['stamp']['epoch'], 1)

    def test_bounds_and_deadline(self):
        import tty
        master, slave = os.openpty()
        try:
            tty.setraw(slave)
            os.set_blocking(slave, False)
            os.write(master, struct.pack('!I', 8193))
            with self.assertRaises(ValueError):
                receive(slave, monotonic() + 1)
            with self.assertRaises(TimeoutError):
                receive(slave, monotonic() + .05)
        finally:
            os.close(slave)
            os.close(master)
