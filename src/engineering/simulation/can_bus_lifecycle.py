# SPDX-License-Identifier: Apache-2.0
"""Consume trusted CAN controller state reports without transmitting or resetting."""
from dataclasses import dataclass

STATES = frozenset(('ERROR-ACTIVE', 'ERROR-WARNING', 'ERROR-PASSIVE',
                    'BUS-OFF', 'STOPPED', 'SLEEPING'))


@dataclass(frozen=True)
class Status:
    state: str
    available: bool
    generation: int


class Bus:
    def __init__(self):
        self._state = 'UNKNOWN'
        self._available = False
        self._generation = 0
        self._tick = -1

    def observe(self, state, tick):
        if type(state) is not str or state not in STATES:
            raise ValueError('unknown controller state')
        if type(tick) is not int or not self._tick < tick < 2**63:
            raise ValueError('stale controller observation')
        self._state, self._tick = state, tick
        # Conservative profile admits error-active only.
        if state != 'ERROR-ACTIVE':
            self._available = False
        return self.status()

    def recover(self, *, approved):
        if approved is not True or self._state != 'ERROR-ACTIVE':
            raise ValueError('CAN recovery not admitted')
        if not self._available:
            self._generation += 1
            self._available = True
        return self.status()

    def status(self):
        return Status(self._state, self._available, self._generation)

    def link_lost(self):
        self._state, self._available = 'UNKNOWN', False
        return self.status()
