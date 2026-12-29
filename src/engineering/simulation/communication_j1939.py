# SPDX-License-Identifier: Apache-2.0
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


def encode(observation):
    """Round-trip the admitted 29-bit PDU1/PDU2 identifier and octets."""
    if type(observation) is not Observation:
        raise ValueError('observation: an Observation is required; expected the result of decode() '
                         'or an equal frozen record')
    priority, pgn, source, destination, data = (observation.priority, observation.pgn,
        observation.source, observation.destination, observation.data)
    for value, high in ((priority, 7), (pgn, 0x3ffff), (source, 255)):
        if type(value) is not int or not 0 <= value <= high:
            raise ValueError('observation.priority/pgn/source: J1939 identifier field out of '
                             'range; expected an int within the 3/18/8-bit width it encodes into')
    if type(data) is not bytes or not 1 <= len(data) <= 8:
        raise ValueError('classical single-frame payload required')
    if (pgn >> 8) & 255 < 240:
        if pgn & 255 or type(destination) is not int or not 0 <= destination <= 255:
            raise ValueError('PDU1 requires canonical PGN and destination')
        wire_pgn = pgn | destination
    else:
        if destination is not None:
            raise ValueError('PDU2 has no destination field')
        wire_pgn = pgn
    return (priority << 26) | (wire_pgn << 8) | source, data


def match(observation, *, pgn, source):
    if type(observation) is not Observation:
        raise ValueError('observation required')
    if (type(pgn) is not int or not 0 <= pgn <= 0x3ffff
            or ((pgn >> 8) & 255) < 240 and pgn & 255
            or type(source) is not int or not 0 <= source <= 255):
        raise ValueError('canonical PGN and source required')
    return observation.pgn == pgn and observation.source == source


def validate_datagram(observed, address, expected, *, interface, pgn, source,
                      bound_interface, interface_unchanged):
    """Validate receive metadata on the isolated, explicitly bound socket.

    Linux TP reassembly can allocate a new skb without skb_iif; Python then
    reports an empty interface name. Only a multi-packet observation on the
    independently verified bound interface may use that representation.
    """
    if (type(address) is not tuple or len(address) != 4
            or bound_interface != interface or interface_unchanged is not True
            or observed != expected or address[2:] != (pgn, source)
            or (address[0] != interface
                and not (address[0] == '' and len(expected) > 8))):
        raise RuntimeError(f'unexpected J1939 observation: address={address!r}, '
                           f'expected_interface={interface!r}, expected_pgn={pgn:#x}, '
                           f'expected_source={source:#x}, observed_size={len(observed)}, '
                           f'expected_size={len(expected)}, payload_match={observed == expected}')
    return 'REASSEMBLED_BOUND_INTERFACE' if address[0] == '' else 'REPORTED_INTERFACE'


def exchange_virtual():
    """Actual kernel J1939 datagrams, only fixed benign data on dedicated vcan."""
    import socket
    from .can_platform import probe_socket, require
    from .communication_socketcan import INTERFACE, virtual_interface

    j1939 = require('CAN_J1939', 'J1939 socket API unavailable')
    af_can = require('AF_CAN', 'J1939 socket API unavailable')
    index = virtual_interface()
    pgn, source, destination = 0xef00, 0x80, 0x81
    # Probe through the capability seam so a kernel that defines CAN_J1939
    # but refuses the socket fails with the typed CanPlatformUnavailable.
    with probe_socket(af_can, socket.SOCK_DGRAM, j1939,
                      capability_name='CAN_J1939',
                      message='J1939 socket API unavailable',
                      factory=socket.socket) as tx, \
            probe_socket(af_can, socket.SOCK_DGRAM, j1939,
                         capability_name='CAN_J1939',
                         message='J1939 socket API unavailable',
                         factory=socket.socket) as rx:
        for peer, address in ((tx, source), (rx, destination)):
            peer.settimeout(3)
            peer.bind((INTERFACE, 0, pgn, address))
        sizes, interface_evidence = [], []
        for data in (b'ZARC', bytes(range(64))):
            if virtual_interface() != index:
                raise RuntimeError('virtual interface changed')
            if tx.sendto(data, (INTERFACE, 0, pgn, destination)) != len(data):
                raise RuntimeError('J1939 send incomplete')
            observed, address = rx.recvfrom(65)
            interface_evidence.append(validate_datagram(
                observed, address, data, interface=INTERFACE, pgn=pgn, source=source,
                bound_interface=rx.getsockname()[0],
                interface_unchanged=virtual_interface() == index))
            sizes.append(len(observed))
        return {'transport': 'LINUX_J1939_VCAN', 'payload_sizes': sizes,
                'interface_evidence': interface_evidence,
                'address_claim': 'NOT RUN', 'acceptance': 'NOT RUN'}
