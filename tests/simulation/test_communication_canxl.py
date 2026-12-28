# SPDX-License-Identifier: Apache-2.0
import struct
import unittest

from engineering.simulation.communication_canxl import Frame, decode, encode


class CanXLTests(unittest.TestCase):
    def test_roundtrip(self):
        for size in (1, 64, 2048):
            f = Frame(0x7ff, 7, 0x12345678, b'x' * size)
            self.assertEqual(decode(encode(f)), f)
        expected = struct.pack('=IBBHI', 1, 0x80, 2, 1, 3) + b'x'
        self.assertEqual(encode(Frame(1, 2, 3, b'x')), expected)

    def test_vcid_linux_uapi_vector(self):
        raw = struct.pack('=IBBHI', 0x00a507ff, 0x80, 2, 1, 3) + b'x'
        f = Frame(0x7ff, 2, 3, b'x', vcid=0xa5)
        self.assertEqual(encode(f), raw)
        self.assertEqual(decode(raw), f)
        with self.assertRaises(ValueError):
            encode(Frame(1, 2, 3, b'x', vcid=256))
        with self.assertRaises(ValueError):
            decode(struct.pack('=IBBHI', 0x01000001, 0x80, 2, 1, 3) + b'x')

    def test_refusals(self):
        for f in (Frame(True, 0, 0, b'x'), Frame(2048, 0, 0, b'x'),
                  Frame(0, 256, 0, b'x'), Frame(0, 0, -1, b'x'),
                  Frame(0, 0, 0, b''), Frame(0, 0, 0, b'x' * 2049)):
            with self.assertRaises(ValueError):
                encode(f)
        valid = encode(Frame(1, 0, 0, b'x'))
        for raw in (valid[:-1], valid + b'x', valid[:4] + b'\x81' + valid[5:]):
            with self.assertRaises(ValueError):
                decode(raw)

    def test_native_virtual_records(self):
        import os
        from engineering.simulation.communication_canxl import virtual_interface, exchange_virtual
        try:
            virtual_interface()
        except RuntimeError as exc:
            if os.environ.get('ZARC_REQUIRE_CANXL') == '1':
                self.fail(str(exc))
            self.skipTest(str(exc))
        result = exchange_virtual()
        self.assertEqual(result['payload_sizes'], [1, 64, 2048])
        self.assertEqual(result['acceptance'], 'NOT RUN')

if __name__ == "__main__":
    unittest.main()
