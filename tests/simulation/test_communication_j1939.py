# SPDX-License-Identifier: MIT
import unittest

from engineering.simulation.communication_j1939 import decode, match


class J1939Tests(unittest.TestCase):
    def test_pdu1_and_pdu2(self):
        a = decode(0x18ef812a, b'ZARC')
        self.assertEqual((a.priority, a.pgn, a.source, a.destination),
                         (6, 0xef00, 0x2a, 0x81))
        b = decode(0x18f1232a, b'x')
        self.assertEqual((b.priority, b.pgn, b.source, b.destination),
                         (6, 0xf123, 0x2a, None))
        self.assertTrue(match(a, pgn=0xef00, source=0x2a))
        self.assertFalse(match(a, pgn=0xef00, source=0x2b))
        with self.assertRaises(ValueError):
            match(a, pgn=0xef81, source=0x2a)

    def test_bounds(self):
        for identifier, data in ((True, b'x'), (0x80000000, b'x'),
                                 (-1, b'x'), (1, b''), (1, b'x' * 9)):
            with self.assertRaises(ValueError):
                decode(identifier, data)


    def test_native_virtual_datagrams(self):
        import os
        import socket
        from engineering.simulation.communication_socketcan import virtual_interface
        from engineering.simulation.communication_j1939 import exchange_virtual
        try:
            if not hasattr(socket, 'CAN_J1939'):
                raise RuntimeError('J1939 socket API unavailable')
            virtual_interface()
        except RuntimeError as exc:
            if os.environ.get('ZARC_REQUIRE_J1939') == '1':
                self.fail(str(exc))
            self.skipTest(str(exc))
        result = exchange_virtual()
        self.assertEqual(result['payload_sizes'], [4, 64])
        self.assertEqual(result['acceptance'], 'NOT RUN')
