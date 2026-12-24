# SPDX-License-Identifier: Apache-2.0
"""Auditable derived-evidence lifecycle projection (ZARC-STD-031).

Records are supplied by an external authenticated decision boundary.
A separately trusted head pin prevents accepting a truncated or substituted
history. No protected original bytes are needed; content origin and decision
authority are outside this module.
"""
import re
from .serialization import sha256_object

MAX_EVENTS = 4096
MAX_TICK = (1 << 63) - 1
FIELDS = {"schema", "event", "package", "original", "actor", "tick",
          "expires", "previous", "target", "rationale"}


def _pin(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _id(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value) is not None


def _time(value):
    return type(value) is int and 0 <= value <= MAX_TICK


def _expire(state, current, tick):
    for original, package in tuple(current.items()):
        record = state[package]
        if tick >= record["expires"]:
            record["state"] = "EXPIRED"
            del current[original]


def project_lifecycle(events, *, expected_head, authorized_actors, now):
    """Validate a bounded append-only log and report current admissibility.

    Approval and withdrawal are declarations authenticated outside this
    function. Supersession atomically replaces a current approved derivative.
    An expired or withdrawn package can never become current again.
    """
    if (type(events) is not list or not 1 <= len(events) <= MAX_EVENTS
            or not _pin(expected_head) or not _time(now)
            or type(authorized_actors) is not frozenset
            or not 1 <= len(authorized_actors) <= 128
            or not all(_id(x) for x in authorized_actors)):
        raise ValueError("invalid log, time, head or authority inventory")
    state, current, previous, prior_tick = {}, {}, None, -1
    for row in events:
        if (type(row) is not dict or set(row) != FIELDS
                or row["schema"] != "zarc.derivative-lifecycle/1"
                or not _pin(row["package"]) or not _pin(row["original"])
                or not _id(row["actor"]) or row["actor"] not in authorized_actors
                or not _time(row["tick"]) or not prior_tick <= row["tick"] <= now
                or row["previous"] != previous
                or type(row["rationale"]) is not str
                or not 1 <= len(row["rationale"].strip()) <= 1024
                or len(row["rationale"]) > 1024):
            raise ValueError("invalid derivative decision or history chain")
        # Resolve expiry at the decision tick, not only the final query tick.
        # This allows a new distinct approval after expiry without permitting
        # an already expired package to be withdrawn or superseded as current.
        _expire(state, current, row["tick"])
        action, package, original = row["event"], row["package"], row["original"]
        target, expires = row["target"], row["expires"]
        if action in ("APPROVE", "SUPERSEDE"):
            if package in state or not _time(expires) or expires <= row["tick"]:
                raise ValueError("duplicate derivative or invalid expiry")
            if action == "APPROVE":
                if target is not None or original in current:
                    raise ValueError("existing current decision requires supersession")
            else:
                if not _pin(target) or current.get(original) != target:
                    raise ValueError(
                        f"supersession target not current: disposition row for package "
                        f"{package!r} names target {target!r}, but current[{original!r}] is "
                        f"{current.get(original)!r}; SUPERSEDE must name the package that is "
                        f"currently approved for that original")
                state[target]["state"] = "SUPERSEDED"
                state[target]["successor"] = package
                state[target]["disposition_actor"] = row["actor"]
                state[target]["disposition_tick"] = row["tick"]
            state[package] = {"original": original, "state": "APPROVED",
                              "expires": expires, "actor": row["actor"],
                              "decision_tick": row["tick"], "successor": None,
                              "disposition_actor": None, "disposition_tick": None}
            current[original] = package
        elif action == "WITHDRAW":
            if (target is not None or expires is not None
                    or current.get(original) != package
                    or state[package]["state"] != "APPROVED"):
                raise ValueError("withdrawal target not current")
            state[package]["state"] = "WITHDRAWN"
            state[package]["disposition_actor"] = row["actor"]
            state[package]["disposition_tick"] = row["tick"]
            del current[original]
        else:
            raise ValueError("unknown derivative decision")
        prior_tick, previous = row["tick"], sha256_object(row)
    if previous != expected_head:
        raise ValueError("history head differs from trusted pin")
    _expire(state, current, now)
    for record in state.values():
        record["admissible"] = record["state"] == "APPROVED"
    return {"head": previous, "packages": state, "current": current,
            "decision_authenticity": "EXTERNAL", "acceptance": "NOT RUN"}
