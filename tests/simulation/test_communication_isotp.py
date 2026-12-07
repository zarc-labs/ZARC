# SPDX-License-Identifier: MIT
import socket
import unittest

from engineering.simulation.communication_isotp import exchange, payload
from engineering.simulation.communication_socketcan import virtual_interface


class IsoTpTests(unittest.TestCase):
    def test_payload_bounds(self):
        self.assertEqual(payload(b'x' * 256), b'x' * 256)
        for value in (b'', b'x' * 257, bytearray(b'x'), 'x'):
            with self.assertRaises(ValueError):
                payload(value)

    def test_virtual_kernel_exchange(self):
        if not hasattr(socket, 'CAN_ISOTP'):
            self.skipTest('ISO-TP API unavailable')
        try:
            virtual_interface()
        except RuntimeError as exc:
            self.skipTest(str(exc))
        result = exchange()
        self.assertEqual(result['payload_sizes'], [4, 64, 256])
        self.assertEqual(result['acceptance'], 'NOT RUN')
