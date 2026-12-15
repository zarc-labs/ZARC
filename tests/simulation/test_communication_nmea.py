# SPDX-License-Identifier: Apache-2.0
import os
import unittest
from unittest.mock import patch

from engineering.simulation.communication_nmea import MAX_CHUNK, MAX_SENTENCE, RmcStream


def sentence(body):
    checksum = 0
    for byte in body.encode('ascii'):
        checksum ^= byte
    return f'${body}*{checksum:02X}\r\n'.encode('ascii')


VALID = sentence('GPRMC,123519,A,4807.038,N,01131.000,E,0,0,230394,,')
UNAVAILABLE = sentence('GNRMC,123519,V,,,,,0,0,230394,,')


class RmcStreamTests(unittest.TestCase):
    def setUp(self):
        self.stream = RmcStream()
        self.stream.start()

    def test_fragmented_and_multiple_sentences(self):
        self.assertEqual(self.stream.feed(VALID[:9], 10), ())
        self.assertEqual(self.stream.feed(VALID[9:-1], 11), ())
        records = self.stream.feed(VALID[-1:] + UNAVAILABLE, 12)
        self.assertEqual(len(records), 2)
        first, second = records
        self.assertEqual(first['latitude_e7'], 481173000)
        self.assertEqual(first['longitude_e7'], 115166667)
        self.assertEqual(first['received_ns'], 12)
        self.assertEqual(first['sequence'], 1)
        self.assertFalse(first['control_authority'])
        self.assertEqual(first['position_authenticity'], 'NOT RUN')
        self.assertFalse(second['available'])
        self.assertIsNone(second['latitude_e7'])
        self.assertEqual(second['sequence'], 2)

    def test_malformed_and_recovery(self):
        for raw in (VALID[:-4] + b'00\r\n', b'\xff\r\n', VALID[:-2] + b'\n', b'junk\r\n'):
            self.assertEqual(self.stream.feed(raw, 1), ())
        self.assertEqual(self.stream.observe()['invalid'], 4)
        self.assertEqual(len(self.stream.feed(VALID, 2)), 1)

    def test_oversize_resynchronization(self):
        self.assertEqual(self.stream.feed(b'x' * MAX_CHUNK, 10), ())
        self.assertTrue(self.stream.observe()['discard_until_newline'])
        self.assertEqual(self.stream.observe()['high_water_bytes'], MAX_SENTENCE)
        records = self.stream.feed(b'\n' + VALID, 11)
        self.assertEqual(len(records), 1)
        self.assertEqual(self.stream.observe()['oversize'], 1)
        self.assertEqual(self.stream.observe()['pending_bytes'], 0)

    def test_close_reopen_invalidates_partial(self):
        self.stream.feed(VALID[:20], 1)
        self.stream.close()
        self.assertEqual(self.stream.observe()['partial_discarded'], 1)
        with self.assertRaises(ValueError):
            self.stream.feed(VALID, 2)
        self.stream.start()
        self.assertEqual(self.stream.feed(VALID[20:], 2), ())
        first, = self.stream.feed(VALID, 3)
        self.assertEqual(first['generation'], 2)
        self.assertEqual(first['sequence'], 1)
        with self.assertRaises(ValueError):
            self.stream.start()

    def test_configuration_refusal_is_atomic(self):
        self.stream.feed(VALID[:10], 20)
        before = self.stream.observe()
        for chunk, stamp in ((b'', 20), (b'x' * (MAX_CHUNK + 1), 20),
                             (bytearray(b'x'), 20), (b'x', 19), (b'x', True)):
            with self.subTest(stamp=stamp), self.assertRaises(ValueError):
                self.stream.feed(chunk, stamp)
            self.assertEqual(self.stream.observe(), before)
        first, = self.stream.feed(VALID[10:], 20)
        self.assertEqual(first['received_ns'], 20)

    @unittest.skipUnless(os.name == 'posix', 'POSIX descriptor fixture required')
    def test_real_pty_fragmentation_timeout_and_capture(self):
        import pty
        import tty
        master, slave = pty.openpty()
        try:
            tty.setraw(slave)
            os.set_blocking(slave, False)
            self.assertEqual(self.stream.poll(slave, 0.02), ('timeout', ()))
            os.write(master, VALID[:15])
            self.assertEqual(self.stream.poll(slave), ('received', ()))
            os.write(master, VALID[15:])
            status, records = self.stream.poll(slave)
            self.assertEqual(status, 'received')
            first, = records
            self.assertGreater(first['received_ns'], 0)
            self.assertEqual(first['capture_clock'], 'HOST_MONOTONIC_NS')
            self.assertEqual(first['latitude_e7'], 481173000)
        finally:
            os.close(slave)
            os.close(master)

    @unittest.skipUnless(os.name == 'posix', 'POSIX descriptor fixture required')
    def test_real_pipe_eof_invalidates_partial(self):
        reader, writer = os.pipe()
        try:
            os.set_blocking(reader, False)
            os.write(writer, VALID[:7])
            self.assertEqual(self.stream.poll(reader), ('received', ()))
            os.close(writer)
            writer = -1
            self.assertEqual(self.stream.poll(reader), ('closed', ()))
            self.assertFalse(self.stream.observe()['active'])
            self.assertEqual(self.stream.observe()['pending_bytes'], 0)
            self.assertEqual(self.stream.observe()['partial_discarded'], 1)
        finally:
            os.close(reader)
            if writer != -1:
                os.close(writer)

    @unittest.skipUnless(os.name == 'posix', 'POSIX descriptor fixture required')
    def test_io_error_invalidates_partial(self):
        reader, writer = os.pipe()
        try:
            os.set_blocking(reader, False)
            self.stream.feed(VALID[:7], 1)
            os.write(writer, b'x')
            with patch('engineering.simulation.communication_nmea.os.read', side_effect=OSError('read failed')):
                with self.assertRaises(OSError):
                    self.stream.poll(reader)
            self.assertFalse(self.stream.observe()['active'])
            self.assertEqual(self.stream.observe()['partial_discarded'], 1)
        finally:
            os.close(reader)
            os.close(writer)

if __name__ == "__main__":
    unittest.main()
