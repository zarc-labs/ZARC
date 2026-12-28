# SPDX-License-Identifier: Apache-2.0
"""Loopback REST/SSE and upstream WebSocket bindings for the service fixture."""
import asyncio
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.metadata import version
from urllib.parse import quote

from .service_ipc import IncarnationClient, IncarnationEndpoint, MAX_FRAME, decode, encode, integer, name


def route(method, path):
    parts = path.split('/')
    fixed = {('GET', '/v1/session'): 'hello', ('GET', '/v1/services'): 'discover',
             ('POST', '/v1/services'): 'register', ('POST', '/v1/clock/advance'): 'advance',
             ('POST', '/v1/session/reset'): 'reset'}
    if (method, path) in fixed:
        return fixed[method, path], {}, False
    if len(parts) == 4 and parts[:3] == ['', 'v1', 'services'] and method == 'DELETE':
        return 'unregister', {'service': name(parts[3])}, False
    if len(parts) in (5, 6) and parts[:3] == ['', 'v1', 'services'] and method == 'POST':
        service = name(parts[3])
        if parts[4:] == ['methods', 'echo']:
            return 'call', {'service': service, 'method': 'echo'}, False
        if parts[4:] == ['events']:
            return 'publish', {'service': service}, False
        if parts[4:] == ['subscriptions']:
            return 'subscribe', {'service': service}, False
    if len(parts) in (4, 5) and parts[:3] == ['', 'v1', 'subscriptions']:
        if not parts[3].isascii() or not parts[3].isdigit() or len(parts[3]) > 16:
            raise ValueError('invalid subscription')
        sub = integer(int(parts[3]), 1)
        if method == 'DELETE' and len(parts) == 4:
            return 'unsubscribe', {'subscription': sub}, False
        if method == 'POST' and parts[4:] == ['poll']:
            return 'poll', {'subscription': sub}, False
        if method == 'GET' and parts[4:] == ['events']:
            return 'poll', {'subscription': sub}, True
    raise LookupError('unknown route')


class ServiceHTTP(HTTPServer):
    def __init__(self, port=0):
        self.endpoint = IncarnationEndpoint()
        super().__init__(('127.0.0.1', port), Handler)

    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(2)
        return conn, address


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, result, status, sse=False):
        body = encode(result)[4:]
        if sse:
            body = b'event: observation\ndata: ' + body + b'\n\n'
        self.send_response(status)
        self.send_header('Content-Type', 'text/event-stream' if sse else 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def dispatch(self):
        try:
            if self.headers.get_all('Host') != [f'127.0.0.1:{self.server.server_port}']:
                raise ValueError('host')
            if self.headers.get_all('Transfer-Encoding'):
                raise ValueError('transfer encoding')
            op, fields, sse = route(self.command, self.path)
            lengths = self.headers.get_all('Content-Length', [])
            if self.command == 'POST':
                if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 4:
                    raise ValueError('content length')
                n = integer(int(lengths[0]), 1, MAX_FRAME)
                if self.headers.get_all('Content-Type') != ['application/json']:
                    raise ValueError('content type')
                raw = self.rfile.read(n)
                if len(raw) != n:
                    raise ValueError('truncated body')
                req = decode(raw)
            else:
                if lengths not in ([], ['0']):
                    raise ValueError('unexpected body')
                req = {}
            epochs = self.headers.get_all('X-ZARC-Epoch', [])
            epoch = None
            if epochs:
                if len(epochs) != 1 or not epochs[0].isascii() or not epochs[0].isdigit() or len(epochs[0]) > 16:
                    raise ValueError('epoch')
                epoch = integer(int(epochs[0]), 1)
            identities = self.headers.get_all('X-ZARC-Incarnation', [])
            if identities and (len(identities) != 1 or len(identities[0]) != 32
                    or any(ch not in '0123456789abcdef' for ch in identities[0])):
                raise ValueError('incarnation')
            identity = identities[0] if identities else None
            if set(req) & ({'wire', 'op', 'epoch', 'incarnation'} | set(fields)):
                raise ValueError('conflicting route field')
            result = self.server.endpoint.run({**req, **fields, 'wire': 1, 'op': op,
                                               'epoch': epoch, 'incarnation': identity})
            self.reply(result, 200 if result['ok'] else 400, sse and result['ok'])
        except LookupError:
            self.reply({**self.server.endpoint.refuse(), 'error': 'unknown route'}, 404)
        except (ValueError, UnicodeError, RecursionError):
            self.reply(self.server.endpoint.refuse(), 400)

    do_GET = do_POST = do_DELETE = dispatch


def serve_http(ready, stop, port=0):
    with ServiceHTTP(port) as server:
        server.timeout = 0.1
        ready.send(server.server_port)
        ready.close()
        for _ in range(1000):
            if stop.is_set():
                return
            server.handle_request()


class HTTPAdapter(IncarnationClient):
    def __init__(self, port):
        super().__init__()
        self.port = integer(port, 1, 65535)

    def _exchange(self, request):
        fields = dict(request)
        identity = fields.pop('incarnation')
        op, epoch = fields.pop('op'), fields.pop('epoch')
        fields.pop('wire')
        fixed = {'hello': ('GET', '/v1/session'), 'discover': ('GET', '/v1/services'),
                 'register': ('POST', '/v1/services'), 'advance': ('POST', '/v1/clock/advance'),
                 'reset': ('POST', '/v1/session/reset')}
        if op in fixed:
            method, path = fixed[op]
        elif op in ('unregister', 'call', 'publish', 'subscribe'):
            service = quote(name(fields.pop('service')), safe='')
            method, path = 'POST', f'/v1/services/{service}'
            if op == 'unregister':
                method = 'DELETE'
            elif op == 'call':
                if fields.pop('method') != 'echo':
                    raise ValueError('unknown method')
                path += '/methods/echo'
            else:
                path += '/events' if op == 'publish' else '/subscriptions'
        elif op in ('poll', 'unsubscribe'):
            sub = integer(fields.pop('subscription'), 1)
            method, path = ('POST', f'/v1/subscriptions/{sub}/poll') if op == 'poll' else ('DELETE', f'/v1/subscriptions/{sub}')
        else:
            raise ValueError('unknown operation')
        headers = {} if epoch is None else {'X-ZARC-Epoch': str(epoch)}
        if identity is not None:
            headers['X-ZARC-Incarnation'] = identity
        if method == 'POST':
            headers['Content-Type'] = 'application/json'
        elif fields:
            raise ValueError('unexpected fields')
        conn = HTTPConnection('127.0.0.1', self.port, timeout=3)
        try:
            conn.request(method, path, body=encode(fields)[4:] if method == 'POST' else None, headers=headers)
            response = conn.getresponse()
            lengths = response.headers.get_all("Content-Length", [])
            if (response.status not in (200, 400, 404)
                    or response.headers.get_all("Content-Type") != ["application/json"]
                    or response.headers.get_all("Transfer-Encoding")
                    or len(lengths) != 1 or not lengths[0].isascii()
                    or not lengths[0].isdigit() or len(lengths[0]) > 4):
                raise ValueError("HTTP: response framing, status or media type outside profile")
            length = integer(int(lengths[0]), 1, MAX_FRAME)
            raw = response.read(length)
            if len(raw) != length:
                raise ValueError("HTTP: truncated response")
            result = decode(raw)
            if type(result.get("ok")) is not bool or result["ok"] != (response.status == 200):
                raise ValueError("HTTP: application verdict disagrees with status")
            return result
        finally:
            conn.close()


def ws_dependencies():
    if version('websockets') != '16.0':
        raise RuntimeError('unverified optional WebSocket dependency')
    from websockets.asyncio.server import serve
    from websockets.sync.client import connect
    return serve, connect


WS_SUBPROTOCOL = 'zarc.service.fixture.v1'


def serve_ws(ready, stop, port=0, *, versioned=False):
    if type(versioned) is not bool:
        raise ValueError('WebSocket: versioned profile flag must be boolean')
    serve, _ = ws_dependencies()
    endpoint = IncarnationEndpoint()
    async def main():
        active = 0
        async def handler(ws):
            nonlocal active
            if active >= 4:
                await ws.close(code=1013)
                return
            active += 1
            try:
                request = await asyncio.wait_for(ws.recv(), 2)
                try:
                    if not isinstance(request, str):
                        raise ValueError('text required')
                    result = endpoint.run(decode(request.encode()))
                except (ValueError, UnicodeError, RecursionError):
                    result = endpoint.refuse()
                await asyncio.wait_for(ws.send(encode(result)[4:].decode()), 2)
            finally:
                active -= 1
        async with serve(handler, '127.0.0.1', port, max_size=MAX_FRAME, max_queue=1,
                         compression=None, open_timeout=2, close_timeout=1, ping_interval=None,
                         subprotocols=[WS_SUBPROTOCOL] if versioned else None) as server:
            ready.send(server.sockets[0].getsockname()[1])
            ready.close()
            for _ in range(600):
                if stop.is_set():
                    break
                await asyncio.sleep(0.05)
    asyncio.run(main())


class WebSocketAdapter(IncarnationClient):
    def __init__(self, port, *, versioned=False):
        super().__init__()
        self.port = integer(port, 1, 65535)
        if type(versioned) is not bool:
            raise ValueError('WebSocket: versioned profile flag must be boolean')
        self.versioned = versioned

    def _exchange(self, request):
        _, connect = ws_dependencies()
        with connect(f'ws://127.0.0.1:{self.port}', max_size=MAX_FRAME, max_queue=1,
                     compression=None, open_timeout=2, close_timeout=1, proxy=None,
                     subprotocols=[WS_SUBPROTOCOL] if self.versioned else None) as ws:
            if self.versioned and ws.subprotocol != WS_SUBPROTOCOL:
                raise ValueError('WebSocket: selected subprotocol not negotiated')
            ws.send(encode(request)[4:].decode())
            result = ws.recv(timeout=2)
            if not isinstance(result, str):
                raise ValueError('text required')
            return decode(result.encode())
