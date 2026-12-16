# SPDX-License-Identifier: Apache-2.0
import unittest
from struct import pack

from engineering.simulation.can_observation import Kind, decode_observation


def classic(word, length, data=b'', extra=0):
    return pack('=IBBBB8s', word, length, 0, 0, extra, data)


def fd(word, length, flags=0, data=b''):
    return pack('=IBBBB64s', word, length, flags, 0, 0, data)


def decode(raw, **kwargs):
    return decode_observation(raw, **({'timestamp_ns': 123, 'clock_id': 'synthetic'} | kwargs))


class CANObservationTests(unittest.TestCase):
    def test_classic_lengths_and_standard_ids(self):
        for identifier in (0, 0x321, 0x7ff):
            for size in range(9):
                raw = classic(identifier, size, bytes(range(8)))
                o = decode(raw)
                self.assertEqual((o.kind, o.identifier, o.extended, o.length, o.dlc, o.payload),
                                 (Kind.CLASSIC_DATA, identifier, False, size, size, bytes(range(size))))
                self.assertEqual((o.raw, o.timestamp_ns, o.clock_id), (raw, 123, 'synthetic'))

    def test_extended_and_raw_dlc(self):
        for identifier in (0, 0x7ff, 0x1fffffff):
            for dlc in range(9, 16):
                o = decode(classic(0x80000000 | identifier, 8, b'12345678', dlc))
                self.assertEqual((o.identifier, o.extended, o.dlc, o.payload),
                                 (identifier, True, dlc, b'12345678'))

    def test_remote_requested_length_not_payload(self):
        for size in range(9):
            o = decode(classic(0xc0000001, size, b'12345678'))
            self.assertEqual((o.kind, o.identifier, o.length, o.payload),
                             (Kind.CLASSIC_REMOTE, 1, size, b''))

    def test_error_mask_not_identifier(self):
        o = decode(classic(0x20000004, 8, b'12345678'))
        self.assertEqual((o.kind, o.identifier, o.error_classes, o.payload),
                         (Kind.CLASSIC_ERROR, None, 4, b'12345678'))

    def test_fd_all_lengths_and_flags(self):
        for dlc, size in enumerate((0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 16, 20, 24, 32, 48, 64)):
            for flags in range(8):
                o = decode(fd(0x80001234, size, flags, bytes(range(64))))
                self.assertEqual((o.kind, o.identifier, o.extended, o.dlc, o.payload),
                                 (Kind.FD_DATA, 0x1234, True, dlc, bytes(range(size))))
                self.assertEqual((o.bitrate_switch, o.error_state_indicator, o.fd_format_flag),
                                 tuple(bool(flags & bit) for bit in (1, 2, 4)))

    def test_malformed_and_unsupported(self):
        for raw in (b'', bytes(15), bytes(17), bytes(71), bytes(73), bytearray(16),
                    classic(0x800, 1), classic(0x321, 9), classic(0x60000001, 8),
                    classic(0xa0000001, 8), classic(0x20000001, 7), fd(0x40000001, 8),
                    fd(0x20000001, 8), fd(0x800, 8), fd(1, 9), fd(1, 65), fd(1, 8, 8)):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                decode(raw)

    def test_clock_metadata_and_limits(self):
        raw = classic(1, 0)
        for timestamp in (-1, 1 << 64, True, 1.0, None):
            with self.assertRaises(ValueError):
                decode(raw, timestamp_ns=timestamp)
        for clock in ('', ' ', 'x' * 65, 'clock\n', 'é', None):
            with self.assertRaises(ValueError):
                decode(raw, clock_id=clock)
        self.assertEqual(decode(raw, timestamp_ns=(1 << 64) - 1).timestamp_ns, (1 << 64) - 1)

    def test_padding_is_not_payload(self):
        raw = pack('=IBBBB8s', 1, 1, 255, 254, 15, b'12345678')
        o = decode(raw)
        self.assertEqual((o.dlc, o.payload, o.raw), (1, b'1', raw))

    def test_fixed_fixture_compatibility(self):
        # Same ABI vectors as the existing restricted virtual SocketCAN fixture.
        for raw, kind, expected in ((pack('=IB3x8s', 0x321, 4, b'ZARC'), Kind.CLASSIC_DATA, b'ZARC'),
                                    (pack('=IBB2x64s', 0x321, 12, 4, bytes(range(12))), Kind.FD_DATA, bytes(range(12)))):
            o = decode(raw)
            self.assertEqual((o.kind, o.identifier, o.payload), (kind, 0x321, expected))


if __name__ == '__main__':
    unittest.main()
