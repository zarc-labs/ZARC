# SPDX-License-Identifier: Apache-2.0
"""Read-only local observation exchange using shared memory and upstream gRPC."""
import hashlib
import json
import mmap
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from importlib.metadata import version
from multiprocessing.shared_memory import SharedMemory
from struct import Struct

from .communication_console import encoded, observations

HEADER = Struct('!8sI32s')
MAGIC = b'ZARCOBS1'
MAX_BYTES = 256 * 1024
MAX_MAPPING_BYTES = HEADER.size + MAX_BYTES + mmap.ALLOCATIONGRANULARITY - 1
GRPC_VERSION = '1.80.0'
PROTOBUF_VERSION = '7.37.0'
METHOD = '/zarc.communication.v1.ObservationService/ReadFixture'


def fixture_bytes():
    return encoded(list(observations())).encode('utf-8')


def decode_snapshot(payload):
    if type(payload) is not bytes or not 0 < len(payload) <= MAX_BYTES:
        raise ValueError('invalid snapshot length')
    try:
        records = json.loads(payload)
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError('invalid snapshot JSON') from exc
    if encoded(records).encode('utf-8') != fixture_bytes():
        raise ValueError('snapshot differs from declared synthetic fixture')
    return records


@contextmanager
def publish_snapshot():
    """Publish immutable bounded data; readers must finish before context exit."""
    payload = fixture_bytes()
    memory = SharedMemory(create=True, size=HEADER.size + len(payload))
    try:
        memory.buf[:HEADER.size] = HEADER.pack(MAGIC, len(payload), hashlib.sha256(payload).digest())
        memory.buf[HEADER.size:] = payload
        yield memory.name
    finally:
        memory.close()
        memory.unlink()


def read_snapshot(name):
    """Read a handle supplied by the owning local process, not by remote input."""
    with_memory = SharedMemory(name=name, create=False)
    try:
        if not HEADER.size < with_memory.size <= MAX_MAPPING_BYTES:
            raise ValueError('invalid shared memory size')
        magic, size, digest = HEADER.unpack(bytes(with_memory.buf[:HEADER.size]))
        # Windows rounds shared-memory allocations up to the system allocation
        # granularity. Treat the size in the header as the logical payload size
        # while still bounding it by the mapped allocation and protocol limit.
        if magic != MAGIC or not 0 < size <= MAX_BYTES or HEADER.size + size > with_memory.size:
            raise ValueError('invalid shared memory header')
        payload = bytes(with_memory.buf[HEADER.size:HEADER.size + size])
        if hashlib.sha256(payload).digest() != digest:
            raise ValueError('snapshot digest mismatch')
        return decode_snapshot(payload)
    finally:
        with_memory.close()


def grpc_dependencies():
    if version('grpcio') != GRPC_VERSION or version('protobuf') != PROTOBUF_VERSION:
        raise RuntimeError('optional gRPC dependency versions differ')
    import grpc
    from google.protobuf.empty_pb2 import Empty
    from google.protobuf.wrappers_pb2 import BytesValue
    return grpc, Empty, BytesValue


@contextmanager
def grpc_fixture():
    """Actual upstream unary RPC; local ephemeral port and finite response."""
    grpc, Empty, BytesValue = grpc_dependencies()
    with ThreadPoolExecutor(max_workers=2) as pool:
        server = grpc.server(pool, maximum_concurrent_rpcs=2, options=(
            ('grpc.max_receive_message_length', 1024),
            ('grpc.max_send_message_length', MAX_BYTES + 16)))

        def read(request, context):
            if request.SerializeToString():
                context.abort(grpc.StatusCode.INVALID_ARGUMENT, 'empty request required')
            return BytesValue(value=fixture_bytes())

        handler = grpc.unary_unary_rpc_method_handler(
            read, request_deserializer=Empty.FromString,
            response_serializer=BytesValue.SerializeToString)
        server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(
            'zarc.communication.v1.ObservationService', {'ReadFixture': handler}),))
        port = server.add_insecure_port('127.0.0.1:0')
        if not port:
            raise RuntimeError('cannot bind local gRPC fixture')
        server.start()
        try:
            yield port
        finally:
            server.stop(0).wait(5)


def read_grpc(port):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid loopback port')
    grpc, Empty, BytesValue = grpc_dependencies()
    with grpc.insecure_channel(f'127.0.0.1:{port}', options=(
            ('grpc.max_receive_message_length', MAX_BYTES + 16),)) as channel:
        call = channel.unary_unary(METHOD, request_serializer=Empty.SerializeToString,
                                  response_deserializer=BytesValue.FromString)
        return decode_snapshot(call(Empty(), timeout=3).value)
