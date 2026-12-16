# SPDX-License-Identifier: Apache-2.0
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


    def test_actual_loopback_udp_discovery_and_tcp_uds(self):
        import multiprocessing as mp
        import struct
        from engineering.simulation.diagnostic_doip import serve_fixture

        # Independently authored peer framing, no provider constructors or parser.
        def wire(kind, payload=b''):
            return struct.pack('>BBHI', 2, 253, kind, len(payload)) + payload

        def read(stream, length):
            result = bytearray()
            while len(result) < length:
                part = stream.recv(length - len(result))
                if not part:
                    raise EOFError('fixture stream closed')
                result.extend(part)
            return bytes(result)

        def reply(stream):
            version, inverse, kind, length = struct.unpack('>BBHI', read(stream, 8))
            self.assertEqual((version, inverse), (2, 253))
            self.assertLessEqual(length, 256)
            return kind, read(stream, length)

        ctx = mp.get_context('spawn')
        ready, send = ctx.Pipe(False)
        provider = ctx.Process(target=serve_fixture, args=(send,), kwargs={'authorized': True})
        provider.start()
        send.close()
        try:
            self.assertTrue(ready.poll(4))
            udp_port, tcp_port = ready.recv()
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as discovery:
                discovery.settimeout(2)
                discovery.sendto(wire(1), ('127.0.0.1', udp_port))
                response, peer = discovery.recvfrom(256)
                self.assertEqual(peer, ('127.0.0.1', udp_port))
                self.assertEqual(response, wire(4, b'ZARC0000000000000' +
                                                bytes.fromhex('1000') + b'ZARC01ZARCG1' + b'\x00'))
            with socket.create_connection(('127.0.0.1', tcp_port), timeout=2) as tester:
                tester.sendall(wire(5, bytes.fromhex('0e000000000000')))
                self.assertEqual(reply(tester), (6, bytes.fromhex('0e0010001000000000')))
                for request, expected in (
                    (bytes.fromhex('221234'), bytes.fromhex('621234') + bytes(range(64))),
                    (bytes.fromhex('220001'), bytes.fromhex('7f2231')),
                    (bytes.fromhex('2e'), bytes.fromhex('7f2e11')),
                ):
                    tester.sendall(wire(0x8001, bytes.fromhex('0e001000') + request))
                    self.assertEqual(reply(tester), (0x8002, bytes.fromhex('10000e0000')))
                    self.assertEqual(reply(tester), (0x8001, bytes.fromhex('10000e00') + expected))
            self.assertEqual(provider.exitcode if provider.exitcode is not None else
                             (provider.join(4) or provider.exitcode), 0)
        finally:
            ready.close()
            if provider.is_alive():
                provider.terminate()
                provider.join(3)

    def test_identification_rejects_other_requests(self):
        from engineering.simulation.diagnostic_doip import identification
        for request in (b'', encode(0, b'\x00'), encode(1, b'') + b'x'):
            with self.assertRaises(ValueError):
                identification(request)

if __name__ == "__main__":
    unittest.main()
