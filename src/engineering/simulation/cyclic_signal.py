# SPDX-License-Identifier: Apache-2.0
"""Selected cyclic signal timing gate on one declared local observation clock.

Development reference for ZARC-CON-030. No transport driver, electrical timing
measurement, synchronized remote clock or control authority is inferred.
"""
from dataclasses import dataclass

from .transport_freshness import Clock, MAX_NS, integer, name


@dataclass(frozen=True)
class CyclicProfile:
    signal_id: str
    revision: str
    clock: Clock
    start_ns: int
    period_ns: int
    tx_window_ns: int
    receive_deadline_ns: int
    max_uncertainty_ns: int

    def __post_init__(self):
        name(self.signal_id)
        name(self.revision)
        if type(self.clock) is not Clock:
            raise ValueError("declared local clock required")
        integer(self.start_ns)
        integer(self.period_ns, 1)
        integer(self.tx_window_ns, 1, self.period_ns)
        integer(self.receive_deadline_ns, self.tx_window_ns, self.period_ns)
        integer(self.max_uncertainty_ns, 0, self.tx_window_ns)
        if self.start_ns + self.period_ns > MAX_NS:
            raise ValueError("cyclic profile exceeds clock range")

    def boundaries(self, sequence):
        integer(sequence)
        start = self.start_ns + sequence * self.period_ns
        if start + self.period_ns > MAX_NS:
            raise ValueError("cyclic slot exceeds clock range")
        return start, start + self.period_ns


class CyclicSignal:
    """Single-owner, read-only development gate for one signal and epoch.

    The caller supplies actual local timestamps and uncertainty. Transmission
    admission uses a half-open slot; the receive deadline is inclusive except
    at the next slot boundary. No catch-up bursts or implicit retries exist.
    A valid value expires at the next nominal period boundary. A duplicate
    or contradictory sample cannot restore availability. Recreate the session
    only with a newly admitted clock epoch on endpoint restart.
    """

    def __init__(self, profile):
        if type(profile) is not CyclicProfile:
            raise ValueError("cyclic profile required")
        self.profile = profile
        self._tx_sequence = -1
        self._rx_sequence = -1
        self._tx_time = None
        self._rx_time = None
        self._value = None
        self._quality = "UNAVAILABLE"
        self._expires_ns = None

    def _time(self, clock, now_ns, uncertainty_ns, prior):
        if clock != self.profile.clock:
            raise ValueError("clock epoch mismatch")
        integer(now_ns)
        integer(uncertainty_ns, 0, self.profile.max_uncertainty_ns)
        if (prior is not None and now_ns < prior) or now_ns + uncertainty_ns > MAX_NS:
            raise ValueError("invalid or regressing local time")
        return now_ns - uncertainty_ns, now_ns + uncertainty_ns

    def admit_transmit(self, sequence, *, clock, now_ns, uncertainty_ns=0):
        """Authorize at most one transmission attempt inside its allocated window."""
        start, end = self.profile.boundaries(sequence)
        lo, hi = self._time(clock, now_ns, uncertainty_ns, self._tx_time)
        self._tx_time = now_ns
        if sequence <= self._tx_sequence:
            return {"status": "REFUSED_DUPLICATE_OR_REORDERED", "missed_slots": 0}
        if lo < start:
            return {"status": "REFUSED_EARLY_OR_UNCERTAIN", "missed_slots": 0}
        skipped = sequence - self._tx_sequence - 1
        # A late slot is consumed rather than retried or sent as catch-up.
        self._tx_sequence = sequence
        if hi > start + self.profile.tx_window_ns or hi >= end:
            return {"status": "REFUSED_LATE_OR_UNCERTAIN", "missed_slots": skipped + 1}
        return {"status": "ADMITTED", "missed_slots": skipped}

    def receive(self, sequence, *, clock, now_ns, uncertainty_ns=0,
                quality, value):
        """Admit selected signed integer observations; never retain failed values."""
        start, end = self.profile.boundaries(sequence)
        lo, hi = self._time(clock, now_ns, uncertainty_ns, self._rx_time)
        if quality not in ("VALID", "INVALID", "UNAVAILABLE"):
            raise ValueError("unsupported source quality")
        if quality == "VALID":
            integer(value, -(1 << 31), (1 << 31) - 1)
        elif value is not None:
            raise ValueError("unavailable source must not carry a value")
        self._rx_time = now_ns
        if sequence < self._rx_sequence:
            return {"status": "REFUSED_REORDERED", "missed_slots": 0}
        if sequence == self._rx_sequence:
            self._value, self._quality = None, "UNAVAILABLE"
            return {"status": "REFUSED_DUPLICATE", "missed_slots": 0}
        if lo < start:
            return {"status": "REFUSED_EARLY_OR_UNCERTAIN", "missed_slots": 0}
        skipped = sequence - self._rx_sequence - 1
        self._rx_sequence = sequence
        self._expires_ns = end
        self._value, self._quality = None, "UNAVAILABLE"
        if hi > start + self.profile.receive_deadline_ns or hi >= end:
            return {"status": "REFUSED_LATE_OR_UNCERTAIN", "missed_slots": skipped + 1}
        self._quality = quality
        self._value = value
        return {"status": "RECEIVED", "missed_slots": skipped}

    def snapshot(self, *, clock, now_ns, uncertainty_ns=0):
        _, hi = self._time(clock, now_ns, uncertainty_ns, self._rx_time)
        self._rx_time = now_ns
        quality, value = self._quality, self._value
        if self._expires_ns is None or hi >= self._expires_ns:
            quality, value = "UNAVAILABLE", None
            self._quality, self._value = quality, value
        return {"signal_id": self.profile.signal_id, "revision": self.profile.revision,
                "clock_id": clock.id, "boot": clock.boot,
                "sequence": self._rx_sequence if self._rx_sequence >= 0 else None,
                "quality": quality, "value": value,
                "expires_ns": self._expires_ns, "control_authority": False}
