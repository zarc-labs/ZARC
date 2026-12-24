# SPDX-License-Identifier: Apache-2.0
"""Host deployment contract for generated CommonAPI bindings; no generator."""
from dataclasses import dataclass
from ._utilities import require_bounded_integer


def integer(n, low, high):
    return require_bounded_integer(n, low, high, 'deployment ID bounds')


def name(n):
    if type(n) is not str or not 1 <= len(n) <= 64 or not n.isascii() or not all(p.isidentifier() for p in n.split('.')):
        raise ValueError('deployment name')
    return n


@dataclass(frozen=True)
class Deployment:
    interface: str
    service: int
    instance: int
    major: int
    minor: int
    methods: tuple
    events: tuple

    def __post_init__(self):
        name(self.interface)
        integer(self.service, 1, 0xfffe)
        integer(self.instance, 1, 0xfffe)
        integer(self.major, 1, 254)
        integer(self.minor, 0, 0xfffffffe)
        seen = set()
        for members, lo, hi in ((self.methods, 1, 0x7fff), (self.events, 0x8000, 0xfffe)):
            if type(members) is not tuple or len(members) > 64:
                raise ValueError('member inventory')
            ids = set()
            for item in members:
                if type(item) is not tuple or len(item) != 2:
                    raise ValueError('member shape')
                label, identifier = item
                name(label)
                integer(identifier, lo, hi)
                if label in seen or identifier in ids:
                    raise ValueError('duplicate deployment member')
                seen.add(label)
                ids.add(identifier)

    def resolve(self, *, interface, service, instance, major, minor, member, event=False):
        if type(event) is not bool:
            raise ValueError('member kind')
        for n in (service, instance, major, minor):
            integer(n, 0, 0xffffffff)
        if (interface, service, instance, major) != (self.interface, self.service, self.instance, self.major) or minor > self.minor:
            raise ValueError('incompatible deployment')
        table = dict(self.events if event else self.methods)
        name(member)
        if member not in table:
            raise ValueError('unmapped member')
        return table[member]


class FixtureProxy:
    """Selected CommonAPI deployment mapped to the existing SOME/IP loopback fixture.

    No generated CommonAPI runtime, Franca parser or external endpoint.
    """
    def __init__(self, deployment, port):
        from .service_someip import SERVICE, INSTANCE, MAJOR, MINOR, METHOD
        if type(deployment) is not Deployment:
            raise ValueError('deployment required')
        if (deployment.service, deployment.instance, deployment.major, deployment.minor) != (
                SERVICE, INSTANCE, MAJOR, MINOR) or deployment.methods != (('echo', METHOD),):
            raise ValueError('unsupported local fixture deployment')
        self.deployment = deployment
        self.port = integer(port, 1, 65535)
        self._session = 0

    def echo(self, value, *, minor):
        import socket
        import struct
        from .service_someip import packet, parse, MAX_PACKET
        d = self.deployment
        member = d.resolve(interface=d.interface, service=d.service, instance=d.instance,
                           major=d.major, minor=minor, member='echo')
        integer(value, 0, 0xffffffff)
        if self._session >= 65535:
            raise ValueError('local fixture correlation exhausted')
        self._session += 1
        session = self._session
        client = 77
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
            peer.settimeout(2)
            peer.connect(('127.0.0.1', self.port))
            peer.send(packet(d.service, member, client, session, d.major, 0, struct.pack('!I', value)))
            response = parse(peer.recv(MAX_PACKET + 1))
        if response[:7] != (d.service, member, client, session, d.major, 0x80, 0) or len(response[7]) != 4:
            raise ValueError('unexpected fixture response identity or size')
        result, = struct.unpack('!I', response[7])
        return result
