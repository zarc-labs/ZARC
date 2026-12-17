# SPDX-License-Identifier: Apache-2.0
"""Dimension regression tests for the virtual-CAN SocketCAN ABI fixture codec.

Covers serialization round-trips, little-endian byte-order pinning, DLC
truncation semantics, invalid-frame refusal and encode determinism on the
pure-Python codec only; no kernel sockets are touched.
"""
import unittest
from struct import Struct, pack

from engineering.simulation.communication_socketcan import (
    CLASSIC, FD, FD_LENGTHS, FIXTURE_ID, decode, encode,
)

LE_CLASSIC = Struct('<IB3x8s')
LE_FD = Struct('<IBB2x64s')


class SocketcanFrameDimensionTests(unittest.TestCase):
    def test_classic_encoding_is_little_endian_pinned(self):
        # Linux SocketCAN struct can_frame is little-endian on every
        # supported host; pin the exact wire bytes, not just a round-trip.
        self.assertEqual(encode(b'ZARC'), LE_CLASSIC.pack(FIXTURE_ID, 4, b'ZARC'))
        self.assertEqual(encode(b'ZARC'),
                         b'\x21\x03\x00\x00\x04\x00\x00\x00ZARC\x00\x00\x00\x00')
        self.assertEqual(CLASSIC.size, LE_CLASSIC.size)

    def test_fd_encoding_is_little_endian_pinned(self):
        payload = bytes(range(12))
        self.assertEqual(encode(payload, fd=True),
                         LE_FD.pack(FIXTURE_ID, 12, 0, payload))
        self.assertEqual(FD.size, LE_FD.size)
        # Empty classical payload: DLC 0, zero-padded data field.
        self.assertEqual(encode(b''), LE_CLASSIC.pack(FIXTURE_ID, 0, b''))

    def test_classic_round_trip_preserves_payload_exactly(self):
        for size in range(9):
            payload = bytes((i * 37 + size) % 256 for i in range(size))
            self.assertEqual(decode(encode(payload, fd=False)), (False, payload))

    def test_fd_round_trip_covers_every_legal_dlc(self):
        for size in sorted(FD_LENGTHS):
            payload = bytes((i * 11) % 256 for i in range(size))
            self.assertEqual(decode(encode(payload, fd=True)), (True, payload))

    def test_dlc_truncation_ignores_padding_beyond_declared_length(self):
        # Classical frame declaring DLC 2 with dirty padding after byte 2.
        frame = LE_CLASSIC.pack(FIXTURE_ID, 2, b'\x01\x02\xff\xff\xff\xff\xff\xff')
        self.assertEqual(decode(frame), (False, b'\x01\x02'))
        # FD frame declaring DLC 12 with non-zero bytes past the declared length.
        frame = LE_FD.pack(FIXTURE_ID, 12, 0, bytes(12) + b'\xee' * 52)
        self.assertEqual(decode(frame), (True, bytes(12)))

    def test_fd_receipt_tolerates_fdf_flag_only(self):
        payload = bytes(range(12))
        self.assertEqual(decode(LE_FD.pack(FIXTURE_ID, 12, 4, payload)),
                         (True, payload))
        for flags in (1, 2, 3, 5, 0x08):
            with self.assertRaises(ValueError):
                decode(LE_FD.pack(FIXTURE_ID, 12, flags, payload))

    def test_rejects_frames_of_ne_abi_size(self):
        for size in (0, 1, 15, 17, 71, 73):
            with self.assertRaises(ValueError):
                decode(bytes(size))

    def test_rejects_foreign_identifiers(self):
        with self.assertRaises(ValueError):
            decode(LE_CLASSIC.pack(0x123, 1, b'x'))
        with self.assertRaises(ValueError):
            decode(LE_FD.pack(0x124, 12, 0, bytes(12)))

    def test_rejects_illegal_payload_types_and_modes(self):
        for payload in ('ZARC', bytearray(b'ZARC'), memoryview(b'ZARC'), None, 4):
            with self.assertRaises(ValueError):
                encode(payload)
        # fd must be a real bool: integral 1 is not a bool here.
        for mode in (1, 0, 'yes', None):
            with self.assertRaises(ValueError):
                encode(b'ZARC', fd=mode)
        with self.assertRaises(ValueError):
            decode(bytearray(16))
        with self.assertRaises(ValueError):
            decode('frame')

    def test_encode_is_deterministic_and_stable(self):
        payloads = [bytes((i * 37 + j) % 256 for i in range(j))
                    for j in (0, 1, 8, 12, 64)]
        first = [encode(p, fd=len(p) > 8) for p in payloads]
        for _ in range(3):
            self.assertEqual([encode(p, fd=len(p) > 8) for p in payloads], first)
        for raw in first:
            fd, payload = decode(raw)
            self.assertEqual(encode(payload, fd=fd), raw)


if __name__ == '__main__':
    unittest.main()