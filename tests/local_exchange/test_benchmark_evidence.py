# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import unittest

from engineering.local_exchange.benchmark_compare import DIRECT, PARTIES, TASKS, WORKFLOWS
from engineering.local_exchange.benchmark_evidence import compare_evidenced
from engineering.local_exchange.serialization import sha256_object


class EvidencedBenchmarkTests(unittest.TestCase):
    def setUp(self):
        protocol = {"schema": "zarc.matched-benchmark/1", "task_id": "fixture",
                    "input_sha256": "a"*64, "configuration_sha256": "b"*64,
                    "obligations_sha256": "c"*64, "expected_output_sha256": "d"*64,
                    "trials": 1, "currency": "EUR",
                    "party_hourly_rate_cents": dict.fromkeys(PARTIES, 3600),
                    "party_budget_cents": dict.fromkeys(PARTIES, 100000),
                    "protocol_authority": "CANDIDATE_NOT_APPROVED"}
        baseline = {"hardware_sha256": "e"*64, "compiler_sha256": "f"*64,
                    "instrumentation_sha256": "1"*64, "lawful_access_review_sha256": "2"*64}
        self.plan = {"schema": "zarc.evidenced-benchmark-plan/1", "protocol": protocol,
                     "baselines": {w: {**baseline, "tool_sha256": str(i+3)*64}
                                   for i, w in enumerate(WORKFLOWS)},
                     "equivalence_review_sha256": "5"*64}
        self.items = [{"schema": "zarc.benchmark-task-observation/1", "workflow": w, "party": p,
                       "trial": 1, "task": t, "plan_sha256": sha256_object(self.plan),
                       "baseline_sha256": sha256_object(self.plan["baselines"][w]),
                       "observer": "fixture-observer", "outcome": "COMPLETED", "reason": None,
                       "output_sha256": "d"*64, "measurement": {
                           "active_seconds": 10 if w == "INCUMBENT" else 8, "wait_seconds": 2,
                           "active_uncertainty_seconds": 1, "direct_cost_cents": dict.fromkeys(DIRECT, 0),
                           "direct_uncertainty_cents": dict.fromkeys(DIRECT, 0), "manual_actions": 1}}
                      for w in WORKFLOWS for p in PARTIES for t in TASKS]

    def run_review(self, **overrides):
        raw = [json.dumps(item, sort_keys=True).encode() for item in self.items]
        args = {"expected_plan_sha256": sha256_object(self.plan),
                "expected_evidence_sha256": [hashlib.sha256(r).hexdigest() for r in raw]}
        return compare_evidenced(self.plan, raw, **{**args, **overrides})

    def test_complete_comparison_and_uncertainty(self):
        report = self.run_review()
        self.assertEqual(report["counts"]["COMPLETED"], 40)
        self.assertEqual(report["comparison"]["rows"][0]["cost_difference_cents"], -20)
        interval = report["conservative_cost_intervals"][0]
        self.assertEqual(interval["difference_minimum_cents"], -40)
        self.assertEqual(interval["difference_maximum_cents"], 0)
        self.assertEqual(report["commercial_benefit"], "NOT ESTABLISHED")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_failed_and_missing_tasks_preserved(self):
        self.items[0].update(outcome="FAILED", reason="fixture failure", output_sha256=None, measurement=None)
        self.items.pop()
        report = self.run_review()
        self.assertEqual(report["counts"], {"COMPLETED": 38, "FAILED": 1, "UNAVAILABLE": 1})
        self.assertIsNone(report["comparison"])
        self.assertEqual(report["conservative_cost_intervals"], [])
        self.assertEqual(report["result"], "HOLD")

    def test_evidence_pin_and_duplicate_refusal(self):
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.run_review(expected_evidence_sha256=["0"*64]*40)
        self.items[-1] = self.items[0]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.run_review()

    def test_mismatched_environment_and_baseline(self):
        self.items[0]["baseline_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "baseline"):
            self.run_review()
        self.plan["baselines"]["ZARC"]["compiler_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "unmatched hardware"):
            self.run_review()


    def add_attribution(self):
        for item in self.items:
            m = item["measurement"]
            m["attribution"] = [
                {"segment_id": "platform-manual", "category": "PLATFORM", "role": "integrator",
                 "task_boundary_sha256": "a"*64, "reused_capability_sha256": None,
                 "manual_active_seconds": 2, "automated_active_seconds": 0,
                 "wait_seconds": 0, "manual_actions": 1, "active_uncertainty_seconds": 0},
                {"segment_id": "external-provider", "category": "EXTERNAL_PROVIDER", "role": "tool operator",
                 "task_boundary_sha256": "b"*64, "reused_capability_sha256": "c"*64,
                 "manual_active_seconds": 0, "automated_active_seconds": 3,
                 "wait_seconds": 2, "manual_actions": 0, "active_uncertainty_seconds": 1},
                {"segment_id": "product-specific", "category": "PRODUCT_SPECIFIC", "role": "product engineer",
                 "task_boundary_sha256": "d"*64, "reused_capability_sha256": None,
                 "manual_active_seconds": m["active_seconds"]-5, "automated_active_seconds": 0,
                 "wait_seconds": 0, "manual_actions": 0, "active_uncertainty_seconds": 0}]

    def test_work_attribution_reconciles_and_preserves_provider_reuse(self):
        self.add_attribution()
        report = self.run_review()
        self.assertEqual(len(report["work_attribution"]), 4)
        for group in report["work_attribution"]:
            self.assertEqual(group["state"], "COMPLETE_PARTITION")
            categories = group["categories"]
            self.assertEqual(categories["PLATFORM"]["manual_active_seconds"], 20)
            self.assertEqual(categories["EXTERNAL_PROVIDER"]["automated_active_seconds"], 30)
            self.assertEqual(categories["EXTERNAL_PROVIDER"]["reused_capability_sha256"], ["c"*64])
            active = sum(row["manual_active_seconds"] + row["automated_active_seconds"]
                         for row in categories.values())
            self.assertEqual(active, 100 if group["workflow"] == "INCUMBENT" else 80)
            self.assertEqual(sum(row["manual_actions"] for row in categories.values()), 10)
            self.assertEqual(sum(row["active_uncertainty_seconds"] for row in categories.values()), 10)
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["comparison"]["rows"][0]["cost_difference_cents"], -20)

    def test_missing_attribution_never_reports_zero_work(self):
        self.add_attribution()
        self.items[0]["measurement"].pop("attribution")
        report = self.run_review()
        group = next(row for row in report["work_attribution"]
                     if row["workflow"] == self.items[0]["workflow"]
                     and row["party"] == self.items[0]["party"])
        self.assertEqual(group["state"], "UNRESOLVED")
        self.assertIsNone(group["categories"])
        self.assertEqual(group["missing_tasks"], [self.items[0]["task"]])
        self.assertIsNotNone(report["comparison"])

    def test_work_attribution_rejects_double_count_and_invalid_owner(self):
        self.add_attribution()
        part = self.items[0]["measurement"]["attribution"][0]
        for field, value in (("manual_active_seconds", 3), ("manual_actions", 2),
                             ("category", "UNKNOWN"), ("segment_id", "external-provider"),
                             ("task_boundary_sha256", "invalid"),
                             ("reused_capability_sha256", "invalid"),
                             ("active_uncertainty_seconds", True)):
            with self.subTest(field=field):
                original = part[field]
                part[field] = value
                with self.assertRaises(ValueError):
                    self.run_review()
                part[field] = original

if __name__ == "__main__":
    unittest.main()
