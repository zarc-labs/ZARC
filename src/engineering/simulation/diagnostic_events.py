"""Synthetic, isolated diagnostic event management; never a vehicle control API."""
# SPDX-License-Identifier: MIT
from copy import deepcopy
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from ._utilities import integer, require

MAX_EVENTS = 32
MAX_COUNT = 65535
MAX_TIME = 2**53 - 1


@dataclass(frozen=True)
class EventPolicy:
    code: str
    fail_samples: int
    pass_samples: int
    aging_cycles: int
    stale_ms: int

    def __post_init__(self):
        require(type(self.code) is str and re.fullmatch(r"FIXTURE_[A-Z0-9_]{1,48}", self.code),
                "synthetic code required")
        require(all(integer(x, 1, MAX_COUNT) for x in
                    (self.fail_samples, self.pass_samples, self.aging_cycles))
                and integer(self.stale_ms, 1, MAX_TIME), "invalid policy limits")


class EventManager:
    """Single-threaded deterministic fixture with explicit snapshot retention.

    Function dependencies accept a list of event codes (confirmed-fault
    inhibition) or a mapping of codes to inhibit states. Pending and unknown
    may additionally inhibit; neither can ever report available.
    """

    def __init__(self, policies, functions):
        require(type(policies) in (tuple, list) and 0 < len(policies) <= MAX_EVENTS
                and all(type(p) is EventPolicy for p in policies), "invalid event policies")
        self._policies = {p.code: p for p in policies}
        require(len(self._policies) == len(policies), "duplicate code")
        require(type(functions) is dict and len(functions) <= MAX_EVENTS, "invalid functions")
        self._functions = {}
        self._inhibit_conditions = {}
        for name, codes in functions.items():
            require(type(name) is str and 0 < len(name) <= 64
                    and type(codes) in (tuple, list, dict)
                    and len(codes) <= MAX_EVENTS
                    and all(type(c) is str and c in self._policies for c in codes)
                    and len(codes) == len(set(codes)), "invalid function dependencies")
            if type(codes) is dict:
                conditions = {}
                for code, states in codes.items():
                    require(type(states) in (tuple, list) and 1 <= len(states) <= 3
                            and all(type(s) is str and s in ("CONFIRMED", "PENDING", "UNKNOWN")
                                    for s in states)
                            and len(states) == len(set(states)) and "CONFIRMED" in states,
                            "invalid inhibit conditions")
                    conditions[code] = tuple(sorted(states))
                self._functions[name] = conditions
                self._inhibit_conditions[name] = conditions
            else:
                # Preserve the policy identity of the original list-form snapshots.
                self._functions[name] = tuple(codes)
                self._inhibit_conditions[name] = {code: ("CONFIRMED",) for code in codes}
        self._time = None
        self._events = {code: self._empty() for code in self._policies}

    @staticmethod
    def _empty():
        return dict(status="UNKNOWN", measured="UNKNOWN", last_ms=None,
                    failures=0, passes=0, age=0, occurrences=0,
                    occurrences_saturated=False,
                    stored=False, freeze_frame=None, enabled=True, storage=True,
                    episode_recorded=False)

    def _advance(self, now):
        require(integer(now, 0, MAX_TIME) and (self._time is None or now >= self._time),
                "invalid monotonic fixture time")
        self._time = now

    def _commit_time(self, now):
        """Advance the fixture clock only after an operation actually completed."""
        self._time = now

    def _event_view(self, code, now):
        event = deepcopy(self._events[code])
        if event["last_ms"] is None or now - event["last_ms"] >= self._policies[code].stale_ms:
            event["status"] = "UNKNOWN"
            event["measured"] = "UNKNOWN"
        return event

    def _get(self, code):
        require(type(code) is str and code in self._policies, "unmapped synthetic event")
        return self._policies[code], self._events[code]

    def sample(self, code, *, failed, now, measurement, enabled=True, storage=True):
        policy, event = self._get(code)
        require(failed is None or type(failed) is bool, "invalid sample quality")
        require(type(enabled) is bool and type(storage) is bool, "invalid conditions")
        require(measurement is None or integer(measurement, -MAX_TIME, MAX_TIME),
                "invalid fixture measurement")
        require(integer(now, 0, MAX_TIME) and
                (event["last_ms"] is None or now > event["last_ms"]), "duplicate or invalid sample time")
        self._advance(now)
        if event["last_ms"] is not None and now - event["last_ms"] >= policy.stale_ms:
            event.update(status="UNKNOWN", failures=0, passes=0, age=0, episode_recorded=False)
        event.update(measured="UNKNOWN" if failed is None else "FAILED" if failed else "PASSED",
                     enabled=enabled, storage=storage, last_ms=now)
        if failed is None or not enabled:
            event.update(status="UNKNOWN", failures=0, passes=0, age=0, episode_recorded=False)
        elif failed:
            event.update(failures=min(MAX_COUNT, event["failures"] + 1), passes=0, age=0)
            if event["failures"] >= policy.fail_samples:
                event["status"] = "CONFIRMED"
                if not event["episode_recorded"]:
                    # Occurrence counting is independent of retention: a
                    # confirmed episode counts once even when storage is off.
                    event["episode_recorded"] = True
                    if event["occurrences"] >= MAX_COUNT:
                        event["occurrences_saturated"] = True
                    else:
                        event["occurrences"] += 1
                        event["occurrences_saturated"] = event["occurrences"] == MAX_COUNT
                if storage and not event["stored"]:
                    # Enabling storage during a confirmed episode retains a frame
                    # without claiming a further occurrence.
                    event.update(stored=True,
                                 freeze_frame={"fixture_time_ms": now, "measurement": measurement})
            elif event["status"] != "CONFIRMED":
                event["status"] = "PENDING"
        else:
            event.update(failures=0, passes=min(MAX_COUNT, event["passes"] + 1))
            if event["passes"] >= policy.pass_samples:
                event.update(status="PASSED", episode_recorded=False)
                # Explicit samples, not elapsed time, qualify aging. Disabled storage preserves history.
                if storage and event["stored"]:
                    event["age"] = min(MAX_COUNT, event["age"] + 1)
                    if event["age"] >= policy.aging_cycles:
                        event.update(stored=False, freeze_frame=None, age=0)
            elif event["status"] != "CONFIRMED":
                event["status"] = "UNKNOWN"
        return self._event_view(code, now)

    def observe(self, now):
        self._advance(now)
        events = {code: self._event_view(code, now) for code in self._events}
        availability = {}
        for name, conditions in self._inhibit_conditions.items():
            states = {c: events[c]["status"] for c in conditions}
            availability[name] = ("INHIBITED" if any(state in conditions[c]
                                                      for c, state in states.items()) else
                                  "AVAILABLE" if all(s == "PASSED" for s in states.values())
                                  else "UNKNOWN")
        return {"schema": "zarc.synthetic-diagnostic-events/1", "fixture_time_ms": now,
                "events": events, "availability": availability,
                "persistence": "EXPLICIT_SNAPSHOT_ONLY", "environment": "SYNTHETIC_HOST",
                "acceptance": "NOT RUN"}

    def reset(self, now):
        """Volatile reset: only an externally pinned snapshot can restore history."""
        self._advance(now)
        self._events = {code: self._empty() for code in self._policies}
        return self.observe(now)

    @staticmethod
    def _digest(record):
        data = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(data.encode("utf-8")).hexdigest()

    def _identity(self):
        return self._digest({"policies": [asdict(self._policies[c]) for c in sorted(self._policies)],
                             "functions": self._functions})

    def snapshot(self, now):
        """Export bounded synthetic historical state without advancing the clock.

        The caller advances its own clock only once the export is persisted; the
        digest is not a signature.
        """
        require(integer(now, 0, MAX_TIME) and (self._time is None or now >= self._time),
                "invalid monotonic fixture time")
        record = {"schema": "zarc.synthetic-diagnostic-memory/2", "policy_sha256": self._identity(),
                  "fixture_time_ms": now, "history": {c: {k: deepcopy(e[k]) for k in
                  ("stored", "occurrences", "occurrences_saturated", "freeze_frame")}
                  for c, e in self._events.items()}}
        return {"record": record, "sha256": self._digest(record)}

    def restore(self, record, expected_sha256, now):
        """Restore history on a reset fixture; measured health remains unknown."""
        require(type(record) is dict and set(record) == {"schema", "policy_sha256", "fixture_time_ms", "history"}
                and record["schema"] == "zarc.synthetic-diagnostic-memory/2"
                and record["policy_sha256"] == self._identity()
                and integer(record["fixture_time_ms"], 0, MAX_TIME), "invalid snapshot identity")
        require(integer(now, record["fixture_time_ms"], MAX_TIME), "invalid restore time")
        history = record["history"]
        require(type(history) is dict and set(history) == set(self._policies), "invalid history inventory")
        candidate = {code: self._empty() for code in self._policies}
        for code, entry in history.items():
            require(type(entry) is dict and set(entry) == {"stored", "occurrences",
                                                           "occurrences_saturated", "freeze_frame"}
                    and type(entry["stored"]) is bool and type(entry["occurrences_saturated"]) is bool
                    and integer(entry["occurrences"], 0, MAX_COUNT)
                    and entry["occurrences_saturated"] == (entry["occurrences"] == MAX_COUNT),
                    "invalid history record")
            frame = entry["freeze_frame"]
            if entry["stored"]:
                require(entry["occurrences"] > 0 and type(frame) is dict
                        and set(frame) == {"fixture_time_ms", "measurement"}
                        and integer(frame["fixture_time_ms"], 0, record["fixture_time_ms"])
                        and (frame["measurement"] is None or integer(frame["measurement"], -MAX_TIME, MAX_TIME)),
                        "invalid historical freeze frame")
            else:
                require(frame is None, "unexpected historical freeze frame")
            candidate[code].update(deepcopy(entry))
        require(type(expected_sha256) is str and self._digest(record) == expected_sha256, "snapshot digest mismatch")
        require(all(e == self._empty() for e in self._events.values()), "reset required before restore")
        self._advance(now)
        self._events = candidate
        return self.observe(now)


MAX_SNAPSHOT_BYTES = 64 * 1024


def _sync_directory(directory):
    """Confirm that a completed replacement is also durable in its directory.

    Replacement and directory synchronisation are separate host operations. When
    the second fails, the new file is already visible but its durability is
    unknown, so the caller must be told instead of receiving a digest for history
    that may not survive a crash. Hosts without POSIX directory handles skip the
    confirmation; neither branch proves physical ECU persistence.
    """
    if os.name != "posix":
        return
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    except OSError as exc:
        raise ValueError("history replaced but directory durability is unconfirmed") from exc
    finally:
        os.close(fd)


def save_event_history(manager, path, *, now):
    """Persist an explicit synthetic history snapshot in a trusted directory.

    The caller owns the directory and must retain the returned digest separately.
    Atomic replacement and fsync are host filesystem operations, not proof of
    physical ECU persistence or power-loss durability on a selected target.
    """
    if type(manager) is not EventManager:
        raise ValueError("invalid event manager")
    path = Path(path)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("invalid history destination")
    snapshot = manager.snapshot(now)
    raw = json.dumps(snapshot["record"], sort_keys=True, separators=(",", ":"),
                     allow_nan=False).encode("utf-8")
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise ValueError("history exceeds storage budget")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
        _sync_directory(path.parent)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    manager._commit_time(now)
    return snapshot["sha256"]


def load_event_history(manager, path, expected_sha256, *, now):
    """Restore only the expected exact history; do not restore measured health."""
    if type(manager) is not EventManager:
        raise ValueError("invalid event manager")
    if type(expected_sha256) is not str or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("invalid trusted history fingerprint")
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("history unavailable")
    with path.open("rb") as stream:
        raw = stream.read(MAX_SNAPSHOT_BYTES + 1)
    if not 1 <= len(raw) <= MAX_SNAPSHOT_BYTES or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("history size or fingerprint mismatch")
    try:
        record = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ValueError("invalid history encoding") from exc
    return manager.restore(record, expected_sha256, now)
