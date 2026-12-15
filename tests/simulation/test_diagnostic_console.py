"""Offline diagnostic console checks; the fake client is not native evidence."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from engineering.simulation.diagnostic_console import synthetic_report, recorded_report, render, write_report


class DiagnosticConsoleTests(unittest.TestCase):
    def test_synthetic_report_and_html(self):
        report = synthetic_report()
        self.assertEqual(report, synthetic_report())
        states = report["states"]
        self.assertEqual(states[2]["availability"]["lamp_indicator"], "INHIBITED")
        self.assertEqual(states[-1]["availability"]["lamp_indicator"], "AVAILABLE")
        self.assertEqual(report["acceptance"], "NOT RUN")
        report["sample"] = "<script>alert(1)</script>"
        html = render(report)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("No live connection", html)

    def test_write_once(self):
        with TemporaryDirectory() as folder:
            out = Path(folder) / "report"
            report = synthetic_report()
            write_report(out, report)
            self.assertEqual(json.loads((out / "report.json").read_text()), report)
            self.assertTrue((out / "index.html").is_file())
            with self.assertRaises(FileExistsError):
                write_report(out, report)

    def test_session_closed_on_refusal(self):
        class Fake:
            closed = False
            def open(self, principal, role):
                return "token"
            def request(self, principal, token, op):
                raise ValueError("refused")
            def close(self, principal, token):
                self.closed = True
        api = Fake()
        with self.assertRaisesRegex(ValueError, "refused"):
            recorded_report(api, "local", "body")
        self.assertTrue(api.closed)

    def test_wrong_report_scope(self):
        with self.assertRaises(ValueError):
            render({"mode": "LIVE", "acceptance": "PASS"})

if __name__ == "__main__":
    unittest.main()
