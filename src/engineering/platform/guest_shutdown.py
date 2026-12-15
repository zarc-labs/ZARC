# SPDX-License-Identifier: Apache-2.0
"""Bounded read-only aggregation of guest shutdown readiness (ZARC-HOST-008).

A trusted local owner provides clock and already-authenticated guest
observations. This module never sends shutdown commands or grants authority.
Each coordination object represents one request in one admitted host epoch.
"""
from dataclasses import dataclass
import re

MAX_TICK = (1 << 63) - 1
MAX_GUESTS = 64
FALLBACKS = ("HOLD_FOR_REVIEW", "DEGRADED_SHUTDOWN_REVIEW")


def _identity(value):
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value):
        raise ValueError("invalid guest or policy identity")
    return value


def _tick(value):
    if type(value) is not int or not 0 <= value <= MAX_TICK:
        raise ValueError("invalid bounded tick")
    return value


@dataclass(frozen=True)
class Guest:
    identity: str
    epoch: int
    max_age: int

    def __post_init__(self):
        _identity(self.identity)
        if not _tick(self.epoch) or not _tick(self.max_age):
            raise ValueError("positive epoch and freshness budget required")


class GuestShutdown:
    """One bounded request; missing or revoked readiness cannot grant completion."""

    def __init__(self, guests, *, request, host_epoch, started, timeout,
                 fallback, policy_ref):
        if type(guests) is not tuple or not 1 <= len(guests) <= MAX_GUESTS:
            raise ValueError("bounded required guest inventory")
        if any(type(guest) is not Guest for guest in guests):
            raise ValueError("invalid guest allocation")
        self._guests = {guest.identity: guest for guest in guests}
        if len(self._guests) != len(guests):
            raise ValueError("duplicate guest")
        if not _tick(request) or not _tick(host_epoch) or not _tick(timeout):
            raise ValueError("positive request, epoch and timeout required")
        if _tick(started) > MAX_TICK - timeout or fallback not in FALLBACKS:
            raise ValueError("deadline overflow or unsupported fallback")
        self._request, self._host_epoch = request, host_epoch
        self._started, self._deadline = started, started + timeout
        self._policy_ref = _identity(policy_ref)
        self._fallback = fallback
        self._now = started
        self._observations = {}
        self._terminal = None

    def advance(self, now, *, trusted):
        if trusted is not True or _tick(now) < self._now:
            raise ValueError("trusted monotonic clock required")
        self._now = now
        if self._terminal is None and now >= self._deadline:
            self._terminal = "TIMED_OUT"

    def observe(self, identity, *, host_epoch, request, guest_epoch, sequence,
                sampled_at, ready, received_at, trusted):
        if trusted is not True:
            raise ValueError("untrusted guest observation")
        self.advance(received_at, trusted=trusted)
        if self._terminal is not None:
            return "CLOSED"
        guest = self._guests.get(_identity(identity))
        if (guest is None or _tick(host_epoch) != self._host_epoch
                or _tick(request) != self._request or _tick(guest_epoch) != guest.epoch):
            return "WRONG_SCOPE"
        if type(ready) is not bool or not _tick(sequence):
            raise ValueError("invalid observation readiness or sequence")
        if not self._started <= _tick(sampled_at) <= self._now:
            return "WRONG_CLOCK"
        if self._now - sampled_at > guest.max_age:
            return "EXPIRED"
        previous = self._observations.get(identity)
        if previous is not None and (sequence <= previous[0] or sampled_at < previous[1]):
            return "STALE"
        self._observations[identity] = (sequence, sampled_at, ready)
        return "RECORDED"

    def guest_restart(self, identity, *, host_epoch, request, guest_epoch, now, trusted):
        """A restarted allocated guest invalidates this entire request."""
        self.advance(now, trusted=trusted)
        guest = self._guests.get(_identity(identity))
        if (guest is None or _tick(host_epoch) != self._host_epoch
                or _tick(request) != self._request or _tick(guest_epoch) <= guest.epoch):
            return "WRONG_SCOPE"
        if self._terminal is not None:
            return "CLOSED"
        self._terminal = "GUEST_RESTARTED"
        return "INVALIDATED"

    def snapshot(self):
        rows = {}
        for identity, guest in sorted(self._guests.items()):
            observation = self._observations.get(identity)
            if observation is None:
                rows[identity] = "MISSING"
            elif self._now - observation[1] > guest.max_age:
                rows[identity] = "STALE"
            else:
                rows[identity] = "READY" if observation[2] else "NOT_READY"
        all_ready = self._terminal is None and all(state == "READY" for state in rows.values())
        state = self._terminal or ("ALL_READY_OBSERVED" if all_ready else "WAITING")
        return {"request": self._request, "host_epoch": self._host_epoch,
                "tick": self._now, "deadline": self._deadline, "guests": rows,
                "state": state, "all_ready": all_ready,
                "fallback": self._fallback if self._terminal is not None else None,
                "policy_ref": self._policy_ref, "control_authority": False,
                "acceptance": "NOT RUN"}
