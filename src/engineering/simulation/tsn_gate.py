# SPDX-License-Identifier: Apache-2.0
"""Admission test over a declared TSN gate schedule; never configures a network
interface.

The model is a taprio-shaped gate list: a base time, a cycle equal to the sum of the
entry durations, and per-entry queue mask and duration. `admit` decides whether one
frame's serialization time fits the contiguous open window remaining for its traffic class, and
refuses with NOT_STARTED before the base time or SYNC_UNAVAILABLE whenever clock
synchronization is not declared. Guard bands, sendSlope, 802.1Qbu frame preemption,
queue contention, switch behaviour and physical timing are not modelled, so this
module produces no latency bound and makes no conformance claim.
"""
from dataclasses import dataclass
from ._utilities import require_bounded_integer

MAX_NS = 2**63 - 1


def integer(n, lo, hi):
    return require_bounded_integer(n, lo, hi, 'gate field')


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
        for index, e in enumerate(self.entries):
            if phase < e.duration_ns:
                if not e.mask & (1 << tc):
                    return 'GATE_CLOSED'
                tx_ns = (wire_bytes * 8 * 10**9 + self.rate - 1) // self.rate
                remaining = e.duration_ns - phase
                # A gate that stays open across entries (including wrap) does not
                # introduce a closing boundary. Bound the search to one full cycle.
                for step in range(1, len(self.entries) + 1):
                    following = self.entries[(index + step) % len(self.entries)]
                    if not following.mask & (1 << tc):
                        break
                    if step == len(self.entries):
                        return 'ADMITTED'  # all entries open for this class
                    remaining += following.duration_ns
                return 'ADMITTED' if tx_ns <= remaining else 'INSUFFICIENT_WINDOW'
            phase -= e.duration_ns
        raise AssertionError('unreachable phase')
