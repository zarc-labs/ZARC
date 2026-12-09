"""Exercise reviewer decision identity and closure boundaries."""
# SPDX-License-Identifier: MIT
import copy
import hashlib
import unittest

from engineering.tooling.pipeline.review_context_findings import IDENTITY, reconcile


class ContextReviewTests(unittest.TestCase):
    def setUp(self):
        self.finding = {"path": "docs/example.md", "line": 1, "term": "reviewed term",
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

    def test_retained_is_not_approval(self):
        report = reconcile(self.scan, self.decisions)
        self.assertEqual(report["open_count"], 0)
        self.assertEqual(report["independent_approval"], "NOT RECORDED")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_unreviewed_and_revision_required(self):
        self.decisions["records"] = []
        self.assertEqual(reconcile(self.scan, self.decisions)["counts"], {"UNREVIEWED": 1})
        for state in ("REVISE", "UNRESOLVED"):
            self.record["disposition"] = state
            self.decisions["records"] = [self.record]
            self.assertEqual(reconcile(self.scan, self.decisions)["open_count"], 1)

    def test_stale_and_duplicate_decisions(self):
        for key in IDENTITY:
            with self.subTest(key=key):
                decisions = copy.deepcopy(self.decisions)
                decisions["records"][0][key] = "changed"
                with self.assertRaises(ValueError):
                    reconcile(self.scan, decisions)
        self.decisions["records"].append(self.record)
        with self.assertRaises(ValueError):
            reconcile(self.scan, self.decisions)

    def test_tampered_scan(self):
        for key, value in (("text", "changed"), ("file_sha256", "b" * 64), ("disposition", "RETAIN")):
            with self.subTest(key=key):
                scan = copy.deepcopy(self.scan)
                scan["findings"][0][key] = value
                with self.assertRaises(ValueError):
                    reconcile(scan, self.decisions)
        self.scan["counts"]["context-review"] = 2
        with self.assertRaises(ValueError):
            reconcile(self.scan, self.decisions)

    def test_missing_rationale_and_revision(self):
        self.record["rationale"] = " "
        with self.assertRaises(ValueError):
            reconcile(self.scan, self.decisions)
        self.record["rationale"] = "fixture rationale"
        self.record["review_date"] = "2026-02-31"
        with self.assertRaises(ValueError):
            reconcile(self.scan, self.decisions)
        self.record["review_date"] = "2026-12-06"
        self.decisions["commit"] = "older"
        with self.assertRaises(ValueError):
            reconcile(self.scan, self.decisions)
