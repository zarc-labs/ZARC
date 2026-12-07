# SPDX-License-Identifier: MIT
"""Passive J1939 identifier interpretation for synthetic CAN observations."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Observation:
    priority: int
    pgn: int
    source: int
    destination: int | None
    data: bytes


def decode(identifier, data):
    """Interpret a raw 29-bit identifier, excluding SocketCAN flag bits."""
    if type(identifier) is not int or not 0 <= identifier <= 0x1fffffff:
        raise ValueError('extended identifier required')
    if type(data) is not bytes or not 1 <= len(data) <= 8:
        raise ValueError('classical single-frame payload required')
    priority = identifier >> 26
    source = identifier & 255
    pgn = (identifier >> 8) & 0x3ffff
    pf = (pgn >> 8) & 255
    destination = (pgn & 255) if pf < 240 else None
    if destination is not None:
        pgn &= 0x3ff00
    return Observation(priority, pgn, source, destination, data)


def match(observation, *, pgn, source):
    if type(observation) is not Observation:
        raise ValueError('observation required')
    if (type(pgn) is not int or not 0 <= pgn <= 0x3ffff
            or ((pgn >> 8) & 255) < 240 and pgn & 255
            or type(source) is not int or not 0 <= source <= 255):
        raise ValueError('canonical PGN and source required')
    return observation.pgn == pgn and observation.source == source
