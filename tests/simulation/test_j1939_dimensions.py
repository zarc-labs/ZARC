# SPDX-License-Identifier: Apache-2.0
"""Dimension regression tests for passive J1939 identifier interpretation.

Covers the PDU1/PDU2 PF boundary at 239/240, 29-bit identifier field
boundaries, decode determinism and strict metadata typing in
validate_datagram. Pure Python; no kernel J1939 sockets are opened.
"""
import unittest

from engineering.simulation.communication_j1939 import (
    Observation, decode, match, validate_datagram,
)


def ident(priority, pgn_field, source):
    """Compose a raw 29-bit identifier from its J1939 field parts."""
    return (priority << 26) | (pgn_field << 8) | source


class J1939DimensionTests(unittest.TestCase):
    def test_pdu1_pdu2_boundary_at_pf_239_240(self):
        # PF 239 (< 240): PDU1 — destination lives in the PGN low byte and
        # is stripped from the canonical PGN.
        a = decode(ident(6, 0xEF81, 0x2A), b'x')
        self.assertEqual((a.pgn, a.destination), (0xEF00, 0x81))
        # PF 240: PDU2 broadcast-style — no destination, PGN keeps the low byte.
        b = decode(ident(6, 0xF081, 0x2A), b'x')
        self.assertEqual((b.pgn, b.destination), (0xF081, None))
        # PF 255: top of the PDU2 range.
        c = decode(ident(6, 0xFFFF, 0x2A), b'x')
        self.assertEqual((c.pgn, c.destination), (0xFFFF, None))

    def test_identifier_field_boundaries(self):
        lowest = decode(0x00000000, b'x')
        self.assertEqual((lowest.priority, lowest.pgn, lowest.source,
                          lowest.destination), (0, 0x0000, 0, 0))
        highest = decode(0x1FFFFFFF, b'x')
        self.assertEqual((highest.priority, highest.pgn, highest.source,
                          highest.destination), (7, 0x3FFFF, 0xFF, None))
        # Source occupies only bits 0-7; changing it never disturbs PGN/priority.
        base = ident(3, 0x00F000, 0x00)
        shifted = ident(3, 0x00F000, 0xFF)
        self.assertEqual((decode(base, b'x').pgn, decode(base, b'x').priority),
                         (decode(shifted, b'x').pgn, decode(shifted, b'x').priority))
        self.assertEqual(decode(base, b'x').source, 0x00)
        self.assertEqual(decode(shifted, b'x').source, 0xFF)

    def test_decode_preserves_data_and_is_deterministic(self):
        data = bytes(range(8))
        first = decode(ident(6, 0xEF81, 0x2A), data)
        for _ in range(5):
            repeat = decode(ident(6, 0xEF81, 0x2A), data)
            self.assertEqual(first, repeat)
            self.assertEqual(hash(first), hash(repeat))
        self.assertIsInstance(first, Observation)
        self.assertEqual(first.data, data)

    def test_match_requires_canonical_pgn_and_valid_ranges(self):
        obs = decode(ident(6, 0xEF81, 0x2A), b'x')
        self.assertTrue(match(obs, pgn=0xEF00, source=0x2A))
        self.assertFalse(match(obs, pgn=0xEF00, source=0x2B))
        self.assertFalse(match(obs, pgn=0xEE00, source=0x2A))
        for bad in ('not an observation', None, 42):
            with self.assertRaises(ValueError):
                match(bad, pgn=0xEF00, source=0x2A)
        for pgn, source in ((0x40000, 1), (-1, 1), (0xEF00, 256),
                            (0xEF00, -1), (0xEF81, 0x2A), (True, 1)):
            with self.assertRaises(ValueError):
                match(obs, pgn=pgn, source=source)

    def test_validate_datagram_rejects_non_bool_truthiness(self):
        data = bytes(range(64))
        scope = dict(interface='vcan-zarc', pgn=0xEF00, source=0x80,
                     bound_interface='vcan-zarc', interface_unchanged=True)
        # interface_unchanged must be the actual True object, not truthy.
        for value in (1, 'yes', object()):
            with self.assertRaises(RuntimeError):
                validate_datagram(data, ('vcan-zarc', 0, 0xEF00, 0x80), data,
                                  **dict(scope, interface_unchanged=value))

    def test_validate_datagram_rejects_malformed_addresses(self):
        data = bytes(range(64))
        scope = dict(interface='vcan-zarc', pgn=0xEF00, source=0x80,
                     bound_interface='vcan-zarc', interface_unchanged=True)
        for address in (('vcan-zarc', 0, 0xEF00),  # too short
                        ('vcan-zarc', 0, 0xEF00, 0x80, 0),  # too long
                        ['vcan-zarc', 0, 0xEF00, 0x80],  # not a tuple
                        'vcan-zarc', None):
            with self.assertRaises(RuntimeError):
                validate_datagram(data, address, data, **scope)

    def test_empty_interface_name_only_for_reassembled_multiframe(self):
        data = bytes(range(64))
        scope = dict(interface='vcan-zarc', pgn=0xEF00, source=0x80,
                     bound_interface='vcan-zarc', interface_unchanged=True)
        # >8 byte observation with empty skb_iif: accepted as reassembled.
        self.assertEqual(validate_datagram(data, ('', 0, 0xEF00, 0x80), data, **scope),
                         'REASSEMBLED_BOUND_INTERFACE')
        # Single-frame (<=8 byte) observation must report the real interface.
        with self.assertRaises(RuntimeError):
            validate_datagram(b'ZARC', ('', 0, 0xEF00, 0x80), b'ZARC', **scope)


if __name__ == '__main__':
    unittest.main()