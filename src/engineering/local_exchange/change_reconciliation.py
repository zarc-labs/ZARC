"""Bounded two-source change reconciliation for local engineering review."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy

from .serialization import canonical_bytes, sha256_object


def _text(value):
    return type(value) is str and bool(value.strip())


def _record(value):
    if type(value) is not dict or set(value) != {"value", "unit", "value_type"}:
        raise ValueError("invalid fact value record")
    kind, raw, unit = value["value_type"], value["value"], value["unit"]
    valid = ((kind == "integer" and type(raw) is int)
             or (kind == "number" and type(raw) in (int, float))
             or (kind == "string" and type(raw) is str)
             or (kind == "boolean" and type(raw) is bool))
    if not valid or (unit is not None and not _text(unit)):
        raise ValueError("invalid fact value type or unit")
    canonical_bytes(value)


def _same(left, right):
    return canonical_bytes(left) == canonical_bytes(right)


def reconcile_changes(baseline, left, right, dispositions=None):
    """Produce a review proposal, never modify inputs or admit a workspace."""
    if type(baseline) is not dict or any(not _text(key) for key in baseline):
        raise ValueError("invalid baseline inventory")
    for value in baseline.values():
        _record(value)
    pin = sha256_object(baseline)
    for proposal in (left, right):
        if (type(proposal) is not dict or set(proposal) != {"source", "revision", "baseline_sha256", "edits"}
                or not _text(proposal["source"]) or not _text(proposal["revision"])
                or proposal["baseline_sha256"] != pin or type(proposal["edits"]) is not dict):
            raise ValueError("invalid or stale change proposal")
        for key, value in proposal["edits"].items():
            if not _text(key) or _same(baseline.get(key), value):
                raise ValueError("empty identity or no-op edit")
            if value is not None:
                _record(value)
    if left["source"] == right["source"]:
        raise ValueError("independent declared source identities required")
    dispositions = {} if dispositions is None else dispositions
    if type(dispositions) is not dict:
        raise ValueError("invalid disposition inventory")
    merged = deepcopy(baseline)
    conflicts = []
    compatible = []
    for key in sorted(left["edits"].keys() | right["edits"].keys()):
        in_left, in_right = key in left["edits"], key in right["edits"]
        a, b = left["edits"].get(key), right["edits"].get(key)
        if in_left and in_right and not _same(a, b):
            conflict = {"key": key, "baseline_sha256": pin, "baseline": baseline.get(key),
                        "left": {"source": left["source"], "revision": left["revision"], "value": a},
                        "right": {"source": right["source"], "revision": right["revision"], "value": b}}
            identity = sha256_object(conflict)
            decision = dispositions.get(identity)
            if identity in dispositions:
                if (type(decision) is not dict or set(decision) != {"actor", "rationale", "choice"}
                        or not _text(decision["actor"]) or not _text(decision["rationale"])
                        or decision["choice"] not in ("left", "right", "baseline")):
                    raise ValueError("invalid accountable disposition")
                value = {"left": a, "right": b, "baseline": baseline.get(key)}[decision["choice"]]
            else:
                value = baseline.get(key)
            conflicts.append(dict(conflict, conflict_id=identity, disposition=decision))
        else:
            value = a if in_left else b
            compatible.append(key)
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = deepcopy(value)
    if set(dispositions) - {item["conflict_id"] for item in conflicts}:
        raise ValueError("unknown or stale conflict disposition")
    unresolved = [item["conflict_id"] for item in conflicts if item["disposition"] is None]
    return deepcopy({"baseline_sha256": pin, "left_proposal": left, "right_proposal": right,
                     "compatible_keys": compatible, "conflicts": conflicts,
                     "unresolved": unresolved, "candidate": None if unresolved else merged,
                     "state": "BLOCKED" if unresolved else "READY FOR REVIEW",
                     "authority_authentication": "NOT VERIFIED", "admission": "NOT RUN",
                     "acceptance": "NOT RUN"})
