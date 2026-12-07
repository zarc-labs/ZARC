# SPDX-License-Identifier: MIT
import tempfile
import unittest
from pathlib import Path

from tools.gen_architecture_traceability import check_generated, write_csv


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


if __name__ == "__main__":
    unittest.main()
