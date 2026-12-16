#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deterministic lockstep virtual workload campaign (Programme B track B04).

This module models a bounded, single-core, fixed-priority software schedule
with execution-budget accounting, queue occupancy, memory-pool reservations,
stack observations and defined resource-exhaustion outcomes. Everything is
integer arithmetic over a logical monotonic campaign clock; there is no wall
clock, no thread, no platform call and no physical timing claim.

Scope boundaries, stated honestly:

* ``LOGICAL_SIMULATION`` only. Results describe the model, never a target.
  Physical worst-case execution time remains separately deferred.
* The scheduler is a cooperative lockstep model: work is consumed in fixed
  slices of at most one quantum, subdivided at arrivals and completions, and each activation
  is charged against its per-period CPU budget.
* The campaign clock is a logical monotonic counter of the declared width
  starting at ``clock_start_ns``; counter wraps are counted, never hidden,
  and the campaign window must fit inside half the clock range so ordering
  stays unambiguous (ZARC-RT-008 modelling, not a physical clock claim).
* Resource exhaustion has defined outcomes (``QUEUE_REJECT``,
  ``POOL_EXHAUSTED``, ``BUDGET_EXCEEDED``, ``STACK_OVERRUN``) that are always
  counted and hashed into the event trace; nothing is silently lost.
* Bounded state: only counters and digests are retained regardless of
  campaign length; event and timing rows are streamed and hashed.
* Verdicts mirror the strict semantics already used by
  ``engineering.platform.physical_campaign`` (queue occupancy must be
  strictly below 80 percent) but apply them to the logical model. A ``PASS``
  here is not acceptance and not a substitute for the native Renode/SIL Kit
  lockstep campaigns, which remain ``NOT RUN`` without their pinned external
  dependencies.

The plan is supplied by the caller and pinned by its own digest. This module
cannot authenticate the plan's origin, approve allocations or authorize any
deployment.
"""
import hashlib
import json
import re

PLAN_SCHEMA = "zarc.lockstep-virtual-workload-plan/1"
REPORT_SCHEMA = "zarc.lockstep-virtual-workload-report/1"

MAX_TASKS = 64
MAX_POOLS = 32
MAX_STACKS = 128
# Bound both nominal scheduler iterations and release-driven subdivisions.
MAX_CAMPAIGN_EVENTS = 2_000_000
MAX_VALUE = (1 << 63) - 1
MIN_CLOCK_BITS = 16
MAX_CLOCK_BITS = 64
EXTRA_CONTEXTS = ("kernel", "isr")
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}")


def _identity(value, field):
    if not isinstance(value, str) or IDENTITY.fullmatch(value) is None:
        raise ValueError("invalid %s" % field)
    return value


def _integer(value, low, high, field):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("invalid %s" % field)
    return value


def _fields(value, expected, what):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise ValueError("unexpected fields in %s" % what)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def plan_sha256(plan):
    return hashlib.sha256(canonical(plan)).hexdigest()


def _task(record):
    _fields(record, ("id", "priority", "period_ns", "deadline_ns", "execution_ns",
                     "budget_ns", "queue_capacity", "pool"), "task")
    return {
        "id": _identity(record["id"], "task id"),
        "priority": _integer(record["priority"], 1, MAX_VALUE, "priority"),
        "period_ns": _integer(record["period_ns"], 1, MAX_VALUE, "period"),
        "deadline_ns": _integer(record["deadline_ns"], 1, MAX_VALUE, "deadline"),
        "execution_ns": _integer(record["execution_ns"], 1, MAX_VALUE, "execution"),
        "budget_ns": _integer(record["budget_ns"], 1, MAX_VALUE, "budget"),
        "queue_capacity": _integer(record["queue_capacity"], 0, MAX_VALUE, "queue capacity"),
        "pool": None if record["pool"] is None else _identity(record["pool"], "pool reference"),
    }


def validate_plan(plan):
    """Return the normalized plan or raise ValueError. Bounded inventories only."""
    if not isinstance(plan, dict):
        raise ValueError("plan must be an object")
    _fields(plan, ("schema", "clock_width_bits", "clock_start_ns", "quantum_ns",
                   "window_ns", "tasks", "pools", "stacks"), "plan")
    if plan["schema"] != PLAN_SCHEMA:
        raise ValueError("unsupported plan schema")
    width = _integer(plan["clock_width_bits"], MIN_CLOCK_BITS, MAX_CLOCK_BITS,
                     "clock width")
    clock_range = 1 << width
    start = _integer(plan["clock_start_ns"], 0, clock_range - 1, "clock start")
    quantum = _integer(plan["quantum_ns"], 1, MAX_VALUE, "quantum")
    window = _integer(plan["window_ns"], 1, MAX_VALUE, "window")
    # The campaign must fit well inside one clock cycle and a quantum must not
    # span the whole cycle, so modular ordering stays unambiguous even across
    # a counted wrap.
    if window >= (1 << (width - 1)):
        raise ValueError("window exceeds half the clock range")
    if quantum > window:
        raise ValueError("quantum exceeds the campaign window")
    if not isinstance(plan["tasks"], list) or not 1 <= len(plan["tasks"]) <= MAX_TASKS:
        raise ValueError("invalid task inventory")
    tasks = {}
    priorities = set()
    for record in plan["tasks"]:
        task = _task(record)
        if task["deadline_ns"] > task["period_ns"]:
            raise ValueError("constrained deadlines required")
        if task["id"] in tasks or task["priority"] in priorities:
            raise ValueError("duplicate task id or priority")
        tasks[task["id"]] = task
        priorities.add(task["priority"])
    release_bound = sum((window + t["period_ns"] - 1) // t["period_ns"] for t in tasks.values())
    if (window + quantum - 1) // quantum + 3 * release_bound > MAX_CAMPAIGN_EVENTS:
        raise ValueError("campaign exceeds logical work bound")
    if not isinstance(plan["pools"], list) or len(plan["pools"]) > MAX_POOLS:
        raise ValueError("invalid pool inventory")
    pools = {}
    for record in plan["pools"]:
        _fields(record, ("id", "block_bytes", "blocks"), "pool")
        pid = _identity(record["id"], "pool id")
        if pid in pools:
            raise ValueError("duplicate pool id")
        pools[pid] = {"block_bytes": _integer(record["block_bytes"], 1, MAX_VALUE, "block size"),
                      "blocks": _integer(record["blocks"], 1, MAX_VALUE, "block count")}
    if not isinstance(plan["stacks"], list) or not 1 <= len(plan["stacks"]) <= MAX_STACKS:
        raise ValueError("invalid stack inventory")
    stacks = {}
    for record in plan["stacks"]:
        _fields(record, ("context", "reserve_bytes", "observed_high_water_bytes"), "stack")
        context = _identity(record["context"], "stack context")
        if context not in tasks and context not in EXTRA_CONTEXTS:
            raise ValueError("stack context is not an allocated runnable context")
        if context in stacks:
            raise ValueError("duplicate stack context")
        stacks[context] = {
            "reserve_bytes": _integer(record["reserve_bytes"], 1, MAX_VALUE, "stack reserve"),
            "observed_high_water_bytes": _integer(
                record["observed_high_water_bytes"], 0, MAX_VALUE, "stack high water"),
        }
    for task in tasks.values():
        if task["pool"] is not None and task["pool"] not in pools:
            raise ValueError("task references an unallocated pool")
    return {"width": width, "start": start, "quantum": quantum, "window": window,
            "tasks": tasks, "pools": pools, "stacks": stacks}


def _execute(plan, accounting):
    """Yield canonical evidence rows ``(kind, text)`` and fill ``accounting``.

    ``kind`` is ``"event"`` or ``"timing"``. Event rows are
    ``sequence,elapsed_ns,CATEGORY,subject,detail``; timing rows are
    ``sequence,release_ns,completion_ns`` for completed activations only.
    Non-completions always surface as counted event rows, so nothing is
    silently lost.
    """
    model = validate_plan(plan)
    clock_range = 1 << model["width"]
    quantum, window = model["quantum"], model["window"]
    tasks = model["tasks"]

    # pending[tid] holds [release_ns, remaining_ns] entries in FIFO order. An
    # entry is either waiting to start or was preempted with work remaining;
    # the list length is the handoff-queue occupancy, so all state stays
    # bounded by the declared capacity regardless of campaign length.
    pending = {tid: [] for tid in tasks}
    budget_period = {tid: -1 for tid in tasks}
    budget_used = {tid: 0 for tid in tasks}
    held = {pid: 0 for pid in model["pools"]}
    peak_occupancy = {tid: 0 for tid in tasks}
    pool_high_water = {pid: 0 for pid in model["pools"]}
    pool_exhausted = {pid: 0 for pid in model["pools"]}
    counters = {tid: {"releases": 0, "completions": 0, "misses": 0, "rejects": 0,
                      "pool_rejects": 0, "budget_exceeded": 0, "dropped_work_ns": 0,
                      "peak_cpu_ns": 0, "max_response_ns": 0} for tid in tasks}
    sequence = 0
    timing_sequence = 0
    wraps = 0
    elapsed = 0
    next_release = {tid: 0 for tid in tasks}

    def event(category, subject, detail):
        nonlocal sequence
        row = "%d,%d,%s,%s,%s" % (sequence, elapsed, category, subject, detail)
        sequence += 1
        return ("event", row)

    while elapsed < window:
        # Admit releases only when their nominal time has actually arrived.
        # Split logical slices at the next release (also a budget-period boundary).
        tick_end = min(elapsed + quantum, window)
        for tid in sorted(tasks):
            task = tasks[tid]
            while next_release[tid] <= elapsed:
                release = next_release[tid]
                counters[tid]["releases"] += 1
                yield event("RELEASE", tid, release)
                if task["pool"] is not None:
                    pool = model["pools"][task["pool"]]
                    if held[task["pool"]] >= pool["blocks"]:
                        pool_high_water[task["pool"]] = max(
                            pool_high_water[task["pool"]], pool["blocks"])
                        pool_exhausted[task["pool"]] += 1
                        counters[tid]["pool_rejects"] += 1
                        yield event("POOL_EXHAUSTED", tid, task["pool"])
                        next_release[tid] += task["period_ns"]
                        continue
                    held[task["pool"]] += 1
                    pool_high_water[task["pool"]] = max(pool_high_water[task["pool"]],
                                                        held[task["pool"]])
                room = (len(pending[tid]) < task["queue_capacity"]
                        or (task["queue_capacity"] == 0 and not pending[tid]))
                if room:
                    pending[tid].append([release, task["execution_ns"]])
                    peak_occupancy[tid] = max(peak_occupancy[tid], len(pending[tid]))
                else:
                    counters[tid]["rejects"] += 1
                    yield event("QUEUE_REJECT", tid, len(pending[tid]))
                    if task["pool"] is not None:
                        held[task["pool"]] -= 1
                next_release[tid] += task["period_ns"]

        tick_end = min(tick_end, min(next_release.values()))
        # Execute at most one quantum, stopping at an earlier release, budget
        # boundary or completion. A preempted activation retains its remainder.
        chosen = None
        for tid in sorted(tasks, key=lambda t: (tasks[t]["priority"], t)):
            if pending[tid]:
                chosen = tid
                break
        if chosen is not None:
            tid = chosen
            task = tasks[tid]
            entry = pending[tid][0]
            period_index = elapsed // task["period_ns"]
            if budget_period[tid] != period_index:
                budget_period[tid] = period_index
                budget_used[tid] = 0
            allowance = task["budget_ns"] - budget_used[tid]
            if allowance == 0:
                # Exhaustion discards this activation instantaneously. Time is
                # unchanged but the pending population decreases; no release
                # or CPU charge is repeated at this timestamp.
                dropped = entry[1]
                counters[tid]["budget_exceeded"] += 1
                yield event("BUDGET_EXCEEDED", tid, budget_used[tid])
                if dropped:
                    counters[tid]["dropped_work_ns"] += dropped
                    yield event("DROPPED_WORK", tid, dropped)
                pending[tid].pop(0)
                if task["pool"] is not None:
                    held[task["pool"]] -= 1
            else:
                charge = min(entry[1], tick_end - elapsed, allowance)
                budget_used[tid] += charge
                counters[tid]["peak_cpu_ns"] = max(counters[tid]["peak_cpu_ns"],
                                                  budget_used[tid])
                entry[1] -= charge
                previous = elapsed
                elapsed += charge
                wraps += ((model["start"] + elapsed) % clock_range) < \
    ((model["start"] + previous) % clock_range)
                if entry[1] == 0:
                    pending[tid].pop(0)
                    release = entry[0]
                    counters[tid]["completions"] += 1
                    response = elapsed - release
                    counters[tid]["max_response_ns"] = max(
                        counters[tid]["max_response_ns"], response)
                    yield ("timing", "%d,%d,%d" % (timing_sequence, release, elapsed))
                    timing_sequence += 1
                    if response > task["deadline_ns"]:
                        counters[tid]["misses"] += 1
                        yield event("DEADLINE_MISS", tid, response)
                    yield event("COMPLETION", tid, response)
                    if task["pool"] is not None:
                        held[task["pool"]] -= 1
        else:
            previous = elapsed
            elapsed = tick_end
            wraps += ((model["start"] + elapsed) % clock_range) < \
    ((model["start"] + previous) % clock_range)

    # Work still outstanding at window end is counted, never silently lost.
    for tid in sorted(tasks):
        outstanding = sum(entry[1] for entry in pending[tid])
        if outstanding:
            for release, _ in pending[tid]:
                if release + tasks[tid]["deadline_ns"] <= window:
                    counters[tid]["misses"] += 1
                    yield event("DEADLINE_MISS", tid, window - release)
            counters[tid]["dropped_work_ns"] += outstanding
            yield event("WINDOW_TRUNCATION", tid, outstanding)
            if tasks[tid]["pool"] is not None:
                held[tasks[tid]["pool"]] -= len(pending[tid])

    for context in sorted(model["stacks"]):
        obs = model["stacks"][context]
        if obs["observed_high_water_bytes"] > obs["reserve_bytes"]:
            yield event("STACK_OVERRUN", context,
                        obs["observed_high_water_bytes"] - obs["reserve_bytes"])
    yield event("WINDOW_END", "campaign", wraps)

    accounting["tasks"] = counters
    accounting["peak_occupancy"] = peak_occupancy
    accounting["pool_high_water"] = pool_high_water
    accounting["pool_exhausted"] = pool_exhausted
    accounting["wraps"] = wraps
    accounting["final_elapsed_ns"] = elapsed


def stream(plan):
    """Yield canonical evidence rows for one deterministic campaign."""
    return _execute(plan, {})


def run_campaign(plan):
    """Execute one bounded campaign and return its honest logical report."""
    model = validate_plan(plan)
    accounting = {}
    events = hashlib.sha256()
    timing = hashlib.sha256()
    event_count = timing_count = 0
    for kind, row in _execute(plan, accounting):
        if kind == "event":
            event_count += 1
            events.update(row.encode("ascii"))
        else:
            timing_count += 1
            timing.update(row.encode("ascii"))

    task_rows = {}
    for tid, counters in accounting["tasks"].items():
        task = model["tasks"][tid]
        peak = accounting["peak_occupancy"][tid]
        capacity = task["queue_capacity"]
        queue_result = ("NOT ALLOCATED" if capacity == 0 else
                        "PASS" if 5 * peak < 4 * capacity else "HOLD")
        task_rows[tid] = dict(counters,
                              queue_peak=peak,
                              queue_result=queue_result)
    pool_rows = {}
    for pid, pool in model["pools"].items():
        high_water = accounting["pool_high_water"][pid]
        exhausted = accounting["pool_exhausted"][pid]
        pool_rows[pid] = {"blocks": pool["blocks"],
                          "block_bytes": pool["block_bytes"],
                          "reserved_bytes": pool["blocks"] * pool["block_bytes"],
                          "high_water_blocks": high_water,
                          "exhausted_events": exhausted,
                          # A pool that ever refused an activation did not
                          # cover the declared workload, however the blocks
                          # were eventually returned.
                          "result": "PASS" if high_water <= pool["blocks"]
                          and exhausted == 0 else "HOLD"}
    stack_rows = {}
    for context, obs in model["stacks"].items():
        stack_rows[context] = {"reserve_bytes": obs["reserve_bytes"],
                               "observed_high_water_bytes": obs["observed_high_water_bytes"],
                               "result": "PASS" if obs["observed_high_water_bytes"]
                               <= obs["reserve_bytes"] else "HOLD"}
    results = {
        "deadline": "PASS" if all(r["misses"] == 0 and r["rejects"] == 0
                                   and r["pool_rejects"] == 0 and r["budget_exceeded"] == 0
                                   for r in task_rows.values()) else "HOLD",
        "execution_budget": "PASS" if all(r["budget_exceeded"] == 0
                                          and r["dropped_work_ns"] == 0
                                          for r in task_rows.values()) else "HOLD",
        "queue_occupancy": "PASS" if all(r["queue_result"] != "HOLD"
                                         for r in task_rows.values()) else "HOLD",
        "memory_pools": "PASS" if all(r["result"] == "PASS" for r in pool_rows.values())
                        else "HOLD",
        "stacks": "PASS" if all(r["result"] == "PASS" for r in stack_rows.values())
                  else "HOLD",
    }
    report = {
        "schema": REPORT_SCHEMA,
        "scope": "LOGICAL_SIMULATION",
        "physical_timing": "NOT RUN",
        "acceptance": "NOT RUN",
        "plan_sha256": plan_sha256(plan),
        "clock": {"width_bits": model["width"], "range_ns": 1 << model["width"],
                  "start_ns": model["start"], "quantum_ns": model["quantum"],
                  "wraps": accounting["wraps"],
                  "final_elapsed_ns": accounting["final_elapsed_ns"]},
        "window_ns": model["window"],
        "tasks": task_rows,
        "pools": pool_rows,
        "stacks": stack_rows,
        "events": {"count": event_count, "sha256": events.hexdigest()},
        "timing": {"rows": timing_count, "sha256": timing.hexdigest()},
        "result": results,
    }
    report["result_sha256"] = hashlib.sha256(canonical(report)).hexdigest()
    return report