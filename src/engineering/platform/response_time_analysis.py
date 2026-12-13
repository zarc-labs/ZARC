# SPDX-License-Identifier: MIT
"""Conservative single-core fixed-priority response-time analysis candidate."""
import re

MAX_TASKS = 128
MAX_ITERATIONS = 10000
MAX_NS = 2**63 - 1


def analyze(tasks):
    """Analyze independent sporadic tasks with unique fixed priorities.

    Assumptions: fully preemptive single core, constrained deadlines, bounded
    execution and blocking including interrupts/overheads, no self-suspension,
    higher-priority release jitter bounded by the supplied values. A task's
    own jitter is included in its release-to-deadline bound conservatively.
    These assumptions and execution bounds need separate independent approval.
    Smaller priority number means higher priority. All times are integer ns.

    Each task row carries one of three outcomes: PASS with reason CONVERGED at a
    fixed point, or HOLD with reason BOUND_EXCEEDS_DEADLINE when an iterate is
    already past the deadline, or ITERATION_LIMIT when no fixed point was reached
    within MAX_ITERATIONS. A HOLD is not a proof that the deadline is missed.
    """
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= MAX_TASKS:
        raise ValueError("invalid task allocation")
    names, priorities = set(), set()
    for task in tasks:
        if not isinstance(task, dict) or set(task) != {
            "id", "priority", "period_ns", "deadline_ns", "execution_ns", "blocking_ns", "jitter_ns"
        }:
            raise ValueError("invalid task fields")
        name = task["id"]
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", name):
            raise ValueError("invalid task identity")
        for key in ("priority", "period_ns", "deadline_ns", "execution_ns", "blocking_ns", "jitter_ns"):
            value = task[key]
            if type(value) is not int or not 0 <= value <= MAX_NS:
                raise ValueError("invalid integer bound")
        if (name in names or task["priority"] in priorities or
                not 0 < task["execution_ns"] <= task["deadline_ns"] <= task["period_ns"] or
                task["jitter_ns"] >= task["period_ns"]):
            raise ValueError("unsupported or duplicate task allocation")
        names.add(name)
        priorities.add(task["priority"])
    ordered = sorted(tasks, key=lambda task: task["priority"])
    rows = []
    for index, task in enumerate(ordered):
        base = task["execution_ns"] + task["blocking_ns"]
        response = base
        result = "HOLD"
        reason = "ITERATION_LIMIT"
        iterations = 0
        for iterations in range(1, MAX_ITERATIONS + 1):
            if response + task["jitter_ns"] > task["deadline_ns"]:
                # The reported value is the iterate that already exceeds the
                # deadline, not a proven bound: the fixed point was not reached.
                reason = "BOUND_EXCEEDS_DEADLINE"
                break
            following = base
            for higher in ordered[:index]:
                jobs = (response + higher["jitter_ns"] + higher["period_ns"] - 1) // higher["period_ns"]
                following += jobs * higher["execution_ns"]
            if following == response:
                result = "PASS"
                reason = "CONVERGED"
                break
            response = following
        if result == "HOLD" and response + task["jitter_ns"] > task["deadline_ns"]:
            reason = "BOUND_EXCEEDS_DEADLINE"
        rows.append({"id": task["id"], "response_bound_or_last_iterate_ns": response + task["jitter_ns"],
                     "deadline_ns": task["deadline_ns"], "iterations": iterations,
                     "result": result, "reason": reason})
    return {"schema": "zarc.fixed-priority-response-analysis/1", "tasks": rows,
            "result": "PASS" if all(row["result"] == "PASS" for row in rows) else "HOLD",
            "acceptance": "NOT RUN", "assumptions_require_independent_review": True}


def analyze_runnable_manifest(manifest, jitter_by_context, *, expected_build_sha256,
                              expected_manifest_sha256, expected_jitter_sha256):
    """Project a pinned, periodic preemptive thread allocation into the analyzer.

    This selected profile requires a lower-number-is-higher-priority native
    domain and nonnegative thread priorities. It does not infer a scheduling
    model from the manifest, establish WCET, or admit cooperative execution.
    All contexts must be eligible; no interrupt, callback, event-driven or
    other context is silently omitted. Caller-supplied execution/blocking
    allocations and jitter remain assumptions requiring independent review.
    Supply stable snapshots and independently selected canonical JSON pins.
    """
    from engineering.local_exchange.serialization import sha256_object
    from .runnable_allocations import validate_runnables

    for pin in (expected_manifest_sha256, expected_jitter_sha256):
        if type(pin) is not str or not re.fullmatch(r"[0-9a-f]{64}", pin):
            raise ValueError("exact independent analysis input pins required")
    validate_runnables(manifest, expected_build_sha256=expected_build_sha256)
    contexts = manifest["contexts"]
    if len(contexts) > MAX_TASKS:
        raise ValueError("runnable inventory exceeds analysis scope")
    if type(jitter_by_context) is not dict or set(jitter_by_context) != {row["id"] for row in contexts}:
        raise ValueError("exact jitter inventory required")
    tasks = []
    for row in contexts:
        if row["kind"] != "thread" or row["trigger"] != "periodic":
            raise ValueError("unsupported context in periodic preemptive analysis")
        tasks.append({"id": row["id"], "priority": row["priority"],
                      "period_ns": row["period_ns"], "deadline_ns": row["deadline_ns"],
                      "execution_ns": row["limits"]["cpu_ns"], "blocking_ns": row["blocking_ns"],
                      "jitter_ns": jitter_by_context[row["id"]]})
    tasks.sort(key=lambda task: task["id"])
    # The existing analyzer rejects negative priorities, nonnumeric or absent
    # bounds, duplicate priorities and unsupported deadline relationships.
    analysis = analyze(tasks)
    if sha256_object(manifest) != expected_manifest_sha256 or sha256_object(jitter_by_context) != expected_jitter_sha256:
        raise ValueError("analysis input digest mismatch")
    tasks.sort(key=lambda task: task["priority"])
    record = {"schema": "zarc.runnable-response-analysis/1", "build_sha256": expected_build_sha256,
              "manifest_sha256": expected_manifest_sha256, "jitter_sha256": expected_jitter_sha256,
              "scope": "DECLARED_PERIODIC_PREEMPTIVE_THREAD_ALLOCATIONS", "tasks": tasks,
              "analysis": analysis, "acceptance": "NOT RUN"}
    return {"record": record, "record_sha256": sha256_object(record)}
