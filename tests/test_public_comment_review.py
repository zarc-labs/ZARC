# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from engineering.tooling.governance.public_comment_review import evaluate


class PublicCommentReviewTests(unittest.TestCase):
    def setUp(self):
        self.cycle = dict(id="cycle-1", draft_sha256="a"*64, opened="2026-11-01", closed="2026-11-30", ballot_date="2026-12-10")
        self.comment = dict(id="c1", draft_sha256="a"*64, received="2026-11-15", commenter="member", statement="Clarify scope", substantive=True, classification_rationale="Normative scope")
        self.disposition = dict(id="c1", draft_sha256="a"*64, reviewer="editor", decision="ESCALATED", rationale="Scope objection", date="2026-12-01", evidence_sha256="b"*64)
        self.appeal = dict(id="c1", draft_sha256="a"*64, raised="2026-12-02", appellant="member", rationale="Object to interpretation", reviewer="panel", outcome="UPHELD", decision_rationale="Retain existing scope", decided="2026-12-04", evidence_sha256="c"*64)

    def run_review(self, comments=None, dispositions=None, appeals=None, as_of="2026-12-07"):
        return evaluate(self.cycle, [self.comment] if comments is None else comments, [self.disposition] if dispositions is None else dispositions, [self.appeal] if appeals is None else appeals, as_of=as_of)

    def test_draft_to_ballot_with_escalated_objection(self):
        result = self.run_review()
        self.assertEqual(result["status"], "REVIEW_RECORDS_READY")
        self.assertEqual(result["records"][0]["disposition"]["reviewer"], "editor")
        self.assertEqual(result["records"][0]["appeal"]["decision_rationale"], "Retain existing scope")
        self.assertFalse(result["authorization_verified"])
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result, self.run_review())

    def test_missing_disposition_and_escalation(self):
        self.assertEqual(self.run_review(dispositions=[], appeals=[])["holds"], ["c1:DISPOSITION_MISSING"])
        self.assertEqual(self.run_review(appeals=[])["holds"], ["c1:ESCALATION_UNRESOLVED"])

    def test_open_or_remanded_appeal(self):
        opened = dict(self.appeal, outcome="OPEN", reviewer=None, decision_rationale=None, decided=None, evidence_sha256=None)
        self.assertIn("c1:APPEAL_OPEN", self.run_review(appeals=[opened])["holds"])
        self.assertIn("c1:REMAND_REQUIRES_NEW_DISPOSITION", self.run_review(appeals=[dict(self.appeal, outcome="REMANDED")])["holds"])

    def test_after_ballot_is_held(self):
        result = self.run_review(appeals=[dict(self.appeal, decided="2026-12-11")], as_of="2026-12-12")
        self.assertIn("c1:APPEAL_AFTER_BALLOT", result["holds"])

    def test_conflicts_and_unbound_inputs_refused(self):
        for patch in (dict(reviewer="editor"), dict(reviewer="member"), dict(draft_sha256="d"*64), dict(decided="2026-12-01")):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.run_review(appeals=[dict(self.appeal, **patch)])
        with self.assertRaises(ValueError):
            self.run_review(dispositions=[dict(self.disposition, reviewer="member")])

    def test_unknown_duplicate_and_window(self):
        with self.assertRaises(ValueError):
            self.run_review(comments=[self.comment, self.comment])
        with self.assertRaises(ValueError):
            self.run_review(dispositions=[dict(self.disposition, id="unknown")])
        with self.assertRaises(ValueError):
            self.run_review(comments=[dict(self.comment, received="2026-12-01")])
        self.assertEqual(self.run_review(comments=[], dispositions=[], appeals=[], as_of="2026-11-15")["status"], "HOLD")

    def test_non_substantive_classification_and_digest(self):
        comment = dict(self.comment, substantive=False, classification_rationale="Typographical")
        result = self.run_review(comments=[comment], dispositions=[], appeals=[])
        self.assertEqual(result["status"], "REVIEW_RECORDS_READY")
        changed = copy.deepcopy(comment)
        changed["statement"] = "Different typo"
        self.assertNotEqual(result["register_sha256"], self.run_review(comments=[changed], dispositions=[], appeals=[])["register_sha256"])
        with self.assertRaises(ValueError):
            self.run_review(comments=[dict(comment, classification_rationale="")], dispositions=[], appeals=[])

if __name__ == "__main__":
    unittest.main()
