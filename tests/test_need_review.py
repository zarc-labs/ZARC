# SPDX-License-Identifier: MIT
import copy
import unittest
from pathlib import Path

from engineering.tooling.requirements.check_need_review import exit_status, reconcile


class NeedReviewTests(unittest.TestCase):
    def setUp(self):
        self.validation = [
            {"need_id": "N01", "need": "Reuse", "linked_requirement_ids": "R1;R2"},
            {"need_id": "N02", "need": "Portability", "linked_requirement_ids": ""},
        ]
        self.row = {"need_id": "N01", "need": "Reuse", "linked_requirement_ids": ["R1", "R2"],
                    "status": "PARTIAL", "rationale": "Candidate review", "remaining_evidence": "Pilot"}
        self.pins = {"needs.csv": "need-pin", "requirements.csv": "req-pin"}
        self.review = {"schema_version": 1, "source_blobs": self.pins, "reviews": [self.row]}

    def reconcile(self, validation, review):
        return reconcile(validation, review, self.pins)

    def test_explicit_unassessed_and_no_acceptance(self):
        result = self.reconcile(self.validation, self.review)
        self.assertEqual(result["unassessed_need_ids"], ["N02"])
        self.assertEqual(result["reviewed"], 1)
        self.assertEqual(result["stakeholder_confirmation"], "NOT RECORDED")
        self.assertEqual(result["validation"], "NOT RUN")

    def test_stale_text_and_order(self):
        for field, value in [("need", "Changed"), ("linked_requirement_ids", ["R2", "R1"])]:
            review = copy.deepcopy(self.review)
            review["reviews"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.reconcile(self.validation, review)

    def test_duplicate_and_unknown(self):
        for rows in [[self.row, self.row], [dict(self.row, need_id="N99")]]:
            with self.assertRaises(ValueError):
                self.reconcile(self.validation, {"schema_version": 1, "source_blobs": self.pins, "reviews": rows})

    def test_reject_approval_fields_and_status(self):
        for row in [dict(self.row, approved=True), dict(self.row, status="ACCEPTED")]:
            with self.assertRaises(ValueError):
                self.reconcile(self.validation, {"schema_version": 1, "source_blobs": self.pins, "reviews": [row]})

    def test_unlinked_need_must_be_gap(self):
        row = dict(self.row, need_id="N02", need="Portability", linked_requirement_ids=[])
        with self.assertRaises(ValueError):
            self.reconcile(self.validation, {"schema_version": 1, "source_blobs": self.pins, "reviews": [row]})
        row["status"] = "GAP"
        self.assertEqual(self.reconcile(self.validation, {"schema_version": 1, "source_blobs": self.pins, "reviews": [row]})["reviewed"], 1)

    def test_stale_source_blobs(self):
        with self.assertRaises(ValueError):
            self.reconcile(self.validation, dict(self.review, source_blobs={}))

    def test_invalid_envelope_and_empty_evidence(self):
        for review in [{"schema_version": True, "source_blobs": self.pins, "reviews": []},
                       {"schema_version": 1, "source_blobs": self.pins, "reviews": [dict(self.row, remaining_evidence=" ")]}]:
            with self.assertRaises(ValueError):
                self.reconcile(self.validation, review)

    def test_complete_review_gate(self):
        # An unassessed need must not be reported as a closed review.
        self.assertEqual(exit_status({"unassessed_need_ids": ["N02"]}, True), 1)
        self.assertEqual(exit_status({"unassessed_need_ids": ["N02"]}, False), 0)
        self.assertEqual(exit_status({"unassessed_need_ids": []}, True), 0)


if __name__ == "__main__":
    unittest.main()
