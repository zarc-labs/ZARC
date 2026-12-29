# SPDX-License-Identifier: Apache-2.0
import multiprocessing as mp
import socket
import struct
import time
import unittest
from engineering.simulation.service_someip import endpoint, parse, parse_sd, MAX_PACKET


# Independent peer encoding/decoding: no use of provider packet constructors.
def wire(service, member, session, major, typ, payload, client=0):
    return struct.pack('>III4B', (service << 16) | member, len(payload) + 8,
                       (client << 16) | session, 1, major, typ, 0) + payload


def sd(typ, ttl, last, port=None):
    option = bytes.fromhex('000904007f0000010011') + struct.pack('>H', port) if port else b''
    entry = bytes([typ, 0, 0, 16 if port else 0]) + bytes.fromhex('1234000101') + ttl.to_bytes(3, 'big') + last.to_bytes(4, 'big')
    return wire(65535, 33024, 1, 1, 2, bytes.fromhex('c000000000000010') + entry + len(option).to_bytes(4, 'big') + option)


class SomeIP(unittest.TestCase):
    # TIMING-DEPENDENT: the endpoint runs in a spawned process, so no in-test fake
    # clock reaches it, and SOME/IP subscription/TTL expiry is itself a wall-clock
    # protocol semantic. The 1.15 s wait below proves a ttl=1 subscription expires;
    # it is the thing under test, not a synchronization shortcut.
    def test_wire_lifecycle(self):
        ctx = mp.get_context('spawn')
        ready, send = ctx.Pipe(False)
        stop = ctx.Event()
        proc = ctx.Process(target=endpoint, args=(send, stop))
        proc.start()
        send.close()
        try:
            self.assertTrue(ready.poll(5))
            sdport, rpcport = ready.recv()
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
                peer.bind(('127.0.0.1', 0))
                peer.settimeout(2)
                discovery, service = ('127.0.0.1', sdport), ('127.0.0.1', rpcport)
                peer.sendto(sd(0, 1, 0xffffffff), discovery)
                offer, addr = peer.recvfrom(256)
                self.assertEqual(addr, discovery)
                self.assertEqual(offer[0:4], bytes.fromhex('ffff8100'))
                self.assertEqual(offer[24:40], bytes.fromhex('01000010123400010100000100000002'))
                self.assertEqual(int.from_bytes(offer[-2:], 'big'), rpcport)
                peer.sendto(sd(6, 1, 1, peer.getsockname()[1]), discovery)
                ack, addr = peer.recvfrom(256)
                self.assertEqual(addr, discovery)
                self.assertEqual(ack[24:40], bytes.fromhex('07000000123400010100000100000001'))
                request = wire(0x1234, 1, 4, 1, 0, b'\0\0\0\x2a', 77)
                peer.sendto(request, service)
                frames = [peer.recvfrom(256) for _ in range(2)]
                self.assertEqual({addr for _, addr in frames}, {service})
                by_type = {p[14]: p for p, _ in frames}
                self.assertEqual(by_type[128], request[:14] + b'\x80\0' + request[16:])
                from engineering.simulation.service_someip import correlate_response
                self.assertEqual(correlate_response(request, by_type[128]), {'ok': True, 'payload': request[16:]})
                self.assertEqual(by_type[2][:4], bytes.fromhex('12348001'))
                self.assertEqual(by_type[2][16:], request[16:])
                peer.sendto(wire(0x1234, 1, 5, 2, 0, b'\0'*4, 77), service)
                err, _ = peer.recvfrom(256)
                self.assertEqual(err[14:], b'\x81\x06')  # RESPONSE, E_WRONG_INTERFACE_VERSION
                self.assertEqual(correlate_response(wire(0x1234, 1, 5, 2, 0, b'\0' * 4, 77), err),
                                 {'ok': False, 'error': 'WRONG_INTERFACE_VERSION'})
                time.sleep(1.15)
                peer.sendto(request, service)
                self.assertEqual(peer.recvfrom(256)[0][14], 128)
                peer.settimeout(.2)
                with self.assertRaises(TimeoutError):
                    peer.recvfrom(256)
                peer.settimeout(2)
                peer.sendto(sd(6, 1, 1, peer.getsockname()[1]), discovery)
                self.assertEqual(peer.recvfrom(256)[0][24], 7)
                peer.sendto(sd(6, 0, 1, peer.getsockname()[1]), discovery)
                # Separate sockets may reorder; wait for stop processing.
                # TIMING-DEPENDENT: the unsubscribe travels on a different socket than
                # the requests it must precede, and the endpoint is another process, so
                # there is no event to await; the pause is the quiet-period the protocol
                # ordering demands.
                time.sleep(.1)
                peer.sendto(request, service)
                self.assertEqual(peer.recvfrom(256)[0][14], 128)
                peer.settimeout(.2)
                with self.assertRaises(TimeoutError):
                    peer.recvfrom(256)
                peer.sendto(b'x' * (MAX_PACKET + 1), service)
                peer.sendto(request, service)
                self.assertEqual(peer.recvfrom(256)[0][14], 128)
        finally:
            ready.close()
            stop.set()
            proc.join(5)
            if proc.is_alive():
                proc.terminate()
                proc.join(3)
        self.assertEqual(proc.exitcode, 0)

    def test_response_identity_and_error_vectors(self):
        from engineering.simulation.service_someip import correlate_response
        q = wire(0x1234, 1, 4, 1, 0, b'1234', 77)
        good = wire(0x1234, 1, 4, 1, 128, b'1234', 77)
        self.assertTrue(correlate_response(q, good)['ok'])
        for bad in (wire(0x1234, 1, 5, 1, 128, b'1234', 77),
                    wire(0x1234, 1, 4, 1, 128, b'5678', 77),
                    wire(0x1234, 1, 4, 1, 128, b'1234', 78)):
            with self.assertRaises(ValueError):
                correlate_response(q, bad)
        wrong = wire(0x1234, 1, 4, 2, 0, b'1234', 77)
        right = wire(0x1234, 1, 4, 1, 0, b'123', 77)
        error = wire(0x1234, 1, 4, 1, 129, b'', 77)
        # Byte 15 is the ReturnCode: 0x06 is E_WRONG_INTERFACE_VERSION, 0x07 is E_MALFORMED_MESSAGE.
        self.assertEqual(correlate_response(wrong, error[:15] + bytes([6]))['error'],
                         'WRONG_INTERFACE_VERSION')
        self.assertEqual(correlate_response(right, error[:15] + bytes([7]))['error'],
                         'MALFORMED_MESSAGE')
        # The codes those two labels used to carry, and each code on the request it does not
        # belong to: 0x08 is E_WRONG_MESSAGE_TYPE and 0x09 is unassigned in the table.
        for request, code in ((wrong, 7), (wrong, 8), (wrong, 9), (right, 6), (right, 8), (right, 9)):
            with self.subTest(code=code), self.assertRaises(ValueError):
                correlate_response(request, error[:15] + bytes([code]))

    def test_decoder_refuses_invalid_size_and_options(self):
        for data in (b'', b'x' * (MAX_PACKET + 1), wire(1, 1, 0, 1, 0, b'')):
            with self.assertRaises(ValueError):
                parse(data)
        valid = sd(6, 1, 1, 30000)
        self.assertEqual(parse_sd(valid)[1:], (6, 1, 1, 30000))
        invalid = valid[:-4] + bytes.fromhex('00060001')
        with self.assertRaises(ValueError):
            parse_sd(invalid)


if __name__ == '__main__':
    unittest.main()
