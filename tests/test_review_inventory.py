"""Regression tests for incomplete, stale or unverifiable review inventories."""
# SPDX-License-Identifier: Apache-2.0
import copy
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import engineering.tooling.publication.check_terminology as terminology
from engineering.tooling.publication.check_terminology import SUMMARY_KEYS, strict_object
from engineering.tooling.publication.verify_review_inventory import checkout_identity_errors, compare_scan, validate

POLICY = {
    "schema": 1,
    "terms": [{"term": "Fixture-only label", "preferred": "Runtime", "action": "avoid"}],
    "review_words": ["assurance"],
    "acronyms": [{"acronym": "ECU", "expansion": "electronic control unit"}],
}


def git(root, *arguments):
    # Inherited signing configuration must not decide whether a fixture commits.
    return subprocess.check_output(["git", *arguments], cwd=root, text=True,
                                   stderr=subprocess.DEVNULL).strip()


def initialise(root):
    git(root, "init", "-q")
    git(root, "add", ".")
    git(root, "-c", "user.name=Inventory Test", "-c", "user.email=inventory@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-q", "-m", "fixture")
    return git(root, "rev-parse", "HEAD")


class ReviewInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.holder = TemporaryDirectory()
        root = Path(cls.holder.name)
        (root / "docs" / "standards").mkdir(parents=True)
        (root / "docs" / "standards" / "terminology.json").write_text(
            json.dumps(POLICY), encoding="utf-8")
        (root / "docs" / "example.md").write_text("assurance in the sample page\n", encoding="utf-8")
        (root / "docs" / "other.md").write_text("ordinary text\n", encoding="utf-8")
        cls.commit = initialise(root)
        cls.root = root
        cls.report = terminology.scan(root, cls.commit)

    @classmethod
    def tearDownClass(cls):
        cls.holder.cleanup()

    def report_copy(self):
        return copy.deepcopy(self.report)

    def test_exact_inventory(self):
        self.assertEqual(validate(self.root, self.report_copy()), [])

    def test_recorded_object_ids_match_git(self):
        for row in self.report["files"]:
            with self.subTest(path=row["path"]):
                expected = git(self.root, "rev-parse", self.commit + ":" + row["path"])
                self.assertEqual(row["blob"], expected)

    def test_missing_file_or_directory(self):
        for field in ("files", "directory_records"):
            report = self.report_copy()
            report[field] = []
            self.assertTrue(validate(self.root, report), field)

    def test_summary_field_removal_is_refused(self):
        for field in SUMMARY_KEYS:
            with self.subTest(field=field):
                report = self.report_copy()
                del report[field]
                self.assertIn("omits summary fields", " ".join(validate(self.root, report)))

    def test_unknown_summary_field_is_refused(self):
        report = self.report_copy()
        report["uncompared"] = 0
        self.assertIn("outside the comparison", " ".join(validate(self.root, report)))

    def test_changed_bytes_or_identity(self):
        for field, value in (("sha256", "b" * 64), ("blob", "c" * 40)):
            with self.subTest(field=field):
                report = self.report_copy()
                report["files"][0][field] = value
                self.assertTrue(validate(self.root, report))

    def test_extracted_line_coverage(self):
        for field, value in (("lines_scanned", 0), ("content_kind", "word-paragraphs"),
                             ("extraction_limitations", ["invented limit"])):
            with self.subTest(field=field):
                report = self.report_copy()
                report["files"][0][field] = value
                self.assertTrue(validate(self.root, report))
        report = self.report_copy()
        report["scanned_lines"] = 0
        self.assertTrue(validate(self.root, report))
        report = self.report_copy()
        report["errors"] = [{"path": "docs/other.md", "error": "invented"}]
        self.assertTrue(validate(self.root, report))

    def test_unresolved_and_directory_coverage_totals_are_checked(self):
        report = self.report_copy()
        self.assertEqual(report["unresolved_findings"], 1)
        report["unresolved_findings"] = 0
        self.assertIn("unresolved_findings", " ".join(validate(self.root, report)))
        report = self.report_copy()
        report["directories_with_unrecorded_members"] = 1
        self.assertIn("directories_with_unrecorded_members", " ".join(validate(self.root, report)))
        report = self.report_copy()
        report["directory_records"][0]["unrecorded_members"] = ["docs/absent.md"]
        self.assertIn("directory_records", " ".join(validate(self.root, report)))

    def test_false_completion(self):
        report = self.report_copy()
        report["semantic_review_complete"] = True
        self.assertTrue(validate(self.root, report))
        report = self.report_copy()
        report["review_status"] = "COMPLETE"
        self.assertTrue(validate(self.root, report))

    def test_wrong_commit(self):
        report = self.report_copy()
        report["commit"] = "d" * 40
        self.assertTrue(validate(self.root, report))

    def test_contextual_finding_identity(self):
        report = self.report_copy()
        report["findings"][0]["text"] = "changed"
        self.assertTrue(validate(self.root, report))
        report = self.report_copy()
        report["findings"] = [{"path": "docs/example.md", "line": 1, "column": 0, "term": "assurance",
                               "action": "context-review", "text": "context", "text_sha256": "e" * 64,
                               "file_sha256": report["files"][0]["sha256"], "disposition": "RETAIN"}]
        self.assertTrue(validate(self.root, report))

    def test_fresh_scan_comparison_covers_every_field(self):
        self.assertEqual(compare_scan(self.report, self.report), [])
        for field, value in (("unresolved_findings", 0),
                             ("directories_with_unrecorded_members", 1),
                             ("findings", []), ("counts", {}), ("files", [])):
            with self.subTest(field=field):
                report = copy.deepcopy(self.report)
                report[field] = value
                self.assertTrue(compare_scan(report, self.report), field)
        report = copy.deepcopy(self.report)
        del report["acronym_counts"]
        self.assertIn("acronym_counts", " ".join(compare_scan(report, self.report)))

    def test_duplicate_field_is_refused(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON field: commit"):
            json.loads('{"commit": "a", "commit": "b"}', object_pairs_hook=strict_object)

    def test_checkout_identity_rejects_tracked_changes(self):
        with TemporaryDirectory() as holder:
            root = Path(holder)
            (root / "docs").mkdir()
            (root / "docs" / "example.md").write_text("sample", encoding="utf-8")
            commit = initialise(root)
            self.assertEqual(checkout_identity_errors(root, commit), [])
            (root / "untracked.json").write_text("{}", encoding="utf-8")
            self.assertEqual(checkout_identity_errors(root, commit), [])
            path = root / "docs" / "example.md"
            path.write_text("changed", encoding="utf-8")
            self.assertTrue(checkout_identity_errors(root, commit))
            git(root, "add", "docs/example.md")
            self.assertTrue(checkout_identity_errors(root, commit))
            # Restoring the worktree does not clear a staged change.
            path.write_text("sample", encoding="utf-8")
            self.assertTrue(checkout_identity_errors(root, commit))
            git(root, "reset", "--hard", "--quiet", "HEAD")
            self.assertEqual(checkout_identity_errors(root, commit), [])
            self.assertTrue(checkout_identity_errors(root, "different-revision"))


if __name__ == "__main__":
    unittest.main()
