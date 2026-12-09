# SPDX-License-Identifier: MIT
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engineering.tooling.evidence.execution_benchmark_report import measure, parse_output

OUTPUT = "object_bytes=1024 grants=100000 queue_high_water=1 elapsed_ns=1000000 ns_per_submit_grant=10\n"


class BenchmarkReportTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_output(OUTPUT)["ns_per_submit_grant"], 10)

    def test_bad_output(self):
        for text in (OUTPUT + OUTPUT, OUTPUT.replace("grants=100000", "grants=0"),
                     OUTPUT.replace("=10\n", "=nan\n"), OUTPUT.replace("=10\n", "=20\n"),
                     OUTPUT.replace("queue_high_water=1", "queue_high_water=2"),
                     OUTPUT.replace("object_bytes=1024", "grants=100000")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_output(text)

    def test_report_and_variance(self):
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp) / "benchmark"
            binary.write_bytes(b"fixture")
            results = [subprocess.CompletedProcess([], 0, text.encode(), b"") for text in
                       (OUTPUT, OUTPUT.replace("1000000", "2000000").replace("=10\n", "=20\n"))]
            with patch("engineering.tooling.evidence.execution_benchmark_report.subprocess.run", side_effect=results) as run:
                report = measure(binary, "a" * 40, "b" * 64, repeats=2)
            self.assertEqual(run.call_count, 2)
            self.assertEqual(report["ns_per_submit_grant"]["median"], 15)
            self.assertEqual(report["budget_verdict"], "NOT ASSESSED")
            self.assertEqual(report["acceptance"], "NOT RUN")

    def test_process_failure_propagates(self):
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp) / "benchmark"
            binary.touch()
            with patch("engineering.tooling.evidence.execution_benchmark_report.subprocess.run", side_effect=subprocess.TimeoutExpired([], 1)):
                with self.assertRaises(subprocess.TimeoutExpired):
                    measure(binary, "a" * 40, "b" * 64)

    def test_invalid_identity_and_repeats(self):
        for revision, repeats in (("main", 5), ("a" * 40, 1)):
            with self.assertRaises(ValueError):
                measure("unused", revision, "b" * 64, repeats)


if __name__ == "__main__":
    unittest.main()
