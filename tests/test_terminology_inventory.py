# SPDX-License-Identifier: MIT
"""An inventory must disclose what it could not read and what nobody reviewed."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import engineering.tooling.publication.check_terminology as terminology

POLICY = "docs/standards/terminology.json"


def commit_all(root):
    for command in (["init", "-q"], ["add", "."],
                    ["-c", "user.email=fixture@example.com", "-c", "user.name=fixture",
                     "commit", "-q", "-m", "fixture"]):
        subprocess.run(["git", "-C", str(root), *command], check=True, capture_output=True)


class TerminologyInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.holder = tempfile.TemporaryDirectory()
        root = Path(cls.holder.name)
        (root / Path(POLICY).parent).mkdir(parents=True)
        (root / POLICY).write_text(Path(POLICY).read_text(encoding="utf-8"), encoding="utf-8")
        (root / "assets").mkdir()
        # Extraction refuses a binary body, so the member cannot be digested.
        (root / "assets" / "blob.bin").write_bytes(b"\x00\x01binary payload")
        (root / "assets" / "notes.md").write_text("assurance is a review word\n", encoding="utf-8")
        commit_all(root)
        cls.root = root
        cls.report = terminology.scan(root)

    @classmethod
    def tearDownClass(cls):
        cls.holder.cleanup()

    def test_unreadable_member_is_recorded_in_its_directory_digest(self):
        self.assertIn("assets/blob.bin", [row["path"] for row in self.report["errors"]])
        rows = {row["path"]: row for row in self.report["directory_records"]}
        assets = rows["assets"]
        self.assertEqual(assets["member_count"], 1)
        self.assertEqual(assets["unrecorded_members"], ["assets/blob.bin"])
        self.assertIn("failed extraction", assets["limitations"])
        self.assertEqual(self.report["directories_with_unrecorded_members"], 1)
        # The digest is not over the whole directory, and the record must not claim it is.
        self.assertLess(assets["member_count"],
                        len([name for name in self.report["tracked_directories"]]))

    def test_context_review_findings_are_marked_unresolved(self):
        unresolved = [row for row in self.report["findings"]
                      if row.get("disposition") == "UNRESOLVED"]
        self.assertTrue(unresolved, self.report["findings"])
        self.assertEqual(self.report["unresolved_findings"], len(unresolved))
        self.assertTrue(all(row["reviewer"] is None for row in unresolved))
        self.assertTrue(all(row["action"] == "context-review" for row in unresolved))

    def test_unresolved_dispositions_are_printed(self):
        with tempfile.TemporaryDirectory() as holder:
            argv = sys.argv
            buffer = io.StringIO()
            sys.argv = ["check_terminology", "--out", str(Path(holder) / "audit.json")]
            try:
                with patch.object(terminology, "ROOT", self.root), \
                        contextlib.redirect_stdout(buffer):
                    code = terminology.main()
            finally:
                sys.argv = argv
        printed = buffer.getvalue()
        # The unreadable member is an extraction error, so the run does not pass.
        self.assertEqual(code, 1, printed)
        self.assertIn("awaiting accountable review", printed)
        self.assertIn("UNRESOLVED assets/notes.md", printed)
        self.assertIn('"unresolved_findings"', printed)
        self.assertIn('"directories_with_unrecorded_members"', printed)

    def test_report_is_serialisable(self):
        json.dumps(self.report)


if __name__ == "__main__":
    unittest.main()
