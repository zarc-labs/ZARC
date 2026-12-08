
# SPDX-License-Identifier: MIT
from pathlib import Path
import tempfile
import unittest

from engineering.pipeline.generate_implementation_register import ROOT, make, make_test_trace, validated_unit_test_ids


class ImplementationTraceTests(unittest.TestCase):
    def test_trace_distinguishes_test_case_links_and_candidate_references(self):
        trace = make_test_trace(make(ROOT))
        self.assertEqual(len(trace["rows"]), 426)
        self.assertEqual(sum(trace["summary"].values()), 426)
        planner = next(row for row in trace["rows"] if row["requirement_id"] == "ZARC-ENG-008")
        self.assertEqual(planner["trace_state"], "CASE_LINKED")
        self.assertIn("tests.engineering_services.test_services.CompositionTests.test_change_plan_keeps_mandatory_tests",
                      planner["unit_test_ids"])
        clause = next(row for row in trace["rows"] if row["trace_state"] == "CANDIDATE_REFERENCE" and row["parent_id"])
        self.assertEqual(clause["unit_test_ids"], [])
        self.assertTrue(all(row["acceptance"] == "NOT RUN" for row in trace["rows"]))

    def test_stale_unit_test_selector_is_rejected(self):
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            path = root / "tests/test_declared.py"
            path.parent.mkdir()
            path.write_text("class CandidateTests:\n    def test_actual(self): pass\n", encoding="utf-8")
            link = {"requirement_id": "ZARC-SAMPLE-001", "test_paths": ["tests/test_declared.py"],
                    "unit_test_ids": ["tests.test_declared.CandidateTests.test_retired"]}
            with self.assertRaisesRegex(ValueError, "selector does not exist"):
                validated_unit_test_ids(root, link)
            link["unit_test_ids"] = ["other.test_declared.CandidateTests.test_actual"]
            with self.assertRaisesRegex(ValueError, "invalid unit test selector"):
                validated_unit_test_ids(root, link)
            link["unit_test_ids"] = ["tests.test_other.CandidateTests.test_actual"]
            with self.assertRaisesRegex(ValueError, "outside linked test files"):
                validated_unit_test_ids(root, link)
