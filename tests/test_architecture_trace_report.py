# SPDX-License-Identifier: Apache-2.0
from contextlib import redirect_stderr, redirect_stdout
import io
import shutil
import tempfile
import unittest
from pathlib import Path

import engineering.tooling.architecture.gen_architecture_traceability as trace
from engineering.tooling.architecture.gen_architecture_traceability import check_generated, write_csv


class ArchitectureTraceReportTests(unittest.TestCase):
    def test_controlled_register_refuses_header_width_padding_and_duplicate_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "register.csv"
            path.write_text("A,B\n1,2\n", encoding="utf-8")
            self.assertEqual(trace.read_csv(path, ("A", "B")), [{"A": "1", "B": "2"}])
            for content in ("B,A\n1,2\n", "A,B\n1,2,3\n", "A,B\n 1,2\n",
                            "A,B\n1\n", "A,B\n"):
                path.write_text(content, encoding="utf-8")
                with self.subTest(content=content), self.assertRaises(ValueError):
                    trace.read_csv(path, ("A", "B"))
            with self.assertRaisesRegex(ValueError, "duplicate identity"):
                trace.index([{"A": "1"}, {"A": "1"}], "A", "fixture")

    def test_equal_priority_conflict_requires_explicit_allocation_precedence(self):
        requirement = {"ID": "ZARC-TST-001", "Requirement": "example", "Profile": "Core"}
        first = dict.fromkeys(trace.ALLOCATION_FIELDS, "shared")
        first.update(Rule_ID="R-1", Priority="90", Family="ZARC-TST", Any_Keyword="")
        second = dict(first, Rule_ID="R-2")
        self.assertIs(trace.choose_rule([first, second], requirement), first)
        second["Component_ID"] = "different"
        with self.assertRaisesRegex(ValueError, "conflicting equal-priority"):
            trace.choose_rule([first, second], requirement)
        first["Priority"] = "91"
        self.assertIs(trace.choose_rule([first, second], requirement), first)

    def test_missing_and_stale_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            table = Path(directory) / "trace.csv"
            report = Path(directory) / "report.md"
            header = ["ID", "Scope"]
            rows = [{"ID": "R1", "Scope": "LAB"}]
            expected = [(table, header, rows)]
            summary = "Current trace report\n"
            self.assertEqual(check_generated(expected, report, summary),
                             [str(table), str(report)])
            write_csv(table, header, rows)
            report.write_text(summary, encoding="utf-8")
            self.assertEqual(check_generated(expected, report, summary), [])
            report.write_text("Old trace report\n", encoding="utf-8")
            self.assertEqual(check_generated(expected, report, summary), [str(report)])
            report.write_text(summary, encoding="utf-8")
            table.write_text("Scope,ID\nLAB,R1\n", encoding="utf-8")
            self.assertEqual(check_generated(expected, report, summary), [str(table)])
            table.write_text("ID,Scope\nR1,PORT\n", encoding="utf-8")
            self.assertEqual(check_generated(expected, report, summary), [str(table)])

    def test_generated_report_text_is_lf_only(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "report.md"
            trace.write_text(target, "line one\nline two\n")
            self.assertEqual(target.read_bytes(), b"line one\nline two\n")

    def run_main(self, argv, clean=False):
        original = trace.tracked_checkout_is_clean
        trace.tracked_checkout_is_clean = lambda: clean
        self.addCleanup(setattr, trace, "tracked_checkout_is_clean", original)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                return trace.main(argv), out.getvalue() + err.getvalue()
            except SystemExit as exit_error:
                return exit_error.code, out.getvalue() + err.getvalue()

    def test_controlled_tables_are_untouched_by_the_default_run(self):
        controlled = {path: path.read_bytes() for path in (trace.OUT, trace.CL_OUT, trace.REPORT)}
        target = trace.ROOT / "build" / "traceability-dry-run-test"
        shutil.rmtree(target, ignore_errors=True)
        code, output = self.run_main(["--out", "build/traceability-dry-run-test"])
        self.assertEqual(code, 0)
        self.assertIn("Dry run", output)
        self.assertEqual({path: path.read_bytes() for path in (trace.OUT, trace.CL_OUT, trace.REPORT)}, controlled)
        self.assertEqual({path.name for path in target.iterdir()},
                         {trace.OUT.name, trace.CL_OUT.name, trace.REPORT.name})
        shutil.rmtree(target, ignore_errors=True)

    def test_apply_requires_a_clean_tracked_checkout(self):
        controlled = {path: path.read_bytes() for path in (trace.OUT, trace.CL_OUT, trace.REPORT)}
        code, output = self.run_main(["--apply"])
        self.assertEqual(code, 2)
        self.assertIn("REFUSED", output)
        self.assertEqual({path: path.read_bytes() for path in (trace.OUT, trace.CL_OUT, trace.REPORT)}, controlled)

    def test_report_option_writes_only_under_build(self):
        code, output = self.run_main(["--report", "docs/not-a-report.md"])
        self.assertEqual(code, 2)
        self.assertIn("must write under build/", output)
        self.assertFalse((trace.ROOT / "docs" / "not-a-report.md").exists())
        target = trace.ROOT / "build" / "traceability-report-test" / "report.md"
        code, output = self.run_main(["--out", "build/traceability-report-test",
                                      "--report", "build/traceability-report-test/report.md"])
        self.assertEqual(code, 0)
        self.assertIn("# Traceability analysis report", target.read_text(encoding="utf-8"))
        shutil.rmtree(target.parent, ignore_errors=True)

    def test_check_accepts_no_writing_options(self):
        for argv in (["--check", "--apply"], ["--check", "--report", "build/x.md"]):
            code, output = self.run_main(argv)
            self.assertEqual(code, 2)
            self.assertIn("--check is read-only", output)


if __name__ == "__main__":
    unittest.main()
