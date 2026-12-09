# SPDX-License-Identifier: MIT
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.tooling.pipeline.merge_assessment_batches import (
    SCHEMA,
    descendant,
    load_document,
    merge_batches,
    record_digest,
)


def document(*records):
    return {"schema": SCHEMA, "records": list(records)}


def record(identity, finding="partial", pin="current"):
    return {"requirement_id": identity, "finding": finding, "pin": pin}


def validate(register, batch, blobs):
    return {item["requirement_id"]: {"review_status": "RECORDED" if item["pin"] == blobs["file"] else "STALE"}
            for item in batch["records"]}


class AssessmentBatchTests(unittest.TestCase):
    def merge(self, existing, *incoming):
        return merge_batches({}, existing, incoming, {"file": "current"}, validate)

    def test_disjoint_and_idempotent(self):
        a, b = record("A"), record("B")
        existing = document(a)
        result, report = self.merge(existing, document(b), document(a, b))
        self.assertEqual(result, document(a, b))
        self.assertEqual(report["added"], ["B"])
        self.assertEqual(report["identical_repeats"], ["A", "B"])
        self.assertEqual(report["superseded"], {})
        self.assertEqual(existing, document(a))
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_conflict_and_duplicate_refusal(self):
        a = record("A")
        for batches in [(document(record("A", "different")),), (document(a, a),),
                        (document(record("B")), document(record("B", "different")))]:
            with self.subTest(batches=batches), self.assertRaises(ValueError):
                self.merge(document(a), *batches)

    def test_stale_prior_retained_but_stale_incoming_refused(self):
        stale = record("A", pin="old")
        result, report = self.merge(document(stale), document(record("B")))
        self.assertEqual(result["records"][0], stale)
        self.assertEqual(report["stale_preserved"], ["A"])
        with self.assertRaises(ValueError):
            self.merge(document(), document(stale))
        with self.assertRaises(ValueError):
            self.merge(document(stale), document(record("A")))

    def test_invalid_schema_and_validator_identity(self):
        with self.assertRaises(ValueError):
            self.merge(document(), {"schema": "old", "records": []})
        with self.assertRaises(ValueError):
            merge_batches({}, document(record("A")), [], {}, lambda *args: {})

    def test_duplicate_json_field_rejected(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "batch.json"
            path.write_text('{"schema":"a","schema":"b","records":[]}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_document(path)
            path.write_text(json.dumps(document(record("A"))), encoding="utf-8")
            obj, digest = load_document(path)
            self.assertEqual(obj, document(record("A")))
            self.assertEqual(len(digest), 64)


def review(identity, base, disposition="PARTIAL", depth="TECHNICAL_REVIEW_RECORDED"):
    return {"requirement_id": identity, "reviewed_base": base, "disposition": disposition,
            "review_depth": depth}


def recorded(register, batch, blobs):
    return {item["requirement_id"]: {"review_status": "RECORDED"} for item in batch["records"]}


class SupersessionTests(unittest.TestCase):
    def setUp(self):
        self.prior = review("A", "1" * 40)

    def merge(self, *batches, supersede=(), may_supersede=None):
        return merge_batches({}, document(self.prior), list(batches), {},
                             recorded, supersede=supersede, may_supersede=may_supersede)

    def test_differing_review_is_refused_without_supersession(self):
        with self.assertRaisesRegex(ValueError, "accountable disposition"):
            self.merge(document(review("A", "2" * 40)))

    def test_supersession_preserves_the_prior_review(self):
        later = review("A", "2" * 40, disposition="IMPLEMENTED")
        result, report = self.merge(document(later), supersede=["A"],
                                    may_supersede=descendant(lambda before, after: True))
        self.assertEqual(result["records"], [later])
        entry = report["superseded"]["A"]
        self.assertEqual(entry["prior_review_digest"], record_digest(self.prior))
        self.assertEqual(entry["prior_disposition"], "PARTIAL")
        self.assertEqual(entry["prior_reviewed_base"], self.prior["reviewed_base"])
        self.assertEqual(entry["prior_review_depth"], "TECHNICAL_REVIEW_RECORDED")
        self.assertEqual(entry["superseding_reviewed_base"], later["reviewed_base"])
        self.assertEqual(entry["superseding_disposition"], "IMPLEMENTED")
        self.assertEqual(report["identical_repeats"], [])

    def test_supersession_requires_a_later_descendant_revision(self):
        same = review("A", self.prior["reviewed_base"], disposition="IMPLEMENTED")
        with self.assertRaisesRegex(ValueError, "later revision"):
            self.merge(document(same), supersede=["A"],
                       may_supersede=descendant(lambda before, after: True))
        later = review("A", "2" * 40)
        with self.assertRaisesRegex(ValueError, "descend from the prior revision"):
            self.merge(document(later), supersede=["A"],
                       may_supersede=descendant(lambda before, after: False))

    def test_supersession_must_name_a_differing_incoming_review(self):
        with self.assertRaisesRegex(ValueError, "names no differing incoming review"):
            self.merge(document(record("B")), supersede=["A"],
                       may_supersede=descendant(lambda before, after: True))

    def test_default_supersession_rule_never_accepts_a_later_revision(self):
        with self.assertRaisesRegex(ValueError, "descend from the prior revision"):
            self.merge(document(review("A", "2" * 40)), supersede=["A"])

    def test_supersession_leaves_the_current_register_untouched(self):
        current = document(self.prior)
        with self.assertRaises(ValueError):
            merge_batches({}, current, [document(review("A", "2" * 40))], {}, recorded)
        self.assertEqual(current, document(self.prior))

    def test_descendant_requires_recorded_revisions(self):
        check = descendant(lambda before, after: True)
        for prior, incoming in [({}, {"reviewed_base": "2" * 40}),
                                ({"reviewed_base": "1" * 40}, {})]:
            with self.subTest(prior=prior), self.assertRaisesRegex(ValueError, "later revision"):
                check("A", prior, incoming)


if __name__ == "__main__":
    unittest.main()
