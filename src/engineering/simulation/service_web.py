# SPDX-License-Identifier: MIT
"""Loopback REST/SSE and upstream WebSocket bindings for the service fixture."""
import asyncio
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.metadata import version
import json
from urllib.parse import quote

from .service_ipc import Client, Registry, MAX_FRAME, decode, encode, integer, name


def run(registry, request):
    try:
        return {'ok': True, **registry.run(request)}
    except (ValueError, UnicodeError, RecursionError):
        return {'ok': False, 'error': 'request refused'}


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
    def __init__(self):
        self.registry = Registry()
        super().__init__(('127.0.0.1', 0), Handler)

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
            if set(req) & ({'wire', 'op', 'epoch'} | set(fields)):
                raise ValueError('conflicting route field')
            result = run(self.server.registry, {**req, **fields, 'wire': 1, 'op': op, 'epoch': epoch})
            self.reply(result, 200 if result['ok'] else 400, sse and result['ok'])
        except LookupError:
            self.reply({'ok': False, 'error': 'unknown route'}, 404)
        except (ValueError, UnicodeError, RecursionError):
            self.reply({'ok': False, 'error': 'request refused'}, 400)

    do_GET = do_POST = do_DELETE = dispatch


def serve_http(ready, stop):
    with ServiceHTTP() as server:
        server.timeout = 0.1
        ready.send(server.server_port)
        ready.close()
        for _ in range(1000):
            if stop.is_set():
                return
            server.handle_request()


class HTTPAdapter(Client):
    def __init__(self, port):
        super().__init__()
        self.port = integer(port, 1, 65535)

    def exchange(self, request):
        fields = dict(request)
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
        if method == 'POST':
            headers['Content-Type'] = 'application/json'
        elif fields:
            raise ValueError('unexpected fields')
        conn = HTTPConnection('127.0.0.1', self.port, timeout=3)
        try:
            conn.request(method, path, body=encode(fields)[4:] if method == 'POST' else None, headers=headers)
            response = conn.getresponse()
            return decode(response.read(MAX_FRAME + 1))
        finally:
            conn.close()


def ws_dependencies():
    if version('websockets') != '16.0':
        raise RuntimeError('unverified optional WebSocket dependency')
    from websockets.asyncio.server import serve
    from websockets.sync.client import connect
    return serve, connect


def serve_ws(ready, stop):
    serve, _ = ws_dependencies()
    registry = Registry()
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
                    result = run(registry, decode(request.encode()))
                except (ValueError, UnicodeError, RecursionError):
                    result = {'ok': False, 'error': 'request refused'}
                await asyncio.wait_for(ws.send(encode(result)[4:].decode()), 2)
            finally:
                active -= 1
        async with serve(handler, '127.0.0.1', 0, max_size=MAX_FRAME, max_queue=1,
                         compression=None, open_timeout=2, close_timeout=1, ping_interval=None) as server:
            ready.send(server.sockets[0].getsockname()[1])
            ready.close()
            for _ in range(600):
                if stop.is_set():
                    break
                await asyncio.sleep(0.05)
    asyncio.run(main())


class WebSocketAdapter(Client):
    def __init__(self, port):
        super().__init__()
        self.port = integer(port, 1, 65535)

    def exchange(self, request):
        _, connect = ws_dependencies()
        with connect(f'ws://127.0.0.1:{self.port}', max_size=MAX_FRAME, max_queue=1,
                     compression=None, open_timeout=2, close_timeout=1, proxy=None) as ws:
            ws.send(encode(request)[4:].decode())
            result = ws.recv(timeout=2)
            if not isinstance(result, str):
                raise ValueError('text required')
            return decode(result.encode())
