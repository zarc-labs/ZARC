# SPDX-License-Identifier: Apache-2.0
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import unittest
from uuid import uuid4
from engineering.simulation.service_native import (require, PINS, DDSAdapter, ZenohAdapter, QUICAdapter,
    serve_dds, serve_zenoh, serve_quic, apply)
from engineering.simulation.service_ipc import Registry, IncarnationEndpoint, encode


def port(kind):
    with socket.socket(socket.AF_INET, kind) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


@contextmanager
def endpoint(target, *args):
    ctx = mp.get_context('spawn')
    ready, stop = ctx.Event(), ctx.Event()
    process = ctx.Process(target=target, args=(*args, ready, stop))
    process.start()
    try:
        if not ready.wait(10):
            raise RuntimeError('native endpoint not ready')
        yield
    finally:
        stop.set()
        process.join(8)
        if process.is_alive():
            process.terminate()
            process.join(3)
        if process.exitcode != 0:
            raise RuntimeError('native endpoint failed')


class NativeService(unittest.TestCase):
    def dependency(self, package):
        """Decide skip or failure by whether the middleware is installed at all.

        `engineering.simulation.service_native.require` raises PackageNotFoundError when
        the distribution is absent and RuntimeError when it is installed at a version
        other than PINS. Only the first is an absent toolchain. The second used to be
        an environment variable's decision: with ZARC_REQUIRE_NATIVE unset -- which is
        every workflow in this repository, measured 2026-12-29 -- a present provider at
        the wrong version was reported as a skip and the discovery campaign read it as a
        green leg. A provider that is installed and cannot be used is a failure.
        """
        try:
            require(package)
        except PackageNotFoundError as exc:
            if os.environ.get('ZARC_REQUIRE_NATIVE') == '1':
                self.fail(str(exc))
            self.skipTest('probed importlib.metadata.version(%r): not installed, so the '
                          'native %s leg has no provider to drive' % (package, package))
        except RuntimeError as exc:
            self.fail('%s: %s is installed at a version other than the pinned %s, and a '
                      'present provider that cannot be used is a failure, not a skip'
                      % (exc, package, PINS[package]))

    def lifecycle(self, client):
        self.assertTrue(client.reconnect()['ok'])
        spec = dict(service='speed', major=1, minor=2)
        self.assertTrue(client.request('register', **spec)['ok'])
        self.assertEqual(client.request('discover')['services'], [spec])
        self.assertFalse(client.request('call', **{**spec, 'major': 2}, method='echo', value=7)['ok'])
        self.assertEqual(client.request('call', **spec, method='echo', value=7)['value'], 7)
        sub = client.request('subscribe', **spec, ttl=4)['subscription']
        self.assertTrue(client.request('advance', tick=2)['ok'])
        self.assertTrue(client.request('publish', **spec, value=9)['ok'])
        event, = client.request('poll', subscription=sub)['events']
        self.assertEqual((event['value'], event['stamp']['tick']), (9, 2))
        self.assertTrue(client.request('unsubscribe', subscription=sub)['ok'])
        self.assertTrue(client.request('unregister', service='speed')['ok'])
        self.assertTrue(client.request('reset')['ok'])
        self.assertFalse(client.request('discover')['ok'])
        self.assertEqual(client.reconnect()['stamp']['epoch'], 2)

    def test_dds(self):
        self.dependency('cyclonedds')
        domain = 70 + int(uuid4().hex[:2], 16) % 30
        namespace = 'zarc_' + uuid4().hex
        with endpoint(serve_dds, domain, namespace):
            self.lifecycle(DDSAdapter(domain, namespace))

    def test_zenoh(self):
        self.dependency('eclipse-zenoh')
        p, key = port(socket.SOCK_STREAM), 'zarc/service/' + uuid4().hex
        with endpoint(serve_zenoh, p, key):
            client = ZenohAdapter(p, key)
            try:
                self.lifecycle(client)
            finally:
                client.close()

    def test_quic(self):
        self.dependency('aioquic')
        openssl = shutil.which('openssl')
        if not openssl:
            self.skipTest("probed shutil.which('openssl') on PATH: absent, so the QUIC "
                          "fixture has no certificate generator")
        with tempfile.TemporaryDirectory() as root:
            cert, key = str(Path(root) / 'cert.pem'), str(Path(root) / 'key.pem')
            subprocess.run([openssl, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                '-days', '1', '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost',
                '-keyout', key, '-out', cert], check=True, capture_output=True, timeout=15)
            p = port(socket.SOCK_DGRAM)
            with endpoint(serve_quic, p, cert, key):
                self.lifecycle(QUICAdapter(p, cert))
                client = QUICAdapter(p, cert)
                first = client.reconnect()['incarnation']
            with endpoint(serve_quic, p, cert, key):
                # Both providers can use the same certificate; the incarnation
                # still distinguishes their service state.
                self.assertFalse(client.request('reset')['ok'])
                self.assertIsNone(client.epoch)
                self.assertNotEqual(client.reconnect()['incarnation'], first)
                self.assertEqual(client.epoch, 1)
                self.assertEqual(client.request('reset')['stamp']['epoch'], 2)

    def test_provider_identity_admission(self):
        a, b = IncarnationEndpoint(), IncarnationEndpoint()
        first = apply(a, b'{"wire":1,"op":"hello"}')
        self.assertNotEqual(a.incarnation, b.incarnation)
        request = encode(dict(wire=1, op='reset', epoch=1, incarnation=first['incarnation']))[4:]
        self.assertFalse(apply(b, request)['ok'])
        self.assertEqual(b.registry.epoch, 1)
        self.assertEqual(apply(a, request)['stamp']['epoch'], 2)

    def test_common_payload_refusal(self):
        registry = Registry()
        self.assertFalse(apply(registry, b'{"wire":2,"op":"reset","epoch":1}')['ok'])
        self.assertEqual(registry.epoch, 1)
        self.assertFalse(apply(registry, b'x' * 8193)['ok'])


class ZenohProfileInteroperability(unittest.TestCase):
    def test_allocated_identity_is_exact(self):
        from engineering.simulation.service_native import zenoh_key
        expected = "zarc/service/" + "a" * 32
        self.assertEqual(zenoh_key(expected), expected)
        for key in (None, "", "zarc/service/**", "zarc/service/" + "A" * 32,
                    expected + "/other"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                ZenohAdapter(7447, key)

    def test_ambiguous_and_misdirected_replies_refused(self):
        from types import SimpleNamespace
        from engineering.simulation.service_native import ZenohAdapter
        class Sample:
            def __init__(self, key):
                self.key_expr = key
                self.payload = SimpleNamespace(to_bytes=lambda: b'{"ok":true}')
        adapter = object.__new__(ZenohAdapter)
        adapter.key = "zarc/service/" + "a" * 32
        adapter.zenoh = SimpleNamespace(Sample=Sample)
        for samples in ([Sample("zarc/service/" + "b" * 32)],
                        [Sample(adapter.key), Sample(adapter.key)]):
            adapter.session = SimpleNamespace(get=lambda *args, **kwargs:
                                              [SimpleNamespace(result=x) for x in samples])
            with self.assertRaises(RuntimeError):
                adapter._exchange({"op": "hello"})


if __name__ == '__main__':
    unittest.main()
