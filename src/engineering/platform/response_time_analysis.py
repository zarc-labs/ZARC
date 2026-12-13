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
