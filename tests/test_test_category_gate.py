# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.tooling.verification.test_category_gate import check_categories, digest


class TestCategoryGateTests(unittest.TestCase):
    def setUp(self):
        self.identity = {"source_commit": "a"*40, "requirements_manifest_sha256": "b"*64}
        self.ids = ["tests.fixture.Case.test_" + c for c in ("positive", "negative", "boundary")]
        self.register = {**self.identity, "rows": [
            {"id": "R1", "acceptance_criteria": "Fixture criterion", "candidate": {
                "additional_links": {"unit_test_ids": self.ids}}},
            {"id": "R1.1", "acceptance_criteria": "Independent clause", "candidate": None}]}
        self.execution = {**self.identity, "schema": "zarc.unit-execution/1", "acceptance": "NOT RUN",
                          "development_verdict": "PASS", "test_outcomes": dict.fromkeys(self.ids, "PASS")}
        self.plan = {**self.identity, "schema": "zarc.test-category-plan/1", "profile": "fixture",
                     "configuration_sha256": "c"*64, "rows": [
                         {"requirement_id": "R1", "applicability": "APPLICABLE", "owner": "owner",
                          "rationale": "selected", "approval_sha256": "d"*64,
                          "categories": {c: {"test_ids": [t], "waiver": None}
                                         for c, t in zip(("positive", "negative", "boundary"), self.ids)}},
                         {"requirement_id": "R1.1", "applicability": "NOT_APPLICABLE", "owner": "owner",
                          "rationale": "unselected fixture clause", "approval_sha256": "e"*64, "categories": {}}]}

    def review(self, expected=None):
        return check_categories(self.register, self.execution, self.plan, expected or digest(self.plan))

    def test_complete_scoped_evidence(self):
        result = self.review()
        self.assertEqual(result["development_verdict"], "PASS")
        self.assertEqual(result["rows"][0]["categories"]["positive"]["tests"][0]["outcome"], "PASS")
        self.assertEqual(result["rows"][1]["verdict"], "NOT APPLICABLE")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["approval_authenticity"], "NOT VERIFIED")

    def test_missing_category_clause_and_unrun_test_block(self):
        del self.plan["rows"][0]["categories"]["boundary"]
        self.plan["rows"].pop()
        del self.execution["test_outcomes"][self.ids[1]]
        self.assertEqual(self.review()["blocked_ids"], ["R1", "R1.1"])

    def test_waiver_and_failure(self):
        self.plan["rows"][0]["categories"]["boundary"] = {
            "test_ids": [], "waiver": {"reviewer": "reviewer", "basis": "fixture rationale",
                                       "approval_sha256": "f"*64}}
        self.assertEqual(self.review()["development_verdict"], "PASS")
        self.execution["test_outcomes"][self.ids[0]] = "FAIL"
        self.assertEqual(self.review()["development_verdict"], "BLOCKED")
        self.plan["rows"][0]["categories"]["boundary"]["waiver"]["reviewer"] = ""
        with self.assertRaises(ValueError):
            self.review()

    def test_all_waivers_report_no_executed_test(self):
        """Three waivers satisfy no test, so the requirement cannot read as PASS."""
        waiver = {"reviewer": "reviewer", "basis": "fixture rationale", "approval_sha256": "f"*64}
        for category in ("positive", "negative", "boundary"):
            self.plan["rows"][0]["categories"][category] = {"test_ids": [], "waiver": waiver}
        result = self.review()
        row = result["rows"][0]
        self.assertEqual(row["verdict"], "BLOCKED")
        self.assertEqual(row["reason"], "NO_EXECUTED_PASSING_TEST")
        self.assertEqual(row["executed_pass_categories"], [])
        self.assertEqual(result["blocked_ids"], ["R1"])
        self.assertEqual(result["development_verdict"], "BLOCKED")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_unrecorded_outcome_cannot_grant_pass(self):
        """A selected test the execution record never ran is not executed evidence."""
        self.execution["test_outcomes"] = {}
        result = self.review()
        self.assertEqual(result["rows"][0]["verdict"], "BLOCKED")
        self.assertEqual(result["rows"][0]["reason"], "NO_EXECUTED_PASSING_TEST")
        self.assertEqual(result["blocked_ids"], ["R1"])
        self.assertEqual(result["development_verdict"], "BLOCKED")

    def test_applicable_row_without_categories_stays_blocked(self):
        self.plan["rows"][0]["categories"] = {}
        row = self.review()["rows"][0]
        self.assertEqual(row["verdict"], "BLOCKED")
        self.assertEqual(row["reason"], "NO_EXECUTED_PASSING_TEST")
        self.assertEqual(row["executed_pass_categories"], [])
        self.assertEqual(row["unverified_categories"], ["boundary", "negative", "positive"])

    def test_wrong_identity_and_unlinked_selector_refused(self):
        with self.assertRaises(ValueError):
            self.review("0"*64)
        self.plan["rows"][0]["categories"]["positive"]["test_ids"] = ["tests.unlinked.Case.test_pass"]
        with self.assertRaises(ValueError):
            self.review()

if __name__ == "__main__":
    unittest.main()
