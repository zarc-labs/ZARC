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
from engineering.output_policy import Refusal, require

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
    require(0 < len(data) <= MAX_FRAME, "outgoing IPC frame", "encoded payload is outside the "
            "frame bound",
            expected="1 to " + str(MAX_FRAME) + " bytes of JSON, got " + str(len(data)))
    return struct.pack('!I', len(data)) + data


def receive(sock):
    deadline = monotonic() + 2
    def read(n):
        data = bytearray()
        while len(data) < n:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError("frame deadline: the peer delivered " + str(len(data)) + " of "
                                   + str(n) + " bytes inside 2 s; expected a local loopback peer "
                                   "that answers within the fixture's read window")
            sock.settimeout(remaining)
            part = sock.recv(n - len(data))
            if not part:
                raise EOFError("truncated frame: the peer closed the socket after " + str(len(data))
                               + " of " + str(n) + " bytes; expected the whole length-prefixed frame")
            data.extend(part)
        return bytes(data)
    n, = struct.unpack('!I', read(4))
    require(0 < n <= MAX_FRAME, "IPC frame length prefix", "declared payload size is outside the "
            "frame bound",
            expected="1 to " + str(MAX_FRAME) + " bytes; the prefix declared " + str(n))
    return decode(read(n))


def decode(data):
    require(0 < len(data) <= MAX_FRAME, "IPC frame payload", "payload is outside the frame bound",
            expected="1 to " + str(MAX_FRAME) + " bytes, got " + str(len(data)))
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise Refusal(
                    "IPC JSON object frame", "duplicate key " + repr(k),
                    expected="each member name once per object, so the peer must not repeat it; "
                             "the second value for " + repr(k) + " is " + repr(v))
            obj[k] = v
        return obj
    def reject_nonfinite(token):
        raise Refusal("IPC frame payload", "non-finite JSON constant",
                      expected="a finite number; " + repr(token) + " has no place in a frame, and "
                               "allow_nan is off on the encode side")

    value = json.loads(data, object_pairs_hook=unique, parse_constant=reject_nonfinite)
    require(type(value) is dict, "IPC frame payload", "the decoded value is not an object",
            expected="a JSON object, because every frame is a request or a result, got "
                     + type(value).__name__)
    return value


def integer(value, low=0, high=MAX_TICK):
    return require_bounded_integer(value, low, high, 'integer range')


def name(value):
    require(type(value) is str and 1 <= len(value) <= 48 and value.isascii()
            and all(c.isalnum() or c in '-_.' for c in value), "service name",
            "not an admitted identifier",
            expected="1 to 48 ASCII characters, alphanumeric with '-', '_' and '.' allowed, got "
                     + repr(value))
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
        require(integer(req.get('epoch'), 1) == self.epoch, "request@epoch", "stale epoch",
                expected="the provider's current epoch " + str(self.epoch) + ", got "
                         + repr(req.get('epoch')) + "; read the new stamp after a restart instead "
                         "of replaying the old one")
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
            require(service in self.services, "request@service", "no such service is registered",
                    expected="one of " + (", ".join(sorted(self.services)) or "none: the registry "
                            "is empty"))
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
                require(req.get('method') == 'echo', "request@method", "no such method",
                        expected="the only method this fixture offers, 'echo', got "
                                 + repr(req.get('method')))
                return {'value': integer(req.get('value')), 'stamp': self.stamp()}
            if op == 'subscribe':
                ttl = integer(req.get('ttl'), 1, 1000)
                expiry = integer(self.tick + ttl)
                require(len(self.subscriptions) < MAX_SUBSCRIPTIONS, "subscriptions",
                        "subscription capacity reached",
                        expected="fewer than " + str(MAX_SUBSCRIPTIONS) + " live subscriptions; "
                                 + str(len(self.subscriptions)) + " are open, so unsubscribe or let "
                                 "the expired ones age out first")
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
                    raise Refusal("request@subscription", "STALE_OUTSTANDING_WORK: the provider "
                                  "epoch advanced and dropped this subscription",
                                  expected="a live subscription id; re-subscribe against the new "
                                           "epoch, got " + repr(sub))
                raise Refusal("request@subscription", "no such subscription",
                              expected="one of the " + str(len(self.subscriptions))
                                       + " live subscription ids, got " + repr(sub))
            service, cursor, expiry = self.subscriptions[sub]
            if op == 'unsubscribe':
                del self.subscriptions[sub]
            else:
                gap = bool(self.events and cursor < self.events[0]['stamp']['sequence'] - 1)
                events = [e for e in self.events if e['service'] == service and e['stamp']['sequence'] > cursor]
                self.subscriptions[sub] = (service, self.sequence, expiry)
                return {'events': events, 'gap': gap, 'stamp': self.stamp()}
        else:
            raise Refusal("request@op", "unknown operation",
                          expected="one of hello, advance, reset, unregister, discover, call, "
                                   "subscribe, poll or unsubscribe, got " + repr(op))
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


def _private_unix_path(path, *, existing):
    """Require a private caller-owned local namespace and avoid symlink endpoints."""
    import os
    from pathlib import Path
    import stat

    path = Path(path)
    if not path.is_absolute():
        raise ValueError("Unix socket path must be absolute")
    parent = path.parent.lstat()
    if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid()
            or parent.st_mode & 0o077):
        raise ValueError("Unix socket directory must be private and caller-owned")
    if existing:
        target = path.lstat()
        if not stat.S_ISSOCK(target.st_mode) or target.st_uid != os.getuid():
            raise ValueError("Unix socket endpoint must be a caller-owned socket")
    elif path.exists() or path.is_symlink():
        raise ValueError("Unix socket endpoint already exists")
    return str(path)


def serve(path, ready, requests):
    """Finite private Unix-socket endpoint; caller owns private directory."""
    path = _private_unix_path(path, existing=False)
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
            raise RuntimeError("handshake refused on reconnect: the provider answered hello with "
                               "ok=" + repr(result.get('ok')) + "; expected a provider that accepts "
                               "hello before any other operation")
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
            raise RuntimeError("provider handshake required: no incarnation is bound to this client "
                               "and the request was op=" + repr(request.get('op')) + "; expected a "
                               "successful hello exchange first, so a restarted provider cannot be "
                               "confused with the one that was replaced")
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
                require(result.get('ok') is True, "exchange response@ok",
                        "handshake refused by the provider",
                        expected="ok=true from the hello exchange, got " + repr(result.get('ok'))
                                 + "; the provider identity stays unbound until it answers")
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
            conn.connect(_private_unix_path(self.path, existing=True))
            conn.sendall(encode(request))
            return receive(conn)


GRPC_METHOD = '/zarc.communication.v1.ServiceFixture/Exchange'


def grpc_dependencies():
    if version('grpcio') != '1.80.0' or version('protobuf') != '7.37.1':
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
            raise RuntimeError("loopback bind failed: add_insecure_port('127.0.0.1:0') returned "
                               + repr(port) + "; expected the server to choose an ephemeral "
                               "loopback port")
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
                ('grpc.max_receive_message_length', MAX_FRAME + 16),
                ('grpc.max_send_message_length', MAX_FRAME + 16),
                ('grpc.enable_http_proxy', 0))) as channel:
            call = channel.unary_unary(GRPC_METHOD,
                request_serializer=BytesValue.SerializeToString,
                response_deserializer=BytesValue.FromString)
            response = decode(call(BytesValue(value=encode(request)[4:]), timeout=3).value)
            if type(response.get('ok')) is not bool:
                raise ValueError('invalid gRPC fixture reply status')
            return response


def serve_tcp(ready, stop, port=0):
    """One bounded local TCP service endpoint; no external interface binding."""
    endpoint = IncarnationEndpoint()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", integer(port, 0, 65535)))
        listener.listen(4)
        listener.settimeout(0.1)
        ready.send(listener.getsockname()[1])
        ready.close()
        for _ in range(1000):
            if stop.is_set():
                return
            try:
                conn, address = listener.accept()
            except socket.timeout:
                continue
            with conn:
                if address[0] != "127.0.0.1":
                    continue
                try:
                    result = endpoint.run(receive(conn))
                except (ValueError, EOFError, UnicodeError, RecursionError, OSError):
                    result = endpoint.refuse()
                try:
                    conn.sendall(encode(result))
                except OSError:
                    pass


class TCPAdapter(IncarnationClient):
    """IPv4 loopback-only, one length-prefixed request per connection."""
    def __init__(self, port):
        super().__init__()
        self.port = integer(port, 1, 65535)

    def _exchange(self, request):
        with socket.create_connection(("127.0.0.1", self.port), timeout=3) as conn:
            conn.sendall(encode(request))
            return receive(conn)


def zmq_dependencies():
    """Only the explicitly provisioned ZeroMQ peer version is admitted."""
    if version('pyzmq') != '27.3.0':
        raise RuntimeError('unverified optional ZeroMQ dependency version')
    import zmq
    return zmq


def _zmq_socket(context, zmq, kind, timeout_ms):
    peer = context.socket(kind)
    peer.setsockopt(zmq.LINGER, 0)
    peer.setsockopt(zmq.SNDTIMEO, 3000)
    peer.setsockopt(zmq.RCVTIMEO, timeout_ms)
    peer.setsockopt(zmq.SNDHWM, 8)
    peer.setsockopt(zmq.RCVHWM, 8)
    peer.setsockopt(zmq.MAXMSGSIZE, MAX_FRAME)
    return peer


def serve_zmq(ready, stop):
    """Finite private-loopback REQ/REP service using one JSON object per message."""
    zmq = zmq_dependencies()
    endpoint = IncarnationEndpoint()
    with zmq.Context() as context:
        with _zmq_socket(context, zmq, zmq.REP, 200) as peer:
            port = peer.bind_to_random_port('tcp://127.0.0.1')
            ready.send(port)
            ready.close()
            deadline = monotonic() + 30
            for _ in range(1000):
                if stop.is_set() or monotonic() >= deadline:
                    break
                try:
                    raw = peer.recv()
                except zmq.Again:
                    continue
                # A multipart envelope is outside the profile; stop without mutation
                # rather than draining an unbounded sequence of frames.
                if peer.getsockopt(zmq.RCVMORE):
                    break
                try:
                    result = endpoint.run(decode(raw))
                except (ValueError, UnicodeError, RecursionError):
                    result = endpoint.refuse()
                peer.send(encode(result)[4:])


class ZmqAdapter(IncarnationClient):
    """Explicit loopback ZeroMQ REQ/REP; no implicit retry or remote trust."""
    def __init__(self, port):
        super().__init__()
        self.port = integer(port, 1, 65535)

    def _exchange(self, request):
        zmq = zmq_dependencies()
        with zmq.Context() as context:
            with _zmq_socket(context, zmq, zmq.REQ, 3000) as peer:
                peer.setsockopt(zmq.IMMEDIATE, 1)
                peer.connect(f'tcp://127.0.0.1:{self.port}')
                peer.send(encode(request)[4:])
                reply = peer.recv()
                if peer.getsockopt(zmq.RCVMORE):
                    raise ValueError('multipart reply outside ZeroMQ fixture profile')
                value = decode(reply)
                if type(value.get('ok')) is not bool:
                    raise ValueError('invalid ZeroMQ fixture status')
                return value
