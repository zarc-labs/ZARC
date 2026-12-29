# SPDX-License-Identifier: Apache-2.0
from concurrent.futures import ThreadPoolExecutor
import json
import socket
import unittest

from engineering.simulation.communication_coap import (
    MAX_DATAGRAM, fixture_payload, fixture_server, read_fixture, read_response,
    request_bytes, response_bytes, serve_once,
)


class CoAPFixtureTests(unittest.TestCase):
    def test_wire_vector(self):
        # Independently constructed header/Uri-Path vector per RFC 7252 sections 3, 5.10.1.
        request = bytes.fromhex('41017d3431bb') + b'observation'
        self.assertEqual(request_bytes(0x7d34, b'1'), request)
        response = response_bytes(request)
        self.assertEqual(response[:9], bytes.fromhex('61457d3431c13220ff'))
        self.assertEqual(read_response(response, 0x7d34, b'1'), json.loads(fixture_payload()))

    def test_fixture_has_actual_session_observation(self):
        observation = json.loads(fixture_payload())
        self.assertFalse(observation['control_authority'])
        self.assertEqual(observation['source'], 'SYNTHETIC_FIXTURE')
        self.assertEqual(observation['observation']['payload'], '01')
        self.assertEqual(observation['observation']['received_tick'], 1)
        self.assertEqual(observation['observation']['clock'], 'SESSION_LOGICAL_TICK')

    def test_invalid_headers_and_size(self):
        for raw in (b'', b'\x49\x01\x00\x01', b'\x80\x01\x00\x01',
                    b'\x50\x01\x00\x01', b'\x40\x00\x00\x01', b'x' * (MAX_DATAGRAM + 1)):
            with self.subTest(raw=raw[:8]):
                self.assertIsNone(response_bytes(raw))

    def test_refusal_statuses(self):
        good = request_bytes(1, b'')
        for raw, code in ((good[:1] + b'\x02' + good[2:], 133),
                          (good[:4] + b'\xb1x', 132),
                          (good + b'\xffx', 128), (good + b'\xff', 128),
                          (good[:4] + b'\xf1x', 128),
                          (good[:4] + b'\xd0', 128),
                          (good + b'\x21x', 130),
                          (good + b'\x61\x00', 134),
                          (good + b'\x61\x32\x01\x32', 130)):
            with self.subTest(raw=raw):
                self.assertEqual(response_bytes(raw), bytes([0x60, code, 0, 1]))

    def test_acceptable_content_and_elective_option(self):
        request = request_bytes(7, b'12345678')
        for raw in (request, request + b'\x61\x32', request + b'\x10'):
            self.assertEqual(read_response(response_bytes(raw), 7, b'12345678'),
                             json.loads(fixture_payload()))

    def test_observation_subscription_is_refused_not_served(self):
        # `no observation subscription` is a claim about Observe (option 6), and 6 is even, so
        # the safe-option tolerance carries it: without a named denial the fixture answers a
        # subscription request with 2.05 Content. Option numbers accumulate, so a client puts
        # Observe ahead of Uri-Path (`0xbb` becomes `0x5b`, the delta 11 -> 5).
        request = request_bytes(3, b'')
        self.assertEqual(response_bytes(request)[1], 69)
        subscribe = request[:4] + b'\x60' + b'\x5b' + request[5:]
        self.assertEqual(response_bytes(subscribe), bytes([0x60, 130, 0, 3]))
        with self.assertRaises(ValueError):
            read_response(response_bytes(subscribe), 3, b'')

    def test_duplicate_read_is_idempotent(self):
        request = request_bytes(42, b'd')
        first = response_bytes(request)
        # The datagram owed to this request, transcribed rather than re-derived: 2.05 Content,
        # message id 42 (002a), one-byte token 'd' (64), then Content-Format 50 (c1 32),
        # Max-Age 0 (20) and the payload marker (ff).
        self.assertEqual(first[:9], bytes.fromhex('6145002a64c13220ff'))
        self.assertEqual(read_response(first, 42, b'd'), json.loads(fixture_payload()))
        # A duplicate read of the same datagram must reproduce the captured reply exactly; a
        # reply that grew a nonce, a counter or any other per-call state fails here.
        second = response_bytes(request)
        self.assertEqual(second, first)
        self.assertEqual(read_response(second, 42, b'd'), json.loads(fixture_payload()))

    def test_response_correlation_and_content_refusal(self):
        response = response_bytes(request_bytes(8, b't'))
        for raw, mid, token in ((response, 9, b't'), (response, 8, b'x'),
                                (response[:-1], 8, b't'), (response + b'x', 8, b't')):
            with self.subTest(mid=mid, token=token), self.assertRaises(ValueError):
                read_response(raw, mid, token)

    def test_real_udp_loopback_exchange(self):
        with fixture_server() as peer, ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(serve_once, peer)
            self.assertEqual(read_fixture(peer.getsockname()[1]), json.loads(fixture_payload()))
            self.assertTrue(future.result(timeout=2))

    def test_bad_datagram_then_recovery_on_same_server(self):
        with fixture_server() as peer, ThreadPoolExecutor(max_workers=1) as pool:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                client.sendto(b'x' * (MAX_DATAGRAM + 1), peer.getsockname())
                self.assertFalse(serve_once(peer))
            future = pool.submit(serve_once, peer)
            self.assertEqual(read_fixture(peer.getsockname()[1]), json.loads(fixture_payload()))
            self.assertTrue(future.result(timeout=2))

    def test_timeout_and_recovery(self):
        with fixture_server() as peer:
            with self.assertRaises(TimeoutError):
                read_fixture(peer.getsockname()[1], timeout=0.05)
        with fixture_server() as peer, ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(serve_once, peer)
            self.assertEqual(read_fixture(peer.getsockname()[1]), json.loads(fixture_payload()))
            self.assertTrue(future.result(timeout=2))

    def test_invalid_configuration(self):
        for port in (0, 65536, True, '5683'):
            with self.subTest(port=port), self.assertRaises(ValueError):
                read_fixture(port)
        for timeout in (0, 4, True, float('nan'), float('inf'), 10**400):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                with fixture_server(timeout):
                    self.fail('invalid timeout admitted')

    def test_many_bounded_exchanges(self):
        with fixture_server(timeout=3) as peer, ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(lambda: all(serve_once(peer) for _ in range(100)))
            for _ in range(100):
                self.assertEqual(read_fixture(peer.getsockname()[1]), json.loads(fixture_payload()))
            self.assertTrue(future.result(timeout=3))

if __name__ == "__main__":
    unittest.main()
