# SPDX-License-Identifier: MIT
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest

from engineering.simulation.protocol_admission import BindingProfile, BindingRegistry, BindingRequest
from engineering.simulation.protocol_runtime import BindingRuntime, options_for, PROVIDERS
from engineering.simulation.service_ipc import serve


def runtime():
    p = BindingProfile('unix-stream', 'zarc-fixture/1', 'host', ('client',),
                       ('discover', 'reset'), 512, 'local-fixture')
    return BindingRuntime(BindingRegistry((p,)))


def request(version='zarc-fixture/1', operations=('discover', 'reset'), budget=512):
    return BindingRequest('unix-stream', version, 'host', 'client', operations, budget)


class ProtocolRuntimeTests(unittest.TestCase):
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
