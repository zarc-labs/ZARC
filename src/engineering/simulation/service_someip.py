# SPDX-License-Identifier: Apache-2.0
"""Selected loopback SOME/IP UDP/SD fixture, not a complete AUTOSAR stack."""
import select
import socket
import struct
from time import monotonic

SERVICE, INSTANCE, MAJOR, MINOR = 0x1234, 1, 1, 2
METHOD, EVENT, GROUP = 1, 0x8001, 1
MAX_PACKET, MAX_SUBS, TTL = 256, 8, 1
HEADER = struct.Struct('!HHIHHBBBB')
SD_ID = (0xffff, 0x8100)

#: SOME/IP ReturnCode values this fixture emits and correlates. The numbers are the table's, not
#: a private ordering: E_OK is 0x00, E_WRONG_INTERFACE_VERSION is 0x06 and E_MALFORMED_MESSAGE is
#: 0x07. 0x08 is E_WRONG_MESSAGE_TYPE and 0x09 is unassigned, so pairing either with the labels
#: below would put a byte on the wire that means something else to any real peer.
E_OK, E_WRONG_INTERFACE_VERSION, E_MALFORMED_MESSAGE = 0x00, 0x06, 0x07


def packet(service, member, client, session, major, kind, payload=b'', code=0):
    if len(payload) > MAX_PACKET - HEADER.size:
        raise ValueError('payload too large')
    return HEADER.pack(service, member, len(payload) + 8, client, session, 1,
                       major, kind, code) + payload


def parse(data):
    if not HEADER.size <= len(data) <= MAX_PACKET:
        raise ValueError('packet size')
    service, member, length, client, session, protocol, major, kind, code = HEADER.unpack_from(data)
    if length != len(data) - 8 or protocol != 1 or session == 0:
        raise ValueError('invalid header')
    return service, member, client, session, major, kind, code, data[HEADER.size:]


def correlate_response(request, response):
    """Match one selected four-byte echo reply to its exact SOME/IP request."""
    svc, method, client, session, major, kind, code, payload = parse(request)
    if (svc, method, kind, code) != (SERVICE, METHOD, 0, 0):
        raise ValueError('request header service_id/member_id/message_type/return_code: not '
                         'selected request; expected the module SERVICE and METHOD with a REQUEST '
                         'message type and E_OK return code')
    rsvc, rmethod, rclient, rsession, rmajor, rkind, rcode, rpayload = parse(response)
    if (rsvc, rmethod, rclient, rsession) != (svc, method, client, session) or rmajor != MAJOR:
        raise ValueError('SOME/IP response correlation mismatch')
    if rkind == 0x80 and rcode == 0 and major == MAJOR and len(payload) == 4 and rpayload == payload:
        return {'ok': True, 'payload': rpayload}
    if rkind == 0x81 and (rcode, rpayload) == (E_WRONG_INTERFACE_VERSION, b'') and major != MAJOR:
        return {'ok': False, 'error': 'WRONG_INTERFACE_VERSION'}
    if rkind == 0x81 and (rcode, rpayload) == (E_MALFORMED_MESSAGE, b'') and major == MAJOR and len(payload) != 4:
        return {'ok': False, 'error': 'MALFORMED_MESSAGE'}
    raise ValueError('reply outside selected SOME/IP echo profile')


def sd_entry(kind, ttl, last, endpoint=False, major=MAJOR, instance=INSTANCE):
    if not 0 <= ttl <= 0xffffff:
        raise ValueError('TTL')
    return struct.pack('!BBBBHHB', kind, 0, 0, 0x10 if endpoint else 0,
                       SERVICE, instance, major) + ttl.to_bytes(3, 'big') + struct.pack('!I', last)


def sd_packet(session, entry, port=None):
    option = b'' if port is None else struct.pack('!HBB4sBBH', 9, 4, 0,
                                                  b'\x7f\x00\x00\x01', 0, 17, port)
    payload = b'\xc0\x00\x00\x00' + struct.pack('!I', 16) + entry + struct.pack('!I', len(option)) + option
    return packet(*SD_ID, 0, session, 1, 2, payload)


def parse_sd(data):
    service, member, client, session, major, kind, code, payload = parse(data)
    if (service, member, client, major, kind, code) != (*SD_ID, 0, 1, 2, 0):
        raise ValueError('not selected SD profile')
    if len(payload) not in (28, 40) or payload[0] & 0x3f or payload[1:4] != b'\0' * 3:
        raise ValueError('SD flags or size')
    if payload[4:8] != b'\0\0\0\x10':
        raise ValueError('one entry required')
    entry = payload[8:24]
    typ, idx1, idx2, count, svc, inst, ver = struct.unpack_from('!BBBBHHB', entry)
    ttl, last = int.from_bytes(entry[9:12], 'big'), int.from_bytes(entry[12:16], 'big')
    n = int.from_bytes(payload[24:28], 'big')
    if n != len(payload) - 28 or idx1 or idx2 or count != (0x10 if n else 0):
        raise ValueError('option reference')
    port = None
    if n:
        length, opt, reserved, ip, reserved2, proto, port = struct.unpack('!HBB4sBBH', payload[28:])
        if (length, opt, reserved, ip, reserved2, proto) != (9, 4, 0, b'\x7f\0\0\x01', 0, 17) or not port:
            raise ValueError('unsupported endpoint option')
    if svc != SERVICE or inst != INSTANCE or ver != MAJOR:
        raise ValueError('service identity')
    return session, typ, ttl, last, port


def endpoint(ready, stop):
    """Two real UDP sockets. One fixed service; finite local-only experiment."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sd, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as rpc:
        for sock in (sd, rpc):
            sock.bind(('127.0.0.1', 0))
        ready.send((sd.getsockname()[1], rpc.getsockname()[1]))
        ready.close()
        subscriptions = {}
        serial = 0
        deadline = monotonic() + 30
        def next_session():
            nonlocal serial
            serial = serial % 65535 + 1
            return serial
        while not stop.is_set() and monotonic() < deadline:
            now = monotonic()
            subscriptions = {k: v for k, v in subscriptions.items() if v > now}
            readable, _, _ = select.select([sd, rpc], [], [], 0.05)
            for sock in readable:
                data, peer = sock.recvfrom(MAX_PACKET + 1)
                if peer[0] != '127.0.0.1':
                    continue
                try:
                    if sock is sd:
                        _, typ, ttl, last, port = parse_sd(data)
                        if typ == 0 and port is None and ttl and last in (MINOR, 0xffffffff):
                            sd.sendto(sd_packet(next_session(), sd_entry(1, TTL, MINOR, True), rpc.getsockname()[1]), peer)
                        elif typ == 6 and last == GROUP and port == peer[1]:
                            granted = min(ttl, TTL)
                            if not ttl:
                                subscriptions.pop(peer, None)
                                continue
                            if peer in subscriptions or len(subscriptions) < MAX_SUBS:
                                subscriptions[peer] = monotonic() + granted
                            else:
                                granted = 0
                            sd.sendto(sd_packet(next_session(), sd_entry(7, granted, GROUP)), peer)
                    else:
                        svc, member, client, session, major, kind, code, payload = parse(data)
                        if (svc, member, kind, code) != (SERVICE, METHOD, 0, 0):
                            continue
                        if major != MAJOR:
                            rpc.sendto(packet(svc, member, client, session, MAJOR, 0x81,
                                              code=E_WRONG_INTERFACE_VERSION), peer)
                        elif len(payload) != 4:
                            rpc.sendto(packet(svc, member, client, session, MAJOR, 0x81,
                                              code=E_MALFORMED_MESSAGE), peer)
                        else:
                            rpc.sendto(packet(svc, member, client, session, MAJOR, 0x80, payload), peer)
                            for target, expiry in list(subscriptions.items()):
                                if expiry > monotonic():
                                    rpc.sendto(packet(SERVICE, EVENT, 0, next_session(), MAJOR, 2, payload), target)
                except ValueError:
                    continue
