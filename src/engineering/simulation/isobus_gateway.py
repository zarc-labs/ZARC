# SPDX-License-Identifier: Apache-2.0
"""Synthetic read-only ISOBUS gateway mappings; no implement control or bus I/O."""
from dataclasses import dataclass
from ._utilities import require_bounded_integer


def integer(n, low, high):
    return require_bounded_integer(n, low, high, 'gateway integer bounds')


@dataclass(frozen=True)
class Mapping:
    pgn: int
    source: int
    destination: int | None
    offset: int
    width: int
    name: str

    def __post_init__(self):
        integer(self.pgn, 0, 0x3ffff)
        integer(self.source, 0, 253)
        pdu1 = ((self.pgn >> 8) & 255) < 240
        if pdu1:
            if self.pgn & 255:
                raise ValueError('canonical PDU1 PGN required')
            integer(self.destination, 0, 255)
        elif self.destination is not None:
            raise ValueError('PDU2 has no destination')
        integer(self.offset, 0, 7)
        integer(self.width, 1, 8 - self.offset)
        if (type(self.name) is not str or not 1 <= len(self.name) <= 64
                or not self.name.isascii() or not self.name.isidentifier()):
            raise ValueError('signal name')


class Gateway:
    def __init__(self, version, mappings):
        if type(version) is not str or not 1 <= len(version) <= 64 or not version.isascii():
            raise ValueError('version required')
        if type(mappings) is not tuple or not 1 <= len(mappings) <= 64:
            raise ValueError('mapping bounds')
        if any(type(m) is not Mapping for m in mappings) or len({m.name for m in mappings}) != len(mappings):
            raise ValueError('mapping identity')
        self.version, self.mappings = version, mappings

    def observe(self, *, version, pgn, source, destination, payload, authorized):
        if authorized is not True or version != self.version:
            raise ValueError('gateway authority or version mismatch')
        integer(pgn, 0, 0x3ffff)
        integer(source, 0, 253)
        if destination is not None:
            integer(destination, 0, 255)
        if type(payload) is not bytes or not 1 <= len(payload) <= 8:
            raise ValueError('single frame only')
        result = {}
        for m in self.mappings:
            if (m.pgn, m.source, m.destination) == (pgn, source, destination):
                if m.offset + m.width > len(payload):
                    raise ValueError('truncated mapped signal')
                result[m.name] = int.from_bytes(payload[m.offset:m.offset + m.width], 'little')
        if not result:
            raise ValueError('unmapped observation')
        return result


def observe_record(gateway, record, *, version, authorized):
    """Map one existing Linux classical CAN ABI record via the J1939 decoder."""
    from struct import Struct
    from .communication_j1939 import decode
    layout = Struct('=IB3x8s')
    if type(gateway) is not Gateway or authorized is not True:
        raise ValueError('allocated read-only gateway authority required')
    if type(record) is not bytes or len(record) != layout.size:
        raise ValueError('classical CAN ABI record required')
    identifier, size, data = layout.unpack(record)
    if identifier & 0xe0000000 != 0x80000000 or not 1 <= size <= 8:
        raise ValueError('extended data frame required')
    observation = decode(identifier & 0x1fffffff, data[:size])
    return gateway.observe(version=version, pgn=observation.pgn, source=observation.source,
                           destination=observation.destination, payload=observation.data,
                           authorized=authorized)


def exchange_virtual():
    """Fixed synthetic read-only gateway observation on dedicated vcan only."""
    import socket
    from struct import Struct
    from .communication_socketcan import CAN_EFF_DATA_MASK, INTERFACE, virtual_interface
    index = virtual_interface()
    layout = Struct('=IB3x8s')
    # Synthetic proprietary PGN; no standardized agricultural command mapping.
    gateway = Gateway('synthetic-1', (Mapping(0xef00, 0x80, 0x81, 0, 2, 'sample'),))
    with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as source, \
            socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as sink:
        for peer in (source, sink):
            peer.settimeout(2)
            peer.bind((INTERFACE,))
        identifier = 0x98ef8180
        sink.setsockopt(socket.SOL_CAN_RAW, socket.CAN_RAW_FILTER,
                        Struct('=II').pack(identifier, CAN_EFF_DATA_MASK))
        raw = layout.pack(identifier, 2, b'\x34\x12')
        if virtual_interface() != index or source.send(raw) != len(raw):
            raise RuntimeError('virtual transport unavailable')
        result = observe_record(gateway, sink.recv(layout.size + 1), version='synthetic-1', authorized=True)
    return {'transport': 'LINUX_ISOBUS_GATEWAY_VCAN', 'values': result, 'acceptance': 'NOT RUN'}
