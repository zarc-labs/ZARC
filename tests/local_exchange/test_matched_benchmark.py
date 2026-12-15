"""Matched benchmark arithmetic and scope refusal; no real cost evidence."""
# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.local_exchange.benchmark_compare import DIRECT, PARTIES, TASKS, WORKFLOWS, compare_matched
from engineering.local_exchange.serialization import sha256_object


class MatchedBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.protocol = {"schema": "zarc.matched-benchmark/1", "task_id": "SYNTHETIC-DEMO",
                         "input_sha256": "a" * 64, "configuration_sha256": "b" * 64,
                         "obligations_sha256": "c" * 64, "expected_output_sha256": "d" * 64,
                         "trials": 2, "currency": "EUR", "party_hourly_rate_cents": {
                             "SUPPLIER": 9000, "RECIPIENT": 6000},
                         "party_budget_cents": {"SUPPLIER": 100000, "RECIPIENT": 100000},
                         "protocol_authority": "CANDIDATE_NOT_APPROVED"}
        self.records = [{"workflow": workflow, "party": party, "trial": trial, "task": task,
                         "protocol_sha256": sha256_object(self.protocol), "input_sha256": "a" * 64,
                         "configuration_sha256": "b" * 64, "obligations_sha256": "c" * 64,
                         "output_sha256": "d" * 64, "evidence_sha256": "e" * 64,
                         "active_seconds": 360 if workflow == "INCUMBENT" else 180,
                         "wait_seconds": 60, "direct_cost_cents": dict.fromkeys(DIRECT, 0)}
                        for workflow in WORKFLOWS for party in PARTIES
                        for trial in (1, 2) for task in TASKS]

    def test_complete_comparison_is_per_party_and_trial(self):
        result = compare_matched(self.protocol, self.records)
        self.assertEqual(len(result["rows"]), 4)
        self.assertEqual(result["rows"][0]["incumbent"]["labor_cents"], 9000)
        self.assertEqual(result["rows"][0]["zarc"]["labor_cents"], 4500)
        self.assertEqual(result["rows"][2]["cost_difference_cents"], -3000)
        self.assertEqual(result["rows"][0]["incumbent"]["wait_seconds"], 600)
        self.assertEqual(result["commercial_benefit"], "NOT ESTABLISHED")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_scope_and_inventory_mismatch_refused(self):
        for field in ("input_sha256", "configuration_sha256", "obligations_sha256", "output_sha256"):
            rows = copy.deepcopy(self.records)
            rows[0][field] = "f" * 64
            with self.assertRaisesRegex(ValueError, "unmatched"):
                compare_matched(self.protocol, rows)
        with self.assertRaises(ValueError):
            compare_matched(self.protocol, self.records[:-1])
        rows = copy.deepcopy(self.records)
        rows[-1] = rows[0]
        with self.assertRaises(ValueError):
            compare_matched(self.protocol, rows)

    def test_cost_transfer_is_not_autoapproved(self):
        row = next(r for r in self.records if r["workflow"] == "ZARC" and r["party"] == "RECIPIENT")
        row["direct_cost_cents"]["licenses"] = 1000000
        result = compare_matched(self.protocol, self.records)
        self.assertTrue(any(r["party"] == "RECIPIENT" for r in result["unresolved"]))
        self.assertTrue(all(r["cost_transfer_approval"] == "NOT RECORDED" for r in result["rows"]))


if __name__ == "__main__":
    unittest.main()
