# SPDX-License-Identifier: Apache-2.0
import os
import socket
import unittest

from engineering.simulation.communication_socketcan import virtual_interface
from engineering.simulation.diagnostic_isotp import exchange


class DiagnosticIsoTpTests(unittest.TestCase):
    def test_native_read_only_exchange(self):
        try:
            if not hasattr(socket, 'CAN_ISOTP'):
                raise RuntimeError('ISO-TP API unavailable')
            virtual_interface()
        except RuntimeError as exc:
            if os.environ.get('ZARC_REQUIRE_ISOTP') == '1':
                self.fail(str(exc))
            self.skipTest(str(exc))
        result = exchange()
        self.assertEqual(result['observations'], [
            {'request_bytes': 3, 'response_bytes': 67, 'sid': 0x62},
            {'request_bytes': 3, 'response_bytes': 3, 'sid': 0x7f},
            {'request_bytes': 3, 'response_bytes': 3, 'sid': 0x7f},
            {'request_bytes': 1, 'response_bytes': 3, 'sid': 0x7f},
        ])
        self.assertEqual(result['acceptance'], 'NOT RUN')

if __name__ == "__main__":
    unittest.main()
