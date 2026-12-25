# SPDX-License-Identifier: Apache-2.0
import multiprocessing as mp
import socket
import struct
import time
import unittest

from engineering.simulation import service_someip
from engineering.simulation.service_someip import parse, parse_sd, MAX_PACKET
from tests.simulation.someip_child_clock import endpoint_on_virtual_clock


# Independent peer encoding/decoding: no use of provider packet constructors.
def wire(service, member, session, major, typ, payload, client=0):
    return struct.pack('>III4B', (service << 16) | member, len(payload) + 8,
                       (client << 16) | session, 1, major, typ, 0) + payload


def sd(typ, ttl, last, port=None):
    option = bytes.fromhex('000904007f0000010011') + struct.pack('>H', port) if port else b''
    entry = bytes([typ, 0, 0, 16 if port else 0]) + bytes.fromhex('1234000101') + ttl.to_bytes(3, 'big') + last.to_bytes(4, 'big')
    return wire(65535, 33024, 1, 1, 2, bytes.fromhex('c000000000000010') + entry + len(option).to_bytes(4, 'big') + option)


class SomeIP(unittest.TestCase):
    def test_wire_lifecycle(self):
        ctx = mp.get_context('spawn')
        ready, send = ctx.Pipe(False)
        stop = ctx.Event()
        # The TTL window is driven from here rather than waited out: `clock` is the child's whole
        # notion of time, so advancing it is the event that retires a subscription.
        clock = ctx.Value('d', 0.0)
        proc = ctx.Process(target=endpoint_on_virtual_clock, args=(send, stop, clock))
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
                self.assertEqual(by_type[2][:4], bytes.fromhex('12348001'))
                self.assertEqual(by_type[2][16:], request[16:])
                peer.sendto(wire(0x1234, 1, 5, 2, 0, b'\0'*4, 77), service)
                err, _ = peer.recvfrom(256)
                self.assertEqual(err[14:], b'\x81\x08')
                # TTL expiry, caused rather than waited for. The SubAck above granted one unit of
                # the child's clock; moving that clock two units past its origin retires the
                # subscription on the endpoint's next look, which is the same arithmetic the
                # 1.15 s sleep approximated. On a loaded runner the sleep could lose the race in
                # either direction; a clock step cannot.
                clock.value = 2.0
                peer.sendto(request, service)
                self.assertEqual(peer.recvfrom(256)[0][14], 128)
                peer.settimeout(.2)
                with self.assertRaises(TimeoutError):
                    peer.recvfrom(256)
                peer.settimeout(2)
                peer.sendto(sd(6, 1, 1, peer.getsockname()[1]), discovery)
                self.assertEqual(peer.recvfrom(256)[0][24], 7)
                peer.sendto(sd(6, 0, 1, peer.getsockname()[1]), discovery)
                # Ordering, handed off rather than gambled on. The unsubscribe and this
                # FindServices leave the same peer socket for the same endpoint discovery socket,
                # so the endpoint's single-threaded loop dequeues them in that order, and it only
                # answers the Find after it has popped the subscription. Receiving the Offer is
                # therefore proof the unsubscribe was processed -- the fact the removed 0.1 s
                # pause was asserting by probability.
                peer.sendto(sd(0, 1, 0xffffffff), discovery)
                offer, addr = peer.recvfrom(256)
                self.assertEqual(addr, discovery)
                self.assertEqual(offer[0:4], bytes.fromhex('ffff8100'))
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

    def test_the_ttl_window_is_read_from_the_monotonic_clock(self):
        # The 1.15 s wait this suite used to sit through demonstrated one thing about the real
        # world beyond the arithmetic: that expiry is computed from the module's monotonic source.
        # Identity says it directly, and reads no clock, so the fake-clock lifecycle above cannot
        # drift into a test of a clock the product never consults.
        self.assertIs(service_someip.monotonic, time.monotonic)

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
