"""Exercise reviewer decision identity and closure boundaries."""
# SPDX-License-Identifier: Apache-2.0
import copy
import hashlib
import json
import subprocess
import unittest

from engineering.tooling.pipeline.review_context_findings import IDENTITY, reconcile, revision_date, strict_object

REVISION_DATE = "2026-12-01"
TODAY = "2026-12-09"


class ContextReviewTests(unittest.TestCase):
    def setUp(self):
        self.finding = {"path": "docs/example.md", "line": 1, "column": 0, "term": "reviewed term",
                        "file_sha256": "a" * 64, "text": "reviewed term in context",
                        "action": "context-review", "disposition": "UNRESOLVED"}
        self.finding["text_sha256"] = hashlib.sha256(self.finding["text"].encode()).hexdigest()
        self.scan = {"schema": 1, "commit": "rev", "errors": [], "semantic_review_complete": False,
                     "files": [{"path": self.finding["path"], "sha256": self.finding["file_sha256"]}],
                     "findings": [self.finding], "counts": {"context-review": 1}}
        self.record = {**{k: self.finding[k] for k in IDENTITY}, "disposition": "RETAIN",
                       "reviewer": "fixture reviewer", "rationale": "accurate in this scope",
                       "review_date": "2026-12-06", "method": "fixture inspection"}
        self.decisions = {"schema": 1, "commit": "rev", "records": [self.record]}

    def reconciled(self, scan=None, decisions=None):
        return reconcile(scan or self.scan, decisions or self.decisions, REVISION_DATE, TODAY)

    def test_retained_is_not_approval(self):
        report = self.reconciled()
        self.assertEqual(report["open_count"], 0)
        self.assertEqual(report["independent_approval"], "NOT RECORDED")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["review_window"], {"revision_date": REVISION_DATE,
                                                   "reviewed_on_or_before": TODAY})

    def test_unreviewed_and_revision_required(self):
        self.decisions["records"] = []
        self.assertEqual(self.reconciled()["counts"], {"UNREVIEWED": 1})
        for state in ("REVISE", "UNRESOLVED"):
            self.record["disposition"] = state
            self.decisions["records"] = [self.record]
            self.assertEqual(self.reconciled()["open_count"], 1)

    def test_stale_and_duplicate_decisions(self):
        for key in IDENTITY:
            with self.subTest(key=key):
                decisions = copy.deepcopy(self.decisions)
                decisions["records"][0][key] = "changed"
                with self.assertRaises(ValueError):
                    self.reconciled(decisions=decisions)
        self.decisions["records"].append(self.record)
        with self.assertRaises(ValueError):
            self.reconciled()

    def test_tampered_scan(self):
        for key, value in (("text", "changed"), ("file_sha256", "b" * 64), ("disposition", "RETAIN")):
            with self.subTest(key=key):
                scan = copy.deepcopy(self.scan)
                scan["findings"][0][key] = value
                with self.assertRaises(ValueError):
                    self.reconciled(scan=scan)
        scan = copy.deepcopy(self.scan)
        scan["counts"]["context-review"] = 2
        with self.assertRaises(ValueError):
            self.reconciled(scan=scan)

    def test_missing_rationale_and_revision(self):
        self.record["rationale"] = " "
        with self.assertRaises(ValueError):
            self.reconciled()
        self.record["rationale"] = "fixture rationale"
        self.record["review_date"] = "2026-02-31"
        with self.assertRaises(ValueError):
            self.reconciled()
        self.record["review_date"] = "2026-12-06"
        self.decisions["commit"] = "older"
        with self.assertRaises(ValueError):
            self.reconciled()

    def test_review_date_must_be_bound_to_the_revision_and_the_review_day(self):
        self.record["review_date"] = "2026-11-30"
        with self.assertRaisesRegex(ValueError, "precedes the reviewed revision"):
            self.reconciled()
        self.record["review_date"] = "2026-12-10"
        with self.assertRaisesRegex(ValueError, "later than the day of review"):
            self.reconciled()
        self.record["review_date"] = REVISION_DATE
        self.assertEqual(self.reconciled()["open_count"], 0)
        self.record["review_date"] = TODAY
        self.assertEqual(self.reconciled()["open_count"], 0)

    def test_unusable_review_window_is_refused(self):
        with self.assertRaisesRegex(ValueError, "source revision date"):
            reconcile(self.scan, self.decisions, "01-12-2026", TODAY)
        with self.assertRaisesRegex(ValueError, "current date"):
            reconcile(self.scan, self.decisions, REVISION_DATE, "2026-13-01")

    def test_distinct_occurrences_on_one_line_require_separate_decisions(self):
        other = dict(self.finding, column=20)
        self.scan["findings"].append(other)
        self.scan["counts"]["context-review"] = 2
        report = self.reconciled()
        self.assertEqual(report["counts"], {"RETAIN": 1, "UNREVIEWED": 1})
        self.assertEqual(report["open_count"], 1)

    def test_duplicate_decision_field_is_refused(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON field: commit"):
            json.loads('{"commit": "a", "commit": "b"}', object_pairs_hook=strict_object)

    def test_revision_date_comes_from_the_commit(self):
        calls = []

        def run(args, **kwargs):
            calls.append((args, kwargs))
            return subprocess.CompletedProcess(args, 0, stdout="2026-12-01T09:30:00+00:00\n", stderr="")

        self.assertEqual(revision_date("repo", "abc", run=run), REVISION_DATE)
        self.assertEqual(calls[0][0], ["git", "show", "-s", "--format=%cI", "abc"])
        self.assertTrue(calls[0][1]["check"])
        def offset(args, **kwargs):
            return subprocess.CompletedProcess(args, 0, stdout="2026-12-01T00:30:00+02:00\n", stderr="")
        self.assertEqual(revision_date("repo", "abc", run=offset), "2026-11-30")

        def empty(args, **kwargs):
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

        with self.assertRaisesRegex(ValueError, "no committer date"):
            revision_date("repo", "abc", run=empty)


if __name__ == "__main__":
    unittest.main()
