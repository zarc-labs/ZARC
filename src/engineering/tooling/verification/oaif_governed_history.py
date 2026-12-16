# SPDX-License-Identifier: Apache-2.0
"""Replay a pinned, bounded governed-service transcript in offline review."""
from hashlib import sha256
import json
import re

MAX_BYTES = 1024 * 1024
MAX_TIME = 2**53 - 1
STATES = {"STOPPED", "STARTING", "READY", "DEGRADED", "FAILED"}
OUTCOMES = {"OK", "INVALID", "INCOMPATIBLE", "UNKNOWN_SERVICE",
            "PRECONDITION", "DEADLINE", "TRANSITION", "DEPENDENCY"}


def require(condition):
    if not condition:
        raise ValueError("invalid or inconsistent governed history")


def fields(value, expected):
    return type(value) is dict and set(value) == set(expected)


def identifier(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]{0,63}", value) is not None


def uint(value, maximum=MAX_TIME):
    return type(value) is int and 0 <= value <= maximum


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def nonfinite(value):
    raise ValueError("nonfinite JSON constant")


def replay(raw, expected_sha256, create, request):
    """Return reviewed history, never a native registry or an authorization.

    create/request are the pinned OAIF review implementation supplied by
    the trusted offline verifier, not application-selected callbacks.
    """
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES and
            type(expected_sha256) is str and
            re.fullmatch(r"[a-f0-9]{64}", expected_sha256) is not None and
            sha256(raw).hexdigest() == expected_sha256)
    try:
        trace = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                           parse_constant=nonfinite)
    except (UnicodeError, RecursionError, ValueError) as error:
        raise ValueError("invalid governed history JSON") from error
    require(fields(trace, ("schema", "scope", "configuration", "clock_domain",
                           "epoch", "descriptors", "steps")) and
            trace["schema"] == "zarc.oaif-governed-history-review/1" and
            trace["scope"] == "OFFLINE_REVIEW_ONLY" and
            all(identifier(trace[k]) for k in ("configuration", "clock_domain", "epoch")))
    descriptors, steps = trace["descriptors"], trace["steps"]
    require(type(descriptors) is list and 1 <= len(descriptors) <= 64 and
            type(steps) is list and len(steps) <= 512)
    for row in descriptors:
        require(fields(row, ("id", "dependencies", "deadline_ms")) and
                identifier(row["id"]) and type(row["dependencies"]) is list and
                len(row["dependencies"]) <= 32 and
                all(identifier(d) for d in row["dependencies"]) and
                uint(row["deadline_ms"]) and row["deadline_ms"] > 0)
    registry = create(trace["configuration"], descriptors)
    ids = set(dict(registry.states))
    require(len(ids) == len(descriptors) and
            all(s == "STOPPED" for _, s in registry.states) and
            registry.completed is None and not registry.events)
    history = []
    for index, step in enumerate(steps):
        require(fields(step, ("input", "expected", "states", "changes")) and
                type(step["input"]) is list and len(step["input"]) == 6 and
                type(step["expected"]) is str and step["expected"] in OUTCOMES and
                type(step["states"]) is dict and set(step["states"]) == ids and
                all(type(s) is str and s in STATES for s in step["states"].values()) and
                type(step["changes"]) is list and len(step["changes"]) <= len(ids))
        for change in step["changes"]:
            require(type(change) is list and len(change) == 3 and
                    identifier(change[0]) and change[0] in ids and
                    all(type(s) is str and s in STATES for s in change[1:]))
        config, service, target, start, completion, preconditions = step["input"]
        # The input may be invalid at the OAIF request boundary; preserve
        # that refusal instead of coercing its timestamp or precondition.
        before = registry
        old_states = dict(before.states)
        old_events = before.events
        old_completed = before.completed
        after, outcome = request(before, config, service, target, start,
                                 completion, preconditions)
        require(outcome == step["expected"] and
                dict(after.states) == step["states"] and
                before.states == tuple(sorted(old_states.items())) and
                before.events == old_events and before.completed == old_completed and
                after.configuration == before.configuration and
                after.descriptors == before.descriptors)
        changes = [[s, old_states[s], state] for s, state in after.states
                   if old_states[s] != state]
        require(changes == step["changes"])
        if outcome == "OK":
            event = (service, start, completion,
                     tuple(tuple(c) for c in changes))
            require(after is not before and changes and after.completed == completion and
                    after.events == old_events + (event,))
            effect = "DEPENDENCY_CASCADE" if len(changes) > 1 else "SINGLE_SERVICE"
        else:
            require(after is before and not changes and after.events == old_events and
                    after.completed == old_completed)
            effect = "NONE"
        history.append({"index": index, "outcome": outcome, "effect": effect,
                        "changes": changes, "states": dict(after.states),
                        "accepted_completion_ms": after.completed,
                        "accepted_events": len(after.events)})
        registry = after
    return {"schema": "zarc.oaif-governed-history-report/1",
            "scope": "OFFLINE_REVIEW_ONLY", "source_sha256": expected_sha256,
            "configuration": trace["configuration"], "clock_domain": trace["clock_domain"],
            "epoch": trace["epoch"], "steps": history,
            "accepted": len(registry.events), "refused": len(steps) - len(registry.events),
            "final_states": dict(registry.states), "accepted_completion_ms": registry.completed,
            "native_execution": "NOT RUN", "clock_calibration": "NOT VERIFIED",
            "authorization": "NOT_GRANTED", "acceptance": "NOT RUN",
            "normative_admission": False}
