# SPDX-License-Identifier: Apache-2.0
"""Local, trusted-host service fixture; proposed adapter, not a wire standard."""
import abc
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from importlib.metadata import version
import json
import socket
import struct
from time import monotonic
from typing import Protocol
from uuid import uuid4
from ._utilities import require_bounded_integer

MAX_FRAME = 8192
MAX_SERVICES = 8
MAX_SUBSCRIPTIONS = 16
MAX_EVENTS = 8
MAX_TICK = (1 << 53) - 1


@dataclass(frozen=True)
class Stamp:
    domain: str
    epoch: int
    tick: int
    sequence: int


class ServiceAdapter(Protocol):
    def request(self, operation: str, **fields) -> dict: ...


def encode(value):
    data = json.dumps(value, allow_nan=False, separators=(',', ':')).encode()
    if not 0 < len(data) <= MAX_FRAME:
        raise ValueError('frame size')
    return struct.pack('!I', len(data)) + data


def receive(sock):
    deadline = monotonic() + 2
    def read(n):
        data = bytearray()
        while len(data) < n:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError('frame deadline')
            sock.settimeout(remaining)
            part = sock.recv(n - len(data))
            if not part:
                raise EOFError('truncated frame')
            data.extend(part)
        return bytes(data)
    n, = struct.unpack('!I', read(4))
    if not 0 < n <= MAX_FRAME:
        raise ValueError('frame size')
    return decode(read(n))


def decode(data):
    if not 0 < len(data) <= MAX_FRAME:
        raise ValueError('frame size')
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError(
                    f"duplicate key {k!r} in an IPC JSON object frame; the protocol expects each "
                    f"member name once per object, so the peer must not repeat it")
            obj[k] = v
        return obj
    value = json.loads(data, object_pairs_hook=unique,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite')))
    if type(value) is not dict:
        raise ValueError('object required')
    return value


def integer(value, low=0, high=MAX_TICK):
    return require_bounded_integer(value, low, high, 'integer range')


def name(value):
    if type(value) is not str or not 1 <= len(value) <= 48 or not value.isascii() or not all(c.isalnum() or c in '-_.' for c in value):
        raise ValueError('identifier')
    return value


class Registry:
    """Single-threaded, explicit logical time; no wall-clock time inference."""
    def __init__(self):
        self.epoch, self.tick, self.sequence = 1, 0, 0
        self.services = {}
        self.subscriptions = {}
        self.events = deque(maxlen=MAX_EVENTS)
        self.next_sub = 1
        self.restarts = 0
        # Subscription identities invalidated by a restart; completing them is
        # stale outstanding work, not an ordinary expiry.
        self._stale_subscriptions = set()

    def stamp(self):
        return vars(Stamp('fixture-logical-tick', self.epoch, self.tick, self.sequence))

    def outstanding_work(self):
        """Detached view of the work outstanding in the current epoch."""
        return {"epoch": self.epoch, "restarts": self.restarts,
                "services": len(self.services), "subscriptions": len(self.subscriptions),
                "events": len(self.events), "sequence": self.sequence}

    def run(self, req):
        integer(req.get('wire'), 1, 1)
        op = req.get('op')
        if op == 'hello':
            return {'stamp': self.stamp(), 'qos': 'bounded-replay-detect-gap'}
        if integer(req.get('epoch'), 1) != self.epoch:
            raise ValueError('stale epoch')
        if op == 'advance':
            self.tick = integer(req.get('tick'), self.tick)
            self.subscriptions = {k: v for k, v in self.subscriptions.items() if v[2] > self.tick}
        elif op == 'reset':
            self.epoch = integer(self.epoch + 1, 1)
            self.tick = self.sequence = 0
            self._stale_subscriptions.update(self.subscriptions)
            self.services.clear()
            self.subscriptions.clear()
            self.events.clear()
            self.next_sub = 1
            self.restarts += 1
        elif op == 'register':
            service = name(req.get('service'))
            major, minor = integer(req.get('major'), 1, 255), integer(req.get('minor'), 0, 255)
            if service in self.services or len(self.services) >= MAX_SERVICES:
                raise ValueError('registry full or duplicate')
            self.services[service] = (major, minor)
        elif op == 'unregister':
            service = name(req.get('service'))
            if service not in self.services:
                raise ValueError('unknown service')
            del self.services[service]
            self.subscriptions = {k: v for k, v in self.subscriptions.items() if v[0] != service}
        elif op == 'discover':
            return {'services': [{'service': k, 'major': v[0], 'minor': v[1]} for k, v in sorted(self.services.items())], 'stamp': self.stamp()}
        elif op == 'outstanding':
            return {'outstanding': self.outstanding_work(), 'stamp': self.stamp()}
        elif op in ('call', 'subscribe', 'publish'):
            service = name(req.get('service'))
            version = (integer(req.get('major'), 1, 255), integer(req.get('minor'), 0, 255))
            actual = self.services.get(service)
            if actual is None or actual[0] != version[0] or actual[1] < version[1]:
                raise ValueError('service unavailable or incompatible')
            if op == 'call':
                if req.get('method') != 'echo':
                    raise ValueError('unknown method')
                return {'value': integer(req.get('value')), 'stamp': self.stamp()}
            if op == 'subscribe':
                ttl = integer(req.get('ttl'), 1, 1000)
                expiry = integer(self.tick + ttl)
                if len(self.subscriptions) >= MAX_SUBSCRIPTIONS:
                    raise ValueError('subscription capacity')
                sub = self.next_sub
                self.next_sub = integer(sub + 1, 1)
                self.subscriptions[sub] = (service, self.sequence, expiry)
                return {'subscription': sub, 'stamp': self.stamp()}
            value = integer(req.get('value'))
            self.sequence = integer(self.sequence + 1, 1)
            self.events.append({'service': service, 'value': value, 'stamp': self.stamp()})
        elif op in ('poll', 'unsubscribe'):
            sub = integer(req.get('subscription'), 1)
            if sub not in self.subscriptions:
                if sub in self._stale_subscriptions:
                    raise ValueError('STALE_OUTSTANDING_WORK')
                raise ValueError('unknown or expired subscription')
            service, cursor, expiry = self.subscriptions[sub]
            if op == 'unsubscribe':
                del self.subscriptions[sub]
            else:
                gap = bool(self.events and cursor < self.events[0]['stamp']['sequence'] - 1)
                events = [e for e in self.events if e['service'] == service and e['stamp']['sequence'] > cursor]
                self.subscriptions[sub] = (service, self.sequence, expiry)
                return {'events': events, 'gap': gap, 'stamp': self.stamp()}
        else:
            raise ValueError('unknown operation')
        return {'stamp': self.stamp()}


class IncarnationEndpoint:
    """Private fixture restart identity, not authentication or a durable replay cache."""
    def __init__(self):
        self.registry = Registry()
        self.incarnation = uuid4().hex

    def refuse(self):
        return {'ok': False, 'error': 'request refused', 'incarnation': self.incarnation}

    def run(self, request):
        if request.get('op') != 'hello' and request.get('incarnation') != self.incarnation:
            return self.refuse()
        try:
            return {'ok': True, **self.registry.run(request), 'incarnation': self.incarnation}
        except (ValueError, UnicodeError, RecursionError):
            return self.refuse()


def serve(path, ready, requests):
    """Finite private Unix-socket endpoint; caller owns private directory."""
    endpoint = IncarnationEndpoint()
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(path)
        listener.listen(4)
        listener.settimeout(5)
        ready.set()
        for _ in range(integer(requests, 1, 1000)):
            conn, _ = listener.accept()
            with conn:
                conn.settimeout(2)
                try:
                    result = endpoint.run(receive(conn))
                except (ValueError, EOFError, UnicodeError, RecursionError, OSError):
                    result = endpoint.refuse()
                try:
                    conn.sendall(encode(result))
                except OSError:
                    pass


class Client(abc.ABC):
    """Transport-independent request surface; a subclass supplies the exchange."""
    def __init__(self):
        self.epoch = None

    def request(self, operation, **fields):
        return self.exchange({**fields, 'wire': 1, 'op': operation, 'epoch': self.epoch})

    @abc.abstractmethod
    def exchange(self, request):
        """Deliver one encoded request to the provider and return its reply."""
        raise NotImplementedError('Client.exchange must be supplied by a transport subclass')

    def reconnect(self):
        result = self.request('hello')
        if not result.get('ok'):
            raise RuntimeError('handshake refused')
        self.epoch = result['stamp']['epoch']
        return result


class IncarnationClient(Client):
    """Refuse an old provider incarnation before mutation, without implicit retry."""
    def __init__(self):
        super().__init__()
        self.incarnation = None

    def exchange(self, request):
        hello = request.get('op') == 'hello'
        if not hello and self.incarnation is None:
            raise RuntimeError('provider handshake required')
        try:
            result = self._exchange({**request, 'incarnation': self.incarnation})
            incarnation = result.get('incarnation')
            if (type(incarnation) is not str or len(incarnation) != 32
                    or any(ch not in '0123456789abcdef' for ch in incarnation)):
                raise ValueError('missing or malformed provider incarnation')
            if not hello and incarnation != self.incarnation:
                self.incarnation = self.epoch = None
                if result.get('ok') is False:
                    return result
                raise RuntimeError('provider restarted; outcome unknown')
            if hello:
                if result.get('ok') is not True:
                    raise RuntimeError('handshake refused')
                self.incarnation = incarnation
            return result
        except BaseException:
            self.incarnation = self.epoch = None
            raise


class LocalAdapter(IncarnationClient):
    def __init__(self, path):
        super().__init__()
        self.path = path

    def _exchange(self, request):
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(3)
            conn.connect(self.path)
            conn.sendall(encode(request))
            return receive(conn)


GRPC_METHOD = '/zarc.communication.v1.ServiceFixture/Exchange'


def grpc_dependencies():
    if version('grpcio') != '1.80.0' or version('protobuf') != '7.37.0':
        raise RuntimeError('unverified optional dependency versions')
    import grpc
    from google.protobuf.wrappers_pb2 import BytesValue
    return grpc, BytesValue


def serve_grpc(ready, stop):
    """Independent actual gRPC process; fixture only, no production authority."""
    grpc, BytesValue = grpc_dependencies()
    endpoint = IncarnationEndpoint()
    options = (('grpc.max_receive_message_length', MAX_FRAME + 16),
               ('grpc.max_send_message_length', MAX_FRAME + 16))
    def exchange(request, context):
        try:
            result = endpoint.run(decode(request.value))
        except (ValueError, UnicodeError, RecursionError):
            result = endpoint.refuse()
        return BytesValue(value=encode(result)[4:])
    with ThreadPoolExecutor(max_workers=1) as pool:
        server = grpc.server(pool, maximum_concurrent_rpcs=1, options=options)
        handler = grpc.unary_unary_rpc_method_handler(exchange,
            request_deserializer=BytesValue.FromString,
            response_serializer=BytesValue.SerializeToString)
        server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(
            'zarc.communication.v1.ServiceFixture', {'Exchange': handler}),))
        port = server.add_insecure_port('127.0.0.1:0')
        if not port:
            raise RuntimeError('loopback bind failed')
        server.start()
        try:
            ready.send(port)
            stop.wait(30)
        finally:
            ready.close()
            server.stop(0).wait(5)


class GrpcAdapter(IncarnationClient):
    def __init__(self, port):
        super().__init__()
        self.port = integer(port, 1, 65535)

    def _exchange(self, request):
        grpc, BytesValue = grpc_dependencies()
        with grpc.insecure_channel(f'127.0.0.1:{self.port}', options=(
                ('grpc.max_receive_message_length', MAX_FRAME + 16),)) as channel:
            call = channel.unary_unary(GRPC_METHOD,
                request_serializer=BytesValue.SerializeToString,
                response_deserializer=BytesValue.FromString)
            return decode(call(BytesValue(value=encode(request)[4:]), timeout=3).value)
