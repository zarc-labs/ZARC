"""Exercise quality gate entry points and report/exit contracts in Git fixtures."""
# SPDX-License-Identifier: Apache-2.0
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.simulation import _utilities
from engineering.tooling.verification import source_quality, verify_source_syntax, virtual_lab_campaign_verdict


class QualityGateCliTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Quality fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.commit("value = 1\n")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root)

    def commit(self, source):
        (self.root / "example.py").write_bytes(source.encode("utf-8"))
        self.git("add", "example.py")
        self.git("commit", "-qm", "fixture")

    def invoke(self, module, *args):
        with patch.object(module, "__file__", str(self.root / "src/engineering/tooling/verification/gate.py")), \
                patch("sys.argv", ["gate", *map(str, args)]), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return module.main()

    def quality(self, name, *args):
        output = self.root / "build" / name
        result = self.invoke(source_quality, "--out", output, *args)
        return result, json.loads((output / "report.json").read_text(encoding="utf-8"))

    def test_quality_report_and_coding_failure(self):
        code, report = self.quality("clean")
        self.assertEqual(code, 0)
        self.assertTrue(report["coding_pass"])
        self.assertFalse(report["screening_pass"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertFalse(report["review"]["manual"]["attestations_complete"])
        self.commit("value = 2 \n")
        code, report = self.quality("violation")
        self.assertEqual(code, 1)
        self.assertFalse(report["coding_pass"])
        self.assertEqual(report["files"][0]["coding_findings"], ["1: trailing whitespace"])

    def ledger(self, python_status):
        """A full analyzer ledger: a real `analyze` returns one row per declared category."""
        categories = source_quality.CATEGORY_SUFFIXES
        rows = {name: {"status": "NOT APPLICABLE", "paths": []} for name in categories}
        paths = ["./example.py"] if python_status == "PASS" else []
        rows["python"] = {"status": python_status, "paths": paths}
        return rows

    def test_quality_completion_requires_evidence_and_passed_screening(self):
        revision, files = source_quality.inventory(self.root)
        row = dict(path=files[0]["path"], blob=files[0]["blob"], lines=files[0]["lines"],
                   reviewer="fixture", evidence="synthetic", decision="CLOSED")
        evidence = self.root / "attestations.json"
        evidence.write_text(json.dumps({"source_commit": revision, "manual": [row]}), encoding="utf-8")
        with patch.object(source_quality, "analyze", return_value=self.ledger("PASS")):
            self.assertEqual(self.quality("missing", "--analyze", "--require-attestations")[0], 1)
            code, report = self.quality("complete", "--analyze", "--require-attestations",
                                        "--attestations", evidence)
            self.assertEqual(code, 0)
            self.assertTrue(report["screening_pass"])
            self.assertEqual(report["acceptance"], "NOT RUN")
        with patch.object(source_quality, "analyze", return_value=self.ledger("ERROR")):
            code, report = self.quality("failed", "--analyze")
            self.assertEqual(code, 1)
            self.assertFalse(report["screening_pass"])

    def test_partial_analyzer_ledger_is_refused(self):
        """H1: one PASSing category with the rest unrecorded must not read as a clean screen."""
        with patch.object(source_quality, "analyze",
                          return_value={"python": {"status": "PASS", "paths": ["./example.py"]}}):
            code, report = self.quality("partial", "--analyze")
            self.assertEqual(code, 1)
            self.assertFalse(report["screening_pass"])
            self.assertIn("no analyzer evidence recorded", " ".join(report["screening"]["problems"]))

    def test_no_applicable_analyzer_does_not_pass_screening(self):
        (self.root / "example.py").unlink()
        (self.root / "notes.txt").write_text("no source in analyzer scope\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", "notes only")
        code, report = self.quality("no-analyzers", "--analyze")
        self.assertEqual(code, 1)
        self.assertFalse(report["screening_pass"])
        self.assertTrue(report["coding_pass"])
        self.assertTrue(all(row["status"] == "NOT APPLICABLE"
                            for row in report["static_analysis"].values()))

    def test_quality_rejects_invalid_cli_scope(self):
        # PRD-202: the destination rule refuses a path the repository controls, not a path
        # outside build/, so the refused case is a tracked file in the scanned tree.
        for args in (("--out", self.root / "example.py"),
                     ("--out", self.root / "build" / "review", "--require-attestations")):
            with self.subTest(args=args), self.assertRaises(SystemExit) as error:
                self.invoke(source_quality, *args)
            self.assertEqual(error.exception.code, 2)

    def test_syntax_cli_report_and_exit_status(self):
        output = self.root / "build" / "syntax.json"
        self.assertEqual(self.invoke(verify_source_syntax, "--output", output), 0)
        report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(report["development_verdict"], "PASS")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.commit("def broken(:\n")
        output = self.root / "build" / "invalid.json"
        self.assertEqual(self.invoke(verify_source_syntax, "--output", output), 1)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["development_verdict"], "FAIL")

    def test_syntax_missing_tool_is_not_a_pass(self):
        with patch.object(verify_source_syntax.subprocess, "run", side_effect=FileNotFoundError("node unavailable")):
            status, parser, detail = verify_source_syntax.parse(self.root / "fixture.js", b"", "javascript", self.root)
            self.assertEqual((status, parser), ("SKIP", "node"))
            self.assertEqual(detail, "node could not be started on this host")

    def test_campaign_cli_exit_status(self):
        self.assertEqual(self.invoke(virtual_lab_campaign_verdict, "smoke", "success", *(["skipped"] * 4)), 0)
        with self.assertRaises(SystemExit) as error:
            self.invoke(virtual_lab_campaign_verdict, "smoke", *(["skipped"] * 5))
        self.assertEqual(error.exception.code, 2)

    def test_shared_validation_helpers(self):
        self.assertEqual(_utilities.digest(b""),
                         "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
        _utilities.exact({"value": 1}, ["value"])
        for value in ({}, {"value": 1, "extra": 2}, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                _utilities.exact(value, ["value"])

if __name__ == "__main__":
    unittest.main()
