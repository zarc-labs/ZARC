# SPDX-License-Identifier: MIT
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
