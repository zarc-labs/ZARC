"""Review-batch reconciliation unit tests with a deterministic validator double."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.tooling.pipeline.merge_assessment_batches import SCHEMA, load_document, merge_batches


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

    def test_explicit_supersession_keeps_prior_record(self):
        before = dict(record("A"), reviewed_base="a" * 40)
        after = dict(record("A", "later"), reviewed_base="b" * 40)
        existing = document(before)
        args = ({}, existing, [document(after)], {"file": "current"}, validate)
        with self.assertRaisesRegex(ValueError, "later descendant"):
            merge_batches(*args, supersede=["A"], ancestry=lambda a, b: False)
        result, report = merge_batches(*args, supersede=["A"], ancestry=lambda a, b: True)
        self.assertEqual(result, document(after))
        self.assertEqual(report["superseded"]["A"]["prior_record"], before)
        self.assertEqual(len(report["superseded"]["A"]["prior_sha256"]), 64)
        self.assertEqual(existing, document(before))
        with self.assertRaisesRegex(ValueError, "did not identify"):
            merge_batches({}, existing, [], {"file": "current"}, validate, supersede=["A"])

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


if __name__ == "__main__":
    unittest.main()
