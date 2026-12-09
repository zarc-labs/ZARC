"""Regression tests for incomplete or stale review inventories."""
# SPDX-License-Identifier: MIT
import copy
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.tooling.publication.verify_review_inventory import checkout_identity_errors, compare_scan, validate


class ReviewInventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "docs").mkdir()
        (self.root / "docs" / "example.md").write_text("sample", encoding="utf-8")
        sha = hashlib.sha256(b"sample").hexdigest()
        members = [["docs/example.md", sha]]
        directory_sha = hashlib.sha256(json.dumps(members, ensure_ascii=False,
                                                  separators=(",", ":")).encode("utf-8")).hexdigest()
        self.report = {"commit": "commit-a", "files": [{"path": "docs/example.md", "sha256": sha}],
                       "directory_records": [{"path": "docs", "sha256": directory_sha, "member_count": 1}],
                       "findings": [], "semantic_review_complete": False, "errors": []}

    def check(self, report):
        with patch("engineering.tooling.publication.verify_review_inventory.tracked_paths", return_value=["docs/example.md"]), \
             patch("engineering.tooling.publication.verify_review_inventory.subprocess.check_output", side_effect=["commit-a\n", ""]):
            return validate(self.root, report)

    def test_exact_inventory(self):
        self.assertEqual(self.check(self.report), [])

    def test_missing_file_or_directory(self):
        for field in ("files", "directory_records"):
            report = copy.deepcopy(self.report)
            report[field] = []
            self.assertTrue(self.check(report))

    def test_changed_bytes(self):
        (self.root / "docs" / "example.md").write_text("changed", encoding="utf-8")
        self.assertTrue(self.check(self.report))

    def test_false_completion(self):
        report = copy.deepcopy(self.report)
        report["semantic_review_complete"] = True
        self.assertTrue(self.check(report))

    def test_wrong_commit(self):
        report = copy.deepcopy(self.report)
        report["commit"] = "commit-b"
        self.assertTrue(self.check(report))

    def test_removed_contextual_finding_detected_by_fresh_scan(self):
        expected = {key: None for key in (
            "schema", "commit", "tracked_files", "tracked_directories",
            "directory_records", "scanned_files", "scanned_lines", "files",
            "findings", "counts", "errors", "context_counts",
            "semantic_review_complete", "limitations",
        )}
        expected["findings"] = [{"path": "docs/example.md", "line": 1}]
        report = copy.deepcopy(expected)
        self.assertEqual(compare_scan(report, expected), [])
        report["findings"] = []
        self.assertTrue(compare_scan(report, expected))
        del report["counts"]
        self.assertEqual(len(compare_scan(report, expected)), 2)

    def test_checkout_identity_rejects_tracked_changes(self):
        def git(*args):
            return subprocess.check_output(
                ["git", *args], cwd=self.root, text=True, stderr=subprocess.STDOUT
            ).strip()

        git("init", "--quiet")
        git("add", "docs/example.md")
        git("-c", "user.name=Inventory Test", "-c", "user.email=inventory@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "initial")
        commit = git("rev-parse", "HEAD")
        self.assertEqual(checkout_identity_errors(self.root, commit), [])
        (self.root / "untracked.json").write_text("{}", encoding="utf-8")
        self.assertEqual(checkout_identity_errors(self.root, commit), [])
        path = self.root / "docs" / "example.md"
        path.write_text("changed", encoding="utf-8")
        self.assertTrue(checkout_identity_errors(self.root, commit))
        git("add", "docs/example.md")
        self.assertTrue(checkout_identity_errors(self.root, commit))
        # Restore the worktree only; a staged change must still be rejected.
        path.write_text("sample", encoding="utf-8")
        self.assertTrue(checkout_identity_errors(self.root, commit))
        git("reset", "--hard", "--quiet", "HEAD")
        self.assertEqual(checkout_identity_errors(self.root, commit), [])
        self.assertTrue(checkout_identity_errors(self.root, "different-revision"))
