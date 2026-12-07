# SPDX-License-Identifier: MIT
"""Kernel ISO-TP transport experiment on the existing dedicated vcan only."""
import socket

from .communication_socketcan import INTERFACE, virtual_interface

MAX_PAYLOAD = 256
TIMEOUT = 2


def payload(data):
    if type(data) is not bytes or not 1 <= len(data) <= MAX_PAYLOAD:
        raise ValueError('ISO-TP fixture payload bounds')
    return data


def exchange():
    """Exchange fixed synthetic short and segmented data; never configure a bus."""
    if not hasattr(socket, 'CAN_ISOTP'):
        raise RuntimeError('kernel ISO-TP API unavailable')
    index = virtual_interface()
    with socket.socket(socket.AF_CAN, socket.SOCK_DGRAM, socket.CAN_ISOTP) as left, \
            socket.socket(socket.AF_CAN, socket.SOCK_DGRAM, socket.CAN_ISOTP) as right:
        for peer, rx, tx in ((left, 0x601, 0x602), (right, 0x602, 0x601)):
            peer.settimeout(TIMEOUT)
            peer.bind((INTERFACE, rx, tx))
        if virtual_interface() != index:
            raise RuntimeError('virtual interface changed')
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
                'physical_timing': 'NOT ASSERTED', 'acceptance': 'NOT RUN'}
