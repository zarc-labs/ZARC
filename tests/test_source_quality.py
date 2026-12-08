"""Test quality evidence scope, rejection paths and analyzer command inventory."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.source_quality import analysis_commands, analyze, attestations, coding_findings, inventory


class SourceQualityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Quality fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.root / "a.py").write_bytes(b"value = 1\n")
        (self.root / "b.c").write_bytes(b"int value;\n")
        (self.root / "image.bin").write_bytes(b"\x00\xff")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.revision, self.files = inventory(self.root)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root)

    def test_inventory_and_clean_checkout(self):
        self.assertEqual(len(self.files), 3)
        self.assertIsNone(self.files[2]["lines"])
        self.assertEqual(self.files[0]["coding"], "PASS")
        (self.root / "a.py").write_text("value = 2\n")
        with self.assertRaisesRegex(ValueError, "not clean"):
            inventory(self.root)

    def test_coding_rules(self):
        self.assertEqual(coding_findings(b"value = 1\n", ".py"), [])
        self.assertEqual(len(coding_findings(b"\tvalue = 1 \r\n", ".py")), 2)
        self.assertTrue(coding_findings(b"\xff", ".c"))
        self.assertTrue(coding_findings(b"\xef\xbb\xbf\x00", ".js"))
        self.assertTrue(coding_findings(b"int x;", ".c"))

    def test_missing_and_complete_attestations(self):
        supplied = {"source_commit": self.revision}
        self.assertFalse(attestations(self.revision, self.files, supplied)["manual"]["attestations_complete"])
        supplied["manual"] = [dict(path=row["path"], blob=row["blob"], lines=row["lines"],
                                   reviewer="fixture", evidence="fixture report", decision="CLOSED") for row in self.files]
        native = self.files[1]
        supplied["misra"] = [dict(path=native["path"], blob=native["blob"], reviewer="fixture",
                                  evidence="report", decision="CLOSED", standards=["MISRA C:2025"],
                                  configuration="fixture", guideline_plan="plan", deviation_register="none",
                                  scope_rationale="C translation unit")]
        self.assertTrue(all(row["attestations_complete"] for row in
                            attestations(self.revision, self.files, supplied).values()))
        supplied["misra"][0]["standards"] = ["MISRA C++:2023 TC1:2026"]
        with self.assertRaisesRegex(ValueError, "wrong language"):
            attestations(self.revision, self.files, supplied)
        supplied["manual"][0]["lines"] = 0
        with self.assertRaisesRegex(ValueError, "incomplete line"):
            attestations(self.revision, self.files, supplied)

    def test_stale_and_duplicate_records(self):
        with self.assertRaisesRegex(ValueError, "revision mismatch"):
            attestations(self.revision, self.files, {"source_commit": "old"})
        row = dict(path="a.py", blob=self.files[0]["blob"], lines=1,
                   reviewer="fixture", evidence="report", decision="OPEN")
        supplied = {"source_commit": self.revision, "manual": [row, row]}
        with self.assertRaisesRegex(ValueError, "invalid or stale"):
            attestations(self.revision, self.files, supplied)

    def test_static_scope_and_tool_failures(self):
        commands = analysis_commands(self.files)
        self.assertEqual(commands["python"][1], ["./a.py"])
        self.assertEqual(commands["misra_c_screening"][1], ["./b.c"])
        out = self.root / "evidence"
        out.mkdir()
        with patch("tools.source_quality.subprocess.run", side_effect=FileNotFoundError("missing")):
            report = analyze(self.root, out, self.files)
        self.assertEqual(report["native_c"]["status"], "ERROR")
        self.assertEqual(report["javascript"]["status"], "NOT APPLICABLE")
