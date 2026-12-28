# SPDX-License-Identifier: Apache-2.0
"""Bounded in-process replay candidate for Genesis OAIF 6 zoneHealth.

Uses the admitted declaration's selected best-effort/source-ordered,
copy-owned, drop-oldest contract. Local host monotonic time only, no durable
delivery, authentication, shared emulator clock or native wire transport.
"""
from collections import deque
from copy import deepcopy
import re
import secrets
from time import monotonic_ns

PIN = re.compile(r"sha256:[0-9a-f]{64}")
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
MAX_CAPACITY = 256
MAX_NS = 60 * 10**9
MAX_SEQUENCE = 2**32 - 1


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identity(value):
    return type(value) is str and IDENTITY.fullmatch(value) is not None


def uint(value, maximum):
    return type(value) is int and 0 <= value <= maximum


class HealthStream:
    """One trusted provider and one named consumer; caller serializes access."""

    def __init__(self, bundle, expected_bundle_sha256, provider, consumer, *,
                 lease_ns=MAX_NS, clock=monotonic_ns):
        require(type(expected_bundle_sha256) is str and PIN.fullmatch(expected_bundle_sha256)
                and bundle.bundle_digest == expected_bundle_sha256, "candidate bundle identity mismatch")
        require(identity(provider) and identity(consumer) and provider != consumer
                and callable(clock) and uint(lease_ns, MAX_NS) and lease_ns > 0, "invalid stream endpoint or lease")
        member = bundle.member("zoneHealth")
        require(member["kind"] == "stream" and member["type"] == "@ZoneHealth" and member["access"] == "read",
                "unsupported health stream")
        flow = member["flow"]
        require(flow["direction"] == "out" and flow["delivery"] == "best-effort" and flow["ordering"] == "source"
                and flow["overflow"] == "drop-oldest" and flow["ownership"] == "copy"
                and uint(flow["capacity"], MAX_CAPACITY) and flow["capacity"] > 0
                and uint(flow["lifetimeNs"], MAX_NS) and flow["lifetimeNs"] > 0,
                "unsupported health flow profile")
        doc = bundle.document()
        rows = [r for r in doc.get("service", []) if r["member"] == "zoneHealth" and r["provider"] == provider]
        require(len(rows) == 1 and rows[0]["discovered"] is True and rows[0]["authorized"] is True
                and rows[0]["revoked"] is False and set(rows[0]["required"]) == {"read", "resume"}
                and {"read", "resume"} <= set(rows[0]["supported"]), "stream service unavailable")
        sessions = [r for r in doc.get("session", []) if r["member"] == "zoneHealth"
                    and r["provider"] == provider and r["consumer"] == consumer]
        require(len(sessions) == 1 and set(sessions[0]["required"]) == {"read", "resume"}
                and {"read", "resume"} <= set(sessions[0]["offered"])
                and sessions[0]["resume"] == "replay", "stream replay profile unavailable")
        # No benchmark checkpoint, time, sequence or lifecycle trace is copied
        # into live state. All runtime state begins empty.
        self.bundle = bundle
        self.bundle_sha256 = expected_bundle_sha256
        self.provider = provider
        self.consumer = consumer
        self.capacity = flow["capacity"]
        self.lifetime = flow["lifetimeNs"]
        self.lease = lease_ns
        self.clock = clock
        self.last_tick = -1
        self.rows = deque()
        self.next_sequence = 1
        self.checkpoint = 0
        self.pending = None
        self.token = None
        self.deadline = None
        self.state = "CREATED"
        self.capacity_drops = 0
        self.expiry_drops = 0

    def _time(self):
        now = self.clock()
        require(type(now) is int and now >= 0 and now >= self.last_tick, "host monotonic clock regressed")
        self.last_tick = now
        return now

    def _prune(self, now):
        while self.rows and self.rows[0][1] <= now:
            self.rows.popleft()
            self.expiry_drops += 1

    def _session(self, consumer, token, state):
        require(self.state == state and consumer == self.consumer and type(token) is str
                and token == self.token, "stream session mismatch")
        now = self._time()
        require(now < self.deadline, "host stream lease expired")
        self._prune(now)
        return now

    def publish(self, provider, value):
        """Copies a real caller-provided typed sample; never generates health."""
        require(self.state != "CLOSED" and provider == self.provider, "stream producer mismatch")
        require(type(value) is dict and uint(value.get("sequence"), MAX_SEQUENCE)
                and value["sequence"] == self.next_sequence, "source sequence mismatch")
        self.bundle.validate_member_value("zoneHealth", value, purpose="payload")
        now = self._time()
        self._prune(now)
        if len(self.rows) == self.capacity:
            self.rows.popleft()
            self.capacity_drops += 1
        self.rows.append((self.next_sequence, now + self.lifetime, deepcopy(value)))
        self.next_sequence += 1

    def open(self, consumer, features):
        require(self.state == "CREATED" and consumer == self.consumer and type(features) is tuple
                and len(features) == 2 and set(features) == {"read", "resume"}, "unsupported stream open")
        now = self._time()
        self._prune(now)
        self.token = secrets.token_hex(16)
        self.deadline = now + self.lease
        self.state = "OPEN"
        return {"session": self.token, "checkpoint": self.checkpoint, "state": self.state,
                "bundle_sha256": self.bundle_sha256, "scope": "LOCAL_COPY_REPLAY_NOT_AUTHENTICATED"}

    def disconnect(self, consumer, token):
        self._session(consumer, token, "OPEN")
        self.pending = None
        self.state = "OFFLINE"
        return self.checkpoint

    def resume(self, consumer, token, checkpoint):
        self._session(consumer, token, "OFFLINE")
        require(type(checkpoint) is int and checkpoint == self.checkpoint, "resume checkpoint mismatch")
        self.state = "OPEN"
        return self.checkpoint

    def read_next(self, consumer, token):
        self._session(consumer, token, "OPEN")
        require(self.pending is None, "acknowledge or disconnect before next read")
        wanted = self.checkpoint + 1
        if wanted == self.next_sequence:
            return {"kind": "EMPTY", "checkpoint": self.checkpoint}
        first = self.rows[0][0] if self.rows else self.next_sequence
        if wanted < first:
            self.pending = ("GAP", first - 1)
            return {"kind": "GAP", "first_missing": wanted, "last_missing": first - 1,
                    "capacity_drops": self.capacity_drops, "expiry_drops": self.expiry_drops}
        row = next((entry for entry in self.rows if entry[0] == wanted), None)
        require(row is not None, "inconsistent stream retention")
        self.pending = ("SAMPLE", wanted)
        return {"kind": "SAMPLE", "sequence": wanted, "value": deepcopy(row[2]), "ownership": "COPY"}

    def acknowledge(self, consumer, token, sequence, *, gap=False):
        self._session(consumer, token, "OPEN")
        require(type(gap) is bool and type(sequence) is int
                and self.pending == ("GAP" if gap else "SAMPLE", sequence), "unobserved or wrong acknowledgement")
        self.checkpoint = sequence
        self.pending = None
        return self.checkpoint

    def close(self, consumer, token):
        self._session(consumer, token, self.state)
        require(self.state in ("OPEN", "OFFLINE"), "invalid close")
        self.rows.clear()
        self.pending = None
        self.state = "CLOSED"
        return self.checkpoint

    def status(self):
        self._prune(self._time())
        return {"schema": "zarc.oaif6-health-stream-status/1", "bundle_sha256": self.bundle_sha256,
                "state": self.state, "checkpoint": self.checkpoint, "next_sequence": self.next_sequence,
                "retained": len(self.rows), "capacity_drops": self.capacity_drops, "expiry_drops": self.expiry_drops,
                "clock": "HOST_MONOTONIC_NOT_SHARED", "acceptance": "NOT RUN"}
