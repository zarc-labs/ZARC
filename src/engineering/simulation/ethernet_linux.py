# SPDX-License-Identifier: Apache-2.0
"""Read-only Linux interface observation; no network or PHY configuration."""
from pathlib import Path
import re

from .ethernet_link import Link, LinkSample, RATES


def name(interface):
    if (type(interface) is not str or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,14}', interface) is None
            or interface == 'lo'):
        raise ValueError('allocated non-loopback interface name required')
    return interface


def field(directory, key):
    with (directory / key).open('r', encoding='ascii') as stream:
        value = stream.read(65)
    if len(value) > 64:
        raise ValueError('interface attribute too long')
    return value.strip()


def sample(interface, phy, *, root=Path('/sys/class/net')):
    """The owner supplies the PHY identity; sysfs does not prove that identity."""
    name(interface)
    if type(phy) is not str or phy not in RATES:
        raise ValueError('unsupported allocated PHY profile')
    directory = Path(root) / interface
    try:
        index = field(directory, 'ifindex')
        carrier = field(directory, 'carrier')
        if not index.isdecimal() or not 1 <= int(index) <= 0x7fffffff or carrier not in ('0', '1'):
            raise ValueError('invalid link identity or carrier')
        if carrier == '0':
            return int(index), LinkSample(phy, 0, False, False)
        speed, duplex = field(directory, 'speed'), field(directory, 'duplex')
        if not speed.isdecimal() or not 1 <= int(speed) <= 100000 or duplex not in ('full', 'half'):
            raise ValueError('unknown speed or duplex')
        if field(directory, 'ifindex') != index or field(directory, 'carrier') != '1':
            return None
        return int(index), LinkSample(phy, int(speed), True, duplex == 'full')
    except (OSError, UnicodeError, ValueError):
        return None


class Provider:
    def __init__(self, interface, phy, *, root=Path('/sys/class/net')):
        self.interface = name(interface)
        self.link = Link(phy)
        self._root = root
        self._index = None

    def poll(self):
        current = sample(self.interface, self.link.phy, root=self._root)
        if current is None:
            self.link.observe(LinkSample(self.link.phy, 0, False, False))
            self._index = None
            return False
        index, observation = current
        if index != self._index:
            self.link.observe(LinkSample(self.link.phy, 0, False, False))
            self._index = index
        return self.link.observe(observation)

    def recover(self, *, approved):
        self.poll()
        return self.link.recover(approved=approved)
