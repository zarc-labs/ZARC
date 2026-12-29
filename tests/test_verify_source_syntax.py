"""Regression tests for the pinned source syntax inventory."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from engineering.tooling.verification.verify_source_syntax import (
    decode_output, environment_detail, declared_shell, inspect, write_report)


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

    def test_declared_interpreter_selects_the_parser(self):
        self.assertEqual(declared_shell(b"#!/usr/bin/env bash\n"), "bash")
        self.assertEqual(declared_shell(b"#!/bin/bash\n"), "bash")
        self.assertEqual(declared_shell(b"#!/bin/sh\n"), "sh")
        self.assertEqual(declared_shell(b"#!/usr/bin/env -S bash -e\n"), "bash")
        self.assertIsNone(declared_shell(b"#!/usr/bin/env python\n"))
        self.assertEqual(declared_shell(b"printf '%s' hello\n"), "sh")

    def test_bash_file_is_parsed_by_bash_not_posix_sh(self):
        # Bash arrays are not POSIX shell; the row must show which parser ran.
        self.commit({"array.sh": "#!/usr/bin/env bash\nitems=(one two)\nprintf '%s' \"${items[1]}\"\n"})
        row = inspect(self.root)["files"][0]
        self.assertEqual(row["parser"], "bash")
        self.assertNotEqual(row["status"], "FAIL", row["error"])

    def test_non_shell_interpreter_is_a_failure(self):
        self.commit({"wrong.sh": "#!/usr/bin/env python\nprint(1)\n"})
        report = inspect(self.root)
        self.assertEqual(report["development_verdict"], "FAIL")
        self.assertIn("not a shell", report["files"][0]["error"])

    def test_repeated_inspection_records_identical_evidence(self):
        # Two runs of the same revision must agree, otherwise the documented audit
        # command cannot be re-run and the report cannot be compared over time.
        sources = {"ok.py": "value = 1\n", "ok.sh": "printf '%s' hello\n"}
        self.commit(sources)
        first = inspect(self.root)
        # Agreement alone is satisfiable by two runs that record nothing, so the report's content is
        # checked against the fixture and against object ids the test reads from Git directly.
        self.assertEqual(first["schema"], "zarc.source-syntax/2")
        self.assertEqual(first["acceptance"], "NOT RUN")
        self.assertEqual(first["source_commit"],
                         self.git("rev-parse", "HEAD").decode("ascii").strip())
        self.assertEqual(first["checked"], len(sources))
        self.assertEqual([row["path"] for row in first["files"]], sorted(sources))
        self.assertEqual(first["development_verdict"], "PASS")
        self.assertEqual({row["language"] for row in first["files"]}, {"python", "shell"})
        for row in first["files"]:
            with self.subTest(path=row["path"]):
                self.assertEqual(row["status"], "PASS")
                self.assertIsNone(row["error"])
                self.assertEqual(
                    row["git_object"],
                    self.git("hash-object", "-t", "blob", "--", row["path"]).decode("ascii").strip())
        self.assertEqual(sum(first["statuses"].values()), len(sources))
        self.assertEqual(inspect(self.root), first)

    def test_environment_diagnostics_record_no_host_narration(self):
        # A relay reports a different failure and a different per-process handle on
        # each run, so the host's account of an unusable parser is not evidence.
        self.assertEqual(environment_detail("bash"), "bash is not usable on this host")

    def test_utf16_launcher_output_is_decoded_before_the_file_name_is_checked(self):
        # A Windows launcher writes UTF-16; read as UTF-8 the file name disappears and
        # an invalid script would be reported as an unavailable parser instead of a fault.
        raw = "bash: broken.sh: line 1: syntax error near unexpected token\n".encode("utf-16-le")
        self.assertIn("broken.sh: line 1", decode_output(raw))

    def test_rerun_records_once_and_never_replaces_different_evidence(self):
        # The documented command must be repeatable in a working tree, but a repeat
        # must not overwrite a report that records a different observation.
        path = self.root / "build" / "syntax-audit.json"
        report = {"schema": "zarc.source-syntax/2", "source_commit": "a", "checked": 0}
        self.assertEqual(write_report(path, report), "RECORDED")
        self.assertEqual(write_report(path, dict(report)), "ALREADY_RECORDED")
        with self.assertRaisesRegex(ValueError, "already records a different syntax result"):
            write_report(path, {**report, "source_commit": "b"})
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["source_commit"], "a")

    def test_unchecked_extensions_are_disclosed(self):
        self.commit({"valid.py": "value = 1\n", "notes.txt": "prose", "service.c": "int main(void);\n"})
        report = inspect(self.root)
        self.assertEqual(report["unchecked_extensions"], {".c": 1, ".txt": 1})
        self.assertEqual(report["checked_extensions"], [".js", ".py", ".sh"])

if __name__ == "__main__":
    unittest.main()
