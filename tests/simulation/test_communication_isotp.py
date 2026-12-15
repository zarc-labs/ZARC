# SPDX-License-Identifier: Apache-2.0
import os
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
        try:
            if not hasattr(socket, 'CAN_ISOTP'):
                raise RuntimeError('ISO-TP API unavailable')
            virtual_interface()
        except RuntimeError as exc:
            if os.environ.get('ZARC_REQUIRE_ISOTP') == '1':
                self.fail(str(exc))
            self.skipTest(str(exc))
        result = exchange()
        self.assertEqual(result['payload_sizes'], [4, 64, 256])
        self.assertEqual(result['acceptance'], 'NOT RUN')
        self.assertTrue(result['idle_timeout_verified'])
        self.assertEqual(result['flow_control'], {'block_size': 4, 'stmin_ms': 1, 'wait_frames': 0})

if __name__ == "__main__":
    unittest.main()
