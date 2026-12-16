#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Reference-host benchmark for the B04 logical workload campaign.

This measures how much simulated scheduling work the *authoring host's*
Python interpreter completes per second for a declared synthetic workload.
It exists so Programme B track B04 can report honestly executed host
numbers instead of fabricated ones.

Honest limitations, stated up front:

* The workload is synthetic and declared below; it is not a vehicle,
  industrial or any customer workload.
* Wall-clock numbers describe this host and this Python build only. They
  are not reference-target measurements, not WCET, not deadline evidence
  and say nothing about physical real-time behaviour. Physical worst-case
  execution time remains separately deferred.
* The campaign itself is deterministic; only the wall-clock measurement
  varies between runs.

Run:  python simulation/providers/lockstep/reference_host_benchmark.py
Output: one JSON object on stdout (also written to --output when given).
"""
import argparse
import importlib.util
import json
import os
import platform
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAMPAIGN = HERE / "virtual_workload_campaign.py"

TASK_COUNT = 16
PERIOD_NS = 1_000_000        # 1 ms synthetic period
WINDOW_NS = 1_000_000_000    # 1 s logical window per campaign
QUANTUM_NS = 50_000          # 50 us quantum
REPEATS = 3


def _load_campaign():
    spec = importlib.util.spec_from_file_location("virtual_workload_campaign", CAMPAIGN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_plan(module):
    """A declared synthetic task set: priorities 1..TASK_COUNT, unique."""
    tasks = []
    for index in range(TASK_COUNT):
        tasks.append({
            "id": "synthetic-%02d" % index,
            "priority": index + 1,
            "period_ns": PERIOD_NS + index * 100_000,
            "deadline_ns": PERIOD_NS + index * 100_000,
            "execution_ns": 10_000 + index * 2_000,
            "budget_ns": 2 * (PERIOD_NS + index * 100_000),
            "queue_capacity": 4,
            "pool": None,
        })
    return {
        "schema": module.PLAN_SCHEMA,
        "clock_width_bits": 64,
        "clock_start_ns": 0,
        "quantum_ns": QUANTUM_NS,
        "window_ns": WINDOW_NS,
        "tasks": tasks,
        "pools": [],
        "stacks": [{"context": "kernel", "reserve_bytes": 4096,
                    "observed_high_water_bytes": 4096}],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=None,
                        help="optional path to also write the JSON result")
    parser.add_argument("--repeats", type=int, default=REPEATS)
    args = parser.parse_args(argv)
    if not 1 <= args.repeats <= 25:
        parser.error("repeats must be between 1 and 25")

    module = _load_campaign()
    plan = build_plan(module)
    runs = []
    for _ in range(args.repeats):
        started = time.perf_counter_ns()
        report = module.run_campaign(plan)
        elapsed = time.perf_counter_ns() - started
        runs.append({"wall_ns": elapsed,
                     "timing_rows": report["timing"]["rows"],
                     "event_rows": report["events"]["count"],
                     "result_sha256": report["result_sha256"]})
    activations = runs[0]["timing_rows"]
    result = {
        "schema": "zarc.b04-reference-host-benchmark/1",
        "scope": "HOST_WALL_CLOCK_OF_LOGICAL_SIMULATION",
        "acceptance": "NOT RUN",
        "workload": {"kind": "SYNTHETIC", "tasks": TASK_COUNT,
                     "window_ns": WINDOW_NS, "quantum_ns": QUANTUM_NS,
                     "plan_sha256": module.plan_sha256(plan)},
        "host": {"system": platform.system(), "release": platform.release(),
                 "machine": platform.machine(), "processor": platform.processor(),
                 "python": platform.python_version(),
                 "implementation": platform.python_implementation(),
                 "cpu_count": os.cpu_count(), "platform": platform.platform()},
        "repeats": runs,
        "summary": {
            "activations_per_campaign": activations,
            "median_wall_ns": sorted(r["wall_ns"] for r in runs)[len(runs) // 2],
            "activations_per_second": int(activations * 1e9
                                          / sorted(r["wall_ns"] for r in runs)[len(runs) // 2]),
        },
        "limitations": [
            "Synthetic declared workload, not a vehicle or customer workload.",
            "Host wall clock measures Python harness throughput only.",
            "Not a reference-target measurement, not WCET, not deadline evidence.",
            "Deterministic campaign: identical result_sha256 across repeats.",
        ],
    }
    text = json.dumps(result, indent=2, sort_keys=True)
    print(text)
    if args.output is not None:
        args.output.write_text(text + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())