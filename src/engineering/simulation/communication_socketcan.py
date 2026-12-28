# SPDX-License-Identifier: Apache-2.0
"""Linux SocketCAN ABI fixture restricted to an explicitly provisioned virtual bus."""
import json
import shutil
import socket
import subprocess
from struct import Struct

from .can_platform import capability, probe_socket, require

INTERFACE = 'vcan-zarc'
FIXTURE_ID = 0x321
# Linux CAN_RAW_FILTER uses the error flag in the mask to select error
# subscriptions. Exact data-frame filters must not set that flag.
CAN_SFF_DATA_MASK = 0xC00007FF
CAN_EFF_DATA_MASK = 0xDFFFFFFF
CLASSIC = Struct('=IB3x8s')
FD = Struct('=IBB2x64s')
FD_LENGTHS = frozenset((*range(9), 12, 16, 20, 24, 32, 48, 64))


def encode(payload, *, fd=False):
    if type(payload) is not bytes or type(fd) is not bool:
        raise ValueError('invalid fixture payload or mode')
    if fd:
        if len(payload) not in FD_LENGTHS:
            raise ValueError('unsupported CAN FD payload length')
        return FD.pack(FIXTURE_ID, len(payload), 0, payload)
    if len(payload) > 8:
        raise ValueError('classical CAN payload too long')
    return CLASSIC.pack(FIXTURE_ID, len(payload), payload)


def decode(frame):
    if type(frame) is not bytes:
        raise ValueError('invalid frame type')
    if len(frame) == CLASSIC.size:
        identifier, length, payload = CLASSIC.unpack(frame)
        if identifier != FIXTURE_ID or length > 8:
            raise ValueError('unsupported classical fixture frame')
        return False, payload[:length]
    if len(frame) == FD.size:
        identifier, length, flags, payload = FD.unpack(frame)
        # Linux may set CANFD_FDF (0x04) on receipt. No BRS/ESI profile here.
        if identifier != FIXTURE_ID or length not in FD_LENGTHS or flags not in (0, 4):
            raise ValueError('unsupported FD fixture frame')
        return True, payload[:length]
    raise ValueError('unsupported SocketCAN ABI size')


def virtual_interface():
    """Check link kind, not only its name; never create or modify any interface."""
    ip = shutil.which('ip')
    if not ip or capability('AF_CAN') is None:
        raise RuntimeError('SocketCAN prerequisites unavailable')
    result = subprocess.run([ip, '-details', '-json', 'link', 'show', 'dev', INTERFACE],
                            capture_output=True, timeout=3)
    if result.returncode:
        raise RuntimeError('dedicated virtual interface unavailable')
    records = json.loads(result.stdout)
    if (len(records) != 1 or records[0].get('ifname') != INTERFACE
            or records[0].get('linkinfo', {}).get('info_kind') != 'vcan'
            or 'UP' not in records[0].get('flags', []) or records[0].get('mtu') != FD.size):
        raise RuntimeError('dedicated CAN FD virtual interface required')
    return records[0]['ifindex']


def exchange(*, observer=None):
    """Two independent kernel sockets; fixed benign data on an isolated vcan only."""
    if observer is not None and not callable(observer):
        raise ValueError('invalid fixture observer')
    # Resolve every SocketCAN constant once, through the capability seam, so
    # an interpreter without the Linux bindings fails with the typed,
    # documented precondition error instead of a bare AttributeError.
    af_can = require('AF_CAN', 'SocketCAN prerequisites unavailable')
    can_raw = require('CAN_RAW', 'SocketCAN prerequisites unavailable')
    sol_can_raw = require('SOL_CAN_RAW', 'SocketCAN prerequisites unavailable')
    fd_frames = require('CAN_RAW_FD_FRAMES', 'SocketCAN prerequisites unavailable')
    raw_filter = require('CAN_RAW_FILTER', 'SocketCAN prerequisites unavailable')
    index = virtual_interface()
    # Probe through the capability seam: on a kernel that defines the
    # constants but refuses AF_CAN sockets (CAN support not compiled in),
    # the fixture fails with the typed CanPlatformUnavailable, not a bare
    # OSError. The factory keeps this module's socket reference as the
    # constructor seam that the mocked-boundary tests inject.
    with probe_socket(af_can, socket.SOCK_RAW, can_raw,
                      message='SocketCAN prerequisites unavailable',
                      factory=socket.socket) as sender, \
            probe_socket(af_can, socket.SOCK_RAW, can_raw,
                         message='SocketCAN prerequisites unavailable',
                         factory=socket.socket) as receiver:
        for peer in (sender, receiver):
            peer.settimeout(2)
            peer.setsockopt(sol_can_raw, fd_frames, 1)
            peer.bind((INTERFACE,))
        receiver.setsockopt(sol_can_raw, raw_filter,
                            Struct('=II').pack(FIXTURE_ID, CAN_SFF_DATA_MASK))
        if virtual_interface() != index:
            raise RuntimeError('virtual interface changed during admission')
        observations = []
        for fd, payload in ((False, b'ZARC'), (True, bytes(range(12)))):
            frame = encode(payload, fd=fd)
            if sender.send(frame) != len(frame):
                raise RuntimeError('incomplete fixture send')
            observed = receiver.recv(FD.size + 1)
            if decode(observed) != (fd, payload):
                raise RuntimeError('unexpected fixture observation')
            observations.append({'fd': fd, 'payload_hex': payload.hex()})
            if observer is not None:
                observer({'protocol': 'canfd' if fd else 'can',
                          'identifier': FIXTURE_ID, 'abi_hex': observed.hex(),
                          'payload_hex': payload.hex(), 'sequence': len(observations)-1,
                          'scope': 'DEDICATED_LINUX_VCAN_FIXTURE'})
    return {'transport': 'LINUX_VCAN', 'observations': observations,
            'physical_timing': 'NOT ASSERTED', 'acceptance': 'NOT RUN'}


def encode_fd_data(identifier, payload, *, extended=False, brs=False, esi=False):
    """Selected CAN FD data-frame ABI with explicit BRS/ESI metadata."""
    if (type(identifier) is not int or any(type(flag) is not bool
            for flag in (extended, brs, esi))):
        raise ValueError("CAN FD: invalid identifier or flag type")
    if not 0 <= identifier <= (0x1fffffff if extended else 0x7ff):
        raise ValueError("CAN FD: identifier outside selected format")
    if type(payload) is not bytes or len(payload) not in FD_LENGTHS:
        raise ValueError("CAN FD: unsupported payload length")
    flags = 4 | int(brs) | (int(esi) << 1)
    return FD.pack(identifier | (0x80000000 if extended else 0), len(payload), flags, payload)


def decode_fd_data(frame):
    """Return identifier, extended, BRS, ESI and payload; no physical claim."""
    if type(frame) is not bytes or len(frame) != FD.size:
        raise ValueError("CAN FD: expected one 72-byte SocketCAN frame")
    identifier, size, flags, payload = FD.unpack(frame)
    if identifier & 0x60000000 or size not in FD_LENGTHS or flags & ~7:
        raise ValueError("CAN FD: unsupported identifier, length or flags")
    extended = bool(identifier & 0x80000000)
    value = identifier & 0x1fffffff
    if not extended and value > 0x7ff:
        raise ValueError("CAN FD: standard identifier outside 11 bits")
    return value, extended, bool(flags & 1), bool(flags & 2), payload[:size]


def encode_classical_data(identifier, payload, *, extended=False):
    """Selected standard/extended data-frame profile; no RTR or error frames."""
    if type(extended) is not bool or type(identifier) is not int:
        raise ValueError("CAN: integer identifier and boolean format required")
    if not 0 <= identifier <= (0x1fffffff if extended else 0x7ff):
        raise ValueError("CAN: identifier outside selected frame format")
    if type(payload) is not bytes or len(payload) > 8:
        raise ValueError("CAN: data payload must contain at most 8 bytes")
    return CLASSIC.pack(identifier | (0x80000000 if extended else 0), len(payload), payload)


def decode_classical_data(frame):
    """Return identifier, format and payload from one Linux data frame."""
    if type(frame) is not bytes or len(frame) != CLASSIC.size:
        raise ValueError("CAN: expected one 16-byte SocketCAN frame")
    identifier, size, payload = CLASSIC.unpack(frame)
    if identifier & 0x60000000 or size > 8:
        raise ValueError("CAN: remote, error or oversized data frame unsupported")
    extended = bool(identifier & 0x80000000)
    value = identifier & 0x1fffffff
    if not extended and value > 0x7ff:
        raise ValueError("CAN: standard identifier outside 11 bits")
    return value, extended, payload[:size]
