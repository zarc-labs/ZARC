# SPDX-License-Identifier: Apache-2.0
"""RFC 7252 selected local UDP observation fixture; no general CoAP stack claim."""
from contextlib import contextmanager
import json
import secrets
import socket
from struct import pack

from .communication_session import CommunicationSession, Link
from .protocol_admission import BindingProfile, BindingRegistry, BindingRequest

MAX_DATAGRAM = 1024
PATH = b'observation'
PROFILE = BindingProfile('coap.local-observation', 'RFC7252', 'host-loopback',
                         ('client', 'server'), ('read-observation',),
                         MAX_DATAGRAM, 'synthetic-read-only')
REGISTRY = BindingRegistry((PROFILE,))


def _admit(role):
    REGISTRY.admit(BindingRequest(PROFILE.id, PROFILE.version, PROFILE.placement,
                                  role, ('read-observation',), MAX_DATAGRAM))


def _timeout(value):
    if type(value) not in (int, float) or not 0 < value <= 3:
        raise ValueError('invalid bounded timeout')
    return value


def _header(kind, code, mid, token):
    if type(mid) is not int or not 0 <= mid <= 65535 or type(token) is not bytes or len(token) > 8:
        raise ValueError('invalid correlation identity')
    return pack('!BBH', 0x40 | (kind << 4) | len(token), code, mid) + token


def _parse_header(raw, kind):
    if type(raw) is not bytes or not 4 <= len(raw) <= MAX_DATAGRAM:
        raise ValueError('invalid datagram length')
    first, code = raw[:2]
    length = first & 15
    if first >> 6 != 1 or ((first >> 4) & 3) != kind or length > 8 or len(raw) < 4 + length:
        raise ValueError('unsupported header')
    return code, int.from_bytes(raw[2:4], 'big'), raw[4:4+length], raw[4+length:]


def _parse_options(raw):
    """Decode a bounded list of options and a nonempty marked payload."""
    options, offset, number = [], 0, 0

    def extended(nibble):
        nonlocal offset
        if nibble < 13:
            return nibble
        if nibble == 15:
            raise ValueError('reserved option encoding')
        count = nibble - 12
        if offset + count > len(raw):
            raise ValueError('truncated option extension')
        value = int.from_bytes(raw[offset:offset+count], 'big')
        offset += count
        return value + (13 if nibble == 13 else 269)

    while offset < len(raw):
        first = raw[offset]
        offset += 1
        if first == 255:
            if offset == len(raw):
                raise ValueError('empty marked payload')
            return tuple(options), raw[offset:]
        if len(options) >= 16:
            raise ValueError('too many options')
        number += extended(first >> 4)
        length = extended(first & 15)
        if number > 65535 or offset + length > len(raw):
            raise ValueError('invalid option extent')
        options.append((number, raw[offset:offset+length]))
        offset += length
    return tuple(options), b''


def fixture_payload():
    """Generate a real observation from the existing logical CAN fixture."""
    session = CommunicationSession((Link('can', 'can', ('sensor', 'body'), 2, 2),))
    session.start()
    session.send('can', 'sensor', 'body', b'\x01')
    observation, = session.step()
    session.stop()
    return json.dumps({'schema': 'zarc.coap-observation/1', 'source': 'SYNTHETIC_FIXTURE',
                       'control_authority': False, 'observation': observation},
                      sort_keys=True, separators=(',', ':')).encode('ascii')


def request_bytes(mid, token):
    return _header(0, 1, mid, token) + b'\xbb' + PATH


#: Options the fixture denies by name rather than by parity. RFC 7252 makes an even option
#: number safe, and the fixture tolerates an undeclared safe option (Content-Format arrives on
#: real clients), so the parity clause below would otherwise serve an observation subscription it
#: declares it does not implement: Observe is number 6, which is even.
DENIED_OPTIONS = frozenset({6})


def response_bytes(raw):
    """Pure selected-profile response; discard datagrams with invalid headers."""
    try:
        code, mid, token, body = _parse_header(raw, 0)
    except ValueError:
        return None
    if not 1 <= code <= 31:
        return None
    try:
        options, payload = _parse_options(body)
    except ValueError:
        return _header(2, 128, mid, token)  # 4.00 Bad Request
    if any(number in DENIED_OPTIONS or (number not in (11, 17) and number % 2)
           for number, _ in options):
        return _header(2, 130, mid, token)  # 4.02 Bad Option
    # Only read-only GET, no upload, no proxy, and no observation subscription.
    if code != 1:
        return _header(2, 133, mid, token)  # 4.05 Method Not Allowed
    if payload:
        return _header(2, 128, mid, token)
    paths = tuple(value for number, value in options if number == 11)
    if paths != (PATH,):
        return _header(2, 132, mid, token)  # 4.04 Not Found
    accepts = tuple(value for number, value in options if number == 17)
    if len(accepts) > 1:
        return _header(2, 130, mid, token)
    if accepts and accepts != (b'\x32',):
        return _header(2, 134, mid, token)  # 4.06 Not Acceptable
    # Content-Format 50 (application/json), Max-Age 0, payload marker.
    reply = _header(2, 69, mid, token) + b'\xc1\x32\x20\xff' + fixture_payload()
    if len(reply) > MAX_DATAGRAM:
        raise ValueError('fixture exceeds datagram budget')
    return reply


def read_response(raw, mid, token):
    code, actual_mid, actual_token, body = _parse_header(raw, 2)
    if (actual_mid, actual_token) != (mid, token):
        raise ValueError('response correlation mismatch')
    if code != 69:
        raise ValueError('response is not 2.05 Content')
    options, payload = _parse_options(body)
    if options != ((12, b'\x32'), (14, b'')) or payload != fixture_payload():
        raise ValueError('response outside declared observation profile')
    return json.loads(payload)


@contextmanager
def fixture_server(timeout=1):
    """Ephemeral IPv4 loopback only; caller owns a finite receive loop."""
    _admit('server')
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
        peer.settimeout(_timeout(timeout))
        peer.bind(('127.0.0.1', 0))
        yield peer


def serve_once(peer):
    """Handle at most one datagram and report whether a reply was sent."""
    if peer.family != socket.AF_INET or peer.type != socket.SOCK_DGRAM or peer.getsockname()[0] != '127.0.0.1':
        raise ValueError('loopback datagram server required')
    _timeout(peer.gettimeout())
    raw, sender = peer.recvfrom(MAX_DATAGRAM + 1)
    if sender[0] != '127.0.0.1':
        return False
    reply = response_bytes(raw)
    if reply is None:
        return False
    peer.sendto(reply, sender)
    return True


def read_fixture(port, timeout=1):
    """One bounded request; no retry or independent peer claim."""
    _admit('client')
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid loopback port')
    mid, token = secrets.randbelow(65536), secrets.token_bytes(4)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
        peer.settimeout(_timeout(timeout))
        peer.connect(('127.0.0.1', port))
        peer.send(request_bytes(mid, token))
        return read_response(peer.recv(MAX_DATAGRAM + 1), mid, token)
