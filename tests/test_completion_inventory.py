"""Ensure complete structural reconciliation without inherited acceptance."""
# SPDX-License-Identifier: MIT
import copy
import unittest
from collections import Counter

from engineering.pipeline.generate_implementation_register import (
    ROOT,
    make,
    make_test_trace,
)
from engineering.pipeline.reconcile_completion import reconcile
from engineering.pipeline.record_unit_execution import join_outcomes


class CompletionInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.register = make(ROOT)
        cls.execution = cls.execution_for(cls.register)

    @staticmethod
    def execution_for(register):
        trace = make_test_trace(register)
        revision = trace["source_commit"]
        outcomes = {case: "PASS" for row in trace["rows"] for case in row["unit_test_ids"]}
        return {"schema": "zarc.unit-execution/1", "source_commit": revision,
                "requirements_manifest_sha256": trace["requirements_manifest_sha256"],
                "test_outcomes": outcomes, "test_summary": dict(Counter(outcomes.values())),
                "trace": join_outcomes(trace, outcomes, revision),
                "development_verdict": "PASS", "acceptance": "NOT RUN"}

    def test_inventory_and_no_acceptance_promotion(self):
        report = reconcile(self.register, self.execution)
        self.assertEqual(len(report["rows"]), 426)
        self.assertEqual(report["inventory_counts"], {"requirement": 380, "clause": 46})
        self.assertTrue(all(row["acceptance"] == "NOT RUN" for row in report["rows"]))
        self.assertTrue(all(row["semantic_review"] == "NOT REVIEWED" for row in report["rows"]))
        lin = next(row for row in report["rows"] if row["requirement_id"] == "ZARC-ADOPT-012")
        self.assertEqual(lin["execution_state"], "LINKED UNIT TESTS PASSED")
        self.assertIn("REVIEW_FULL_ACCEPTANCE_CRITERIA_AND_OTHER_REQUIRED_EVIDENCE",
                      lin["next_action"])

    def test_each_independent_obligation_carries_its_own_action(self):
        report = reconcile(self.register, self.execution)
        both = [row for row in report["rows"]
                if row["test_execution"] and row["workflow_test_refs"]]
        self.assertTrue(both)
        for row in both:
            self.assertEqual(row["next_action"],
                             ["REVIEW_FULL_ACCEPTANCE_CRITERIA_AND_OTHER_REQUIRED_EVIDENCE",
                              "COLLECT_EXACT_WORKFLOW_TEST_EVIDENCE_AND_REVIEW_CRITERIA"])
        self.assertEqual(sum(report["next_action_counts"].values()),
                         sum(len(row["next_action"]) for row in report["rows"]))
        self.assertTrue(all(row["next_action"] for row in report["rows"]))

    def test_forged_join_summary_or_verdict_refused(self):
        for field in ("trace", "test_summary"):
            bad = copy.deepcopy(self.execution)
            bad[field] = {}
            with self.assertRaises(ValueError):
                reconcile(self.register, bad)
        bad = copy.deepcopy(self.execution)
        bad["development_verdict"] = "FAIL"
        with self.assertRaisesRegex(ValueError, "development verdict"):
            reconcile(self.register, bad)

    def test_kind_exchange_is_refused(self):
        register = copy.deepcopy(self.register)
        for row in register["rows"]:
            row["kind"] = "clause" if row["kind"] == "requirement" else "requirement"
        # Exchanging the populations keeps the sorted counts, so the label follows the
        # count rather than being inferred from the multiset.
        with self.assertRaisesRegex(ValueError, "inventory mismatch"):
            reconcile(register, self.execution_for(register))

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
