# SPDX-License-Identifier: Apache-2.0
"""Dimension regression tests for the synthetic read-only ISOBUS gateway.

Covers little-endian multi-byte signal extraction at pinned values, mapping
field and name validation, gateway inventory overload bounds, observation
payload selection/truncation refusal and classical CAN ABI record DLC
trimming with deterministic replay. Pure Python; no kernel sockets are opened.
"""
import unittest
from struct import Struct

from engineering.simulation.isobus_gateway import Gateway, Mapping, observe_record

ABI = Struct('=IB3x8s')


class IsobusDimensionTests(unittest.TestCase):
    def test_little_endian_signal_extraction_is_pinned(self):
        gateway = Gateway('v1', (
            Mapping(0xEF00, 0x80, 0x81, 0, 4, 'wide32'),
            Mapping(0xEF00, 0x80, 0x81, 0, 8, 'wide64'),
            Mapping(0xEF00, 0x80, 0x81, 2, 2, 'middle'),
        ))
        result = gateway.observe(version='v1', pgn=0xEF00, source=0x80,
                                 destination=0x81, authorized=True,
                                 payload=b'\x78\x56\x34\x12\xEF\xCD\xAB\x9A')
        self.assertEqual(result['wide32'], 0x12345678)
        self.assertEqual(result['wide64'], 0x9AABCDEF12345678)
        self.assertEqual(result['middle'], 0x1234)

    def test_mapping_offset_width_boundaries(self):
        # Full-frame extremes are legal.
        self.assertIsNotNone(Mapping(0xEF00, 1, 2, 0, 8, 'full'))
        self.assertIsNotNone(Mapping(0xEF00, 1, 2, 7, 1, 'lastByte'))
        for args in ((0xEF00, 1, 2, 8, 1, 'offset8'), (0xEF00, 1, 2, 7, 2, 'overflow'),
                     (0xEF00, 1, 2, 0, 0, 'zeroWidth'), (0xEF00, 1, 2, 1, 8, 'span8'),
                     (0xEF00, 254, 2, 0, 1, 'source254'), (0xEF00, -1, 2, 0, 1, 'sourceNeg')):
            with self.assertRaises(ValueError):
                Mapping(*args)

    def test_pdu1_requires_destination_pdu2_forbids_it(self):
        # PDU1 (PF < 240) must carry a destination.
        with self.assertRaises(ValueError):
            Mapping(0xEF00, 1, None, 0, 1, 'pdu1NoDest')
        # PDU2 (PF >= 240) must not carry one.
        self.assertIsNotNone(Mapping(0xF100, 1, None, 0, 1, 'pdu2'))
        with self.assertRaises(ValueError):
            Mapping(0xF100, 1, 2, 0, 1, 'pdu2WithDest')
        # PDU1 requires a canonical PGN: the destination low byte only.
        with self.assertRaises(ValueError):
            Mapping(0xEF01, 1, 2, 0, 1, 'nonCanonical')

    def test_signal_name_validation(self):
        for name in ('9lives', 'a b', 'signal-name', 'x' * 65, 'signal\u00e9', '', None):
            with self.assertRaises(ValueError):
                Mapping(0xEF00, 1, 2, 0, 1, name)
        self.assertIsNotNone(Mapping(0xEF00, 1, 2, 0, 1, 'valid_name_1'))

    def test_gateway_inventory_overload_bounds(self):
        one = Mapping(0xEF00, 1, 2, 0, 1, 'sig')
        for mappings in ((), [one], (one, one), ('not a mapping', None),
                         tuple(Mapping(0xEF00, i, 2, 0, 1, f'sig{i}')
                               for i in range(1, 66))):
            with self.assertRaises(ValueError):
                Gateway('v1', mappings)
        # Boundary: exactly 64 uniquely named mappings is admissible.
        gateway = Gateway('v1', tuple(Mapping(0xEF00, i, 2, 0, 1, f'sig{i}')
                                      for i in range(1, 65)))
        self.assertEqual(len(gateway.mappings), 64)
        for version in ('', 'v' * 65, 'vérsion', None, 1):
            with self.assertRaises(ValueError):
                Gateway(version, (one,))

    def test_observation_payload_bounds_and_selection(self):
        gateway = Gateway('v1', (Mapping(0xEF00, 1, 2, 0, 2, 'sample'),))
        base = dict(version='v1', pgn=0xEF00, source=1, destination=2,
                    authorized=True)
        for payload in (b'', b'x' * 9, bytearray(b'xy'), 'xy', None):
            with self.assertRaises(ValueError):
                gateway.observe(payload=payload, **base)
        # Mapped signal extending past the received payload is refused.
        with self.assertRaises(ValueError):
            gateway.observe(payload=b'x', **base)
        # An observation that matches no mapping is refused, not silently empty.
        with self.assertRaises(ValueError):
            gateway.observe(payload=b'xy', **dict(base, destination=3))
        # Version mismatch and missing authority are refused.
        with self.assertRaises(ValueError):
            gateway.observe(payload=b'xy', **dict(base, version='v2'))
        with self.assertRaises(ValueError):
            gateway.observe(payload=b'xy', **dict(base, authorized=False))

    def test_abi_record_dlc_trims_payload_beyond_declared_size(self):
        gateway = Gateway('v1', (Mapping(0xEF00, 0x80, 0x81, 0, 2, 'sample'),))
        raw = ABI.pack(0x98EF8180, 2, b'\x34\x12\xFF\xFF\x00\x00\x00\x00')
        self.assertEqual(observe_record(gateway, raw, version='v1',
                                        authorized=True), {'sample': 0x1234})
        for record in (ABI.pack(0x98EF8180, 9, bytes(9)),
                       ABI.pack(0x98EF8180, 0, b''), b'short',
                       ABI.pack(0x18EF8180, 2, b'\x34\x12'),
                       ABI.pack(0x98EF8180, 2, b'\x34\x12')[:15]):
            with self.assertRaises(ValueError):
                observe_record(gateway, record, version='v1', authorized=True)
        with self.assertRaises(ValueError):
            observe_record('not a gateway', raw, version='v1', authorized=True)

    def test_abi_record_replay_is_deterministic(self):
        gateway = Gateway('v1', (Mapping(0xEF00, 0x80, 0x81, 0, 4, 'wide'),))
        raw = ABI.pack(0x98EF8180, 4, b'\x78\x56\x34\x12')
        first = observe_record(gateway, raw, version='v1', authorized=True)
        self.assertEqual(first, {'wide': 0x12345678})
        for _ in range(3):
            self.assertEqual(observe_record(gateway, raw, version='v1',
                                            authorized=True), first)


if __name__ == '__main__':
    unittest.main()