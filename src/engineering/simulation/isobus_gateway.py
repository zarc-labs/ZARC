# SPDX-License-Identifier: MIT
"""Synthetic read-only ISOBUS gateway mappings; no implement control or bus I/O."""
from dataclasses import dataclass


def integer(n, low, high):
    if type(n) is not int or not low <= n <= high:
        raise ValueError('gateway integer bounds')
    return n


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
