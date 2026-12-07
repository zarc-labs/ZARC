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


    def test_selected_private_route_exchange(self):
        from engineering.simulation.diagnostic_doip import Session

        def handler(request):
            self.assertEqual(request, b'\x22\x12\x34')
            return b'\x62\x12\x34ZARC'

        s = Session(0x0e00, 0x1000, handler)
        left, right = socket.socketpair()
        with left, right:
            for peer in (left, right):
                peer.settimeout(1)
            left.sendall(encode(0x0005, bytes.fromhex('0e000000000000')))
            s.step(right, authorized=True)
            self.assertEqual(receive(left), (0x0006, bytes.fromhex('0e0010001000000000')))
            left.sendall(encode(0x8001, bytes.fromhex('0e001000221234')))
            s.step(right, authorized=True)
            self.assertEqual(receive(left), (0x8002, bytes.fromhex('10000e0000')))
            self.assertEqual(receive(left), (0x8001, bytes.fromhex('10000e00621234') + b'ZARC'))
            s.close()
            self.assertFalse(s.active)

    def test_route_authority_and_inactive_refusal(self):
        from engineering.simulation.diagnostic_doip import Session
        activation = bytes.fromhex('0e000000000000')
        message = bytes.fromhex('0e001000221234')
        for kind, body, authorized in ((0x8001, message, True),
                                        (0x0005, activation, False),
                                        (0x0005, bytes.fromhex('0e010000000000'), True)):
            s = Session(0x0e00, 0x1000, lambda _: self.fail('unexpected handler'))
            with self.assertRaises(ValueError):
                s.handle(kind, body, authorized=authorized)
            self.assertTrue(s.closed)
            self.assertFalse(s.active)
