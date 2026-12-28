# SPDX-License-Identifier: Apache-2.0
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from engineering.simulation.can_platform import CanPlatformUnavailable, require
from engineering.simulation.communication_j1939 import decode, match, validate_datagram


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

    def test_reassembled_metadata_requires_bound_interface(self):
        data = bytes(range(64))
        scope = dict(interface='vcan-zarc', pgn=0xef00, source=0x80,
                     bound_interface='vcan-zarc', interface_unchanged=True)
        self.assertEqual(validate_datagram(data, ('', 0, 0xef00, 0x80), data, **scope),
                         'REASSEMBLED_BOUND_INTERFACE')
        self.assertEqual(validate_datagram(data, ('vcan-zarc', 0, 0xef00, 0x80), data, **scope),
                         'REPORTED_INTERFACE')
        for address, expected, kwargs in (
                (('', 0, 0xef00, 0x80), b'ZARC', scope),
                (('other', 0, 0xef00, 0x80), data, scope),
                (('', 0, 0xef00, 0x81), data, scope),
                (('', 0, 0xf000, 0x80), data, scope),
                (('', 0, 0xef00, 0x80), data, dict(scope, bound_interface='other')),
                (('', 0, 0xef00, 0x80), data, dict(scope, interface_unchanged=False))):
            with self.assertRaises(RuntimeError):
                validate_datagram(expected, address, expected, **kwargs)
        with self.assertRaises(RuntimeError):
            validate_datagram(b'wrong', ('', 0, 0xef00, 0x80), data, **scope)

    def test_wire_identifier_encoding(self):
        from engineering.simulation.communication_j1939 import Observation, encode
        for obs, wire in ((Observation(6, 0xef00, 0x2a, 0x81, b'ZARC'), 0x18ef812a),
                          (Observation(6, 0xf123, 0x2a, None, b'x'), 0x18f1232a)):
            self.assertEqual(encode(obs), (wire, obs.data))
            self.assertEqual(decode(wire, obs.data), obs)
        for bad in (Observation(6, 0xef81, 0x2a, 0x81, b'x'),
                    Observation(6, 0xf123, 0x2a, 0x81, b'x'),
                    Observation(8, 0xf123, 0x2a, None, b'x'),
                    Observation(6, 0xef00, 0x2a, None, b'x')):
            with self.assertRaises(ValueError):
                encode(bad)

    def test_bounds(self):
        for identifier, data in ((True, b'x'), (0x80000000, b'x'),
                                 (-1, b'x'), (1, b''), (1, b'x' * 9)):
            with self.assertRaises(ValueError):
                decode(identifier, data)


    def test_exchange_virtual_raises_typed_precondition_error_without_constants(self):
        # MD-D2C-01 regression: an interpreter without the J1939 binding
        # gets the typed precondition failure, never a bare AttributeError.
        from engineering.simulation.communication_j1939 import exchange_virtual
        with patch('engineering.simulation.can_platform.socket', SimpleNamespace()):
            with self.assertRaises(CanPlatformUnavailable) as raised:
                exchange_virtual()
        self.assertEqual(raised.exception.capability, 'CAN_J1939')
        self.assertIn('J1939 socket API unavailable', str(raised.exception))
        self.assertIsInstance(raised.exception, RuntimeError)

    def test_native_virtual_datagrams(self):
        import os
        from engineering.simulation.communication_socketcan import virtual_interface
        from engineering.simulation.communication_j1939 import exchange_virtual
        try:
            require('CAN_J1939', 'J1939 socket API unavailable')
            virtual_interface()
        except RuntimeError as exc:
            if os.environ.get('ZARC_REQUIRE_J1939') == '1':
                self.fail(str(exc))
            self.skipTest(str(exc))
        result = exchange_virtual()
        self.assertEqual(result['payload_sizes'], [4, 64])
        self.assertEqual(result['acceptance'], 'NOT RUN')

if __name__ == "__main__":
    unittest.main()
