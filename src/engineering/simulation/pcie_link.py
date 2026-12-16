# SPDX-License-Identifier: Apache-2.0
"""Read-only PCIe link observation from an explicitly allocated sysfs device."""
from dataclasses import dataclass
from pathlib import Path
import re

SPEEDS = {'2.5 GT/s': 1, '5.0 GT/s': 2, '8.0 GT/s': 3,
          '16.0 GT/s': 4, '32.0 GT/s': 5, '64.0 GT/s': 6}
WIDTHS = (1, 2, 4, 8, 12, 16, 32)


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
