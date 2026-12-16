"""RT-012 synthetic observations; no physical memory claim."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.runtime_memory import summarize_runtime_memory


class RuntimeMemoryTests(unittest.TestCase):
    def setUp(self):
        self.plan = {
            "schema": "zarc.runtime-memory-plan/1", "source_commit": "a" * 40,
            "image_sha256": "b" * 64, "allocation_sha256": "c" * 64,
            "workload_sha256": "d" * 64, "clock_id": "fixture",
            "start_ms": 0, "end_ms": 20, "max_gap_ms": 10,
            "regions": [{"id": "stack0", "kind": "stack", "allocated_bytes": 100},
                        {"id": "pool0", "kind": "pool", "allocated_bytes": 50}]}
        self.samples = [{"region_id": name, "time_ms": t, "used_bytes": usage}
                        for name, usage in (("stack0", 100), ("pool0", 42))
                        for t in (0, 10, 20)]

    def run_summary(self, plan=None, samples=None):
        plan = self.plan if plan is None else plan
        digest = sha256_object(plan)
        observations = {"schema": "zarc.runtime-memory-observations/1",
                        "plan_sha256": digest,
                        "samples": self.samples if samples is None else samples}
        return summarize_runtime_memory(plan, observations,
                                        expected_plan_sha256=digest,
                                        expected_observations_sha256=sha256_object(observations))

    def test_exact_capacity_and_observed_maximum(self):
        before = deepcopy(self.samples)
        report = self.run_summary()
        rows = {r["region_id"]: r for r in report["record"]["rows"]}
        self.assertEqual(rows["stack0"]["observed_peak_bytes"], 100)
        self.assertEqual(rows["pool0"]["observed_peak_bytes"], 42)
        self.assertEqual(report["record"]["result"], "OBSERVED_WITHIN_BUDGET")
        self.assertEqual(report["record"]["acceptance"], "NOT RUN")
        self.assertEqual(report["record_sha256"], sha256_object(report["record"]))
        self.assertEqual(self.samples, before)
        self.assertEqual(report, self.run_summary())

    def test_missing_region_and_sampling_gap(self):
        for samples in (self.samples[:3], self.samples[:1] + self.samples[2:]):
            with self.subTest(samples=samples):
                report = self.run_summary(samples=samples)["record"]
                self.assertEqual(report["result"], "INCOMPLETE")

    def test_over_budget_takes_precedence_over_incomplete(self):
        samples = [{**self.samples[0], "used_bytes": 101}]
        report = self.run_summary(samples=samples)["record"]
        self.assertEqual(report["result"], "OBSERVED_OVER_BUDGET")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_heap_window_uses_same_budget_and_coverage_rules(self):
        plan = deepcopy(self.plan)
        plan["regions"].append({"id": "heap0", "kind": "heap", "allocated_bytes": 64})
        heap = [{"region_id": "heap0", "time_ms": t, "used_bytes": used}
                for t, used in ((0, 0), (10, 64), (20, 32))]
        record = self.run_summary(plan=plan, samples=self.samples + heap)["record"]
        row = next(r for r in record["rows"] if r["region_id"] == "heap0")
        self.assertEqual(row["kind"], "heap")
        self.assertEqual(row["observed_peak_bytes"], 64)
        self.assertTrue(row["sampling_window_complete"])
        self.assertEqual(record["result"], "OBSERVED_WITHIN_BUDGET")
        self.assertEqual(record["acceptance"], "NOT RUN")
        for samples in (self.samples, self.samples + heap[::2]):
            with self.subTest(samples=samples):
                self.assertEqual(self.run_summary(plan=plan, samples=samples)["record"]["result"],
                                 "INCOMPLETE")
        heap[1]["used_bytes"] = 65
        self.assertEqual(self.run_summary(plan=plan, samples=self.samples + heap)["record"]["result"],
                         "OBSERVED_OVER_BUDGET")
        plan["regions"][-1]["kind"] = "unknown"
        with self.assertRaisesRegex(ValueError, "unsupported memory region"):
            self.run_summary(plan=plan, samples=self.samples + heap)

    def test_no_samples_preserves_all_missing_regions(self):
        report = self.run_summary(samples=[])
        record = report["record"]
        self.assertEqual(record["result"], "INCOMPLETE")
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(report["record_sha256"], sha256_object(record))
        self.assertEqual({row["region_id"] for row in record["rows"]}, {"stack0", "pool0"})
        for row in record["rows"]:
            self.assertEqual(row["sample_count"], 0)
            self.assertIsNone(row["observed_peak_bytes"])
            self.assertIsNone(row["first_sample_ms"])
            self.assertIsNone(row["last_sample_ms"])
            self.assertFalse(row["sampling_window_complete"])
            self.assertEqual(row["result"], "INCOMPLETE")
        with self.assertRaisesRegex(ValueError, "invalid sample inventory"):
            self.run_summary(samples={})

    def test_bad_samples_refused(self):
        for samples in (
            self.samples + [self.samples[0]],
            [{**self.samples[0], "time_ms": True}],
            [{**self.samples[0], "used_bytes": -1}],
            [{**self.samples[0], "region_id": "unknown"}],
            [{**self.samples[0], "time_ms": 21}],
        ):
            with self.subTest(samples=samples), self.assertRaises(ValueError):
                self.run_summary(samples=samples)

    def test_invalid_plan_and_digest_refused(self):
        for changes in ({"max_gap_ms": 0}, {"end_ms": 0},
                        {"regions": self.plan["regions"] * 2},
                        {"image_sha256": "not-a-digest"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.run_summary(plan={**self.plan, **changes})
        digest = sha256_object(self.plan)
        observations = {"schema": "zarc.runtime-memory-observations/1",
                        "plan_sha256": digest, "samples": self.samples}
        with self.assertRaises(ValueError):
            summarize_runtime_memory(self.plan, observations,
                                     expected_plan_sha256=digest,
                                     expected_observations_sha256="0" * 64)


if __name__ == "__main__":
    unittest.main()
