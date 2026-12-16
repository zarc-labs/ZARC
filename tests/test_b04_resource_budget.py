# SPDX-License-Identifier: Apache-2.0
"""B04 resource-budget tests for the lockstep logical campaign.

Covers execution-budget accounting per period, queue occupancy thresholds,
memory-pool reservation accounting and stack observation reconciliation.
All assertions describe the logical model only; nothing here is target
evidence, acceptance or a physical timing claim.
"""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN = ROOT / "simulation" / "providers" / "lockstep" / "virtual_workload_campaign.py"


def load_campaign():
    spec = importlib.util.spec_from_file_location("b04_resource_budget_campaign", CAMPAIGN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CAMPAIGN_MODULE = load_campaign()


def single_task_plan(task, **overrides):
    plan = {
        "schema": CAMPAIGN_MODULE.PLAN_SCHEMA,
        "clock_width_bits": 32,
        "clock_start_ns": 0,
        "quantum_ns": 100,
        "window_ns": 3_000,
        "tasks": [task],
        "pools": [],
        "stacks": [{"context": "kernel", "reserve_bytes": 1_024,
                    "observed_high_water_bytes": 1_024}],
    }
    plan.update(overrides)
    return plan


class ExecutionBudgetTests(unittest.TestCase):
    def test_budget_exhaustion_stops_work_and_counts_drop(self):
        # 500 ns of work against a 300 ns per-period budget: every period
        # charges exactly its allowance, then the remainder is dropped with a
        # counted, hashed outcome.
        plan = single_task_plan(
            {"id": "tight", "priority": 1, "period_ns": 1_000, "deadline_ns": 1_000,
             "execution_ns": 500, "budget_ns": 300, "queue_capacity": 4, "pool": None},
            window_ns=3_000)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        row = report["tasks"]["tight"]
        self.assertEqual(row["releases"], 3)
        self.assertEqual(row["budget_exceeded"], 3)
        self.assertEqual(row["dropped_work_ns"], 600)
        self.assertEqual(row["completions"], 0)
        # The peak is the per-period maximum, never a cumulative sum: the
        # budget genuinely resets at every period boundary.
        self.assertEqual(row["peak_cpu_ns"], 300)
        self.assertEqual(report["result"]["execution_budget"], "HOLD")

    def test_within_budget_completes_and_passes(self):
        plan = single_task_plan(
            {"id": "calm", "priority": 1, "period_ns": 1_000, "deadline_ns": 900,
             "execution_ns": 400, "budget_ns": 1_000, "queue_capacity": 4, "pool": None},
            window_ns=5_000)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        row = report["tasks"]["calm"]
        self.assertEqual(row["budget_exceeded"], 0)
        self.assertEqual(row["dropped_work_ns"], 0)
        self.assertEqual(row["peak_cpu_ns"], 400)
        self.assertEqual(row["completions"], 5)
        self.assertEqual(report["result"]["execution_budget"], "PASS")
        self.assertEqual(report["result"]["deadline"], "PASS")

    def test_budget_reset_across_many_periods(self):
        plan = single_task_plan(
            {"id": "steady", "priority": 1, "period_ns": 500, "deadline_ns": 500,
             "execution_ns": 200, "budget_ns": 250, "queue_capacity": 2, "pool": None},
            window_ns=5_000)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        row = report["tasks"]["steady"]
        self.assertEqual(row["budget_exceeded"], 0)
        self.assertEqual(row["peak_cpu_ns"], 200)
        self.assertEqual(row["completions"], row["releases"])


class QueueOccupancyTests(unittest.TestCase):
    def test_occupancy_strictly_below_eighty_percent_passes(self):
        plan = single_task_plan(
            {"id": "calm", "priority": 1, "period_ns": 1_000, "deadline_ns": 1_000,
             "execution_ns": 500, "budget_ns": 2_000, "queue_capacity": 5, "pool": None},
            window_ns=5_000)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        row = report["tasks"]["calm"]
        self.assertEqual(row["queue_peak"], 1)
        self.assertEqual(row["queue_result"], "PASS")

    def test_exactly_eighty_percent_occupancy_holds(self):
        # Four outstanding activations against capacity five is exactly 80
        # percent: strictly-below semantics from physical_campaign apply, so
        # this is a HOLD, mirroring ZARC-RT-013 assessment behaviour.
        plan = single_task_plan(
            {"id": "backlog", "priority": 1, "period_ns": 1_000, "deadline_ns": 1_000,
             "execution_ns": 4_000, "budget_ns": 100_000, "queue_capacity": 5,
             "pool": None},
            window_ns=4_000)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        row = report["tasks"]["backlog"]
        self.assertEqual(row["queue_peak"], 4)
        self.assertEqual(row["queue_result"], "HOLD")
        self.assertEqual(report["result"]["queue_occupancy"], "HOLD")


class MemoryPoolTests(unittest.TestCase):
    def test_pool_reservation_and_high_water(self):
        plan = single_task_plan(
            {"id": "user", "priority": 1, "period_ns": 1_000, "deadline_ns": 1_000,
             "execution_ns": 300, "budget_ns": 1_000, "queue_capacity": 2,
             "pool": "bufpool"},
            pools=[{"id": "bufpool", "block_bytes": 128, "blocks": 3}],
            window_ns=3_000)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        pool = report["pools"]["bufpool"]
        self.assertEqual(pool["reserved_bytes"], 3 * 128)
        self.assertEqual(pool["exhausted_events"], 0)
        self.assertGreaterEqual(pool["high_water_blocks"], 1)
        self.assertLessEqual(pool["high_water_blocks"], 3)
        self.assertEqual(pool["result"], "PASS")
        self.assertEqual(report["result"]["memory_pools"], "PASS")


class StackObservationTests(unittest.TestCase):
    def test_stack_high_water_within_reserve_passes(self):
        plan = single_task_plan(
            {"id": "worker", "priority": 1, "period_ns": 1_000, "deadline_ns": 1_000,
             "execution_ns": 200, "budget_ns": 1_000, "queue_capacity": 2, "pool": None},
            window_ns=2_000,
            stacks=[{"context": "worker", "reserve_bytes": 512,
                     "observed_high_water_bytes": 512}])
        report = CAMPAIGN_MODULE.run_campaign(plan)
        self.assertEqual(report["stacks"]["worker"]["result"], "PASS")
        self.assertEqual(report["result"]["stacks"], "PASS")

    def test_stack_overrun_is_reported_and_holds(self):
        plan = single_task_plan(
            {"id": "worker", "priority": 1, "period_ns": 1_000, "deadline_ns": 1_000,
             "execution_ns": 200, "budget_ns": 1_000, "queue_capacity": 2, "pool": None},
            window_ns=2_000,
            stacks=[{"context": "worker", "reserve_bytes": 512,
                     "observed_high_water_bytes": 600}])
        report = CAMPAIGN_MODULE.run_campaign(plan)
        self.assertEqual(report["stacks"]["worker"]["result"], "HOLD")
        self.assertEqual(report["result"]["stacks"], "HOLD")
        events = [text for kind, text in CAMPAIGN_MODULE.stream(plan) if kind == "event"]
        overruns = [text for text in events if text.split(",")[2] == "STACK_OVERRUN"]
        self.assertEqual(len(overruns), 1)
        self.assertEqual(overruns[0].split(",")[4], "88")


if __name__ == "__main__":
    unittest.main()