# SPDX-License-Identifier: Apache-2.0
"""Kernel ISO-TP transport experiment on the existing dedicated vcan only."""
import socket
from contextlib import contextmanager
from struct import pack

from .can_platform import probe_socket, require
from .communication_socketcan import INTERFACE, virtual_interface

MAX_PAYLOAD = 256
TIMEOUT = 2
# Linux UAPI linux/can/isotp.h, selected classical CAN profile.
SOL_CAN_ISOTP = 106
CAN_ISOTP_RECV_FC = 2
FLOW_CONTROL = pack('=BBB', 4, 1, 0)  # block size, STmin in ms, no wait frames


def payload(data):
    if type(data) is not bytes or not 1 <= len(data) <= MAX_PAYLOAD:
        raise ValueError('ISO-TP fixture payload bounds')
    return data


@contextmanager
def open_pair():
    """Open the fixed fixture peer pair on an explicitly allocated virtual bus."""
    isotp = require('CAN_ISOTP', 'kernel ISO-TP API unavailable')
    af_can = require('AF_CAN', 'kernel ISO-TP API unavailable')
    index = virtual_interface()
    # Probe through the capability seam so a kernel that defines CAN_ISOTP
    # but refuses the socket fails with the typed CanPlatformUnavailable.
    with probe_socket(af_can, socket.SOCK_DGRAM, isotp,
                      capability_name='CAN_ISOTP',
                      message='kernel ISO-TP API unavailable',
                      factory=socket.socket) as left, \
            probe_socket(af_can, socket.SOCK_DGRAM, isotp,
                         capability_name='CAN_ISOTP',
                         message='kernel ISO-TP API unavailable',
                         factory=socket.socket) as right:
        for peer, rx, tx in ((left, 0x601, 0x602), (right, 0x602, 0x601)):
            peer.settimeout(TIMEOUT)
            peer.setsockopt(SOL_CAN_ISOTP, CAN_ISOTP_RECV_FC, FLOW_CONTROL)
            if peer.getsockopt(SOL_CAN_ISOTP, CAN_ISOTP_RECV_FC, 3) != FLOW_CONTROL:
                raise RuntimeError('ISO-TP flow control configuration mismatch')
            peer.bind((INTERFACE, rx, tx))
        if virtual_interface() != index:
            raise RuntimeError('virtual interface changed')
        yield left, right, index


def exchange():
    """Exchange fixed synthetic short and segmented data; never configure a bus."""
    with open_pair() as (left, right, index):
        # Prove a bounded idle receive and then recover on the same socket.
        right.settimeout(.05)
        try:
            right.recv(MAX_PAYLOAD + 1)
        except TimeoutError:
            pass
        else:
            raise RuntimeError('unexpected packet before fixture send')
        finally:
            right.settimeout(TIMEOUT)
        results = []
        for data in (b'ZARC', bytes(range(64)), bytes(range(256))):
            if virtual_interface() != index:
                raise RuntimeError('virtual interface changed')
            if left.send(payload(data)) != len(data):
                raise RuntimeError('incomplete ISO-TP send')
            observed = right.recv(MAX_PAYLOAD + 1)
            if payload(observed) != data:
                raise RuntimeError('ISO-TP fixture mismatch')
            results.append(len(observed))
        return {'transport': 'LINUX_ISOTP_VCAN', 'payload_sizes': results,
                'flow_control': {'block_size': 4, 'stmin_ms': 1, 'wait_frames': 0},
                'idle_timeout_verified': True, 'physical_timing': 'NOT ASSERTED', 'acceptance': 'NOT RUN'}
