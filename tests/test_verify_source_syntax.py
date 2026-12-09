"""Regression tests for the pinned source syntax inventory."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from engineering.tooling.verification.verify_source_syntax import inspect


class SourceSyntaxTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Syntax fixture")
        self.git("config", "user.email", "fixture@example.invalid")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root)

    def commit(self, sources):
        for name, source in sources.items():
            (self.root / name).write_text(source, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def test_pinned_inventory_and_untracked_source_ignored(self):
        self.commit({"valid.py": "value = 1\n", "valid.js": "const value = 1;\n",
                     "valid.sh": "printf '%s' hello\n", "notes.txt": "not source"})
        (self.root / "untracked.py").write_text("invalid !", encoding="utf-8")
        report = inspect(self.root)
        self.assertEqual(report["source_commit"], self.git("rev-parse", "HEAD").decode().strip())
        self.assertEqual(report["checked"], 3)
        self.assertEqual(report["development_verdict"], "PASS")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual({row["path"] for row in report["files"]}, {"valid.py", "valid.js", "valid.sh"})

    def test_invalid_syntax_fails_each_language(self):
        self.commit({"bad.py": "def f(:\n", "bad.js": "const = ;\n", "bad.sh": "if then\n"})
        report = inspect(self.root)
        self.assertEqual(report["development_verdict"], "FAIL")
        self.assertEqual(report["checked"], 3)
        self.assertTrue(all(row["status"] == "FAIL" and row["error"] for row in report["files"]))

    def test_changed_checkout_refused(self):
        self.commit({"valid.py": "value = 1\n"})
        (self.root / "valid.py").write_text("value = 2\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not clean"):
            inspect(self.root)

    def test_empty_scope_refused(self):
        self.commit({"notes.txt": "not source"})
        with self.assertRaisesRegex(ValueError, "empty syntax inventory"):
            inspect(self.root)
