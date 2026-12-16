"""Reconciliation must preserve later clause scope and never imply acceptance."""
# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from pathlib import Path

from engineering.tooling.pipeline.reconcile_h0 import reconcile


class H0ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.parents = {"P": {"Scope": "H0", "Requirement": "r", "Acceptance": "a"}}
        self.clauses = {"P.1": {"Parent_ID": "P", "Scope": "H1", "Requirement": "c", "Acceptance": "b"}}
        self.notes = {"schema": "zarc.h0-candidate-review/1",
                      "review_kind": "AI_ASSISTED_CANDIDATE_REVIEW",
                      "requirements_blob": "a", "clauses_blob": "b", "rows": [
            {"requirement_id": "P", "scope": "H0", "assessment": "candidate",
             "remaining": "review", "disposition": "CANDIDATE_PARTIAL", "acceptance": "NOT RUN"},
            {"requirement_id": "P.1", "scope": "H1", "assessment": "deferred",
             "remaining": "peer", "disposition": "LATER_SCOPE_OPEN", "acceptance": "NOT RUN"}]}
        self.trace = {"source_commit": "a", "requirements_manifest_sha256": "b", "rows": [
            {"requirement_id": "P", "scope": "H0", "source_paths": ["source.py"],
             "test_reference": "t", "unit_test_ids": ["unit"]},
            {"requirement_id": "P.1", "scope": "H1", "source_paths": [],
             "test_reference": None, "unit_test_ids": []}]}

    def test_scoped_reconciliation(self):
        result = reconcile(self.parents, self.clauses, self.notes, self.trace)
        self.assertEqual((result["h0_parents"], result["related_clauses"]), (1, 1))
        self.assertEqual(result["rows"][1]["disposition"], "LATER_SCOPE_OPEN")
        self.assertEqual(result["rows"][1]["unit_test_ids"], [])
        self.assertTrue(all(r["acceptance"] == "NOT RUN" for r in result["rows"]))

    def test_missing_and_promoted_clause_refused(self):
        bad = copy.deepcopy(self.notes)
        bad["rows"].pop()
        with self.assertRaises(ValueError):
            reconcile(self.parents, self.clauses, bad, self.trace)
        bad = copy.deepcopy(self.notes)
        bad["rows"][1]["scope"] = "H0"
        with self.assertRaises(ValueError):
            reconcile(self.parents, self.clauses, bad, self.trace)

    def test_execution_from_other_revision_refused(self):
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            reconcile(self.parents, self.clauses, self.notes, self.trace,
                      {"source_commit": "other"})

    def test_actual_controlled_inventory(self):
        # The full CI runs in a clean tracked checkout. This test is intentionally
        # not a substitute for review or an acceptance verdict.
        root = Path(__file__).resolve().parents[1]
        import json
        from engineering.tooling.pipeline.reconcile_h0 import BASE, NOTES, read_rows
        from engineering.pipeline.generate_implementation_register import make, make_test_trace
        notes = json.loads((root / NOTES).read_text(encoding="utf-8"))
        report = reconcile(read_rows(root / BASE / "requirements.csv", "ID"),
                           read_rows(root / BASE / "clauses.csv", "Clause_ID"),
                           notes, make_test_trace(make(root)))
        self.assertEqual((report["h0_parents"], report["related_clauses"]), (15, 8))
        self.assertEqual(len(report["rows"]), 23)


if __name__ == "__main__":
    unittest.main()
