"""Bounded read-only observation receiver and local stream fixture."""
# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass, field
from copy import deepcopy
from engineering.platform.reset_admission import assess_reset
import re
import time

from . import typed_observation as wire


class ReceiverError(ValueError):
    """Invalid receiver configuration, state transition or stream frame."""


# Declared delivery profiles. An unordered profile carries no increasing-sequence
# claim, so the receiver must not report one for it and must not refuse a
# reordered identity as a regression. See ZARC-TEC-013 acceptance criteria.
DELIVERY_PROFILES = ("ordered", "unordered")
SEQUENCE_CLAIMS = {"ordered": "INCREASING_GENERATION", "unordered": "NOT CLAIMED"}
# Bounded per-link memory of admitted generation identities, so a reused
# sequence identity stays distinguishable from a fresh sample.
MAX_RECENT_IDENTITIES = 64
GENERATION_TOP = wire.U32
# The view status vocabulary and the allocated per-consumer response
# vocabulary. The response table itself is declared per consumer, never
# inferred from the status alone (ZARC-TEC-012).
CONSUMER_VIEW_STATUSES = ("LINK_DOWN", "UNSYNCHRONIZED", "SNAPSHOT_REQUIRED", "TIME_UNCERTAIN",
                          "STALE", "UNKNOWN_QUALITY", "INVALID_QUALITY", "AVAILABLE")
CONSUMER_RESPONSES = ("ACCEPT_VALUE", "DEGRADED_USE", "UNAVAILABLE")


def _uint(value, upper=wire.U32, lower=0):
    if type(value) is not int or not lower <= value <= upper:
        raise ReceiverError("INTEGER_RANGE")
    return value


def _id(value):
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", value):
        raise ReceiverError("IDENTITY")
    return value


@dataclass(frozen=True)
class Route:
    link: str
    producer: str
    producer_clock: str
    binding: str
    max_age: int
    delivery: str = "ordered"

    def __post_init__(self):
        for value in (self.link, self.producer, self.producer_clock):
            _id(value)
        if self.binding not in ("json", "cbor", "protobuf"):
            raise ReceiverError("BINDING")
        _uint(self.max_age, lower=1)
        if self.delivery not in DELIVERY_PROFILES:
            raise ReceiverError("DELIVERY_PROFILE")


@dataclass(frozen=True)
class Clock:
    """Trusted mapping: receiver_tick = producer_tick + offset (+/- uncertainty)."""
    producer_clock: str
    receiver_clock: str
    sync_epoch: int
    offset: int
    uncertainty: int
    # None/zero defaults retain the exact logical-time fixture contract.
    producer_anchor: int | None = None
    receiver_valid_until: int | None = None
    drift_ppm: int = 0

    def __post_init__(self):
        _id(self.producer_clock)
        _id(self.receiver_clock)
        _uint(self.sync_epoch, lower=1)
        if type(self.offset) is not int or not -wire.U32 <= self.offset <= wire.U32:
            raise ReceiverError("OFFSET")
        _uint(self.uncertainty)
        _uint(self.drift_ppm, 1000000)
        if (self.producer_anchor is None) != (self.receiver_valid_until is None):
            raise ReceiverError("CLOCK_VALIDITY")
        if self.producer_anchor is None:
            if self.drift_ppm:
                raise ReceiverError("CLOCK_VALIDITY")
        else:
            _uint(self.producer_anchor)
            _uint(self.receiver_valid_until, 2**63 - 1)
            if self.receiver_valid_until < self.producer_anchor + self.offset + self.uncertainty:
                raise ReceiverError("CLOCK_VALIDITY")


@dataclass
class _Link:
    route: Route
    session: int = 0
    epoch: int = 0
    opened: bool = False
    clock: Clock | None = None
    sync_epoch: int = 0
    last: dict | None = None  # highest admitted structurally valid generation
    needs_snapshot: bool = True
    conflict_generation: int | None = None
    arrival_age: tuple[int, int] | None = None
    reset_policy: dict | None = None
    last_accepted_snapshot: bool = False
    # Bounded admitted generation identities of the current epoch/session.
    recent: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ConsumerPolicy:
    """Allocated per-consumer response table (ZARC-TEC-012).

    A consumer declares which view status maps to which allocated response.
    A status the table does not declare receives no response at all, so an
    invalid, missing, out-of-range or stale input can never be dressed up as
    a valid result by an undeclared consumer. ACCEPT_VALUE is only ever
    allocatable against AVAILABLE.
    """
    consumer: str
    responses: object

    def __post_init__(self):
        _id(self.consumer)
        if type(self.responses) not in (dict, tuple) or not self.responses:
            raise ReceiverError("CONSUMER_POLICY")
        table = {}
        for status, response in self.responses.items():
            if status not in CONSUMER_VIEW_STATUSES or response not in CONSUMER_RESPONSES:
                raise ReceiverError("CONSUMER_POLICY")
            if status in table:
                raise ReceiverError("CONSUMER_POLICY")
            if response == "ACCEPT_VALUE" and status != "AVAILABLE":
                raise ReceiverError("CONSUMER_POLICY")
            table[status] = response
        object.__setattr__(self, "responses", tuple(sorted(table.items())))


class Receiver:
    """Single-owner logical-time fixture; no operations or authentication."""
    def __init__(self, routes, receiver_clock="host"):
        self._clock_id = _id(receiver_clock)
        if type(routes) not in (list, tuple) or not 1 <= len(routes) <= 16:
            raise ReceiverError("ROUTE_CAPACITY")
        if any(type(route) is not Route for route in routes):
            raise ReceiverError("ROUTE_TYPE")
        if len({r.link for r in routes}) != len(routes) or len({r.producer for r in routes}) != len(routes):
            raise ReceiverError("DUPLICATE_ROUTE")
        self._links = {route.link: _Link(route) for route in routes}
        self._now = 0

    def _link(self, link):
        _id(link)
        if link not in self._links:
            raise ReceiverError("UNKNOWN_LINK")
        return self._links[link]

    def _session(self, link, session):
        state = self._link(link)
        _uint(session, lower=1)
        if not state.opened or session != state.session:
            raise ReceiverError("SESSION")
        return state

    def _check_clock(self, state, clock):
        if type(clock) is not Clock or clock.producer_clock != state.route.producer_clock or clock.receiver_clock != self._clock_id:
            raise ReceiverError("CLOCK_IDENTITY")
        if clock.receiver_valid_until is not None and self._now > clock.receiver_valid_until:
            raise ReceiverError("CLOCK_EXPIRED")
        if clock.sync_epoch <= state.sync_epoch:
            raise ReceiverError("SYNC_EPOCH")

    def advance(self, now):
        _uint(now, 2**63 - 1)
        if now < self._now:
            raise ReceiverError("CLOCK_REGRESSION")
        self._now = now

    def open(self, link, session, epoch, clock=None):
        state = self._link(link)
        _uint(session, lower=1)
        _uint(epoch, lower=1)
        if state.opened or session <= state.session or epoch < state.epoch:
            raise ReceiverError("OPEN_STATE")
        if state.reset_policy is not None and epoch != state.epoch:
            raise ReceiverError("RESET_EPOCH")
        if clock is not None:
            self._check_clock(state, clock)
        if epoch != state.epoch:
            state.last = None
            state.conflict_generation = None
        state.arrival_age = None
        # A new approved session (and epoch where declared) is the only thing
        # that retires previously admitted generation identities.
        state.recent.clear()
        state.session, state.epoch, state.opened = session, epoch, True
        state.clock, state.needs_snapshot = clock, True
        if clock is not None:
            state.sync_epoch = clock.sync_epoch

    def set_clock(self, link, session, clock):
        state = self._session(link, session)
        self._check_clock(state, clock)
        state.clock, state.sync_epoch = clock, clock.sync_epoch
        state.arrival_age = None
        state.needs_snapshot = True

    def lose_clock(self, link, session):
        state = self._session(link, session)
        state.clock = None
        state.arrival_age = None
        state.needs_snapshot = True

    def close(self, link, session):
        state = self._session(link, session)
        state.opened = False
        state.clock = None
        state.arrival_age = None
        state.needs_snapshot = True

    def begin_reset(self, link, session, *, new_epoch, cause,
                    allowed_retention_causes, expected_schema, retained):
        """Trusted producer reset notification; invalidate the actual link state.

        This single-owner receiver does not authenticate reset metadata or
        close an externally owned socket. The old session is immediately
        unusable even if that socket remains open. Retention is copied,
        never exposed before a new synchronized, current snapshot.
        """
        state = self._session(link, session)
        args = dict(previous_epoch=state.epoch, current_epoch=new_epoch,
                    cause=cause, allowed_retention_causes=deepcopy(allowed_retention_causes),
                    expected_schema=expected_schema, retained=deepcopy(retained))
        result = assess_reset(**args, snapshot=None)
        self.close(link, session)
        state.epoch = new_epoch
        state.last = None
        state.conflict_generation = None
        state.reset_policy = args
        return {**result, "prior_sessions": "INVALIDATED_RECEIVER_LINK"}

    def complete_reset(self, link, session):
        """Release retained bytes once, only after actual receiver recovery.

        Admission requires a new session, new clock mapping and an accepted
        current-epoch snapshot with available quality and bounded freshness.
        An observation event cannot substitute for snapshot recovery.
        """
        state = self._session(link, session)
        if state.reset_policy is None:
            raise ReceiverError("RESET_NOT_PENDING")
        view = self.view(link)
        snapshot = None
        if view["status"] == "AVAILABLE" and not state.needs_snapshot and state.last_accepted_snapshot:
            snapshot = dict(epoch=state.epoch, generation=state.last["generation"],
                            complete=True, valid=True)
        result = assess_reset(**state.reset_policy, snapshot=snapshot)
        if result["candidate_recovery"] == "REVIEW_READY":
            state.reset_policy = None
        return {**result, "prior_sessions": "INVALIDATED_RECEIVER_LINK"}

    def receive(self, link, session, kind, payload):
        state = self._session(link, session)
        if kind not in ("snapshot", "event"):
            raise ReceiverError("KIND")
        record = wire.decode(payload, state.route.binding)
        if record["producer"] != state.route.producer or record["epoch"] != state.epoch:
            raise ReceiverError("PRODUCER_OR_EPOCH")
        last = state.last
        if state.conflict_generation is not None and record["generation"] <= state.conflict_generation:
            raise ReceiverError("GENERATION_CONFLICT")
        if state.route.delivery == "unordered":
            # An unordered profile inherits no increasing-sequence claim, so a
            # reordered identity is admissible and only a reused identity is
            # refused. The bounded admitted identities carry that distinction.
            outcome = self._reused_identity(state, record, kind)
            if outcome is not None:
                return outcome
        elif last is not None:
            if record["generation"] < last["generation"]:
                if last["generation"] == GENERATION_TOP:
                    # uint32 generation counter wrap. The lower identity is a
                    # reused sequence identity and never a fresh sample until the
                    # approved epoch or session semantics were re-opened.
                    raise ReceiverError("GENERATION_WRAP")
                raise ReceiverError("OBSERVATION_REGRESSION")
            if record["generation"] == last["generation"]:
                if record != last:
                    state.needs_snapshot = True
                    state.conflict_generation = record["generation"]
                    raise ReceiverError("GENERATION_CONFLICT")
                if kind == "event":
                    return "DUPLICATE"
            if record["tick"] < last["tick"]:
                raise ReceiverError("OBSERVATION_REGRESSION")
        if kind == "event" and (state.needs_snapshot or last is None
                                or (state.route.delivery != "unordered"
                                    and record["generation"] != last["generation"] + 1)):
            state.last, state.needs_snapshot = record, True
            state.arrival_age = None
            self._remember(state, record)
            return "SNAPSHOT_REQUIRED"
        state.last = record
        state.last_accepted_snapshot = kind == "snapshot"
        state.needs_snapshot = False
        state.conflict_generation = None
        state.arrival_age = self._age(state, record)
        self._remember(state, record)
        return "ACCEPTED"

    def _reused_identity(self, state, record, kind):
        """Classify a record against the admitted identities retained for this link.

        Returns None when the generation identity is new and may be admitted,
        "DUPLICATE" or "SNAPSHOT_REQUIRED" for a benign byte-identical re-send,
        and refuses a reused identity that carries a different payload.
        """
        retained = state.recent.get(record["generation"])
        if retained is None:
            return None
        if retained != record:
            state.needs_snapshot = True
            state.conflict_generation = record["generation"]
            raise ReceiverError("GENERATION_CONFLICT")
        if kind == "event":
            # A benign re-send never refreshes the retained sample, and one
            # re-sent while a fresh baseline is still missing stays unusable.
            return "SNAPSHOT_REQUIRED" if state.needs_snapshot else "DUPLICATE"
        return None

    def _remember(self, state, record):
        """Retain the admitted identity of an unordered profile, bounded.

        The retained sample's identity is never evicted, so it can always be
        told apart from a fresh sample.
        """
        if state.route.delivery != "unordered":
            return
        recent = state.recent
        recent[record["generation"]] = record
        if len(recent) <= MAX_RECENT_IDENTITIES:
            return
        retained = None if state.last is None else state.last["generation"]
        for generation in list(recent):
            if len(recent) <= MAX_RECENT_IDENTITIES:
                break
            if generation != retained:
                del recent[generation]

    def _age(self, state, record):
        clock = state.clock
        if clock is None or (clock.receiver_valid_until is not None and self._now > clock.receiver_valid_until):
            return None
        uncertainty = clock.uncertainty
        if clock.producer_anchor is not None:
            if record["tick"] < clock.producer_anchor:
                return None
            distance = record["tick"] - clock.producer_anchor
            # Round outward, never underestimate the declared drift bound.
            uncertainty += (distance * clock.drift_ppm + 999999) // 1000000
        age = self._now - record["tick"] - clock.offset
        return age - uncertainty, age + uncertainty

    def view(self, link):
        state = self._link(link)
        record = state.last
        result = {"link": link, "producer": state.route.producer, "session": state.session,
                  "epoch": state.epoch, "generation": None if record is None else record["generation"],
                  # Declared delivery profile and the ordering claim it carries.
                  # An unordered profile must not be read as an increasing
                  # sequence, so the claim is stated explicitly rather than
                  # inherited by the consumer.
                  "delivery": state.route.delivery,
                  "sequence_claim": SEQUENCE_CLAIMS[state.route.delivery],
                  # Admitted provenance class of the retained record; consumers
                  # must not read a fixture or demo value as a live capture.
                  "origin": None if record is None else record["origin"],
                  "producer_clock": state.route.producer_clock, "receiver_clock": self._clock_id,
                  "sync_epoch": None if state.clock is None else state.clock.sync_epoch,
                  "clock_valid_until": None if state.clock is None else state.clock.receiver_valid_until,
                  "clock_drift_ppm": None if state.clock is None else state.clock.drift_ppm,
                  "arrival_age_interval": state.arrival_age, "age_interval": None, "quality": None if record is None else record["quality"], "value": None}
        if not state.opened:
            status = "LINK_DOWN"
        elif state.clock is None:
            status = "UNSYNCHRONIZED"
        elif state.clock.receiver_valid_until is not None and self._now > state.clock.receiver_valid_until:
            status = "UNSYNCHRONIZED"
        elif state.needs_snapshot or record is None:
            status = "SNAPSHOT_REQUIRED"
        else:
            interval = self._age(state, record)
            result["age_interval"] = interval
            if interval is None or interval[0] < 0 or state.arrival_age is None or state.arrival_age[0] < 0:
                status = "TIME_UNCERTAIN"
            elif interval[1] > state.route.max_age:
                status = "STALE"
            elif record["quality"] != 1:
                status = "UNKNOWN_QUALITY" if record["quality"] == 0 else "INVALID_QUALITY"
            else:
                status, result["value"] = "AVAILABLE", record["value"]
        result["status"] = status
        return result

    def consumer_response(self, link, policy):
        """Project one view through the consumer's allocated response table.

        An undeclared status receives UNDECLARED_POLICY and never a value;
        only ACCEPT_VALUE against AVAILABLE carries the admitted value. The
        response is declared policy for the selected benign consumer, not an
        acceptance verdict.
        """
        if type(policy) is not ConsumerPolicy:
            raise ReceiverError("CONSUMER_POLICY")
        view = self.view(link)
        status = view["status"]
        response = dict(policy.responses).get(status)
        if response is None:
            return {"consumer": policy.consumer, "link": link, "status": status,
                    "response": "UNDECLARED_POLICY", "value": None,
                    "origin": view["origin"], "acceptance": "NOT RUN"}
        value = view["value"] if response == "ACCEPT_VALUE" else None
        return {"consumer": policy.consumer, "link": link, "status": status,
                "response": response, "value": value, "origin": view["origin"],
                "acceptance": "NOT RUN"}


def frame(kind, payload):
    if kind not in ("snapshot", "event") or type(payload) is not bytes or not 1 <= len(payload) <= wire.MAX_WIRE:
        raise ReceiverError("FRAME")
    return bytes([1 if kind == "snapshot" else 2]) + len(payload).to_bytes(2, "big") + payload


def receive_frame(sock, receiver, link, session, timeout=1.0):
    """Read one frame on a connected local stream with an absolute deadline.

    Caller owns and must discard the stream after any framing/I/O failure.
    Link is invalidated on stream failure, not on application-level refusal.
    """
    receiver._session(link, session)
    if type(timeout) not in (int, float) or not 0 < timeout <= 5:
        raise ReceiverError("TIMEOUT_CONFIG")
    deadline = time.monotonic() + timeout
    previous_timeout = sock.gettimeout()

    def read_exact(count):
        out = bytearray()
        while len(out) < count:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ReceiverError("STREAM_TIMEOUT")
            sock.settimeout(remaining)
            chunk = sock.recv(count - len(out))
            if not chunk:
                raise ReceiverError("STREAM_EOF")
            out.extend(chunk)
        return bytes(out)

    try:
        header = read_exact(3)
        size = int.from_bytes(header[1:], "big")
        if header[0] not in (1, 2) or not 1 <= size <= wire.MAX_WIRE:
            raise ReceiverError("FRAME_HEADER")
        payload = read_exact(size)
    except (OSError, ReceiverError) as exc:
        receiver.close(link, session)
        raise ReceiverError("STREAM_FAILURE") from exc
    finally:
        try:
            sock.settimeout(previous_timeout)
        except OSError as exc:
            if receiver._link(link).opened:
                receiver.close(link, session)
                raise ReceiverError("STREAM_FAILURE") from exc
    return receiver.receive(link, session, "snapshot" if header[0] == 1 else "event", payload)


def receive_datagram(sock, receiver, link, session, timeout=1.0):
    """Read one bounded connected loopback UDP observation datagram.

    This binding requires the unordered route profile. Datagram loss does not
    imply a lost link or refresh a retained sample. The receiver's existing
    generation, clock and freshness checks remain authoritative.
    """
    import socket

    state = receiver._session(link, session)
    if state.route.delivery != "unordered":
        raise ReceiverError("route.delivery: UDP_REQUIRES_UNORDERED_ROUTE; expected the delivery "
                            "of the route this link was opened with to be unordered")
    if type(timeout) not in (int, float) or not 0 < timeout <= 5:
        raise ReceiverError("timeout: TIMEOUT_CONFIG; expected an int or float number of seconds "
                            "in (0, 5]")
    try:
        if (sock.family != socket.AF_INET or sock.type & 15 != socket.SOCK_DGRAM
                or sock.getsockname()[0] != "127.0.0.1"
                or sock.getpeername()[0] != "127.0.0.1"):
            raise ReceiverError("sock: UDP_LOOPBACK_PEER_REQUIRED; expected an AF_INET SOCK_DGRAM "
                                "socket whose local and peer address are both 127.0.0.1")
    except OSError as exc:
        raise ReceiverError("sock.getpeername: UDP_CONNECTED_PEER_REQUIRED; expected a connected "
                            "datagram socket, the only way this binding learns its peer") from exc
    previous_timeout = sock.gettimeout()
    try:
        sock.settimeout(timeout)
        packet = sock.recv(wire.MAX_WIRE + 4)
    except socket.timeout as exc:
        raise ReceiverError("sock.recv: UDP_TIMEOUT; expected a datagram before the deadline the "
                            "timeout argument sets") from exc
    except OSError as exc:
        raise ReceiverError("sock.recv: UDP_RECEIVE_FAILURE; expected the loopback socket to stay "
                            "readable for the whole call") from exc
    finally:
        sock.settimeout(previous_timeout)
    if (len(packet) < 4 or packet[0] not in (1, 2)
            or not 1 <= int.from_bytes(packet[1:3], "big") <= wire.MAX_WIRE
            or int.from_bytes(packet[1:3], "big") != len(packet) - 3):
        raise ReceiverError("packet: UDP_FRAME; expected a type byte of 1 or 2, then a 2-byte "
                            "big-endian length in [1, MAX_WIRE] equal to the datagram size minus 3")
    return receiver.receive(link, session, "snapshot" if packet[0] == 1 else "event",
                            packet[3:])
