"""Test need coverage projection without implying validation."""
# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.tooling.requirements.assess_stakeholder_needs import SCHEMA, assess_needs


class StakeholderNeedAssessmentTests(unittest.TestCase):
    def setUp(self):
        self.needs = [{"ID": "N01", "Need": "One"}, {"ID": "N02", "Need": "Two"},
                      {"ID": "N03", "Need": "Unlinked"}]
        self.requirements = [{"ID": "R1", "Parent": "N01", "Stakeholder_needs": "N01;N02"},
                             {"ID": "R2", "Parent": "N01", "Stakeholder_needs": "N01"}]
        self.clauses = [{"Clause_ID": "R1.1", "Parent_ID": "R1"}]
        self.report = {"schema": SCHEMA, "source_commit": "revision",
                       "requirements_manifest_sha256": "manifest", "acceptance": "NOT RUN", "rows": [
            {"requirement_id": "R1", "kind": "requirement", "parent_id": "", "review_status": "RECORDED",
             "disposition": "PARTIAL", "acceptance": "NOT RUN"},
            {"requirement_id": "R2", "kind": "requirement", "parent_id": "", "review_status": "STALE",
             "disposition": "STALE_REVIEW", "acceptance": "NOT RUN"},
            {"requirement_id": "R1.1", "kind": "clause", "parent_id": "R1", "review_status": "PENDING",
             "disposition": "NOT ASSESSED", "acceptance": "NOT RUN"}]}

    def assess(self):
        return assess_needs(self.needs, self.requirements, self.clauses,
                            self.report, "revision", "manifest")

    def test_shared_links_and_stale_reviews(self):
        result = self.assess()
        first, second, third = result["rows"]
        self.assertEqual(first["requirements"]["ids"], ["R1", "R2"])
        self.assertEqual(first["requirements"]["recorded_dispositions"], {"PARTIAL": 1})
        self.assertEqual(first["requirements"]["pending_ids"], ["R2"])
        self.assertEqual(second["requirements"]["ids"], ["R1"])
        self.assertEqual(second["clauses"]["pending_ids"], ["R1.1"])
        self.assertEqual(third["linkage"], "UNLINKED")
        self.assertEqual(result["unlinked_need_ids"], ["N03"])
        self.assertEqual(result["validation"], "NOT RUN")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_refuses_stale_identity_and_acceptance(self):
        original = copy.deepcopy(self.report)
        for key in ("source_commit", "requirements_manifest_sha256", "schema", "acceptance"):
            with self.subTest(key=key):
                self.report[key] = "different"
                with self.assertRaises(ValueError):
                    self.assess()
                self.report = copy.deepcopy(original)
        self.report["rows"][0]["acceptance"] = "PASS"
        with self.assertRaises(ValueError):
            self.assess()

    def test_refuses_missing_and_duplicate_rows(self):
        row = self.report["rows"].pop()
        with self.assertRaises(ValueError):
            self.assess()
        self.report["rows"].extend([row, row])
        with self.assertRaises(ValueError):
            self.assess()

    def test_refuses_uncontrolled_status_or_disposition(self):
        pairs = [("REVIEWED", "PARTIAL"), ("RECORDED", "ACCEPTED"), ("STALE", "PARTIAL"),
                 ("PENDING", "PARTIAL"), ("RECORDED", "NOT ASSESSED"),
                 ("REQUIRES_EVIDENCE", "IMPLEMENTED"), ([], "PARTIAL"), ("RECORDED", [])]
        for status, disposition in pairs:
            with self.subTest(status=status, disposition=disposition):
                self.report["rows"][1].update(review_status=status, disposition=disposition)
                with self.assertRaises(ValueError):
                    self.assess()
        self.report["rows"][1].update(review_status="REQUIRES_EVIDENCE", disposition="NOT_VERIFIED")
        self.assertIn("R2", self.assess()["rows"][0]["requirements"]["pending_ids"])

    def test_refuses_invalid_linkage(self):
        for linkage in ("N01;N99", "N02;N01", "N01;N01"):
            with self.subTest(linkage=linkage):
                self.requirements[0]["Stakeholder_needs"] = linkage
                with self.assertRaises(ValueError):
                    self.assess()
        self.requirements[0]["Stakeholder_needs"] = "N01;N02"
        self.report["rows"][2]["parent_id"] = "R2"
        with self.assertRaises(ValueError):
            self.assess()


if __name__ == "__main__":
    unittest.main()
