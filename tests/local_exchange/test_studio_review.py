"""Local Studio review navigation and conservative assessment tests."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engineering.local_exchange import studio_project as studio
from engineering.local_exchange import studio_review as review
from engineering.local_exchange.serialization import canonical_bytes


class StudioReviewTests(unittest.TestCase):
    def setUp(self):
        self.project = {"schema": studio.SCHEMA, "name": "local", "source_commit": "a" * 40,
                        "cases": ["smoke"], "timeout": 20}
        self.report = {"source_commit": "a" * 40, "requirements_manifest_sha256": "b" * 64,
                       "acceptance": "NOT RUN", "limitations": ["Candidate references only"],
                       "rows": [{"id": "R1"}, {"id": "R1.1"}, {"id": "R2"}],
                       "reverse": {"needs": {"N1": ["R1", "R2"], "N2": []},
                                   "verification_ids": {"V-R1": ["R1"]},
                                   "clauses": {"R1": ["R1.1"]}}}

    def test_select_parent_clause_need_and_verification(self):
        for identity, expected in (("R1", ["R1", "R1.1"]), ("R1.1", ["R1.1"]),
                                   ("N1", ["R1", "R2"]), ("N2", []), ("V-R1", ["R1"])):
            with self.subTest(identity=identity):
                self.assertEqual([r["id"] for r in review.select_trace(self.report, identity)], expected)
        for identity in ("", "unknown", None):
            with self.subTest(identity=identity), self.assertRaises(ValueError):
                review.select_trace(self.report, identity)

    def test_trace_view_uses_current_revision_and_existing_register(self):
        with patch.object(review, "require_revision") as revision, \
                patch.object(review, "make", return_value={"register": True}) as make, \
                patch.object(review, "read", return_value={}) as read, \
                patch.object(review, "build_trace", return_value=self.report) as trace:
            result = review.trace_view(self.project, Path("checkout"), "R1")
            self.assertEqual(revision.call_count, 2)
            make.assert_called_once_with(Path("checkout"))
            self.assertEqual(read.call_count, 4)
            trace.assert_called_once_with({"register": True}, {}, {}, {}, {})
            self.assertEqual(result, studio.seal(result["record"]))
            self.assertEqual(result["record"]["execution"], "NOT JOINED")
            self.assertEqual(result["record"]["acceptance"], "NOT RUN")
            self.report["source_commit"] = "c" * 40
            with self.assertRaisesRegex(ValueError, "revision"):
                review.trace_view(self.project, Path("checkout"), "R1")

    def test_revision_admission_refuses_dirty_or_changed_source(self):
        with patch.object(studio, "git_head", return_value="b" * 40):
            with self.assertRaisesRegex(ValueError, "pinned"):
                review.require_revision(Path("checkout"), "a" * 40)
        with patch.object(studio, "git_head", return_value="a" * 40), \
                patch.object(review.subprocess, "check_output", return_value=" M tracked.py"):
            with self.assertRaisesRegex(ValueError, "clean"):
                review.require_revision(Path("checkout"), "a" * 40)

    def test_dependency_view_refuses_reuse_and_retains_mandatory_checks(self):
        before = {"configuration_sha256": "c" * 64, "dependencies": {
            "module": {"kind": "implementation", "semantic_sha256": "d" * 64}}}
        after = {"configuration_sha256": "c" * 64, "dependencies": {
            "module": {"kind": "implementation", "semantic_sha256": "e" * 64}}}
        checks = [{"check_id": "test", "dependencies": ["module"], "mandatory": True,
                   "source_result": "PASS", "source_configuration_sha256": "c" * 64,
                   "source_evidence_sha256": "f" * 64}]
        with tempfile.TemporaryDirectory() as temp:
            paths = [Path(temp) / name for name in ("before.json", "after.json", "checks.json")]
            for path, value in zip(paths, (before, after, checks)):
                path.write_bytes(canonical_bytes(value))
            result = review.dependency_view(self.project, *paths)
        record = result["record"]
        self.assertEqual(record["assessment"]["checks"][0]["state"], "INVALIDATED")
        self.assertEqual(record["assessment"]["required_execution"], ["test"])
        self.assertEqual(record["assessment"]["mandatory_execution"], ["test"])
        self.assertFalse(record["reuse_authorized"])
        self.assertEqual(record["recipient_decision"], "NOT_RECORDED")
        self.assertEqual(result, studio.seal(record))


    def campaign(self):
        baseline = {"configuration_sha256": "c" * 64, "dependencies": {
            "module": {"kind": "implementation", "semantic_sha256": "d" * 64}}}
        changed = {"configuration_sha256": "c" * 64, "dependencies": {
            "module": {"kind": "implementation", "semantic_sha256": "e" * 64}}}
        checks = [{"check_id": "test", "dependencies": ["module"], "mandatory": True,
                   "source_result": "PASS", "source_configuration_sha256": "c" * 64,
                   "source_evidence_sha256": "f" * 64}]
        return {"schema": "zarc.studio-recipient-campaign/1", "source_commit": "a" * 40,
                "recipients": [
                    {"supplier_id": "A", "recipient_id": "R", "configuration_id": "first",
                     "baseline": baseline, "active": changed, "checks": checks},
                    {"supplier_id": "B", "recipient_id": "R", "configuration_id": "second",
                     "baseline": baseline, "active": baseline, "checks": checks}]}

    def test_multi_recipient_review_keeps_configuration_and_checks_separate(self):
        report = review.recipient_campaign(self.project, self.campaign())
        self.assertEqual(report, review.recipient_campaign(self.project, self.campaign()))
        record = report["record"]
        self.assertEqual(record["required_check_count"], 2)
        first, second = [row["record"] for row in record["recipients"]]
        self.assertEqual(first["assessment"]["checks"][0]["state"], "INVALIDATED")
        self.assertEqual(second["assessment"]["checks"][0]["state"], "CANDIDATE_UNCHANGED")
        for row in (first, second):
            self.assertEqual(row["assessment"]["required_execution"], ["test"])
            self.assertFalse(row["reuse_authorized"])
            self.assertEqual(row["recipient_decision"], "NOT_RECORDED")

    def test_campaign_duplicate_revision_and_scope_refused(self):
        document = self.campaign()
        document["recipients"].append(document["recipients"][0])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            review.recipient_campaign(self.project, document)
        document = self.campaign()
        document["source_commit"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "revision"):
            review.recipient_campaign(self.project, document)
        document = self.campaign()
        document["recipients"][0]["approved"] = True
        with self.assertRaisesRegex(ValueError, "fields"):
            review.recipient_campaign(self.project, document)

    def test_retained_campaign_requires_pin_and_recomputation(self):
        document = self.campaign()
        report = review.recipient_campaign(self.project, document)
        with tempfile.TemporaryDirectory() as temp:
            source, retained = [Path(temp) / name for name in ("source.json", "report.json")]
            source.write_bytes(canonical_bytes(document))
            retained.write_bytes(canonical_bytes(report))
            pin = report["record_sha256"]
            result = review.verify_recipient_campaign(self.project, source, retained, pin)
            self.assertEqual(result["record"]["local_recomputation"], "MATCH")
            self.assertEqual(result["record"]["acceptance"], "NOT RUN")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                review.verify_recipient_campaign(self.project, source, retained, "0" * 64)
            document["recipients"][0]["active"] = document["recipients"][0]["baseline"]
            source.write_bytes(canonical_bytes(document))
            with self.assertRaisesRegex(ValueError, "recomputed"):
                review.verify_recipient_campaign(self.project, source, retained, pin)


if __name__ == "__main__":
    unittest.main()
