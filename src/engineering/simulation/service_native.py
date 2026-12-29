# SPDX-License-Identifier: Apache-2.0
"""Optional upstream middleware candidates; native execution must be verified."""
import asyncio
from dataclasses import dataclass
from importlib.metadata import version
import json
import ssl
from threading import Lock
from time import monotonic, sleep
from uuid import uuid4

from .service_ipc import IncarnationClient, IncarnationEndpoint, MAX_FRAME, decode, encode, integer

PINS = {'cyclonedds': '11.0.1', 'eclipse-zenoh': '1.6.2', 'aioquic': '1.3.0'}


def require(package):
    if version(package) != PINS[package]:
        raise RuntimeError('selected middleware version unavailable: ' + package)


def apply(registry, payload):
    # Retain the existing Registry helper for the ROS fixture until its
    # separately reviewed protocol update; native endpoints require identity.
    try:
        request = decode(payload)
        if isinstance(registry, IncarnationEndpoint):
            return registry.run(request)
        return {'ok': True, **registry.run(request)}
    except (ValueError, UnicodeError, RecursionError):
        if isinstance(registry, IncarnationEndpoint):
            return registry.refuse()
        return {'ok': False, 'error': 'request refused'}


# DDS uses native discovery, CDR serialization and reliable bounded history.
DDS_CONFIG = '''<CycloneDDS><Domain Id="any"><General><Interfaces>
<NetworkInterface name="lo"/></Interfaces><AllowMulticast>false</AllowMulticast>
</General><Discovery><ParticipantIndex>auto</ParticipantIndex><Peers>
<Peer Address="127.0.0.1"/></Peers></Discovery></Domain></CycloneDDS>'''


def dds_entities(domain, namespace, provider):
    require('cyclonedds')
    from cyclonedds.domain import Domain, DomainParticipant
    from cyclonedds.idl import IdlStruct
    from cyclonedds.idl.types import bounded_str
    from cyclonedds.pub import DataWriter
    from cyclonedds.sub import DataReader
    from cyclonedds.topic import Topic
    from cyclonedds.qos import Qos, Policy
    from cyclonedds.util import duration

    @dataclass
    class Exchange(IdlStruct, typename='ZarcServiceExchangeV1'):
        correlation: bounded_str[32]
        payload: bounded_str[MAX_FRAME]

    d = Domain(integer(domain, 0, 100), DDS_CONFIG)
    p = DomainParticipant(domain)
    request = Topic(p, namespace + '_request', Exchange)
    reply = Topic(p, namespace + '_reply', Exchange)
    qos = Qos(Policy.Reliability.Reliable(duration(seconds=1)),
              Policy.History.KeepLast(8), Policy.ResourceLimits(8, 1, 8))
    reader = DataReader(p, request if provider else reply, qos=qos)
    writer = DataWriter(p, reply if provider else request, qos=qos)
    return d, p, request, reply, reader, writer, Exchange


def dds_wait_writer(writer):
    deadline = monotonic() + 5
    while monotonic() < deadline:
        if writer.get_publication_matched_status().current_count > 0:
            return
        sleep(.02)
    raise TimeoutError('DDS discovery deadline')


def serve_dds(domain, namespace, ready, stop):
    entities = dds_entities(domain, namespace, True)
    reader, writer, message = entities[-3:]
    registry = IncarnationEndpoint()
    ready.set()
    deadline = monotonic() + 45
    for _ in range(1000):
        if stop.is_set() or monotonic() >= deadline:
            break
        for sample in reader.take(8):
            if not isinstance(sample, message):
                continue
            dds_wait_writer(writer)
            result = apply(registry, sample.payload.encode())
            writer.write(message(sample.correlation, encode(result)[4:].decode()))
        sleep(.02)


class DDSAdapter(IncarnationClient):
    def __init__(self, domain, namespace):
        super().__init__()
        self.entities = dds_entities(domain, namespace, False)

    def _exchange(self, request):
        reader, writer, message = self.entities[-3:]
        dds_wait_writer(writer)
        correlation = uuid4().hex
        writer.write(message(correlation, encode(request)[4:].decode()))
        deadline = monotonic() + 3
        while monotonic() < deadline:
            for sample in reader.take(8):
                if isinstance(sample, message) and sample.correlation == correlation:
                    return decode(sample.payload.encode())
            sleep(.02)
        raise TimeoutError('DDS response unknown; no automatic retry')


# Zenoh direct TCP peer/queryable; no public scouting or router required.
def zenoh_key(key):
    prefix = "zarc/service/"
    if (type(key) is not str or not key.startswith(prefix) or len(key) != len(prefix) + 32
            or any(c not in "0123456789abcdef" for c in key[len(prefix):])):
        raise ValueError("Zenoh: exact allocated fixture key required")
    return key


def zenoh_config(port, provider):
    port = integer(port, 1, 65535)
    if type(provider) is not bool:
        raise ValueError("Zenoh: provider flag must be boolean")
    require('eclipse-zenoh')
    import zenoh
    config = zenoh.Config()
    config.insert_json5('mode', '"peer"')
    config.insert_json5('scouting/multicast/enabled', 'false')
    config.insert_json5('scouting/gossip/enabled', 'false')
    config.insert_json5('listen/endpoints', json.dumps([f'tcp/127.0.0.1:{port}'] if provider else []))
    config.insert_json5('connect/endpoints', json.dumps([] if provider else [f'tcp/127.0.0.1:{port}']))
    return zenoh, config


def serve_zenoh(port, key, ready, stop):
    key = zenoh_key(key)
    zenoh, config = zenoh_config(port, True)
    registry = IncarnationEndpoint()
    guard = Lock()
    def handle(query):
        if not guard.acquire(blocking=False):
            result = {**registry.refuse(), 'error': 'busy'}
        else:
            try:
                result = apply(registry, query.payload.to_bytes() if query.payload is not None else b'')
            finally:
                guard.release()
        query.reply(key, encode(result)[4:])
    with zenoh.open(config) as session:
        queryable = session.declare_queryable(key, handle, complete=True)
        try:
            ready.set()
            stop.wait(45)
        finally:
            queryable.undeclare()


class ZenohAdapter(IncarnationClient):
    def __init__(self, port, key):
        super().__init__()
        self.key = zenoh_key(key)
        self.zenoh, config = zenoh_config(port, False)
        self.session = self.zenoh.open(config)

    def close(self):
        session, self.session = self.session, None
        self.epoch = self.incarnation = None
        if session is not None:
            session.close()

    def _exchange(self, request):
        if self.session is None:
            raise RuntimeError('self.session: Zenoh session closed; expected an open session, and '
                               'close() never reopens one, so build a new ZenohAdapter')
        replies = self.session.get(self.key, payload=encode(request)[4:], timeout=3.0)
        result = None
        for reply in replies:
            sample = reply.result
            if (not isinstance(sample, self.zenoh.Sample) or result is not None
                    or str(sample.key_expr) != self.key):
                raise RuntimeError('ambiguous or failed Zenoh query')
            result = decode(sample.payload.to_bytes())
        if result is None:
            raise TimeoutError('Zenoh response unknown; no automatic retry')
        return result


# QUIC uses actual TLS and stream transport, not a TCP substitute.
ALPN = ['zarc-service-fixture/1']


async def stream_read(reader):
    size = int.from_bytes(await reader.readexactly(4), 'big')
    if not 0 < size <= MAX_FRAME:
        raise ValueError('frame size')
    body = await reader.readexactly(size)
    if await reader.read(1):
        raise ValueError('unexpected trailing data')
    return body


def serve_quic(port, certificate, key, ready, stop):
    require('aioquic')
    from aioquic.asyncio import serve
    from aioquic.quic.configuration import QuicConfiguration
    registry = IncarnationEndpoint()
    async def main():
        tasks = set()
        config = QuicConfiguration(is_client=False, alpn_protocols=ALPN,
                                   idle_timeout=5, max_data=MAX_FRAME * 8,
                                   max_stream_data=MAX_FRAME + 4)
        config.load_cert_chain(certificate, key)
        async def handle(reader, writer):
            try:
                body = await asyncio.wait_for(stream_read(reader), 2)
                writer.write(encode(apply(registry, body)))
                writer.write_eof()
            except (ValueError, OSError, asyncio.IncompleteReadError, TimeoutError):
                writer.close()
        def stream(reader, writer):
            if len(tasks) >= 4:
                writer.close()
                return
            task = asyncio.create_task(handle(reader, writer))
            tasks.add(task)
            task.add_done_callback(tasks.discard)
        server = await serve('127.0.0.1', port, configuration=config, stream_handler=stream)
        try:
            ready.set()
            for _ in range(900):
                if stop.is_set():
                    break
                await asyncio.sleep(.05)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            server.close()
    asyncio.run(main())


class QUICAdapter(IncarnationClient):
    def __init__(self, port, certificate):
        super().__init__()
        self.port = integer(port, 1, 65535)
        self.certificate = certificate

    def _exchange(self, request):
        require('aioquic')
        from aioquic.asyncio import connect
        from aioquic.quic.configuration import QuicConfiguration
        async def run():
            config = QuicConfiguration(is_client=True, alpn_protocols=ALPN,
                                       idle_timeout=5, server_name='localhost',
                                       verify_mode=ssl.CERT_REQUIRED,
                                       max_data=MAX_FRAME * 8, max_stream_data=MAX_FRAME + 4)
            config.load_verify_locations(self.certificate)
            async with connect('127.0.0.1', self.port, configuration=config) as protocol:
                reader, writer = await protocol.create_stream()
                writer.write(encode(request))
                writer.write_eof()
                return decode(await stream_read(reader))
        async def bounded():
            return await asyncio.wait_for(run(), 8)
        return asyncio.run(bounded())
