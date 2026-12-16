# SPDX-License-Identifier: Apache-2.0
"""B04 simulated timing campaign tests for the lockstep logical model.

Verifies timing-row shape and integrity, deadline-miss detection, logical
counter-wrap behaviour, honest scope labelling and a cross-check against the
existing conservative fixed-priority response-time analysis. Logical model
behaviour only; no physical timing, WCET or acceptance claim.
"""
import hashlib
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN = ROOT / "simulation" / "providers" / "lockstep" / "virtual_workload_campaign.py"


def load_campaign():
    spec = importlib.util.spec_from_file_location("b04_timing_campaign", CAMPAIGN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CAMPAIGN_MODULE = load_campaign()


def light_plan(**overrides):
    plan = {
        "schema": CAMPAIGN_MODULE.PLAN_SCHEMA,
        "clock_width_bits": 32,
        "clock_start_ns": 0,
        "quantum_ns": 1_000,
        "window_ns": 100_000,
        "tasks": [
            {"id": "fast", "priority": 1, "period_ns": 10_000, "deadline_ns": 10_000,
             "execution_ns": 500, "budget_ns": 20_000, "queue_capacity": 4, "pool": None},
            {"id": "slow", "priority": 2, "period_ns": 20_000, "deadline_ns": 20_000,
             "execution_ns": 2_000, "budget_ns": 40_000, "queue_capacity": 4, "pool": None},
        ],
        "pools": [],
        "stacks": [{"context": "kernel", "reserve_bytes": 4_096,
                    "observed_high_water_bytes": 4_096}],
    }
    plan.update(overrides)
    return plan


def timing_rows(plan):
    rows = []
    for kind, row in CAMPAIGN_MODULE.stream(plan):
        if kind == "timing":
            sequence, release, completion = row.split(",")
            rows.append((int(sequence), int(release), int(completion)))
    return rows


class TimingRowTests(unittest.TestCase):
    def test_rows_are_ordered_and_consistent(self):
        plan = light_plan()
        rows = timing_rows(plan)
        self.assertTrue(rows)
        by_id = {task["id"]: task for task in plan["tasks"]}
        previous_sequence = -1
        for sequence, release, completion in rows:
            self.assertEqual(sequence, previous_sequence + 1)
            previous_sequence = sequence
            self.assertGreaterEqual(completion, release)
            self.assertLess(release, plan["window_ns"])
            self.assertLessEqual(completion, plan["window_ns"])
            self.assertGreaterEqual(completion - release, 1)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        self.assertEqual(report["timing"]["rows"], len(rows))
        completions = sum(row["completions"] for row in report["tasks"].values())
        self.assertEqual(completions, len(rows))

    def test_evidence_digests_recompute_from_stream(self):
        plan = light_plan()
        events = hashlib.sha256()
        timing = hashlib.sha256()
        event_count = timing_count = 0
        for kind, row in CAMPAIGN_MODULE.stream(plan):
            if kind == "event":
                event_count += 1
                events.update(row.encode("ascii"))
            else:
                timing_count += 1
                timing.update(row.encode("ascii"))
        report = CAMPAIGN_MODULE.run_campaign(plan)
        self.assertEqual(report["events"]["sha256"], events.hexdigest())
        self.assertEqual(report["events"]["count"], event_count)
        self.assertEqual(report["timing"]["sha256"], timing.hexdigest())
        self.assertEqual(report["timing"]["rows"], timing_count)
        self.assertEqual(report["plan_sha256"], CAMPAIGN_MODULE.plan_sha256(plan))

    def test_report_declares_logical_scope_only(self):
        report = CAMPAIGN_MODULE.run_campaign(light_plan())
        self.assertEqual(report["scope"], "LOGICAL_SIMULATION")
        self.assertEqual(report["physical_timing"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")


class DeadlineMissTests(unittest.TestCase):
    def test_overload_produces_counted_deadline_misses(self):
        # A heavy task plus a burst of higher-priority releases pushes the
        # heavy task past its deadline. The miss is observed centrally by the
        # campaign and reported independently of the overloaded context,
        # modelling ZARC-RT-034 logical supervision; independent physical
        # supervision remains a runtime integration item.
        plan = light_plan(tasks=[
            {"id": "guard", "priority": 1, "period_ns": 5_000, "deadline_ns": 5_000,
             "execution_ns": 4_500, "budget_ns": 20_000, "queue_capacity": 2,
             "pool": None},
            {"id": "victim", "priority": 2, "period_ns": 10_000, "deadline_ns": 10_000,
             "execution_ns": 3_000, "budget_ns": 20_000, "queue_capacity": 2,
             "pool": None}],
            window_ns=50_000)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        self.assertGreater(report["tasks"]["victim"]["misses"], 0)
        self.assertEqual(report["result"]["deadline"], "HOLD")
        events = [text for kind, text in CAMPAIGN_MODULE.stream(plan) if kind == "event"]
        misses = [text for text in events if text.split(",")[2] == "DEADLINE_MISS"]
        self.assertEqual(len(misses), report["tasks"]["victim"]["misses"])

    def test_non_aligned_release_is_never_executed_early(self):
        plan = light_plan(quantum_ns=100, window_ns=500, tasks=[
            {"id": "nonaligned", "priority": 1, "period_ns": 150, "deadline_ns": 150,
             "execution_ns": 80, "budget_ns": 100, "queue_capacity": 4, "pool": None}])
        for _, release, completion in timing_rows(plan):
            self.assertGreaterEqual(completion - release, 80)
        releases = [(int(row.split(",")[1]), int(row.split(",")[4]))
                    for kind, row in CAMPAIGN_MODULE.stream(plan)
                    if kind == "event" and row.split(",")[2] == "RELEASE"]
        self.assertTrue(all(actual == nominal for actual, nominal in releases))

    def test_final_partial_slice_cannot_charge_work_past_window(self):
        plan = light_plan(quantum_ns=100, window_ns=150, tasks=[
            {"id": "partial", "priority": 1, "period_ns": 1000, "deadline_ns": 150,
             "execution_ns": 180, "budget_ns": 1000, "queue_capacity": 4, "pool": None}])
        report = CAMPAIGN_MODULE.run_campaign(plan)
        row = report["tasks"]["partial"]
        self.assertEqual(row["completions"], 0)
        self.assertEqual(row["peak_cpu_ns"], 150)
        self.assertEqual(row["dropped_work_ns"], 30)
        self.assertEqual(row["misses"], 1)
        self.assertEqual(report["result"]["deadline"], "HOLD")

    def test_impractically_large_campaign_is_refused(self):
        with self.assertRaises(ValueError):
            CAMPAIGN_MODULE.run_campaign(light_plan(window_ns=10_000_000, quantum_ns=1))

    def test_underloaded_campaign_meets_deadlines(self):
        report = CAMPAIGN_MODULE.run_campaign(light_plan())
        self.assertEqual(report["result"]["deadline"], "PASS")
        self.assertTrue(all(row["misses"] == 0 for row in report["tasks"].values()))


class ClockWrapTests(unittest.TestCase):
    def test_counter_wrap_is_counted_and_ordering_survives(self):
        plan = light_plan(clock_width_bits=16, clock_start_ns=60_000,
                          window_ns=20_000, quantum_ns=1_000)
        report = CAMPAIGN_MODULE.run_campaign(plan)
        self.assertGreaterEqual(report["clock"]["wraps"], 1)
        self.assertEqual(report["clock"]["final_elapsed_ns"], plan["window_ns"])
        rows = timing_rows(plan)
        self.assertTrue(rows)
        previous = -1
        for sequence, release, completion in rows:
            self.assertEqual(sequence, previous + 1)
            previous = sequence
            self.assertGreaterEqual(completion, release)

    def test_oversized_window_is_refused(self):
        plan = light_plan(clock_width_bits=16, window_ns=40_000)
        with self.assertRaises(ValueError):
            CAMPAIGN_MODULE.run_campaign(plan)


class ResponseTimeAnalysisCrossCheck(unittest.TestCase):
    def test_simulated_responses_within_conservative_analysis_bound(self):
        # The existing conservative fixed-priority analysis (pre-existing,
        # separately reviewed) must bound the simulated observations for the
        # same declared task set. The simulated response may exceed the
        # analytic bound by at most one quantum because lockstep work is
        # consumed in quantum slices and releases are observed at quantum
        # boundaries; that documented granularity is added to the bound.
        analysis = self._load_analysis()
        if analysis is None:
            self.skipTest("this worktree's engineering package is shadowed by an "
                          "installed copy; CI runs with PYTHONPATH=src")
        plan = light_plan()
        tasks = [{"id": task["id"], "priority": task["priority"],
                  "period_ns": task["period_ns"], "deadline_ns": task["deadline_ns"],
                  "execution_ns": task["execution_ns"], "blocking_ns": 0,
                  "jitter_ns": 0} for task in plan["tasks"]]
        result = analysis.analyze(tasks)
        self.assertEqual(result["result"], "PASS")
        report = CAMPAIGN_MODULE.run_campaign(plan)
        bounds = {row["id"]: row["response_bound_or_last_iterate_ns"]
                  for row in result["tasks"]}
        for tid, row in report["tasks"].items():
            self.assertLessEqual(row["max_response_ns"],
                                 bounds[tid] + plan["quantum_ns"])

    @staticmethod
    def _load_analysis():
        src = str(ROOT / "src")
        if src not in sys.path:
            sys.path.insert(0, src)
        try:
            from engineering.platform import response_time_analysis
        except ImportError:
            return None
        resolved = Path(response_time_analysis.__file__).resolve()
        if ROOT not in resolved.parents:
            return None
        return response_time_analysis


if __name__ == "__main__":
    unittest.main()