# SPDX-License-Identifier: MIT
from contextlib import redirect_stderr, redirect_stdout
import io
import shutil
import tempfile
import unittest
from pathlib import Path

import engineering.tooling.architecture.gen_architecture_traceability
from engineering.tooling.architecture.gen_architecture_traceability import check_generated, csv_bytes, write_all


class ArchitectureTraceReportTests(unittest.TestCase):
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
            write_all([(table, csv_bytes(header, rows))])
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
            trace.write_all([(target, "line one\nline two\n".encode("utf-8"))])
            self.assertEqual(target.read_bytes(), b"line one\nline two\n")
            self.assertEqual(sorted(p.name for p in target.parent.iterdir()), ["report.md"])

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

    def test_register_header_width_padding_and_duplicate_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "register.csv"
            path.write_text("A,B\n1,2\n", encoding="utf-8")
            self.assertEqual(trace.read_csv(path, ("A", "B")), [{"A": "1", "B": "2"}])
            for content, header in (("A,B\n1,2,3\n", ("A", "B")), ("A,B\n 1,2\n", ("A", "B")),
                                    ("A,B\n1,2\n", ("B", "A")), ("A,B\n\n", ("A", "B"))):
                with self.subTest(content=content):
                    path.write_text(content, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        trace.read_csv(path, header)
        with self.assertRaises(ValueError):
            trace.index([{"ID": "X"}, {"ID": "X"}], "ID", "rows")

    def test_ambiguous_adr_identity_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            original = trace.BASE
            trace.BASE = Path(directory)
            self.addCleanup(setattr, trace, "BASE", original)
            decisions = trace.BASE / "adr"
            decisions.mkdir()
            (decisions / "ADR-0001-one.md").write_text("x", encoding="utf-8")
            self.assertEqual(trace.adr_error("ADR-0001"), None)
            (decisions / "ADR-0001-two.md").write_text("x", encoding="utf-8")
            self.assertIn("ambiguous", trace.adr_error("ADR-0001"))
            self.assertIn("missing", trace.adr_error("ADR-0099"))

    def test_equal_precedence_selection_does_not_follow_row_order(self):
        base = {"Priority": "85", "Family": "ZARC-X", "Any_Keyword": "",
                "Capability_ID": "CAP-01", "Subsystem": "SYS-ENG", "Component_ID": "CMP-001",
                "Interfaces": "INT-001", "ADRs": "ADR-0001", "Disposition": "COMPONENT",
                "Note": "first"}
        other = dict(base, Rule_ID="R-002", Component_ID="CMP-002", Note="second")
        request = {"ID": "ZARC-X-001", "Requirement": "Text.", "Profile": "Core"}
        for rules in ([dict(base, Rule_ID="R-001"), other], [other, dict(base, Rule_ID="R-001")]):
            with self.subTest(order=rules[0]["Rule_ID"]):
                _, tied = trace.choose_rule(rules, request)
                self.assertEqual(len(tied), 2)
                self.assertTrue(trace.conflicting(tied))
        same = [dict(base, Rule_ID="R-001"), dict(other, Component_ID="CMP-001", Rule_ID="R-002")]
        self.assertFalse(trace.conflicting(trace.choose_rule(same, request)[1]))

    def test_repository_generation_reports_clause_divergence_without_reallocating(self):
        rows, cl_rows, stats = trace.build()
        self.assertEqual(stats["errors"], [])
        self.assertEqual(stats["unallocated"], [])
        self.assertEqual(len(rows), stats["requirements"])
        self.assertEqual(len(cl_rows), stats["clauses"])
        self.assertTrue(stats["clause_findings"], "the recorded divergence must stay visible")
        self.assertTrue(stats["scope_findings"])
        for row in cl_rows:
            self.assertIn(row["Parent_ID"], {r["Requirement_ID"] for r in rows})
            self.assertTrue(row["Review_Note"].startswith("Inherits parent allocation "))
            self.assertEqual(row["Verification_Strategy"],
                             next(r["Verification_Strategy"] for r in rows
                                  if r["Requirement_ID"] == row["Parent_ID"]))


if __name__ == "__main__":
    unittest.main()
