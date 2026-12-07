# SPDX-License-Identifier: MIT
"""Bounded DoIP generic-header stream candidate for local synthetic fixtures."""
import struct

HEADER = struct.Struct('!BBHI')
VERSION = 2
MAX_PAYLOAD = 256
# Selected message types only; no route activation or diagnostic authority here.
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
