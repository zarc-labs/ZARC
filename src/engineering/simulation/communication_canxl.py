# SPDX-License-Identifier: Apache-2.0
"""Selected Linux CAN XL ABI record codec; no physical bus access."""
import struct
from dataclasses import dataclass

HEADER = struct.Struct('=IBBHI')
XLF = 0x80
VCID_SHIFT = 16
VCID_MASK = 0xff << VCID_SHIFT
MAX_DATA = 2048


@dataclass(frozen=True)
class Frame:
    priority: int
    sdt: int
    acceptance: int
    data: bytes
    vcid: int = 0


def encode(frame):
    if type(frame) is not Frame:
        raise ValueError('frame type')
    for value, maximum in ((frame.priority, 0x7ff), (frame.sdt, 255),
                           (frame.acceptance, 0xffffffff), (frame.vcid, 255)):
        if type(value) is not int or not 0 <= value <= maximum:
            raise ValueError('field range')
    if type(frame.data) is not bytes or not 1 <= len(frame.data) <= MAX_DATA:
        raise ValueError('payload size')
    return HEADER.pack(frame.priority | (frame.vcid << VCID_SHIFT), XLF, frame.sdt, len(frame.data),
                       frame.acceptance) + frame.data


def decode(raw):
    if type(raw) is not bytes or not HEADER.size + 1 <= len(raw) <= HEADER.size + MAX_DATA:
        raise ValueError('record size')
    priority, flags, sdt, size, acceptance = HEADER.unpack_from(raw)
    if flags != XLF or priority & ~(0x7ff | VCID_MASK) or size != len(raw) - HEADER.size:
        raise ValueError('unsupported flags, priority or length')
    return Frame(priority & 0x7ff, sdt, acceptance, raw[HEADER.size:],
                 (priority & VCID_MASK) >> VCID_SHIFT)

# Selected Linux 6.12 UAPI option (linux/can/raw.h).
CAN_RAW_XL_FRAMES = 7
INTERFACE = 'vcan-zarc-xl'
MTU = HEADER.size + MAX_DATA


def virtual_interface():
    import json
    import shutil
    import socket
    import subprocess
    ip = shutil.which('ip')
    if not ip or not hasattr(socket, 'AF_CAN'):
        raise RuntimeError('SocketCAN unavailable')
    result = subprocess.run([ip, '-details', '-json', 'link', 'show', 'dev', INTERFACE],
                            capture_output=True, timeout=3)
    if result.returncode:
        raise RuntimeError('dedicated virtual CAN XL interface unavailable')
    records = json.loads(result.stdout)
    if (len(records) != 1 or records[0].get('ifname') != INTERFACE
            or records[0].get('linkinfo', {}).get('info_kind') != 'vcan'
            or 'UP' not in records[0].get('flags', [])
            or records[0].get('mtu') != MTU):
        raise RuntimeError('dedicated virtual CAN XL interface required')
    return records[0]['ifindex']


def exchange_virtual():
    """Fixed synthetic frames on a dedicated XL virtual bus only."""
    import socket
    index = virtual_interface()
    with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as sender, \
            socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as receiver:
        for peer in (sender, receiver):
            peer.settimeout(2)
            peer.setsockopt(socket.SOL_CAN_RAW, CAN_RAW_XL_FRAMES, 1)
            if peer.getsockopt(socket.SOL_CAN_RAW, CAN_RAW_XL_FRAMES) != 1:
                raise RuntimeError('CAN XL option not enabled')
            peer.bind((INTERFACE,))
        sizes = []
        for n in (1, 64, MAX_DATA):
            if virtual_interface() != index:
                raise RuntimeError('virtual interface changed')
            frame = Frame(0x321, 0, 0x1234, bytes(i % 256 for i in range(n)))
            raw = encode(frame)
            if sender.send(raw) != len(raw) or decode(receiver.recv(MTU + 1)) != frame:
                raise RuntimeError('virtual CAN XL exchange mismatch')
            sizes.append(n)
        return {'transport': 'LINUX_CANXL_VCAN', 'payload_sizes': sizes,
                'physical_timing': 'NOT ASSERTED', 'acceptance': 'NOT RUN'}
