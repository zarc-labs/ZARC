# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.simulation.e2e_integrity import Receiver, encode


class E2ETests(unittest.TestCase):
    def test_corruption_sequence_and_restart(self):
        r = Receiver(7, 1)
        a = encode(7, 1, 1, b'ZARC')
        self.assertEqual(r.receive(a), b'ZARC')
        for bad in (a, encode(7, 1, 3, b'x'), encode(8, 1, 2, b'x'),
                    encode(7, 2, 2, b'x'), a[:-1] + bytes([a[-1] ^ 1])):
            with self.assertRaises(ValueError):
                r.receive(bad)
        self.assertEqual(r.receive(encode(7, 1, 2, b'x')), b'x')
        r.restart(2)
        with self.assertRaises(ValueError):
            r.receive(a)
        self.assertEqual(r.receive(encode(7, 2, 1, b'x' * 256)), b'x' * 256)
        with self.assertRaises(ValueError):
            r.restart(2)
        with self.assertRaises(ValueError):
            encode(7, 2, 2, b'x' * 257)

    def test_invalid_identifiers_and_counters(self):
        for value in (True, -1, 2**32, 1.5, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                encode(value, 1, 1, b'x')
        for args in ((7, 0, 1, b'x'), (7, 1, 0, b'x'),
                     (7, 1, 1, bytearray(b'x')), (7, 1, 1, b'')):
            with self.subTest(args=args), self.assertRaises(ValueError):
                encode(*args)
        with self.assertRaises(ValueError):
            Receiver(7, 0)

    def test_frame_size_and_type_rejection_preserve_state(self):
        receiver = Receiver(7, 1)
        frame = encode(7, 1, 1, b'x')
        for invalid in (bytearray(frame), b'', b'x' * 275):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                receiver.receive(invalid)
            self.assertEqual(receiver.sequence, 0)
        self.assertEqual(receiver.receive(frame), b'x')

    def test_maximum_epoch_and_identifier(self):
        maximum = 2**32 - 1
        receiver = Receiver(maximum, maximum - 1)
        receiver.restart(maximum)
        self.assertEqual(receiver.receive(encode(maximum, maximum, 1, b'x')), b'x')
        with self.assertRaises(ValueError):
            receiver.restart(maximum + 1)
        self.assertEqual(receiver.epoch, maximum)
        self.assertEqual(receiver.sequence, 1)

if __name__ == "__main__":
    unittest.main()
