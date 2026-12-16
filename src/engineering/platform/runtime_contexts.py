"""Reconcile bounded, build-bound runnable context inventories (ZARC-RT-019)."""
# SPDX-License-Identifier: Apache-2.0
import re

MAX_CONTEXTS = 4096
MAX_BYTES = (1 << 63) - 1
KINDS = frozenset({"thread", "workqueue", "interrupt", "callback", "vendor", "provider"})
FIELDS = frozenset({"id", "kind", "owner", "stack_bytes"})


def _identity(value, field):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,127}", value):
        raise ValueError(f"invalid {field}")
    return value


def _bytes(value):
    if type(value) is not int or not 0 <= value <= MAX_BYTES:
        raise ValueError("invalid byte reservation")
    return value


def _inventory(document, build_sha256, phase):
    if not isinstance(document, dict) or set(document) != {"build_sha256", "phase", "contexts"}:
        raise ValueError("invalid inventory fields")
    if document["build_sha256"] != build_sha256 or document["phase"] != phase:
        raise ValueError("inventory build or phase mismatch")
    rows = document["contexts"]
    if not isinstance(rows, list) or len(rows) > MAX_CONTEXTS:
        raise ValueError("invalid context inventory size")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise ValueError("invalid context record")
        identity = _identity(row["id"], "context id")
        kind = row["kind"]
        if not isinstance(kind, str) or kind not in KINDS or identity in result:
            raise ValueError("invalid context kind or duplicate identity")
        owner = _identity(row["owner"], "owner")
        stack = _bytes(row["stack_bytes"])
        # A callback or interrupt can use a separate shared reservation.
        # Zero is not evidence that an independent thread needs no stack.
        if kind in {"thread", "workqueue", "vendor", "provider"} and not stack:
            raise ValueError("independent runnable has no allocated stack")
        result[identity] = (kind, owner, stack)
    return result


def reconcile_contexts(approved, startup, steady, memory, *, expected_build_sha256):
    """Compare exact declared inventories, never infer that observation is complete.

    The caller must independently obtain the approved allocation, native build
    memory report and both authorized observations. Context IDs refer to
    independently stack-owning execution units or shared-stack callbacks.
    A workqueue/thread appearing under two names must be normalized by the
    selected collector before calling this function. Separate kernel and ISR
    reservations exclude all per-context stack reservations.
    """
    if not isinstance(expected_build_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_build_sha256):
        raise ValueError("expected exact build identity required")
    approved_rows = _inventory(approved, expected_build_sha256, "approved")
    startup_rows = _inventory(startup, expected_build_sha256, "startup")
    steady_rows = _inventory(steady, expected_build_sha256, "steady")
    if not approved_rows:
        raise ValueError("empty approved runtime allocation")
    fields = {"build_sha256", "context_stack_bytes", "kernel_stack_bytes",
              "isr_stack_bytes", "total_stack_bytes"}
    if not isinstance(memory, dict) or set(memory) != fields:
        raise ValueError("invalid memory report")
    if memory["build_sha256"] != expected_build_sha256:
        raise ValueError("memory report build mismatch")
    reservations = memory["context_stack_bytes"]
    if not isinstance(reservations, dict) or len(reservations) > MAX_CONTEXTS:
        raise ValueError("invalid stack allocation collection")
    reserved = {_identity(k, "memory context id"): _bytes(v) for k, v in reservations.items()}
    kernel = _bytes(memory["kernel_stack_bytes"])
    isr = _bytes(memory["isr_stack_bytes"])
    total = _bytes(memory["total_stack_bytes"])
    issues = []
    for phase, observed in (("startup", startup_rows), ("steady", steady_rows)):
        for identity in sorted(set(observed) - set(approved_rows)):
            issues.append({"phase": phase, "id": identity, "reason": "UNEXPECTED"})
        for identity in sorted(set(approved_rows) - set(observed)):
            issues.append({"phase": phase, "id": identity, "reason": "MISSING"})
        for identity in sorted(set(approved_rows) & set(observed)):
            if approved_rows[identity] != observed[identity]:
                issues.append({"phase": phase, "id": identity, "reason": "ALLOCATION_MISMATCH"})
    expected = {identity: row[2] for identity, row in approved_rows.items() if row[2]}
    for identity in sorted(set(reserved) | set(expected)):
        if identity not in reserved or identity not in expected or reserved[identity] != expected[identity]:
            issues.append({"phase": "memory", "id": identity, "reason": "STACK_MISMATCH"})
    computed = sum(reserved.values()) + kernel + isr
    if computed > MAX_BYTES or computed != total:
        issues.append({"phase": "memory", "id": "total", "reason": "TOTAL_MISMATCH"})
    return {
        "schema": "zarc.runtime-context-reconciliation/1",
        "build_sha256": expected_build_sha256,
        "approved_count": len(approved_rows),
        "startup_count": len(startup_rows),
        "steady_count": len(steady_rows),
        "context_stack_bytes": sum(reserved.values()),
        "kernel_stack_bytes": kernel,
        "isr_stack_bytes": isr,
        "declared_total_stack_bytes": total,
        "issues": issues,
        "reconciliation": "MATCH" if not issues else "REFUSED",
        "collector_completeness": "NOT ASSESSED",
        "approval_authenticity": "NOT ASSESSED",
        "acceptance": "NOT RUN",
    }


def reconcile_pinned_contexts(approved, startup, steady, memory, *, expected_build_sha256,
                              expected_input_sha256):
    """Bind the existing reconciliation to four separately selected JSON pins.

    Inputs must be caller-owned snapshots, not concurrently modified. Digest
    agreement proves consistency with the supplied pins, not their authenticity.
    A pinned mismatch in observed allocations remains a REFUSED reconciliation.
    """
    from engineering.local_exchange.serialization import sha256_object

    inputs = {"approved": approved, "startup": startup, "steady": steady, "memory": memory}
    if (type(expected_input_sha256) is not dict or set(expected_input_sha256) != set(inputs)
            or any(type(v) is not str or not re.fullmatch(r"[0-9a-f]{64}", v)
                   for v in expected_input_sha256.values())):
        raise ValueError("exact independent runtime context input pins required")
    result = reconcile_contexts(approved, startup, steady, memory,
                                expected_build_sha256=expected_build_sha256)
    actual = {name: sha256_object(value) for name, value in inputs.items()}
    if actual != expected_input_sha256:
        raise ValueError("runtime context input digest mismatch")
    record = {"schema": "zarc.pinned-runtime-context-reconciliation/1",
              "input_sha256": actual, "context_reconciliation": result,
              "input_binding": "MATCH_SCOPED", "acceptance": "NOT RUN"}
    return {"record": record, "record_sha256": sha256_object(record)}


MAX_INPUT_BYTES = 4 * 1024 * 1024


def _read_snapshot(path):
    import json
    from pathlib import Path

    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError("context snapshot unavailable or oversized")
    with path.open("rb") as stream:
        raw = stream.read(MAX_INPUT_BYTES + 1)
    if not raw or len(raw) > MAX_INPUT_BYTES:
        raise ValueError("context snapshot unavailable or oversized")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate context snapshot field")
            result[key] = value
        return result

    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def main(argv=None):
    """Review retained local snapshots; emit only a complete scoped report."""
    import argparse
    import json
    import sys

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--build-sha256", required=True)
    names = ("approved", "startup", "steady", "memory")
    for name in names:
        parser.add_argument("--" + name, required=True)
        parser.add_argument("--" + name + "-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        snapshots = [_read_snapshot(getattr(args, name)) for name in names]
        pins = {name: getattr(args, name + "_sha256") for name in names}
        report = reconcile_pinned_contexts(*snapshots, expected_build_sha256=args.build_sha256,
                                           expected_input_sha256=pins)
        print(json.dumps(report, sort_keys=True, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, TypeError, RecursionError) as error:
        print("Runtime context review refused: " + str(error), file=sys.stderr)
        return 2
    return 0 if report["record"]["context_reconciliation"]["reconciliation"] == "MATCH" else 1


if __name__ == "__main__":
    raise SystemExit(main())
