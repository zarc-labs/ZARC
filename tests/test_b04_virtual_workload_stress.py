# SPDX-License-Identifier: Apache-2.0
"""B04 virtual workload stress tests for the lockstep logical campaign.

These tests stress the deterministic scheduler model with bounded virtual
workloads. They assert model behaviour only: no physical timing, target
performance or acceptance claim is made or implied.
"""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN = ROOT / "simulation" / "providers" / "lockstep" / "virtual_workload_campaign.py"


def load_campaign():
    spec = importlib.util.spec_from_file_location("b04_virtual_workload_campaign", CAMPAIGN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CAMPAIGN_MODULE = load_campaign()


def base_plan(**overrides):
    plan = {
        "schema": CAMPAIGN_MODULE.PLAN_SCHEMA,
        "clock_width_bits": 32,
        "clock_start_ns": 0,
        "quantum_ns": 100,
        "window_ns": 10_000,
        "tasks": [
            {"id": "alpha", "priority": 1, "period_ns": 1_000, "deadline_ns": 900,
             "execution_ns": 300, "budget_ns": 1_000, "queue_capacity": 4, "pool": None},
            {"id": "beta", "priority": 2, "period_ns": 2_000, "deadline_ns": 2_000,
             "execution_ns": 500, "budget_ns": 1_000, "queue_capacity": 2, "pool": None},
        ],
        "pools": [],
        "stacks": [{"context": "kernel", "reserve_bytes": 2_048,
                    "observed_high_water_bytes": 1_024}],
    }
    plan.update(overrides)
    return plan


class DeterminismTests(unittest.TestCase):
    def test_identical_plan_replays_identical_evidence(self):
        plan = base_plan()
        first = CAMPAIGN_MODULE.run_campaign(plan)
        second = CAMPAIGN_MODULE.run_campaign(plan)
        self.assertEqual(first["events"]["sha256"], second["events"]["sha256"])
        self.assertEqual(first["timing"]["sha256"], second["timing"]["sha256"])
        self.assertEqual(first["result_sha256"], second["result_sha256"])
        self.assertEqual(first["plan_sha256"], CAMPAIGN_MODULE.plan_sha256(plan))

    def test_changed_plan_changes_evidence(self):
        plan = base_plan()
        original = CAMPAIGN_MODULE.run_campaign(plan)
        plan["tasks"][0]["execution_ns"] = 301
        changed = CAMPAIGN_MODULE.run_campaign(plan)
        self.assertNotEqual(original["events"]["sha256"], changed["events"]["sha256"])


class BoundedWorkloadTests(unittest.TestCase):
    def test_large_bounded_workload_completes_with_bounded_report(self):
        tasks = []
        for index in range(32):
            tasks.append({"id": "task-%02d" % index, "priority": index + 1,
                          "period_ns": 5_000 + index * 100,
                          "deadline_ns": 5_000 + index * 100,
                          "execution_ns": 1_000 + index * 50,
                          "budget_ns": 10_000 + index * 200,
                          "queue_capacity": 4, "pool": None})
        plan = base_plan(tasks=tasks, window_ns=200_000, quantum_ns=500)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        self.assertEqual(report["scope"], "LOGICAL_SIMULATION")
        self.assertLess(len(json.dumps(report)), 64 * 1024,
                        "report must stay bounded regardless of campaign length")
        for index, task in enumerate(tasks):
            expected = -(-plan["window_ns"] // task["period_ns"])
            self.assertEqual(report["tasks"][task["id"]]["releases"], expected)
        total_completions = sum(row["completions"] for row in report["tasks"].values())
        self.assertEqual(report["timing"]["rows"], total_completions)
        self.assertGreater(total_completions, 0)

    def test_no_queue_allocation_refuses_second_outstanding_activation(self):
        plan = base_plan(
            tasks=[{"id": "solo", "priority": 1, "period_ns": 100,
                    "deadline_ns": 100, "execution_ns": 500, "budget_ns": 1_000,
                    "queue_capacity": 0, "pool": None}])
        report = CAMPAIGN_MODULE.run_campaign(plan)
        row = report["tasks"]["solo"]
        self.assertEqual(row["queue_result"], "NOT ALLOCATED")
        self.assertGreater(row["rejects"], 0,
                           "overload without a queue must surface counted refusals")
        self.assertEqual(report["result"]["queue_occupancy"], "PASS")


class ExhaustionHandlingTests(unittest.TestCase):
    def test_queue_saturation_is_counted_and_holds(self):
        plan = base_plan(
            tasks=[{"id": "burst", "priority": 1, "period_ns": 1_000,
                    "deadline_ns": 1_000, "execution_ns": 5_000, "budget_ns": 10_000,
                    "queue_capacity": 1, "pool": None}],
            window_ns=10_000)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        row = report["tasks"]["burst"]
        self.assertGreater(row["rejects"], 0)
        self.assertLessEqual(row["queue_peak"], 1)
        self.assertEqual(row["queue_result"], "HOLD")
        self.assertEqual(report["result"]["queue_occupancy"], "HOLD")

    def test_pool_exhaustion_is_counted_and_holds(self):
        plan = base_plan(
            tasks=[{"id": "holder", "priority": 1, "period_ns": 1_000,
                    "deadline_ns": 1_000, "execution_ns": 3_000, "budget_ns": 10_000,
                    "queue_capacity": 4, "pool": "tiny"}],
            pools=[{"id": "tiny", "block_bytes": 64, "blocks": 1}],
            window_ns=6_000)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        pool = report["pools"]["tiny"]
        self.assertEqual(pool["reserved_bytes"], 64)
        self.assertLessEqual(pool["high_water_blocks"], 1)
        self.assertGreater(pool["exhausted_events"], 0)
        self.assertEqual(pool["result"], "HOLD")
        self.assertGreater(report["tasks"]["holder"]["pool_rejects"], 0)
        self.assertEqual(report["result"]["memory_pools"], "HOLD")

    def test_counts_survive_combined_overload(self):
        # Three simultaneously overloaded contexts exercise the queue, pool
        # and budget exhaustion categories at once; every release must remain
        # visible in the counters (ZARC-RT-017 modelling: occurrence counts
        # are preserved, never silently lost).
        plan = base_plan(
            tasks=[
                {"id": "budgethog", "priority": 1, "period_ns": 500,
                 "deadline_ns": 500, "execution_ns": 2_000, "budget_ns": 300,
                 "queue_capacity": 4, "pool": None},
                {"id": "queuehog", "priority": 2, "period_ns": 500,
                 "deadline_ns": 500, "execution_ns": 4_000, "budget_ns": 100_000,
                 "queue_capacity": 1, "pool": None},
                {"id": "poolhog", "priority": 3, "period_ns": 100,
                 "deadline_ns": 100, "execution_ns": 1_000, "budget_ns": 100_000,
                 "queue_capacity": 2, "pool": "tiny"},
            ],
            pools=[{"id": "tiny", "block_bytes": 32, "blocks": 1}],
            stacks=[{"context": "queuehog", "reserve_bytes": 256,
                     "observed_high_water_bytes": 512}],
            window_ns=5_000)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        self.assertEqual(report["tasks"]["queuehog"]["releases"], 10)
        self.assertEqual(report["tasks"]["poolhog"]["releases"], 50)
        row = report["tasks"]["budgethog"]
        self.assertGreater(row["budget_exceeded"], 0)
        self.assertGreater(row["dropped_work_ns"], 0)
        self.assertEqual(report["result"]["execution_budget"], "HOLD")
        self.assertEqual(report["stacks"]["queuehog"]["result"], "HOLD")
        events = [text for kind, text in CAMPAIGN_MODULE.stream(plan) if kind == "event"]
        categories = {text.split(",")[2] for text in events}
        for expected in ("RELEASE", "BUDGET_EXCEEDED", "QUEUE_REJECT",
                         "POOL_EXHAUSTED", "STACK_OVERRUN"):
            self.assertIn(expected, categories)


class PlanValidationTests(unittest.TestCase):
    def test_invalid_plans_are_refused(self):
        cases = {
            "wrong schema": base_plan(schema="other/1"),
            "missing field": {k: v for k, v in base_plan().items() if k != "window_ns"},
            "duplicate priority": base_plan(tasks=[
                base_plan()["tasks"][0],
                dict(base_plan()["tasks"][0], id="other")]),
            "deadline beyond period": base_plan(tasks=[
                dict(base_plan()["tasks"][0], deadline_ns=5_000)]),
            "unknown pool reference": base_plan(tasks=[
                dict(base_plan()["tasks"][0], pool="ghost")]),
            "unallocated stack context": base_plan(stacks=[
                {"context": "ghost", "reserve_bytes": 16,
                 "observed_high_water_bytes": 0}]),
            "quantum beyond window": base_plan(quantum_ns=100_000),
            "window beyond half clock range": base_plan(
                clock_width_bits=16, window_ns=40_000),
            "empty task inventory": base_plan(tasks=[]),
            "negative execution": base_plan(tasks=[
                dict(base_plan()["tasks"][0], execution_ns=-1)]),
            "non-integer period": base_plan(tasks=[
                dict(base_plan()["tasks"][0], period_ns=1_000.5)]),
            "too many tasks": base_plan(tasks=[
                dict(base_plan()["tasks"][0], id="t-%03d" % index, priority=index + 1)
                for index in range(CAMPAIGN_MODULE.MAX_TASKS + 1)]),
        }
        for label, plan in cases.items():
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    CAMPAIGN_MODULE.run_campaign(plan)

    def test_valid_plan_is_accepted(self):
        report = CAMPAIGN_MODULE.run_campaign(base_plan())
        self.assertEqual(report["schema"], CAMPAIGN_MODULE.REPORT_SCHEMA)


if __name__ == "__main__":
    unittest.main()