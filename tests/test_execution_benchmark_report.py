# SPDX-License-Identifier: Apache-2.0
import subprocess
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engineering.tooling.evidence.execution_benchmark_report import assess_budget, measure, parse_output, parse_run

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
            self.assertIsNone(report["benchmark_build_metadata"])
            self.assertEqual(report["budget_verdict"], "NOT ASSESSED")
            self.assertEqual(report["acceptance"], "NOT RUN")

    def test_current_repeated_run_checks_summary_and_retains_cpu_ticks(self):
        accounting = ("profile_enabled=0 cpu_clock_ticks=2 cpu_ticks_per_second=1000 "
                      "trace_storage_bytes=0 collection_bytes=0\n")
        current = ("benchmark_repetitions=5 compiler=gcc 16.2.0 cplusplus=201703 pointer_bytes=8 "
                   "assertions=enabled revision_and_environment=external_runner_metadata\n"
                   + (accounting + OUTPUT) * 5
                   + "min_elapsed_ns=1000000 median_elapsed_ns=1000000 max_elapsed_ns=1000000\n")
        samples = parse_run(current)
        self.assertEqual(len(samples), 5)
        self.assertTrue(all(sample["cpu_clock_ticks"] == 2 for sample in samples))
        for corrupted in (current.replace("median_elapsed_ns=1000000", "median_elapsed_ns=1"),
                          current.replace("trace_storage_bytes=0", "trace_storage_bytes=1"),
                          current.replace("benchmark_repetitions=5", "benchmark_repetitions=4")):
            with self.assertRaises(ValueError):
                parse_run(corrupted)

    def test_mixed_measurement_formats_and_tick_rates_refused(self):
        accounting = ("profile_enabled=0 cpu_clock_ticks=2 cpu_ticks_per_second=1000 "
                      "trace_storage_bytes=0 collection_bytes=0\n")
        current = ("benchmark_repetitions=5 compiler=gcc 16.2.0 cplusplus=201703 pointer_bytes=8 "
                   "assertions=enabled revision_and_environment=external_runner_metadata\n"
                   + (accounting + OUTPUT) * 5
                   + "min_elapsed_ns=1000000 median_elapsed_ns=1000000 max_elapsed_ns=1000000\n")
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp) / "benchmark"
            binary.touch()
            results = [subprocess.CompletedProcess([], 0, current.encode(), b"") for _ in range(2)]
            with patch("engineering.tooling.evidence.execution_benchmark_report.subprocess.run", side_effect=results):
                report = measure(binary, "a" * 40, "b" * 64, repeats=2)
            self.assertEqual(report["benchmark_build_metadata"], current.splitlines()[0])
            self.assertEqual(len(report["samples"]), 10)
            for other in (OUTPUT,
                          current.replace("cpu_ticks_per_second=1000", "cpu_ticks_per_second=2000"),
                          current.replace("compiler=gcc 16.2.0", "compiler=gcc 16.3.0"),
                          current.replace("cplusplus=201703", "cplusplus=202002"),
                          current.replace("pointer_bytes=8", "pointer_bytes=4"),
                          current.replace("assertions=enabled", "assertions=disabled")):
                results = [subprocess.CompletedProcess([], 0, text.encode(), b"")
                           for text in (current, other)]
                with patch("engineering.tooling.evidence.execution_benchmark_report.subprocess.run",
                           side_effect=results), self.assertRaises(ValueError):
                    measure(binary, "a" * 40, "b" * 64, repeats=2)

    def test_nonintegral_timeout_refused(self):
        for timeout in (True, 1.5):
            with self.assertRaises(ValueError):
                measure("unused", "a" * 40, "b" * 64, timeout=timeout)


    def test_pinned_host_budget_accepts_bounds_and_holds_insufficient_or_exceeded_samples(self):
        report = {"source_commit": "a"*40, "configuration_sha256": "b"*64,
                  "binary_sha256": "c"*64, "host": {"system": "fixture"},
                  "samples": [parse_output(OUTPUT), parse_output(OUTPUT)],
                  "budget_verdict": "NOT ASSESSED", "acceptance": "NOT RUN"}
        budget = {key: report[key] for key in
                  ("source_commit", "configuration_sha256", "binary_sha256", "host")}
        budget.update(schema="zarc.execution-benchmark-budget/1", min_samples=2,
                      max_median_ns=10, max_sample_ns=10)

        def evaluate(value):
            raw = json.dumps(value).encode()
            return assess_budget(report, raw, hashlib.sha256(raw).hexdigest())

        result = evaluate(budget)
        self.assertEqual(result["budget_verdict"], "WITHIN_DECLARED_LIMITS")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(evaluate(dict(budget, min_samples=3))["budget_verdict"], "INCOMPLETE")
        self.assertEqual(evaluate(dict(budget, max_median_ns=9))["budget_verdict"], "EXCEEDS_DECLARED_LIMITS")
        self.assertEqual(report["budget_verdict"], "NOT ASSESSED")
        for changed in (dict(budget, binary_sha256="d"*64), dict(budget, min_samples=True),
                        dict(budget, max_median_ns=11)):
            with self.assertRaises(ValueError):
                evaluate(changed)
        with self.assertRaises(ValueError):
            assess_budget(report, json.dumps(budget).encode(), "0"*64)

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
