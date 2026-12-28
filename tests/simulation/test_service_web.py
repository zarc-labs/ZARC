# SPDX-License-Identifier: Apache-2.0
from contextlib import contextmanager
from http.client import HTTPConnection
from importlib.metadata import PackageNotFoundError
import json
import multiprocessing as mp
import unittest
from engineering.simulation.service_web import HTTPAdapter, WebSocketAdapter, serve_http, serve_ws, ws_dependencies


@contextmanager
def endpoint(target, port=0):
    ctx = mp.get_context('spawn')
    ready, send = ctx.Pipe(duplex=False)
    stop = ctx.Event()
    proc = ctx.Process(target=target, args=(send, stop, port))
    proc.start()
    send.close()
    try:
        if not ready.poll(10):
            raise RuntimeError('endpoint not ready')
        yield ready.recv()
    finally:
        ready.close()
        stop.set()
        proc.join(6)
        if proc.is_alive():
            proc.terminate()
            proc.join(3)
        if proc.exitcode != 0:
            raise RuntimeError('endpoint did not stop cleanly')


class ServiceWeb(unittest.TestCase):
    def lifecycle(self, adapter, port):
        producer, consumer = adapter(port), adapter(port)
        producer.reconnect()
        consumer.reconnect()
        spec = dict(service='speed', major=1, minor=2)
        self.assertTrue(producer.request('register', **spec)['ok'])
        self.assertEqual(consumer.request('discover')['services'], [spec])
        self.assertFalse(consumer.request('call', **{**spec, 'major': 2}, method='echo', value=7)['ok'])
        self.assertEqual(consumer.request('call', **spec, method='echo', value=7)['value'], 7)
        sub = consumer.request('subscribe', **spec, ttl=4)['subscription']
        self.assertTrue(producer.request('advance', tick=2)['ok'])
        self.assertTrue(producer.request('publish', **spec, value=9)['ok'])
        event, = consumer.request('poll', subscription=sub)['events']
        self.assertEqual(event['stamp']['tick'], 2)
        self.assertEqual(event['value'], 9)
        self.assertTrue(consumer.request('unsubscribe', subscription=sub)['ok'])
        self.assertTrue(producer.request('unregister', service='speed')['ok'])
        self.assertTrue(producer.request('reset')['ok'])
        self.assertFalse(consumer.request('discover')['ok'])
        self.assertEqual(consumer.reconnect()['stamp']['epoch'], 2)

    def test_http_and_sse(self):
        with endpoint(serve_http) as port:
            self.lifecycle(HTTPAdapter, port)
            client = HTTPAdapter(port)
            client.reconnect()
            spec = dict(service='speed', major=1, minor=0)
            self.assertTrue(client.request('register', **spec)['ok'])
            sub = client.request('subscribe', **spec, ttl=3)['subscription']
            self.assertTrue(client.request('publish', **spec, value=17)['ok'])
            conn = HTTPConnection('127.0.0.1', port, timeout=3)
            try:
                conn.request('GET', f'/v1/subscriptions/{sub}/events', headers={'X-ZARC-Epoch': '2', 'X-ZARC-Incarnation': client.incarnation})
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader('Content-Type'), 'text/event-stream')
                raw = response.read().decode()
                self.assertTrue(raw.startswith('event: observation\ndata: '))
                event, = json.loads(raw.splitlines()[1][6:])['events']
                self.assertEqual(event['value'], 17)
                self.assertEqual(event['stamp']['epoch'], 2)
                conn.request('GET', '/v1/unknown')
                self.assertEqual(conn.getresponse().status, 404)
            finally:
                conn.close()

    def restart(self, target, adapter):
        with endpoint(target) as port:
            client = adapter(port)
            before = client.reconnect()['incarnation']
        with endpoint(target, port) as actual:
            self.assertEqual(port, actual)
            self.assertFalse(client.request('reset')['ok'])
            self.assertIsNone(client.epoch)
            with self.assertRaises(RuntimeError):
                client.request('discover')
            self.assertNotEqual(client.reconnect()['incarnation'], before)
            self.assertEqual(client.epoch, 1)
            self.assertEqual(client.request('reset')['stamp']['epoch'], 2)

    def test_http_restart(self):
        self.restart(serve_http, HTTPAdapter)

    def test_websocket(self):
        try:
            ws_dependencies()
        except (ImportError, PackageNotFoundError, RuntimeError) as exc:
            self.skipTest(str(exc))
        with endpoint(serve_ws) as port:
            self.lifecycle(WebSocketAdapter, port)
        self.restart(serve_ws, WebSocketAdapter)


class HttpResponseInteroperability(unittest.TestCase):
    def test_refuses_inconsistent_reference_peer(self):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from threading import Thread

        body = b'{"ok":true,"incarnation":"0123456789abcdef0123456789abcdef","stamp":{"epoch":1}}'

        class Peer(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(self.server.code)
                self.send_header("Content-Type", self.server.media)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        for code, media in ((500, "application/json"), (400, "application/json"),
                            (200, "text/plain")):
            with self.subTest(code=code, media=media), HTTPServer(("127.0.0.1", 0), Peer) as server:
                server.code, server.media = code, media
                server.timeout = 3
                worker = Thread(target=server.handle_request)
                worker.start()
                try:
                    client = HTTPAdapter(server.server_port)
                    with self.assertRaises(ValueError):
                        client.reconnect()
                    self.assertIsNone(client.incarnation)
                finally:
                    worker.join(4)
                self.assertFalse(worker.is_alive())


def serve_versioned_ws(ready, stop, port):
    serve_ws(ready, stop, port, versioned=True)


class VersionedWebSocketInteroperability(unittest.TestCase):
    def test_reference_peer_and_version_refusal(self):
        from engineering.simulation.service_web import WS_SUBPROTOCOL
        try:
            _, connect = ws_dependencies()
        except (ImportError, PackageNotFoundError, RuntimeError) as exc:
            self.skipTest(str(exc))
        from websockets.exceptions import InvalidHandshake
        with endpoint(serve_versioned_ws) as port:
            url = f"ws://127.0.0.1:{port}"
            with connect(url, subprotocols=[WS_SUBPROTOCOL], proxy=None, open_timeout=2) as raw:
                self.assertEqual(raw.subprotocol, WS_SUBPROTOCOL)
                raw.send('{"wire":1,"op":"hello","epoch":null,"incarnation":null}')
                hello = json.loads(raw.recv(timeout=2))
                self.assertTrue(hello["ok"])
            with self.assertRaises(InvalidHandshake):
                with connect(url, subprotocols=["other.fixture.v2"], proxy=None, open_timeout=2):
                    self.fail("unsupported protocol accepted")
            client = WebSocketAdapter(port, versioned=True)
            self.assertEqual(client.reconnect()["incarnation"], hello["incarnation"])
            self.assertEqual(client.request("discover")["services"], [])


if __name__ == '__main__':
    unittest.main()
