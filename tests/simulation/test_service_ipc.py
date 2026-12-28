# SPDX-License-Identifier: Apache-2.0
import abc
import multiprocessing as mp
from importlib.metadata import PackageNotFoundError
from pathlib import Path
import socket
import struct
import tempfile
import unittest
from engineering.simulation.service_ipc import Client, LocalAdapter, serve, MAX_EVENTS, MAX_SUBSCRIPTIONS, MAX_FRAME, MAX_SERVICES, Registry, receive, GrpcAdapter, serve_grpc, grpc_dependencies


class RegistryOutstandingWorkTests(unittest.TestCase):
    """Registry-level outstanding-work reconciliation; no socket needed."""

    def test_outstanding_work_invalidated_after_restart(self):
        registry = Registry()
        registry.run(dict(wire=1, epoch=1, op='register', service='s0', major=1, minor=0))
        sub = registry.run(dict(wire=1, epoch=1, op='subscribe', service='s0', major=1, minor=0, ttl=5))['subscription']
        registry.run(dict(wire=1, epoch=1, op='publish', service='s0', major=1, minor=0, value=1))
        before = registry.outstanding_work()
        self.assertEqual(before['subscriptions'], 1)
        self.assertEqual(before['events'], 1)
        self.assertEqual(before['restarts'], 0)
        registry.run(dict(wire=1, epoch=1, op='reset'))
        after = registry.outstanding_work()
        self.assertEqual(after['restarts'], 1)
        self.assertEqual(after['subscriptions'], 0)
        self.assertEqual(after['events'], 0)
        self.assertEqual(after['services'], 0)
        # Pre-restart subscription is stale outstanding work, not mere expiry.
        with self.assertRaises(ValueError) as context:
            registry.run(dict(wire=1, epoch=2, op='poll', subscription=sub))
        self.assertIn('STALE_OUTSTANDING_WORK', str(context.exception))
        with self.assertRaises(ValueError) as context:
            registry.run(dict(wire=1, epoch=2, op='unsubscribe', subscription=sub))
        self.assertIn('STALE_OUTSTANDING_WORK', str(context.exception))
        # A fresh subscription in the new epoch is unaffected by the stale id.
        registry.run(dict(wire=1, epoch=2, op='register', service='s1', major=1, minor=0))
        fresh = registry.run(dict(wire=1, epoch=2, op='subscribe', service='s1', major=1, minor=0, ttl=5))['subscription']
        self.assertEqual(registry.run(dict(wire=1, epoch=2, op='poll', subscription=fresh))['events'], [])
        self.assertEqual(registry.outstanding_work()['subscriptions'], 1)


@unittest.skipUnless(hasattr(socket, 'AF_UNIX'), 'Unix sockets unavailable')
class ServiceIPC(unittest.TestCase):
    def test_registry_bounds(self):
        registry = Registry()
        for i in range(MAX_SERVICES):
            registry.run(dict(wire=1, epoch=1, op='register', service=f's{i}', major=1, minor=0))
        for service in ('s0', 'overflow'):
            with self.assertRaises(ValueError):
                registry.run(dict(wire=1, epoch=1, op='register', service=service, major=1, minor=0))
        self.assertEqual(len(registry.services), MAX_SERVICES)
        registry.run(dict(wire=1, epoch=1, op='advance', tick=5))
        with self.assertRaises(ValueError):
            registry.run(dict(wire=1, epoch=1, op='advance', tick=4))
        self.assertEqual(registry.tick, 5)

    def test_independent_process_service_lifecycle(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / 'service.sock')
            ctx = mp.get_context('spawn')
            ready = ctx.Event()
            server = ctx.Process(target=serve, args=(path, ready, 49))
            server.start()
            try:
                self.assertTrue(ready.wait(5))
                provider, consumer = LocalAdapter(path), LocalAdapter(path)
                self.assertTrue(provider.reconnect()['ok'])
                self.assertTrue(consumer.reconnect()['ok'])
                spec = dict(service='speed', major=1, minor=2)
                self.assertTrue(provider.request('register', **spec)['ok'])
                self.assertEqual(consumer.request('discover')['services'], [spec])
                self.assertFalse(consumer.request('call', **{**spec, 'major': 2}, method='echo', value=7)['ok'])
                self.assertEqual(consumer.request('call', **{**spec, 'minor': 1}, method='echo', value=7)['value'], 7)
                sub = consumer.request('subscribe', **spec, ttl=4)['subscription']
                self.assertTrue(provider.request('advance', tick=2)['ok'])
                for i in range(MAX_EVENTS + 1):
                    self.assertTrue(provider.request('publish', **spec, value=i)['ok'])
                poll = consumer.request('poll', subscription=sub)
                self.assertTrue(poll['gap'])
                self.assertEqual([e['value'] for e in poll['events']], list(range(1, MAX_EVENTS + 1)))
                self.assertEqual(poll['events'][-1]['stamp'], dict(domain='fixture-logical-tick', epoch=1, tick=2, sequence=9))
                self.assertTrue(provider.request('advance', tick=4)['ok'])
                self.assertFalse(consumer.request('poll', subscription=sub)['ok'])
                subs = [consumer.request('subscribe', **spec, ttl=5)['subscription'] for _ in range(MAX_SUBSCRIPTIONS)]
                self.assertFalse(consumer.request('subscribe', **spec, ttl=5)['ok'])
                self.assertTrue(consumer.request('unsubscribe', subscription=subs[0])['ok'])
                self.assertTrue(provider.request('unregister', service='speed')['ok'])
                self.assertFalse(consumer.request('poll', subscription=subs[1])['ok'])
                self.assertTrue(provider.request('reset')['ok'])
                self.assertFalse(consumer.request('discover')['ok'])
                self.assertEqual(consumer.reconnect()['stamp']['epoch'], 2)
                self.assertEqual(consumer.request('discover')['services'], [])
                self.assertFalse(consumer.request('advance', tick=-1)['ok'])
                # Independently encoded invalid wire frames, then a valid request.
                for raw in (struct.pack('!I', MAX_FRAME + 1), b'\x00\x00\x00\x0b{"wire": 2}'):
                    with socket.socket(socket.AF_UNIX) as peer:
                        peer.settimeout(3)
                        peer.connect(path)
                        peer.sendall(raw)
                        self.assertFalse(receive(peer)['ok'])
                # Explicitly exhaust the finite fixture request budget.
                for _ in range(2):
                    self.assertTrue(consumer.request('discover')['ok'])
                server.join(6)
                self.assertEqual(server.exitcode, 0)
            finally:
                if server.is_alive():
                    server.terminate()
                server.join(3)


    def test_process_restart_refuses_stale_epoch_one(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'service.sock'
            ctx = mp.get_context('spawn')
            client = LocalAdapter(str(path))
            def start(count):
                ready = ctx.Event()
                server = ctx.Process(target=serve, args=(str(path), ready, count))
                server.start()
                self.assertTrue(ready.wait(5))
                return server
            old = start(1)
            new = None
            try:
                first = client.reconnect()['incarnation']
                old.join(6)
                self.assertEqual(old.exitcode, 0)
                path.unlink()
                new = start(4)
                self.assertFalse(client.request('reset')['ok'])
                self.assertIsNone(client.epoch)
                with self.assertRaises(RuntimeError):
                    client.request('discover')
                self.assertNotEqual(client.reconnect()['incarnation'], first)
                self.assertEqual(client.epoch, 1)
                self.assertEqual(client.request('discover')['services'], [])
                self.assertEqual(client.request('reset')['stamp']['epoch'], 2)
                new.join(6)
                self.assertEqual(new.exitcode, 0)
            finally:
                for server in (old, new):
                    if server is not None:
                        if server.is_alive():
                            server.terminate()
                        server.join(3)


class GrpcService(unittest.TestCase):
    def test_independent_grpc_endpoint(self):
        try:
            grpc_dependencies()
        except (ImportError, PackageNotFoundError, RuntimeError) as exc:
            self.skipTest(str(exc))
        ctx = mp.get_context('spawn')
        ready, send = ctx.Pipe(duplex=False)
        stop = ctx.Event()
        server = ctx.Process(target=serve_grpc, args=(send, stop))
        server.start()
        send.close()
        try:
            self.assertTrue(ready.poll(10))
            port = ready.recv()
            import json
            grpc, BytesValue = grpc_dependencies()
            with grpc.insecure_channel(f'127.0.0.1:{port}') as channel:
                # A separately serialized peer does not call ZARC encode/decode or adapter.
                exchange = channel.unary_unary(
                    '/zarc.communication.v1.ServiceFixture/Exchange',
                    request_serializer=BytesValue.SerializeToString,
                    response_deserializer=BytesValue.FromString)
                for wire, expected in ((2, False), (1, True)):
                    request = {'wire': wire, 'op': 'hello', 'epoch': None,
                               'incarnation': None}
                    response = exchange(BytesValue(value=json.dumps(request).encode()),
                                        timeout=3)
                    self.assertIs(json.loads(response.value)['ok'], expected)
            producer, consumer = GrpcAdapter(port), GrpcAdapter(port)
            producer.reconnect()
            consumer.reconnect()
            spec = dict(service='speed', major=1, minor=0)
            self.assertTrue(producer.request('register', **spec)['ok'])
            self.assertEqual(consumer.request('discover')['services'], [spec])
            self.assertEqual(consumer.request('call', **spec, method='echo', value=42)['value'], 42)
            sub = consumer.request('subscribe', **spec, ttl=3)['subscription']
            self.assertTrue(producer.request('advance', tick=2)['ok'])
            self.assertTrue(producer.request('publish', **spec, value=42)['ok'])
            event, = consumer.request('poll', subscription=sub)['events']
            self.assertEqual(event['value'], 42)
            self.assertEqual(event['stamp']['tick'], 2)
            self.assertTrue(producer.request('reset')['ok'])
            self.assertFalse(consumer.request('discover')['ok'])
            self.assertEqual(consumer.reconnect()['stamp']['epoch'], 2)
        finally:
            ready.close()
            stop.set()
            server.join(6)
            if server.is_alive():
                server.terminate()
                server.join(3)
        self.assertEqual(server.exitcode, 0)


class ClientAbstractBaseTests(unittest.TestCase):
    """The bare NotImplementedError must not leave Client directly instantiable."""

    def test_client_cannot_be_instantiated_without_exchange(self):
        self.assertTrue(issubclass(Client, abc.ABC))
        self.assertIn('exchange', Client.__abstractmethods__)
        with self.assertRaises(TypeError) as caught:
            Client()
        self.assertIn('abstract', str(caught.exception))
        self.assertIn('exchange', str(caught.exception))

    def test_transport_subclass_supplying_exchange_is_constructible(self):
        class StubClient(Client):
            def exchange(self, request):
                return {'ok': True, 'op': request['op'], 'seen': request}

        client = StubClient()
        self.assertIsNone(client.epoch)
        hello = client.request('hello')
        self.assertTrue(hello['ok'])
        self.assertEqual(hello['seen']['op'], 'hello')
        self.assertEqual(hello['seen']['wire'], 1)

    def test_incomplete_subclass_still_refuses_construction(self):
        class HalfClient(Client):
            def describe(self):
                return 'no exchange supplied'

        with self.assertRaises(TypeError):
            HalfClient()


class TcpInteroperability(unittest.TestCase):
    def test_raw_peer_and_service_lifecycle(self):
        import json
        from engineering.simulation.service_ipc import TCPAdapter, serve_tcp
        ctx = mp.get_context("spawn")
        ready, send = ctx.Pipe(duplex=False)
        stop = ctx.Event()
        process = ctx.Process(target=serve_tcp, args=(send, stop))
        process.start()
        send.close()
        try:
            self.assertTrue(ready.poll(10))
            port = ready.recv()
            # Independently assemble and parse the framed handshake.
            body = b'{"wire":1,"op":"hello","epoch":null,"incarnation":null}'
            with socket.create_connection(("127.0.0.1", port), timeout=3) as raw:
                raw.sendall(struct.pack("!I", len(body)) + body)
                reader = raw.makefile("rb")
                with reader:
                    length, = struct.unpack("!I", reader.read(4))
                    hello = json.loads(reader.read(length))
            self.assertTrue(hello["ok"])
            client = TCPAdapter(port)
            self.assertEqual(client.reconnect()["incarnation"], hello["incarnation"])
            spec = dict(service="speed", major=1, minor=0)
            self.assertTrue(client.request("register", **spec)["ok"])
            self.assertEqual(client.request("call", **spec, method="echo", value=7)["value"], 7)
            self.assertFalse(client.request("call", **{**spec, "major": 2},
                                            method="echo", value=7)["ok"])
            self.assertTrue(client.request("reset")["ok"])
            self.assertFalse(client.request("discover")["ok"])
            self.assertEqual(client.reconnect()["stamp"]["epoch"], 2)
        finally:
            ready.close()
            stop.set()
            process.join(6)
            if process.is_alive():
                process.terminate()
                process.join(3)
        self.assertEqual(process.exitcode, 0)


@unittest.skipUnless(hasattr(socket, 'AF_UNIX'), 'Unix sockets unavailable')
class UnixNamespaceTests(unittest.TestCase):
    def test_namespace_refusal_and_independent_peer(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'service.sock'
            public = Path(directory) / 'public'
            public.mkdir(mode=0o755)
            with self.assertRaises(ValueError):
                LocalAdapter(str(public / 'service.sock')).reconnect()
            path.write_text('not a socket')
            with self.assertRaises(ValueError):
                LocalAdapter(str(path)).reconnect()
            path.unlink()
            with socket.socket(socket.AF_UNIX) as raw:
                raw.bind(str(path))
                alias = Path(directory) / 'alias.sock'
                alias.symlink_to(path)
                with self.assertRaises(ValueError):
                    LocalAdapter(str(alias)).reconnect()
            path.unlink()
            ctx = mp.get_context('spawn')
            ready = ctx.Event()
            server = ctx.Process(target=serve, args=(str(path), ready, 1))
            server.start()
            try:
                self.assertTrue(ready.wait(5))
                with socket.socket(socket.AF_UNIX) as peer:
                    peer.settimeout(3)
                    peer.connect(str(path))
                    payload = json.dumps({'wire': 1, 'op': 'hello', 'epoch': None,
                                          'incarnation': None}).encode()
                    peer.sendall(struct.pack('!I', len(payload)) + payload)
                    with peer.makefile('rb') as reply:
                        size, = struct.unpack('!I', reply.read(4))
                        value = json.loads(reply.read(size))
                    self.assertIs(value['ok'], True)
                    self.assertEqual(value['stamp']['epoch'], 1)
                server.join(6)
                self.assertEqual(server.exitcode, 0)
            finally:
                if server.is_alive():
                    server.terminate()
                server.join(3)

class ZmqService(unittest.TestCase):
    def test_independent_req_rep_peer(self):
        import json
        import os
        from engineering.simulation.service_ipc import ZmqAdapter, serve_zmq, zmq_dependencies
        try:
            zmq = zmq_dependencies()
        except (ImportError, PackageNotFoundError, RuntimeError) as exc:
            if os.environ.get('ZARC_REQUIRE_ZEROMQ') == '1':
                self.fail(str(exc))
            self.skipTest(str(exc))
        ctx = mp.get_context('spawn')
        ready, send = ctx.Pipe(duplex=False)
        stop = ctx.Event()
        server = ctx.Process(target=serve_zmq, args=(send, stop))
        server.start()
        send.close()
        try:
            self.assertTrue(ready.poll(10))
            port = ready.recv()
            with zmq.Context() as context:
                with context.socket(zmq.REQ) as peer:
                    peer.setsockopt(zmq.LINGER, 0)
                    peer.setsockopt(zmq.RCVTIMEO, 3000)
                    peer.setsockopt(zmq.SNDTIMEO, 3000)
                    peer.connect(f'tcp://127.0.0.1:{port}')
                    for wire, expected in ((2, False), (1, True)):
                        peer.send(json.dumps({'wire': wire, 'op': 'hello', 'epoch': None,
                                              'incarnation': None}).encode())
                        self.assertIs(json.loads(peer.recv())['ok'], expected)
            producer, consumer = ZmqAdapter(port), ZmqAdapter(port)
            self.assertTrue(producer.reconnect()['ok'])
            self.assertTrue(consumer.reconnect()['ok'])
            spec = dict(service='speed', major=1, minor=0)
            self.assertTrue(producer.request('register', **spec)['ok'])
            self.assertEqual(consumer.request('discover')['services'], [spec])
            self.assertEqual(consumer.request('call', **spec, method='echo', value=42)['value'], 42)
            sub = consumer.request('subscribe', **spec, ttl=3)['subscription']
            producer.request('publish', **spec, value=42)
            self.assertEqual(consumer.request('poll', subscription=sub)['events'][0]['value'], 42)
            producer.request('reset')
            self.assertFalse(consumer.request('discover')['ok'])
            self.assertEqual(consumer.reconnect()['stamp']['epoch'], 2)
        finally:
            ready.close()
            stop.set()
            server.join(6)
            if server.is_alive():
                server.terminate()
                server.join(3)
        self.assertEqual(server.exitcode, 0)


if __name__ == '__main__':
    unittest.main()
