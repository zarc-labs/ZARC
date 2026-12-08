"""Ensure complete structural reconciliation without inherited acceptance."""
# SPDX-License-Identifier: MIT
import copy
from collections import Counter
import unittest

from engineering.pipeline.generate_implementation_register import ROOT, make, make_test_trace
from engineering.pipeline.record_unit_execution import join_outcomes
from engineering.pipeline.reconcile_completion import reconcile


class CompletionInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.register = make(ROOT)
        trace = make_test_trace(cls.register)
        revision = trace["source_commit"]
        outcomes = {case: "PASS" for row in trace["rows"] for case in row["unit_test_ids"]}
        cls.execution = {"schema": "zarc.unit-execution/1", "source_commit": revision,
                         "requirements_manifest_sha256": trace["requirements_manifest_sha256"],
                         "test_outcomes": outcomes, "test_summary": dict(Counter(outcomes.values())),
                         "trace": join_outcomes(trace, outcomes, revision),
                         "development_verdict": "PASS", "acceptance": "NOT RUN"}

    def test_inventory_and_no_acceptance_promotion(self):
        report = reconcile(self.register, self.execution)
        self.assertEqual(len(report["rows"]), 426)
        self.assertEqual(sum(report["next_action_counts"].values()), 426)
        self.assertTrue(all(row["acceptance"] == "NOT RUN" for row in report["rows"]))
        self.assertTrue(all(row["semantic_review"] == "NOT REVIEWED" for row in report["rows"]))
        lin = next(row for row in report["rows"] if row["requirement_id"] == "ZARC-ADOPT-012")
        self.assertEqual(lin["execution_state"], "LINKED UNIT TESTS PASSED")
        self.assertEqual(lin["next_action"], "REVIEW_FULL_ACCEPTANCE_CRITERIA_AND_OTHER_REQUIRED_EVIDENCE")

    def test_forged_join_or_summary_refused(self):
        for field in ("trace", "test_summary"):
            bad = copy.deepcopy(self.execution)
            bad[field] = {}
            with self.assertRaises(ValueError):
                reconcile(self.register, bad)

    def test_other_revision_and_incomplete_register_refused(self):
        bad = copy.deepcopy(self.execution)
        bad["source_commit"] = "0" * 40
        with self.assertRaises(ValueError):
            reconcile(self.register, bad)
        register = copy.deepcopy(self.register)
        register["rows"].pop()
        with self.assertRaises(ValueError):
            reconcile(register, self.execution)


if __name__ == "__main__":
    unittest.main()
