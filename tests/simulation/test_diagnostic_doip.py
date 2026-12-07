# SPDX-License-Identifier: MIT
import socket
import unittest

from engineering.simulation.diagnostic_doip import encode, receive


class DoIPFramingTests(unittest.TestCase):
    def test_golden_and_two_messages(self):
        self.assertEqual(encode(1, b''), bytes.fromhex('02fd000100000000'))
        left, right = socket.socketpair()
        with left, right:
            right.settimeout(1)
            left.sendall(encode(1, b'') + encode(0, b'\x00'))
            self.assertEqual(receive(right), (1, b''))
            self.assertEqual(receive(right), (0, b'\x00'))
            self.assertEqual(right.gettimeout(), 1)

    def test_reject_header_before_body(self):
        for header in ('03fc000100000000', '02fd999900000000',
                       '02fd8001ffffffff', '02fd000100000001'):
            left, right = socket.socketpair()
            with left, right:
                right.settimeout(1)
                left.sendall(bytes.fromhex(header))
                with self.assertRaises(ValueError):
                    receive(right)

    def test_eof_and_timeout(self):
        left, right = socket.socketpair()
        with left, right:
            right.settimeout(.05)
            with self.assertRaises(TimeoutError):
                receive(right)
            left.sendall(b'\x02')
            left.shutdown(socket.SHUT_WR)
            with self.assertRaises(EOFError):
                receive(right)
        for kind, body in ((1, b'x'), (0x8001, b'x' * 257), (False, b'x')):
            with self.assertRaises(ValueError):
                encode(kind, body)
