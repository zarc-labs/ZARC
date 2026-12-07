# SPDX-License-Identifier: MIT
"""Selected passive CANopen CC heartbeat observation; never sends NMT commands."""
from dataclasses import dataclass

STATES = {0: 'BOOTUP', 4: 'STOPPED', 5: 'OPERATIONAL', 127: 'PRE_OPERATIONAL'}
MAX_TICK = 2**63 - 1


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('integer range')
    return value


def decode(identifier, payload):
    integer(identifier, 0x701, 0x77f)
    if type(payload) is not bytes or len(payload) != 1 or payload[0] not in STATES:
        raise ValueError('unsupported heartbeat or boot-up')
    return identifier - 0x700, STATES[payload[0]]


@dataclass(frozen=True)
class Observation:
    state: str
    generation: int
    age_ms: int | None


class Monitor:
    def __init__(self, nodes):
        if type(nodes) is not dict or not 1 <= len(nodes) <= 127:
            raise ValueError('node inventory')
        self._limits = {integer(node, 1, 127): integer(period, 1, 60000)
                        for node, period in nodes.items()}
        self._last = {}
        self._generations = dict.fromkeys(self._limits, 0)
        self._tick = 0

    def observe(self, identifier, payload, tick):
        node, state = decode(identifier, payload)
        integer(tick, self._tick, MAX_TICK)
        if node not in self._limits:
            raise ValueError('node not admitted')
        previous = self._last.get(node)
        if previous is not None and tick <= previous[0]:
            raise ValueError('duplicate or stale observation')
        if state == 'BOOTUP':
            self._generations[node] += 1
        self._last[node] = (tick, state)
        self._tick = tick
        return self.status(node, tick)

    def status(self, node, tick):
        integer(node, 1, 127)
        integer(tick, self._tick, MAX_TICK)
        if node not in self._limits:
            raise ValueError('node not admitted')
        self._tick = tick
        previous = self._last.get(node)
        generation = self._generations[node]
        if previous is None:
            return Observation('UNAVAILABLE', generation, None)
        age = tick - previous[0]
        state = previous[1] if age < self._limits[node] else 'UNAVAILABLE'
        return Observation(state, generation, age)
