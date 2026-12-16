# SPDX-License-Identifier: Apache-2.0
"""Observe declared PHY state without mutating network configuration."""
from dataclasses import dataclass

RATES = {'100BASE-T1': 100, '1000BASE-T1': 1000,
         '2.5GBASE-T1': 2500, '5GBASE-T1': 5000, '10GBASE-T1': 10000,
         '100BASE-TX': 100, '1000BASE-T': 1000}


@dataclass(frozen=True)
class LinkSample:
    phy: str
    speed_mbps: int
    carrier: bool
    full_duplex: bool


class Link:
    def __init__(self, phy):
        if type(phy) is not str or phy not in RATES:
            raise ValueError('unsupported PHY profile')
        self.phy = phy
        self.available = False
        self.generation = 0
        self._eligible = False

    def observe(self, sample):
        if (type(sample) is not LinkSample or type(sample.phy) is not str
                or type(sample.speed_mbps) is not int
                or type(sample.carrier) is not bool or type(sample.full_duplex) is not bool):
            raise ValueError('invalid link sample')
        self._eligible = (sample.phy == self.phy and sample.carrier
                          and sample.speed_mbps == RATES[self.phy] and sample.full_duplex)
        if not self._eligible:
            self.available = False
        return self.available

    def recover(self, *, approved):
        if approved is not True or not self._eligible:
            raise ValueError('link recovery not admitted')
        if not self.available:
            self.generation += 1
            self.available = True
        return self.generation
