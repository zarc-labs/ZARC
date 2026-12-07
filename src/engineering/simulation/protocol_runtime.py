# SPDX-License-Identifier: MIT
"""Explicit host service binding composition using existing real adapters.

Fixture-only host profile; not a new authorization source or native transport ICD.
All network adapters below use their existing local-only implementation.
"""
from pathlib import Path
import re
from types import MappingProxyType

from .protocol_admission import BindingRegistry, BindingRequest
from .service_ipc import LocalAdapter, GrpcAdapter, encode, integer
from .service_mqtt import MQTTAdapter
from .service_native import DDSAdapter, ZenohAdapter, QUICAdapter
from .service_ros import ROSAdapter
from .service_web import HTTPAdapter, WebSocketAdapter

# Versioned implementation selections, not claims of approved standard editions.
PROVIDERS = MappingProxyType({
    ('unix-stream', 'zarc-fixture/1'): (LocalAdapter, ('path',)),
    ('grpc', 'grpcio-1.80.0'): (GrpcAdapter, ('port',)),
    ('mqtt', 'mqtt-3.1.1+paho-2.1.0'): (MQTTAdapter, ('port', 'namespace')),
    ('dds', 'cyclonedds-11.0.1'): (DDSAdapter, ('domain', 'namespace')),
    ('ros2', 'jazzy'): (ROSAdapter, ('domain', 'service')),
    ('zenoh', 'eclipse-zenoh-1.6.2'): (ZenohAdapter, ('port', 'key')),
    ('quic', 'aioquic-1.3.0'): (QUICAdapter, ('port', 'certificate')),
    ('http', 'zarc-rest-fixture/1'): (HTTPAdapter, ('port',)),
    ('websocket', 'websockets-16.0'): (WebSocketAdapter, ('port',)),
})
OPERATIONS = frozenset(('register', 'unregister', 'discover', 'call', 'subscribe',
                       'publish', 'poll', 'unsubscribe', 'advance', 'reset'))


def local_file(value, *, socket=False):
    if type(value) is not str or not 1 <= len(value) <= 1024:
        raise ValueError('local path required')
    path = Path(value)
    if not path.is_absolute():
        raise ValueError('absolute local path required')
    path = path.resolve(strict=True)
    if socket:
        if not path.is_socket() or path.parent.stat().st_mode & 0o077:
            raise ValueError('private local socket required')
    elif not path.is_file():
        raise ValueError('local trust file required')
    return str(path)


def options_for(key, options):
    if key not in PROVIDERS or type(options) is not dict:
        raise ValueError('unsupported host provider or options')
    _, names = PROVIDERS[key]
    if set(options) != set(names):
        raise ValueError('provider options mismatch')
    values = dict(options)
    if 'port' in values:
        integer(values['port'], 1, 65535)
    if 'domain' in values:
        integer(values['domain'], 70, 99)  # dedicated local fixture allocation
    patterns = {
        'namespace': r'[0-9a-f]{32}' if key[0] == 'mqtt' else r'zarc_[0-9a-f]{32}',
        'service': r'/zarc_fixture_[0-9a-f]{32}',
        'key': r'zarc/service/[0-9a-f]{32}',
    }
    for field, pattern in patterns.items():
        if field in values and (type(values[field]) is not str
                                or re.fullmatch(pattern, values[field]) is None):
            raise ValueError('fixture namespace or service mismatch')
    if 'path' in values:
        values['path'] = local_file(values['path'], socket=True)
    if 'certificate' in values:
        values['certificate'] = local_file(values['certificate'])
    return values


def size(value):
    """Logical fixture JSON payload, excluding provider-specific wire overhead."""
    return len(encode(value)) - 4


def response_epoch(result):
    if type(result) is not dict or result.get('ok') is not True:
        raise ValueError('successful provider response required')
    stamp = result.get('stamp')
    if type(stamp) is not dict or stamp.get('domain') != 'fixture-logical-tick':
        raise ValueError('clock identity unavailable')
    integer(stamp.get('tick'))
    integer(stamp.get('sequence'))
    return integer(stamp.get('epoch'), 1)


class BindingRuntime:
    """Single owner; explicit open/close, no fallback and no implicit retry."""
    def __init__(self, registry):
        if type(registry) is not BindingRegistry:
            raise ValueError('binding registry required')
        self._registry = registry
        self._client = self._request = None
        self._generation = 0
        self._epoch = None

    @property
    def available(self):
        return self._client is not None

    @property
    def generation(self):
        return self._generation

    def close(self):
        client, self._client = self._client, None
        self._request = self._epoch = None
        if client is not None:
            cleanup = getattr(client, 'close', None)
            if callable(cleanup):
                cleanup()

    def open(self, request, options):
        if self.available:
            raise ValueError('close existing binding before opening another')
        if type(request) is not BindingRequest or request.placement != 'host' or request.role != 'client':
            raise ValueError('host client allocation required')
        self._registry.admit(request)
        if not set(request.operations) <= OPERATIONS:
            raise ValueError('unsupported fixture operation')
        key = (request.id, request.version)
        values = options_for(key, options)
        if size({'wire': 1, 'op': 'hello', 'epoch': None}) > request.max_message_bytes:
            raise ValueError('handshake exceeds selected budget')
        client = PROVIDERS[key][0](**values)
        self._client = client
        try:
            result = client.reconnect()
            epoch = response_epoch(result)
            if size(result) > request.max_message_bytes or client.epoch != epoch:
                raise ValueError('handshake budget or epoch mismatch')
        except BaseException:
            self.close()
            raise
        self._epoch, self._request = epoch, request
        self._generation += 1
        return self._generation

    def request(self, generation, operation, **fields):
        if not self.available or type(generation) is not int or generation != self._generation:
            raise ValueError('binding unavailable or stale generation')
        if (type(operation) is not str or operation not in self._request.operations
                or {'wire', 'epoch', 'op', 'incarnation'} & fields.keys()):
            raise ValueError('operation outside allocated contract')
        budget = self._request.max_message_bytes
        if size({**fields, 'wire': 1, 'op': operation, 'epoch': self._epoch}) > budget:
            raise ValueError('request exceeds selected logical payload budget')
        try:
            result = self._client.request(operation, **fields)
            if type(result) is not dict or type(result.get('ok')) is not bool or size(result) > budget:
                raise ValueError('invalid provider response or budget exceeded')
            if not result['ok']:
                # Refusal might indicate a stale provider epoch. No implicit retry.
                self.close()
                return result
            expected = self._epoch + (1 if operation == 'reset' else 0)
            if response_epoch(result) != expected:
                raise ValueError('provider epoch changed unexpectedly')
            if operation == 'reset':
                self.close()
            return result
        except BaseException:
            self.close()
            raise
