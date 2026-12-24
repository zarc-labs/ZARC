# SPDX-License-Identifier: Apache-2.0
"""Consume trusted clock-provider observations; no PTP clock discipline."""
from dataclasses import dataclass
from ._utilities import require_bounded_integer

LIMIT = 2**63 - 1


def integer(n, low=0, high=LIMIT):
    return require_bounded_integer(n, low, high, 'clock field')


@dataclass(frozen=True)
class Quality:
    state: str
    epoch: int
    grandmaster: str | None
    uncertainty_ns: int | None


class ClockQuality:
    def __init__(self, max_age_ns, max_error_ns):
        self._age = integer(max_age_ns, 1)
        self._error = integer(max_error_ns, 1)
        self._tick = 0
        self._epoch = 0
        self._sample = None
        self._identity = None

    def observe(self, tick, grandmaster, offset_ns, uncertainty_ns, *, locked, measurement_age_ns=0):
        integer(tick, self._tick)
        if (type(grandmaster) is not str or len(grandmaster) != 16
                or any(c not in '0123456789abcdef' for c in grandmaster)
                or type(locked) is not bool):
            raise ValueError('clock provider identity or state')
        integer(offset_ns, -LIMIT)
        integer(uncertainty_ns)
        integer(measurement_age_ns)
        if self._sample is not None and tick <= self._sample[0]:
            raise ValueError('duplicate clock observation')
        was_valid = self.status(tick).state == 'SYNCHRONIZED'
        valid = (locked and measurement_age_ns < self._age
                 and abs(offset_ns) + uncertainty_ns <= self._error)
        if valid and (not was_valid or grandmaster != self._identity):
            self._epoch += 1
        self._identity = grandmaster
        self._sample = (tick, valid, abs(offset_ns) + uncertainty_ns, measurement_age_ns)
        self._tick = tick
        return self.status(tick)

    def invalidate(self, tick):
        integer(tick, self._tick)
        self._sample = None
        return self.status(tick)

    def status(self, tick):
        integer(tick, self._tick)
        self._tick = tick
        sample = self._sample
        if sample is None or not sample[1] or tick - sample[0] + sample[3] >= self._age:
            return Quality('UNAVAILABLE', self._epoch, None, None)
        return Quality('SYNCHRONIZED', self._epoch, self._identity, sample[2])
