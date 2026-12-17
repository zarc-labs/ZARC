
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import tempfile
import unittest

from engineering.pipeline.generate_independent_review_pack import ROOT
from engineering.pipeline.generate_implementation_register import make, make_test_trace, validated_unit_test_ids, explicit_mapping_summary, split


class ImplementationTraceTests(unittest.TestCase):
    def test_normalized_semicolon_list(self):
        self.assertEqual(split(" A ; - ; B ; "), ["A", "B"])

    def test_named_method_on_non_unittest_class_is_refused(self):
        with tempfile.TemporaryDirectory() as output:
            root = Path(output)
            path = root / "tests/test_declared.py"
            path.parent.mkdir()
            path.write_text("class CandidateTests:\n    def test_actual(self): pass\n", encoding="utf-8")
            link = {"requirement_id": "REQ-A", "test_paths": ["tests/test_declared.py"],
                    "unit_test_ids": ["tests.test_declared.CandidateTests.test_actual"]}
            with self.assertRaisesRegex(ValueError, "not runner-discoverable"):
                validated_unit_test_ids(root, link)
            path.write_text("import unittest\nclass Parent(unittest.TestCase): pass\n"
                            "class CandidateTests(Parent):\n    def test_actual(self): pass\n", encoding="utf-8")
            self.assertEqual(validated_unit_test_ids(root, link), link["unit_test_ids"])

    def test_trace_distinguishes_test_case_links_and_unassessed_clauses(self):
        trace = make_test_trace(make(ROOT))
        self.assertEqual(len(trace["rows"]), 428)
        self.assertEqual(sum(trace["summary"].values()), 428)
        planner = next(row for row in trace["rows"] if row["requirement_id"] == "ZARC-ENG-008")
        self.assertEqual(planner["trace_state"], "CASE_LINKED")
        self.assertIn("tests.engineering_services.test_services.CompositionTests.test_change_plan_keeps_mandatory_tests",
                      planner["unit_test_ids"])
        clause = next(row for row in trace["rows"] if row["trace_state"] == "NOT ASSESSED" and row["parent_id"])
        self.assertEqual(clause["unit_test_ids"], [])
        self.assertTrue(all(row["acceptance"] == "NOT RUN" for row in trace["rows"]))

    def test_explicit_mapping_is_not_inferred_from_candidate_reference(self):
        rows = [{"id": "REQ-A", "candidate": {"paths": ["example.py"]}},
                {"id": "REQ-B", "candidate": {"additional_links": {"requirement_id": "REQ-B"}}},
                {"id": "REQ-C", "candidate": None}]
        self.assertEqual(explicit_mapping_summary(rows),
                         {"mapped": 1, "unmapped": 2, "unmapped_ids": ["REQ-A", "REQ-C"],
                          "acceptance": "NOT RUN"})

    def test_discovery_only_not_promoted(self):
        register = make(ROOT)
        by_id = {row["id"]: row for row in register["rows"]}
        for discovery in register["discovery_only"]:
            candidate = by_id[discovery["id"]]["candidate"] or {}
            self.assertNotIn("additional_links", candidate)
            self.assertEqual(discovery["candidate_link"]["source_paths"], discovery["source_paths"])
            self.assertEqual(discovery["candidate_link"]["design"], discovery["design"])
            self.assertEqual(by_id[discovery["id"]]["acceptance"], "NOT RUN")
        self.assertEqual(len(register["rows"]), 428)

    def test_explicit_mapping_summary_covers_register(self):
        register = make(ROOT)
        summary = register["explicit_candidate_mapping"]
        self.assertEqual(summary["mapped"] + summary["unmapped"], len(register["rows"]))
        self.assertEqual(summary["unmapped"], len(summary["unmapped_ids"]))
        self.assertEqual(summary["acceptance"], "NOT RUN")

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

if __name__ == "__main__":
    unittest.main()
