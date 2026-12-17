# SPDX-License-Identifier: Apache-2.0
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from engineering.simulation.can_platform import CanPlatformUnavailable, require
from engineering.simulation.communication_isotp import exchange, payload
from engineering.simulation.communication_socketcan import virtual_interface


class IsoTpTests(unittest.TestCase):
    def test_payload_bounds(self):
        self.assertEqual(payload(b'x' * 256), b'x' * 256)
        for value in (b'', b'x' * 257, bytearray(b'x'), 'x'):
            with self.assertRaises(ValueError):
                payload(value)

    def test_exchange_raises_typed_precondition_error_without_constants(self):
        # MD-D2C-01 regression: an interpreter without the ISO-TP binding
        # gets the typed precondition failure, never a bare AttributeError.
        with patch('engineering.simulation.can_platform.socket', SimpleNamespace()):
            with self.assertRaises(CanPlatformUnavailable) as raised:
                exchange()
        self.assertEqual(raised.exception.capability, 'CAN_ISOTP')
        self.assertIn('kernel ISO-TP API unavailable', str(raised.exception))
        self.assertIsInstance(raised.exception, RuntimeError)

    def test_virtual_kernel_exchange(self):
        try:
            require('CAN_ISOTP', 'kernel ISO-TP API unavailable')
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
