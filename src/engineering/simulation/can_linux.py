# SPDX-License-Identifier: Apache-2.0
"""Read-only SocketCAN controller status; never configures or transmits."""
from dataclasses import dataclass
import json
import re
import shutil
import subprocess

from .can_bus_lifecycle import Bus, STATES
from ._utilities import require_bounded_integer


def integer(value, low, high):
    return require_bounded_integer(value, low, high, 'CAN numeric field')


def name(value):
    if type(value) is not str or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,14}', value) is None:
        raise ValueError('allocated interface name required')
    return value


@dataclass(frozen=True)
class Allocation:
    interface: str
    bitrate: int
    data_bitrate: int | None = None

    def __post_init__(self):
        name(self.interface)
        integer(self.bitrate, 1, 1000000)
        if self.data_bitrate is not None:
            integer(self.data_bitrate, self.bitrate, 10000000)


@dataclass(frozen=True)
class Sample:
    index: int
    state: str
    compatible: bool


def parse(raw, allocation):
    if type(allocation) is not Allocation or type(raw) is not str or len(raw) > 65536:
        raise ValueError('CAN status bounds')
    records = json.loads(raw)
    if type(records) is not list or len(records) != 1 or type(records[0]) is not dict:
        raise ValueError('one allocated CAN link required')
    link = records[0]
    if link.get('ifname') != allocation.interface:
        raise ValueError('interface identity mismatch')
    index = integer(link.get('ifindex'), 1, 0x7fffffff)
    info = link.get('linkinfo')
    if type(info) is not dict or info.get('info_kind') != 'can':
        raise ValueError('physical SocketCAN controller required')
    data = info.get('info_data')
    if type(data) is not dict or data.get('state') not in STATES:
        raise ValueError('unknown CAN controller status')
    state = data['state']
    flags, modes = link.get('flags'), data.get('ctrlmode', [])
    if (type(flags) is not list or type(modes) is not list
            or any(type(x) is not str for x in flags + modes)):
        raise ValueError('unsupported controller flags')
    def bitrate(key):
        timing = data.get(key)
        if type(timing) is dict:
            return integer(timing.get('bitrate'), 1, 10000000)
        return integer(data.get(key + '_bitrate'), 1, 10000000)
    nominal = bitrate('bittiming')
    fd = allocation.data_bitrate is not None
    compatible = ('UP' in flags and link.get('mtu') == (72 if fd else 16)
                  and ('FD' in modes) == fd and nominal == allocation.bitrate
                  and not set(modes) & {'LOOPBACK', 'FD-NON-ISO', 'PRESUME-ACK', 'LISTEN-ONLY'})
    if fd:
        compatible = compatible and bitrate('data_bittiming') == allocation.data_bitrate
    return Sample(index, state, compatible)


def read(allocation):
    ip = shutil.which('ip')
    if not ip:
        raise RuntimeError('iproute2 unavailable')
    result = subprocess.run([ip, '-details', '-json', 'link', 'show', 'dev', allocation.interface],
                            capture_output=True, text=True, timeout=3, check=True)
    return parse(result.stdout, allocation)


class Provider:
    def __init__(self, allocation):
        if type(allocation) is not Allocation:
            raise ValueError('allocated controller required')
        self.allocation, self.bus = allocation, Bus()
        self._index = None
        self._tick = -1

    def poll(self, tick):
        integer(tick, self._tick + 1, 2**63 - 1)
        self._tick = tick
        try:
            sample = read(self.allocation)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
            self._index = None
            return self.bus.link_lost()
        if self._index != sample.index:
            self.bus.link_lost()
            self._index = sample.index
        if not sample.compatible:
            return self.bus.link_lost()
        return self.bus.observe(sample.state, tick)

    def recover(self, tick, *, approved):
        self.poll(tick)
        return self.bus.recover(approved=approved)
