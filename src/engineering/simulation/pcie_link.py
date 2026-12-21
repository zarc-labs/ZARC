# SPDX-License-Identifier: Apache-2.0
"""Read-only PCIe link observation and a bounded buffer ownership contract.

The link side stays observational: it reads two declared sysfs attributes from
an explicitly allocated device and never writes. The ownership side is pure
in-process bookkeeping over caller-declared identities, so an independent peer
can verify the declared contract, buffer ownership and restart behavior without
implying a physical measurement, an authenticated party or an acceptance.
"""
from dataclasses import dataclass
from pathlib import Path
import re

SPEEDS = {'2.5 GT/s': 1, '5.0 GT/s': 2, '8.0 GT/s': 3,
          '16.0 GT/s': 4, '32.0 GT/s': 5, '64.0 GT/s': 6}
WIDTHS = (1, 2, 4, 8, 12, 16, 32)

# Bounded buffer ownership contract of one declared PCIe binding.
BUFFER_CONTRACT_SCHEMA = 'zarc.pcie-buffer-contract/1'
MAX_BUFFERS = 16
MAX_BUFFER_BYTES = 65536
IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,31}')


@dataclass(frozen=True)
class Link:
    generation: int
    width: int


def sample(device, *, root=Path('/sys/bus/pci/devices')):
    if type(device) is not str or re.fullmatch(r'[0-9a-f]{4}:[0-9a-f]{2}:[01][0-9a-f]\.[0-7]', device) is None:
        raise ValueError('PCI domain:bus:device.function required')
    directory = Path(root) / device
    def read(name):
        with (directory / name).open('r', encoding='ascii') as stream:
            value = stream.read(65)
        if len(value) > 64:
            raise ValueError('attribute bounds')
        return value.strip()
    try:
        speed = read('current_link_speed').removesuffix(' PCIe')
        width = read('current_link_width')
    except OSError:
        return None
    if speed not in SPEEDS or width not in tuple(str(w) for w in WIDTHS):
        return None
    return Link(SPEEDS[speed], int(width))


class Admission:
    def __init__(self, min_generation, min_width):
        if type(min_generation) is not int or min_generation not in SPEEDS.values() or type(min_width) is not int or min_width not in WIDTHS:
            raise ValueError('PCIe allocation')
        self.minimum = Link(min_generation, min_width)
        self.epoch = 0
        self.available = False
        self._eligible = False

    def observe(self, link):
        self._eligible = (type(link) is Link and type(link.generation) is int
                          and link.generation in SPEEDS.values()
                          and type(link.width) is int and link.width in WIDTHS
                          and link.generation >= self.minimum.generation
                          and link.width >= self.minimum.width)
        if not self._eligible:
            self.available = False
        return self.available

    def recover(self, *, approved):
        if approved is not True or not self._eligible:
            raise ValueError('PCIe recovery refused')
        if not self.available:
            self.epoch += 1
            self.available = True
        return self.epoch


def _identity(value, role):
    if type(value) is not str or IDENTIFIER.fullmatch(value) is None:
        raise ValueError(role + ' identity required')
    return value


class BufferContract:
    """Bounded buffer ownership ledger for one declared PCIe binding.

    The owner and the independent peer are caller-declared identities. Nothing
    here authenticates a party, touches hardware or grants acceptance. The
    ledger bounds the buffer count and size, records who holds each buffer and
    in which epoch, and refuses an operation that names a stale epoch, so a
    restart stays observable instead of silently reusing an earlier ownership
    claim.
    """

    def __init__(self, *, owner, peer, buffers=4, buffer_bytes=4096):
        self.owner = _identity(owner, 'owner')
        self.peer = _identity(peer, 'peer')
        if self.owner == self.peer:
            raise ValueError('independent peer required')
        if type(buffers) is not int or not 1 <= buffers <= MAX_BUFFERS:
            raise ValueError('buffer count')
        if type(buffer_bytes) is not int or not 1 <= buffer_bytes <= MAX_BUFFER_BYTES:
            raise ValueError('buffer bounds')
        self.buffers = buffers
        self.buffer_bytes = buffer_bytes
        self.epoch = 0
        self.restarts = 0
        self.transfers = 0
        self._slots = {index: {'state': 'FREE', 'holder': None, 'bytes': 0,
                               'since_epoch': 0} for index in range(buffers)}

    def _slot(self, index):
        if type(index) is not int or index not in self._slots:
            raise ValueError('UNKNOWN_BUFFER')
        return self._slots[index]

    def _check_epoch(self, epoch):
        if epoch is not None and (type(epoch) is not int or epoch != self.epoch):
            raise ValueError('STALE_EPOCH')

    def claim(self, index, *, owner, size, epoch=None):
        slot = self._slot(index)
        self._check_epoch(epoch)
        if owner not in (self.owner, self.peer):
            raise ValueError('UNKNOWN_PARTY')
        if slot['state'] != 'FREE':
            raise ValueError('BUFFER_NOT_FREE')
        if type(size) is not int or not 1 <= size <= self.buffer_bytes:
            raise ValueError('BUFFER_SIZE')
        slot.update(state='HELD', holder=owner, bytes=size, since_epoch=self.epoch)
        return {'decision': 'CLAIMED', 'index': index, 'holder': owner, 'bytes': size,
                'epoch': self.epoch, 'authority': 'CALLER_DECLARED_NOT_AUTHENTICATED',
                'acceptance': 'NOT RUN'}

    def transfer(self, index, *, from_owner, to_owner, epoch=None):
        slot = self._slot(index)
        self._check_epoch(epoch)
        if slot['state'] != 'HELD' or slot['holder'] != from_owner:
            raise ValueError('NOT_OWNER')
        if to_owner not in (self.owner, self.peer) or to_owner == from_owner:
            raise ValueError('UNKNOWN_PARTY')
        slot['holder'] = to_owner
        slot['since_epoch'] = self.epoch
        self.transfers += 1
        return {'decision': 'TRANSFERRED', 'index': index, 'holder': to_owner,
                'epoch': self.epoch, 'authority': 'CALLER_DECLARED_NOT_AUTHENTICATED',
                'acceptance': 'NOT RUN'}

    def release(self, index, *, owner, epoch=None):
        slot = self._slot(index)
        self._check_epoch(epoch)
        if slot['state'] != 'HELD' or slot['holder'] != owner:
            raise ValueError('NOT_OWNER')
        released = slot['bytes']
        slot.update(state='FREE', holder=None, bytes=0, since_epoch=self.epoch)
        return {'decision': 'RELEASED', 'index': index, 'bytes': released,
                'epoch': self.epoch, 'authority': 'CALLER_DECLARED_NOT_AUTHENTICATED',
                'acceptance': 'NOT RUN'}

    def restart(self, *, approved):
        """Invalidate every holding under an approved restart, then advance epoch."""
        if approved is not True:
            raise ValueError('restart refused')
        released = sum(1 for slot in self._slots.values() if slot['state'] == 'HELD')
        for slot in self._slots.values():
            slot.update(state='FREE', holder=None, bytes=0, since_epoch=self.epoch)
        self.epoch += 1
        self.restarts += 1
        return {'decision': 'RESTARTED', 'epoch': self.epoch, 'restarts': self.restarts,
                'released_buffers': released, 'execution_authority': False,
                'acceptance': 'NOT RUN'}

    def peer_view(self):
        """Read-only ledger snapshot an independent peer verifies against."""
        return {'schema': BUFFER_CONTRACT_SCHEMA, 'owner': self.owner, 'peer': self.peer,
                'buffers': self.buffers, 'buffer_bytes': self.buffer_bytes,
                'epoch': self.epoch, 'restarts': self.restarts, 'transfers': self.transfers,
                'ledger': {index: dict(slot) for index, slot in self._slots.items()},
                'authority': 'CALLER_DECLARED_NOT_AUTHENTICATED',
                'execution_authority': False, 'acceptance': 'NOT RUN',
                'limitations': ['Identities and holdings are caller-declared and not authenticated.',
                                'No hardware access: the ledger does not measure a physical binding.']}
