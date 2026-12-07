# SPDX-License-Identifier: MIT
"""Host deployment contract for generated CommonAPI bindings; no generator."""
from dataclasses import dataclass


def integer(n, low, high):
    if type(n) is not int or not low <= n <= high:
        raise ValueError('deployment ID bounds')
    return n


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
