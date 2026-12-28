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
                f"member zoneHealth kind {member.get('kind')!r} type {member.get('type')!r} access {member.get('access')!r}: unsupported health stream; expected a read stream member of @ZoneHealth")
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
                and {"read", "resume"} <= set(rows[0]["supported"]), f"service rows for zoneHealth on provider {provider}: stream service unavailable; expected one row that is discovered, authorized, not revoked and requires and supports read and resume")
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
        #: The source sequence the consumer had reached when it last reconnected. A read below it is
        #: a recovery from the retained buffer, not a live delivery, and the two stay distinguishable
        #: because this marker is written only by `resume`.
        self.resume_watermark = 0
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
                and token == self.token, f"stream state {self.state!r} against {state!r}, consumer {consumer!r} against {self.consumer!r}, token type {type(token).__name__}: stream session mismatch; expected the named consumer to hold the open session token in state {state!r}")
        now = self._time()
        require(now < self.deadline, "host stream lease expired")
        self._prune(now)
        return now

    def declaration(self):
        """The contract's own words for this stream member, verbatim from the admitted bundle.

        A Studio panel needs `unit` and `meaning` to render a value at all. Reading them from the
        bundle the stream is pinned to -- rather than restating them here -- keeps one copy of the
        data model, and the returned `basis` token says out loud that this is a declaration and not an
        observation of execution.
        """
        member = self.bundle.member("zoneHealth")
        return {"member": "zoneHealth", "kind": member["kind"], "type": member["type"],
                "unit": member["unit"], "meaning": member["meaning"],
                "access": member.get("access"),
                "flow": dict(member["flow"]),
                "basis": "ADMITTED_CANDIDATE_DECLARATION_NOT_AN_OBSERVATION",
                "bundle_sha256": self.bundle_sha256}

    def publish(self, provider, value):
        """Copies a real caller-provided typed sample; never generates health."""
        require(self.state != "CLOSED" and provider == self.provider, f"publish provider {provider!r} while the stream state is {self.state!r}: stream producer mismatch; expected the pinned provider of a stream that is not CLOSED")
        require(type(value) is dict and uint(value.get("sequence"), MAX_SEQUENCE)
                and value["sequence"] == self.next_sequence, f"value.sequence {value.get('sequence')!r}: source sequence mismatch; expected an int in 0..{MAX_SEQUENCE} equal to the next sequence {self.next_sequence}")
        self.bundle.validate_member_value("zoneHealth", value, purpose="payload")
        now = self._time()
        self._prune(now)
        if len(self.rows) == self.capacity:
            self.rows.popleft()
            self.capacity_drops += 1
        # `live` here means one specific measurable thing: a consumer session was open at the moment
        # this sample entered the buffer. A sample buffered while no session was open is `recorded`
        # from the instant it lands, and stays so after a resume. The token is fixed at publish time,
        # so a later reconnect cannot upgrade a stored value into a live one.
        self.rows.append((self.next_sequence, now + self.lifetime, deepcopy(value),
                          "live" if self.state == "OPEN" else "recorded"))
        self.next_sequence += 1

    def open(self, consumer, features):
        require(self.state == "CREATED" and consumer == self.consumer and type(features) is tuple
                and len(features) == 2 and set(features) == {"read", "resume"}, f"open state {self.state!r} consumer {consumer!r} features {features!r}: unsupported stream open; expected a CREATED stream, the named consumer and the pair read, resume")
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
        require(type(checkpoint) is int and checkpoint == self.checkpoint, f"resume checkpoint {checkpoint!r}: resume checkpoint mismatch; expected an int equal to the retained checkpoint {self.checkpoint}")
        self.state = "OPEN"
        self.resume_watermark = self.next_sequence
        return self.checkpoint

    def read_next(self, consumer, token):
        self._session(consumer, token, "OPEN")
        require(self.pending is None, "acknowledge or disconnect before next read")
        wanted = self.checkpoint + 1
        declaration = self.declaration()
        identity = {"unit": declaration["unit"], "meaning": declaration["meaning"],
                    "member": "zoneHealth", "bundle_sha256": self.bundle_sha256,
                    "clock": "HOST_MONOTONIC_NOT_SHARED"}
        if wanted == self.next_sequence:
            return {"kind": "EMPTY", "checkpoint": self.checkpoint, **identity,
                    "provenance_state": "unavailable", "reason": "NO_SAMPLE_AT_HEAD",
                    "value": None}
        first = self.rows[0][0] if self.rows else self.next_sequence
        if wanted < first:
            self.pending = ("GAP", first - 1)
            return {"kind": "GAP", "first_missing": wanted, "last_missing": first - 1,
                    "capacity_drops": self.capacity_drops, "expiry_drops": self.expiry_drops,
                    **identity, "provenance_state": "unavailable", "value": None,
                    "reason": "SEQUENCES_EVICTED_BEFORE_DELIVERY"}
        row = next((entry for entry in self.rows if entry[0] == wanted), None)
        require(row is not None, f"read_next wanted sequence {wanted} among retained rows from {first}: inconsistent stream retention; expected a buffered row for the next unread sequence")
        self.pending = ("SAMPLE", wanted)
        # All four states have exactly one spelling here and none of them is an absent field:
        # `live` / `recorded` were fixed when the sample entered the buffer, `unavailable` is the
        # EMPTY and GAP branches above, and `synthetic` is never produced by this class because a
        # provider supplies every value it publishes.
        return {"kind": "SAMPLE", "sequence": wanted, "value": deepcopy(row[2]),
                "ownership": "COPY", "provenance_state": row[3],
                "recovered_after_resume": wanted < self.resume_watermark,
                "retained_from": "IN_MEMORY_BOUNDED_BUFFER",
                **identity, "declaration": declaration}

    def acknowledge(self, consumer, token, sequence, *, gap=False):
        self._session(consumer, token, "OPEN")
        require(type(gap) is bool and type(sequence) is int
                and self.pending == ("GAP" if gap else "SAMPLE", sequence), "unobserved or wrong acknowledgement")
        self.checkpoint = sequence
        self.pending = None
        return self.checkpoint

    def close(self, consumer, token):
        self._session(consumer, token, self.state)
        require(self.state in ("OPEN", "OFFLINE"), f"close while the stream state is {self.state!r}: invalid close; expected an OPEN or OFFLINE stream")
        self.rows.clear()
        self.pending = None
        self.state = "CLOSED"
        return self.checkpoint

    def status(self):
        self._prune(self._time())
        live = sum(1 for row in self.rows if row[3] == "live")
        return {"schema": "zarc.oaif6-health-stream-status/1", "bundle_sha256": self.bundle_sha256,
                "state": self.state, "checkpoint": self.checkpoint, "next_sequence": self.next_sequence,
                "retained": len(self.rows), "capacity_drops": self.capacity_drops, "expiry_drops": self.expiry_drops,
                # Bounded retention stated as facts a consumer can check: the declared ceiling, the
                # declared lifetime, and every drop the buffer actually took. Not a "retention: ok".
                "retention": {"capacity": self.capacity, "lifetime_ns": self.lifetime,
                              "retained": len(self.rows), "headroom": self.capacity - len(self.rows),
                              "capacity_drops": self.capacity_drops,
                              "expiry_drops": self.expiry_drops,
                              "resume_watermark": self.resume_watermark, "durable": False},
                # All four provenance states are named on every status read, including the ones this
                # stream cannot hold. A consumer shown only `live: 3` would have to infer that
                # synthetic is zero; stating it removes the inference.
                "provenance_states": {"live": live, "recorded": len(self.rows) - live,
                                      "synthetic": 0,
                                      "unavailable": self.capacity_drops + self.expiry_drops},
                "synthetic_basis": "NOT_PRODUCED_BY_THIS_STREAM_PROVIDER_ROUTE",
                "declaration": self.declaration(),
                "clock": "HOST_MONOTONIC_NOT_SHARED", "acceptance": "NOT RUN"}
