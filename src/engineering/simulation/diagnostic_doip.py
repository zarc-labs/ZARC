# SPDX-License-Identifier: Apache-2.0
"""Bounded DoIP generic-header stream candidate for local synthetic fixtures."""
import struct
from time import monotonic_ns

HEADER = struct.Struct('!BBHI')
VERSION = 2
MAX_PAYLOAD = 256
# Selected fixture message types only. 0x0000 and 0x8003 shape a stream for local
# framing and are absent from enum zarc_doip_type, so the runtime rejects them on
# read; the declared alive-check pair 0x0007/0x0008 has no fixture path.
# tests/simulation/test_diagnostic_doip.py pins both directions of that split.
SIZES = {0x0000: (1, 1), 0x0001: (0, 0), 0x0004: (32, 33),
         0x0005: (7, 7), 0x0006: (9, 9), 0x8001: (5, MAX_PAYLOAD),
         0x8002: (5, MAX_PAYLOAD), 0x8003: (5, MAX_PAYLOAD)}


def validate(kind, length):
    if (type(kind) is not int or type(length) is not int
            or kind not in SIZES or not SIZES[kind][0] <= length <= SIZES[kind][1]):
        raise ValueError('unsupported DoIP payload type or length')


def encode(kind, data):
    if type(data) is not bytes:
        raise ValueError('payload type')
    validate(kind, len(data))
    return HEADER.pack(VERSION, VERSION ^ 255, kind, len(data)) + data


def read_exact(stream, size):
    result = bytearray()
    while len(result) < size:
        chunk = stream.recv(size - len(result))
        if not chunk:
            raise EOFError('DoIP stream closed')
        result.extend(chunk)
    return bytes(result)


def receive(stream):
    """Read exactly one message on a caller-owned, timeout-configured stream."""
    if stream.gettimeout() is None or stream.gettimeout() <= 0 or stream.gettimeout() > 2:
        raise ValueError('finite stream timeout required')
    # One wall-clock budget, not a refreshed timeout for each fragment.
    from time import monotonic
    original = stream.gettimeout()
    deadline = monotonic() + original

    class Bounded:
        def recv(self, size):
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError('DoIP receive deadline')
            stream.settimeout(remaining)
            return stream.recv(size)

    try:
        version, inverse, kind, length = HEADER.unpack(read_exact(Bounded(), HEADER.size))
        if version != VERSION or inverse != VERSION ^ 255:
            raise ValueError('DoIP version mismatch')
        validate(kind, length)
        return kind, read_exact(Bounded(), length)
    finally:
        stream.settimeout(original)


class Session:
    """One explicitly allocated synthetic route; no vehicle access or external listener."""

    def __init__(self, tester, entity, handler, *, idle_ms=5000, lifetime_ms=15000,
                 max_operations=32, clock=lambda: monotonic_ns() // 1000000):
        if (type(tester) is not int or type(entity) is not int
                or not 1 <= tester <= 0xfffe or not 1 <= entity <= 0xfffe
                or tester == entity or not callable(handler)):
            raise ValueError('route allocation')
        self.tester, self.entity, self.handler = tester, entity, handler
        if (type(idle_ms) is not int or type(lifetime_ms) is not int or
                not 0 < idle_ms <= lifetime_ms <= 60000 or
                type(max_operations) is not int or not 1 <= max_operations <= 64 or
                not callable(clock)):
            raise ValueError('invalid route budgets')
        now = clock()
        if type(now) is not int or now < 0:
            raise ValueError('invalid route clock')
        self._clock, self._last = clock, now
        self._idle, self._expiry = idle_ms, now + lifetime_ms
        self._limit, self._operations = max_operations, 0
        self.active = False
        self.closed = False

    def close(self):
        self.active = False
        self.closed = True

    def handle(self, kind, body, *, authorized):
        if self.closed:
            raise ValueError('closed route')
        now = self._clock()
        if (type(now) is not int or now < self._last or now >= self._expiry or
                now - self._last >= self._idle or self._operations >= self._limit):
            self.close()
            raise ValueError('route budget exhausted or clock invalid')
        if type(body) is not bytes:
            raise ValueError('payload type')
        validate(kind, len(body))
        if authorized is not True:
            self.close()
            raise ValueError('diagnostic route authority absent')
        if kind == 0x0005:
            source, activation = struct.unpack_from('!HB', body)
            if source != self.tester or activation != 0 or body[3:] != bytes(4):
                self.close()
                raise ValueError('activation outside allocated route')
            if self.active:
                self.close()
                raise ValueError('duplicate route activation')
            self._last = now
            self.active = True
            return (encode(0x0006, struct.pack('!HHB4x', self.tester, self.entity, 0x10)),)
        if kind != 0x8001 or not self.active:
            self.close()
            raise ValueError('diagnostic route inactive or unsupported')
        source, target = struct.unpack_from('!HH', body)
        if (source, target) != (self.tester, self.entity):
            self.close()
            raise ValueError('logical address outside allocated route')
        self._operations += 1
        self._last = now
        response = self.handler(body[4:])
        if type(response) is not bytes or not 1 <= len(response) <= MAX_PAYLOAD - 4:
            self.close()
            raise ValueError('handler response outside bounds')
        addresses = struct.pack('!HH', self.entity, self.tester)
        return (encode(0x8002, addresses + b'\x00'),
                encode(0x8001, addresses + response))

    def step(self, stream, *, authorized):
        """One exchange on an existing private stream; caller owns admission and I/O."""
        try:
            kind, body = receive(stream)
            for packet in self.handle(kind, body, authorized=authorized):
                stream.sendall(packet)
        except (ValueError, EOFError, OSError):
            self.close()
            raise


# Fixed synthetic identification, unrelated to any physical vehicle.
FIXTURE_VIN = b'ZARC0000000000000'
FIXTURE_ENTITY = 0x1000
FIXTURE_TESTER = 0x0e00
FIXTURE_DID = 0x1234
MAX_FIXTURE_CONNECTIONS = 8


class ConnectionGate:
    """Declared per-run connection bound for the synthetic DoIP fixture.

    This is a fixture resource bound only; production connection limits,
    vehicle-network policy and independent peer validation remain outside
    this candidate. ``admit`` bounds the connections admitted for service in
    one run; ``decline`` records a connection refused without DoIP service.
    """

    def __init__(self, max_connections):
        if type(max_connections) is not int or not 1 <= max_connections <= MAX_FIXTURE_CONNECTIONS:
            raise ValueError('invalid connection limit')
        self._limit = max_connections
        self._admitted = 0
        self.refused = 0

    def admit(self):
        if self._admitted >= self._limit:
            self.refused += 1
            return False
        self._admitted += 1
        return True

    def decline(self):
        self.refused += 1

    def status(self):
        return {'limit': self._limit, 'admitted': self._admitted, 'refused': self.refused}


def identification(data):
    """Selected UDP vehicle-identification request/response, no broadcast."""
    if data != encode(0x0001, b''):
        raise ValueError('unsupported vehicle identification request')
    body = FIXTURE_VIN + struct.pack('!H', FIXTURE_ENTITY) + b'ZARC01ZARCG1' + b'\x00'
    return encode(0x0004, body)


def read_only_session():
    from .diagnostic_uds import ReadOnlyUDS
    catalog = ReadOnlyUDS({FIXTURE_DID: bytes(range(64))})
    # Session.handle checks the out-of-band route authority before this callback.
    return Session(FIXTURE_TESTER, FIXTURE_ENTITY,
                   lambda request: catalog.exchange(request, authorized=True))


def serve_fixture(ready, *, authorized, max_connections=1, refuse_window_s=0.0):
    """One local UDP identification and one TCP connection; finite synthetic fixture.

    ``max_connections`` declares the per-run connection bound enforced through
    the fixture gate. ``refuse_window_s`` opens a bounded window after the
    service path completes during which further connections are accepted and
    closed without any DoIP service; the default zero preserves the original
    single-connection behavior.
    """
    import socket
    if type(authorized) is not bool:
        raise ValueError('explicit route authority required')
    gate = ConnectionGate(max_connections)
    if type(refuse_window_s) not in (int, float) or not 0 <= refuse_window_s <= 10:
        raise ValueError('invalid refusal window')
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as discovery, \
            socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        for sock in (discovery, listener):
            sock.bind(('127.0.0.1', 0))
            sock.settimeout(3)
        listener.listen(max_connections)
        ready.send((discovery.getsockname()[1], listener.getsockname()[1]))
        ready.close()
        data, address = discovery.recvfrom(HEADER.size + MAX_PAYLOAD + 1)
        if address[0] != '127.0.0.1':
            raise ValueError('local fixture peer required')
        discovery.sendto(identification(data), address)
        stream, address = listener.accept()
        with stream:
            if address[0] != '127.0.0.1':
                raise ValueError('local fixture peer required')
            if not gate.admit():
                raise ValueError('connection limit reached')
            stream.settimeout(2)
            session = read_only_session()
            try:
                # Activation plus three selected diagnostic operations.
                for _ in range(4):
                    session.step(stream, authorized=authorized)
            finally:
                session.close()
        # Bounded refusal window: peers arriving after the service path is
        # complete are declined and receive no DoIP service.
        if refuse_window_s:
            from time import monotonic
            deadline = monotonic() + refuse_window_s
            while True:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    break
                listener.settimeout(min(remaining, 1.0))
                try:
                    extra, _ = listener.accept()
                except (TimeoutError, OSError):
                    break
                with extra:
                    gate.decline()
