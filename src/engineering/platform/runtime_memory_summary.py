"""Summarize supplied stack, heap and pool high-water observations for ZARC-RT-012.

Moved here from :mod:`engineering.simulation.runtime_memory`, which re-exports it, so that
:mod:`engineering.platform.memory_runtime_evidence` can bind a timed review to the same summary
without the `platform` -> `simulation` package edge the census records as debt (row Z1-001,
docs/architecture/package-layering.md). It reads only caller-supplied pinned records; it runs no
simulation, so the accounting law sits with the platform memory family that consumes it.
"""
# SPDX-License-Identifier: Apache-2.0
from engineering.local_exchange.serialization import sha256_object

from .bounded_values import require_bounded_integer

MAX_BYTES = 2**32
MAX_TIME = 2**63 - 1
MAX_REGIONS = 256
MAX_SAMPLES = 100000


def _fields(value, expected):
    if type(value) is not dict or set(value) != set(expected):
        raise ValueError("unexpected or missing observation fields")


def _integer(value, low, high):
    return require_bounded_integer(value, low, high, 'observation integer outside bounds')



def _digest(value, length=64):
    if (type(value) is not str or len(value) != length
            or any(c not in "0123456789abcdef" for c in value)):
        raise ValueError("invalid digest identity")


def _identity(value):
    if (type(value) is not str or not 1 <= len(value) <= 80
            or any(not c.isascii() or not (c.isalnum() or c in "-_.") for c in value)):
        raise ValueError("invalid region or clock identity")
    return value


def summarize_runtime_memory(plan, observations, *, expected_plan_sha256,
                             expected_observations_sha256):
    """Report observed maxima, not inferred peaks or physical acceptance.

    The caller supplies separately pinned declarations and observations.
    A complete sampling window does not prove that unsampled peaks are absent.
    """
    _fields(plan, ("schema", "source_commit", "image_sha256", "allocation_sha256",
                   "workload_sha256", "clock_id", "start_ms", "end_ms",
                   "max_gap_ms", "regions"))
    _fields(observations, ("schema", "plan_sha256", "samples"))
    if (plan["schema"] != "zarc.runtime-memory-plan/1"
            or observations["schema"] != "zarc.runtime-memory-observations/1"):
        raise ValueError("unsupported runtime memory schema")
    _digest(expected_plan_sha256)
    _digest(expected_observations_sha256)
    _digest(plan["source_commit"], 40)
    for field in ("image_sha256", "allocation_sha256", "workload_sha256"):
        _digest(plan[field])
    _identity(plan["clock_id"])
    start = _integer(plan["start_ms"], 0, MAX_TIME - 1)
    end = _integer(plan["end_ms"], start + 1, MAX_TIME)
    gap_limit = _integer(plan["max_gap_ms"], 1, end - start)
    if type(plan["regions"]) is not list or not 1 <= len(plan["regions"]) <= MAX_REGIONS:
        raise ValueError("invalid region inventory")
    regions = {}
    for region in plan["regions"]:
        _fields(region, ("id", "kind", "allocated_bytes"))
        name = _identity(region["id"])
        if name in regions or region["kind"] not in ("stack", "heap", "pool"):
            raise ValueError("duplicate or unsupported memory region")
        regions[name] = (region["kind"], _integer(region["allocated_bytes"], 1, MAX_BYTES))
    if type(observations["samples"]) is not list or len(observations["samples"]) > MAX_SAMPLES:
        raise ValueError("invalid sample inventory")
    if (sha256_object(plan) != expected_plan_sha256
            or observations["plan_sha256"] != expected_plan_sha256
            or sha256_object(observations) != expected_observations_sha256):
        raise ValueError("runtime memory input identity mismatch")

    states = {name: {"first": None, "last": None, "max_gap": 0, "peak": 0,
                     "count": 0} for name in regions}
    for sample in observations["samples"]:
        _fields(sample, ("region_id", "time_ms", "used_bytes"))
        name = _identity(sample["region_id"])
        if name not in states:
            raise ValueError("sample for undeclared region")
        timestamp = _integer(sample["time_ms"], start, end)
        used = _integer(sample["used_bytes"], 0, MAX_BYTES)
        state = states[name]
        if state["last"] is not None:
            if timestamp <= state["last"]:
                raise ValueError("region timestamps must strictly increase")
            state["max_gap"] = max(state["max_gap"], timestamp - state["last"])
        else:
            state["first"] = timestamp
        state["last"] = timestamp
        state["peak"] = max(state["peak"], used)
        state["count"] += 1

    rows = []
    for name in sorted(regions):
        kind, capacity = regions[name]
        state = states[name]
        complete = (state["first"] == start and state["last"] == end
                    and state["max_gap"] <= gap_limit)
        peak = state["peak"] if state["count"] else None
        result = ("OBSERVED_OVER_BUDGET" if peak is not None and peak > capacity else
                  "INCOMPLETE" if not complete else "OBSERVED_WITHIN_BUDGET")
        rows.append({"region_id": name, "kind": kind, "allocated_bytes": capacity,
                     "observed_peak_bytes": peak, "sample_count": state["count"],
                     "first_sample_ms": state["first"], "last_sample_ms": state["last"],
                     "max_sample_gap_ms": state["max_gap"] if state["count"] > 1 else None,
                     "sampling_window_complete": complete, "result": result})
    results = {row["result"] for row in rows}
    record = {"schema": "zarc.runtime-memory-summary/1",
              "source_commit": plan["source_commit"], "image_sha256": plan["image_sha256"],
              "allocation_sha256": plan["allocation_sha256"],
              "workload_sha256": plan["workload_sha256"], "clock_id": plan["clock_id"],
              "plan_sha256": expected_plan_sha256,
              "observations_sha256": expected_observations_sha256, "rows": rows,
              "result": ("OBSERVED_OVER_BUDGET" if "OBSERVED_OVER_BUDGET" in results else
                         "INCOMPLETE" if "INCOMPLETE" in results else "OBSERVED_WITHIN_BUDGET"),
              "scope": "SUPPLIED_SAMPLES_ONLY", "acceptance": "NOT RUN",
              "limitations": ["Collector, clock and allocation authority not independently verified.",
                              "Sampled maxima are not guaranteed continuous high-water bounds.",
                              "Static flash/RAM headroom and physical acceptance are separate."]}
    return {"record": record, "record_sha256": sha256_object(record)}
