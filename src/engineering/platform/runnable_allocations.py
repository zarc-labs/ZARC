"""Validate explicit runnable allocations and project a reconciliation inventory."""
# SPDX-License-Identifier: MIT
import re

MAX_CONTEXTS = 4096
MAX_VALUE = (1 << 63) - 1
KINDS = {"thread", "workqueue", "interrupt", "callback", "vendor", "provider"}
TRIGGERS = {"periodic", "event", "interrupt", "callback", "startup"}
LIMITS = {"cpu_ns", "stack_bytes", "heap_bytes", "queue_items", "io_bytes_per_activation"}


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,127}", value):
        raise ValueError("invalid allocation identity")
    return value


def _number(value, minimum=0):
    if type(value) is not int or not minimum <= value <= MAX_VALUE:
        raise ValueError("invalid allocation quantity")
    return value


def _limit(value, minimum=0):
    """A missing allocation is not the same as an explicitly approved N/A."""
    if type(value) is int:
        return _number(value, minimum)
    if not isinstance(value, dict) or set(value) != {"not_applicable", "approval_ref"}:
        raise ValueError("missing allocation or approved inapplicability")
    reason = value["not_applicable"]
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 512:
        raise ValueError("inapplicability needs a rationale")
    _id(value["approval_ref"])
    return None


def validate_runnables(manifest, *, expected_build_sha256):
    """Validate a versioned selected inventory, returning its RT-019 projection.

    Timing units are nanoseconds, storage is bytes, queue limits are items,
    priority is an integer in the selected native priority domain. The
    supplied approval references are identifiers, not verified signatures.
    """
    if not isinstance(expected_build_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_build_sha256):
        raise ValueError("exact build identity required")
    if not isinstance(manifest, dict) or set(manifest) != {"schema", "build_sha256", "priority_min",
                                                           "priority_max", "contexts"}:
        raise ValueError("invalid runnable manifest")
    if manifest["schema"] != "zarc.runnable-allocations/1" or manifest["build_sha256"] != expected_build_sha256:
        raise ValueError("schema or build mismatch")
    lo, hi = manifest["priority_min"], manifest["priority_max"]
    if any(type(n) is not int or not -(1 << 31) <= n < (1 << 31) for n in (lo, hi)) or lo > hi:
        raise ValueError("invalid native priority domain")
    rows = manifest["contexts"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_CONTEXTS:
        raise ValueError("invalid context inventory size")
    fields = {"id", "kind", "owner", "trigger", "trigger_ref", "period_ns", "deadline_ns",
              "priority", "blocking_ns", "limits", "approval_ref"}
    result, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != fields:
            raise ValueError("incomplete or unknown runnable fields")
        identity, owner = _id(row["id"]), _id(row["owner"])
        _id(row["trigger_ref"])
        _id(row["approval_ref"])
        kind, trigger = row["kind"], row["trigger"]
        if identity in seen or not isinstance(kind, str) or kind not in KINDS:
            raise ValueError("duplicate or unknown context")
        if not isinstance(trigger, str) or trigger not in TRIGGERS:
            raise ValueError("unknown trigger")
        if trigger == "periodic":
            period = _number(row["period_ns"], 1)
        else:
            if _limit(row["period_ns"]) is not None:
                raise ValueError("nonperiodic context requires explicit period inapplicability")
            period = None
        deadline = _limit(row["deadline_ns"], 1)
        blocking = _limit(row["blocking_ns"])
        # Native priority domains can be negative, so handle signed priorities.
        priority = row["priority"] if type(row["priority"]) is int else _limit(row["priority"])
        if priority is not None and not lo <= priority <= hi:
            raise ValueError("priority outside selected domain")
        limits = row["limits"]
        if not isinstance(limits, dict) or set(limits) != LIMITS:
            raise ValueError("incomplete resource allocation")
        resources = {name: _limit(value) for name, value in limits.items()}
        stack = resources["stack_bytes"]
        if kind in {"thread", "workqueue", "vendor", "provider"} and not stack:
            raise ValueError("independent runnable needs a stack allocation")
        if deadline is not None:
            if blocking is not None and blocking > deadline:
                raise ValueError("blocking exceeds deadline")
            if resources["cpu_ns"] is not None and resources["cpu_ns"] > deadline:
                raise ValueError("CPU allocation exceeds deadline")
        if period is not None and resources["cpu_ns"] is not None and resources["cpu_ns"] > period:
            raise ValueError("CPU allocation exceeds period")
        seen.add(identity)
        result.append({"id": identity, "kind": kind, "owner": owner, "stack_bytes": stack or 0})
    return {"schema": "zarc.runnable-allocation-validation/1",
            "build_sha256": expected_build_sha256,
            "inventory": {"build_sha256": expected_build_sha256, "phase": "approved",
                          "contexts": sorted(result, key=lambda row: row["id"])},
            "validation": "VALID",
            "approval_authenticity": "NOT ASSESSED",
            "runtime_reconciliation": "NOT RUN",
            "acceptance": "NOT RUN"}
