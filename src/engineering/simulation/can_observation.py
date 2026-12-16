# SPDX-License-Identifier: Apache-2.0
"""Passive, bounded decoder of recorded Linux CAN ABI observations.

No network I/O, frame transmission, bus configuration or timing inference.
"""
from dataclasses import dataclass
from enum import Enum
from struct import Struct

_CLASSIC = Struct('=IBBBB8s')
_FD = Struct('=IBBBB64s')
_EFF = 0x80000000
_RTR = 0x40000000
_ERR = 0x20000000
_ID_MASK = 0x1fffffff
_FD_DLC = {length: dlc for dlc, length in enumerate(
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 16, 20, 24, 32, 48, 64))}


class Kind(Enum):
    CLASSIC_DATA = 'classic_data'
    CLASSIC_REMOTE = 'classic_remote'
    CLASSIC_ERROR = 'classic_error'
    FD_DATA = 'fd_data'


@dataclass(frozen=True)
class Observation:
    kind: Kind
    identifier: int | None
    extended: bool
    error_classes: int | None
    payload: bytes
    length: int
    dlc: int
    bitrate_switch: bool
    error_state_indicator: bool
    fd_format_flag: bool
    raw: bytes
    timestamp_ns: int
    clock_id: str


def decode_observation(raw, *, timestamp_ns, clock_id):
    """Decode one recorded ABI frame; timestamps are supplied, not measured.

    Classical remote frames carry a requested length, not data. Error masks
    are not arbitration identifiers. Padding is retained in raw, not payload.
    """
    if type(raw) is not bytes or len(raw) not in (_CLASSIC.size, _FD.size):
        raise ValueError('unsupported recorded CAN ABI size')
    if type(timestamp_ns) is not int or not 0 <= timestamp_ns <= (1 << 64) - 1:
        raise ValueError('invalid observation timestamp')
    if (type(clock_id) is not str or not 1 <= len(clock_id) <= 64
            or not all(33 <= ord(c) <= 126 for c in clock_id)):
        raise ValueError('invalid observation clock identity')
    fd = len(raw) == _FD.size
    word, length, flags, _, extra, data = (_FD if fd else _CLASSIC).unpack(raw)
    extended = bool(word & _EFF)
    remote = bool(word & _RTR)
    error = bool(word & _ERR)
    identifier = word & _ID_MASK
    error_classes = None
    brs = esi = fdf = False
    if error:
        if fd or extended or remote or length != 8:
            raise ValueError('invalid classical error observation')
        error_classes, identifier = identifier, None
        kind, dlc = Kind.CLASSIC_ERROR, 8
    else:
        if not extended and identifier > 0x7ff:
            raise ValueError('invalid standard identifier')
        if fd:
            if remote or length not in _FD_DLC or flags & ~7:
                raise ValueError('unsupported CAN FD observation')
            kind, dlc = Kind.FD_DATA, _FD_DLC[length]
            brs, esi, fdf = (bool(flags & bit) for bit in (1, 2, 4))
        else:
            if length > 8:
                raise ValueError('invalid classical CAN length')
            # len8_dlc is meaningful only for 8-byte frames and codes 9..15.
            # Outside that case Linux treats the byte as unused padding.
            dlc = extra if length == 8 and 9 <= extra <= 15 else length
            kind = Kind.CLASSIC_REMOTE if remote else Kind.CLASSIC_DATA
    payload = b'' if remote else data[:length]
    return Observation(kind, identifier, extended, error_classes, payload,
                       length, dlc, brs, esi, fdf, raw, timestamp_ns, clock_id)
