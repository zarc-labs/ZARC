# SPDX-License-Identifier: Apache-2.0
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest

from engineering.simulation.protocol_admission import BindingProfile, BindingRegistry, BindingRequest
from engineering.simulation.protocol_runtime import BindingRuntime, options_for, PROVIDERS, size, request_size
from engineering.simulation.service_ipc import serve


def runtime():
    p = BindingProfile('unix-stream', 'zarc-fixture/1', 'host', ('client',),
                       ('discover', 'reset'), 512, 'local-fixture')
    return BindingRuntime(BindingRegistry((p,)))


def request(version='zarc-fixture/1', operations=('discover', 'reset'), budget=512):
    return BindingRequest('unix-stream', version, 'host', 'client', operations, budget)


class ProtocolRuntimeTests(unittest.TestCase):
    @unittest.skipIf(sys.platform == 'win32', 'AF_UNIX not available on Windows')
    def test_real_private_socket_lifecycle(self):
        with TemporaryDirectory() as root:
            path = str(Path(root) / 'service.sock')
            ready = Event()
            peer = Thread(target=serve, args=(path, ready, 3), daemon=True)
            peer.start()
            self.assertTrue(ready.wait(3))
            r = runtime()
            try:
                generation = r.open(request(), {'path': path})
                self.assertEqual(generation, 1)
                self.assertTrue(r.available)
                with self.assertRaises(ValueError):
                    r.request(generation + 1, 'discover')
                with self.assertRaises(ValueError):
                    r.request(generation, 'call', method='echo')
                with self.assertRaises(ValueError):
                    r.request(generation, 'discover', padding='x' * 513)
                with self.assertRaises(ValueError):
                    r.request(generation, 'discover', epoch=1)
                # Fits the old payload calculation but not the actual envelope.
                padding = 'x' * (512 - size(dict(wire=1, op='discover', epoch=1, padding='')))
                self.assertGreater(request_size('discover', 1, 'a' * 32, {'padding': padding}), 512)
                with self.assertRaises(ValueError):
                    r.request(generation, 'discover', padding=padding)
                self.assertTrue(r.available)
                self.assertEqual(r.request(generation, 'discover')['services'], [])
                self.assertEqual(r.request(generation, 'reset')['stamp']['epoch'], 2)
                self.assertFalse(r.available)
                with self.assertRaises(ValueError):
                    r.request(generation, 'discover')
            finally:
                r.close()
                peer.join(7)
            self.assertFalse(peer.is_alive())

    def test_refusal_before_provider_creation(self):
        r = runtime()
        for req in (request('unknown'), request(operations=('call',)), request(budget=513)):
            with self.assertRaises(ValueError):
                r.open(req, {'path': '/does-not-exist'})
            self.assertFalse(r.available)
        self.assertEqual(r.generation, 0)
        self.assertEqual(len(PROVIDERS), 9)

    def test_monotonic_provider_stamp(self):
        from unittest.mock import patch
        from engineering.simulation.service_ipc import IncarnationEndpoint

        endpoint = IncarnationEndpoint()
        class Peer:
            def __init__(self, path):
                self.epoch = None
                self.incarnation = None
                self.closed = False
            def reconnect(self):
                result = endpoint.run(dict(wire=1, op='hello'))
                self.incarnation = result['incarnation']
                self.epoch = result['stamp']['epoch']
                return result
            def request(self, operation, **fields):
                return endpoint.run(dict(wire=1, op=operation, epoch=self.epoch,
                                         incarnation=self.incarnation, **fields))
            def close(self):
                self.closed = True
        key = ('unix-stream', 'zarc-fixture/1')
        r = runtime()
        with patch('engineering.simulation.protocol_runtime.PROVIDERS', {key: (Peer, ('path',))}), patch(
                'engineering.simulation.protocol_runtime.local_file', return_value='/fixture'):
            generation = r.open(request(), {'path': '/fixture'})
            endpoint.registry.tick = 10
            self.assertEqual(r.request(generation, 'discover')['stamp']['tick'], 10)
            endpoint.registry.tick = 9
            with self.assertRaises(ValueError):
                r.request(generation, 'discover')
            self.assertFalse(r.available)

    def test_exact_options_and_isolation(self):
        for key, options in (
            (('mqtt', 'mqtt-3.1.1+paho-2.1.0'), {'port': 1883, 'namespace': '#'}),
            (('dds', 'cyclonedds-11.0.1'), {'domain': 0, 'namespace': 'zarc_' + 'a' * 32}),
            (('grpc', 'grpcio-1.80.0'), {'port': 1, 'host': 'external'}),
            (('ros2', 'jazzy'), {'domain': 70, 'service': '/other'}),
            (('quic', 'aioquic-1.3.0'), {'port': 443, 'certificate': 'relative'}),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                options_for(key, options)

if __name__ == "__main__":
    unittest.main()
