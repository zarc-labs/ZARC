# SPDX-License-Identifier: Apache-2.0
"""Logical time-aware gate model; never configures a network interface."""
from dataclasses import dataclass

MAX_NS = 2**63 - 1


def integer(n, lo, hi):
    if type(n) is not int or not lo <= n <= hi:
        raise ValueError('gate field')
    return n


@dataclass(frozen=True)
class Entry:
    mask: int
    duration_ns: int


class GateSchedule:
    def __init__(self, entries, *, classes, base_ns, rate_bps):
        self.classes = integer(classes, 1, 8)
        self.base_ns = integer(base_ns, 0, MAX_NS)
        self.rate = integer(rate_bps, 1, 10**11)
        if type(entries) is not tuple or not 1 <= len(entries) <= 256:
            raise ValueError('gate list size')
        for entry in entries:
            if type(entry) is not Entry:
                raise ValueError('gate entry')
            integer(entry.mask, 0, (1 << classes) - 1)
            integer(entry.duration_ns, 1, MAX_NS)
        self.entries = entries
        self.cycle = integer(sum(e.duration_ns for e in entries), 1, MAX_NS)

    def admit(self, tc, now_ns, wire_bytes, *, synchronized):
        integer(tc, 0, self.classes - 1)
        integer(now_ns, 0, MAX_NS)
        integer(wire_bytes, 1, 16384)
        if synchronized is not True:
            return 'SYNC_UNAVAILABLE'
        if now_ns < self.base_ns:
            return 'NOT_STARTED'
        phase = (now_ns - self.base_ns) % self.cycle
        for e in self.entries:
            if phase < e.duration_ns:
                if not e.mask & (1 << tc):
                    return 'GATE_CLOSED'
                tx_ns = (wire_bytes * 8 * 10**9 + self.rate - 1) // self.rate
                return 'ADMITTED' if tx_ns <= e.duration_ns - phase else 'INSUFFICIENT_WINDOW'
            phase -= e.duration_ns
        raise AssertionError('unreachable phase')
