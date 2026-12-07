# SPDX-License-Identifier: MIT
"""Selected Linux CAN XL ABI record codec; no physical bus access."""
import struct
from dataclasses import dataclass

HEADER = struct.Struct('=IBBHI')
XLF = 0x80
MAX_DATA = 2048


@dataclass(frozen=True)
class Frame:
    priority: int
    sdt: int
    acceptance: int
    data: bytes


def encode(frame):
    if type(frame) is not Frame:
        raise ValueError('frame type')
    for value, maximum in ((frame.priority, 0x7ff), (frame.sdt, 255),
                           (frame.acceptance, 0xffffffff)):
        if type(value) is not int or not 0 <= value <= maximum:
            raise ValueError('field range')
    if type(frame.data) is not bytes or not 1 <= len(frame.data) <= MAX_DATA:
        raise ValueError('payload size')
    return HEADER.pack(frame.priority, XLF, frame.sdt, len(frame.data),
                       frame.acceptance) + frame.data


def decode(raw):
    if type(raw) is not bytes or not HEADER.size + 1 <= len(raw) <= HEADER.size + MAX_DATA:
        raise ValueError('record size')
    priority, flags, sdt, size, acceptance = HEADER.unpack_from(raw)
    if flags != XLF or priority > 0x7ff or size != len(raw) - HEADER.size:
        raise ValueError('unsupported flags, priority or length')
    return Frame(priority, sdt, acceptance, raw[HEADER.size:])
