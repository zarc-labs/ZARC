# SPDX-License-Identifier: Apache-2.0
"""Host-measured benchmark evidence; no formal benchmark result is claimed."""
from copy import deepcopy
import unittest

from engineering.platform.inference_benchmark_evidence import benchmark_evidence
from engineering.platform.virtual_mobility import digest

MODEL = {"version": "1", "weights": [2, 3], "bias": 1}
SAMPLES = [{"input": [1, 2], "expected": 9}, {"input": [0, 1], "expected": 4}]


def workload(**kwargs):
    return dict({"schema": "zarc.benchmark-workload/1", "workload_ref": "workload-a",
                 "samples_sha256": digest(SAMPLES), "representative": True,
                 "mlperf_tiny_applicable": False, "submission_rules_met": False}, **kwargs)


def provider(**kwargs):
    return dict({"schema": "zarc.benchmark-provider/1", "provider_ref": "provider-a",
                 "runtime": "reference/1", "runtime_version": "1", "device": "host"}, **kwargs)


def hardware(**kwargs):
    return dict({"schema": "zarc.benchmark-hardware/1", "hardware_ref": "hardware-a",
                 "target": "synthetic-host", "machine": "fixture"}, **kwargs)


class InferenceBenchmarkEvidenceTests(unittest.TestCase):
    def test_host_measurement_reports_accuracy_latency_memory_and_unmeasured_energy(self):
        original = deepcopy((MODEL, SAMPLES))
        report = benchmark_evidence(MODEL, SAMPLES, workload=workload(), provider=provider(),
                                    hardware=hardware(), repeats=3)
        self.assertEqual(report["accuracy_mean_absolute_error"], 0)
        self.assertEqual(report["sample_count"], 2)
        self.assertEqual(report["repeat_count"], 3)
        self.assertGreater(report["latency_ns"]["mean"], 0)
        self.assertGreaterEqual(report["latency_ns"]["variance"], 0)
        self.assertGreaterEqual(report["peak_memory_bytes"]["max"], 0)
        self.assertEqual(report["energy_per_inference_millijoules"], "NOT MEASURED")
        self.assertEqual(report["measurement_scope"], "HOST_PROXY")
        self.assertEqual(report["mlperf_tiny_result"], "NOT APPLICABLE")
        self.assertFalse(report["formal_benchmark_claim"])
        self.assertEqual(report["target_measurement"], "NOT RUN")
        self.assertEqual(report["independent_reproduction"], "NOT RUN")
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual((MODEL, SAMPLES), original)

    def test_applicable_methodology_stays_unsubmitted(self):
        report = benchmark_evidence(MODEL, SAMPLES,
                                    workload=workload(mlperf_tiny_applicable=True,
                                                      submission_rules_met=True),
                                    provider=provider(), hardware=hardware(), repeats=2)
        self.assertEqual(report["mlperf_tiny_result"], "NOT SUBMITTED")
        self.assertFalse(report["formal_benchmark_claim"])
        self.assertTrue(report["submission_rules_met"])

    def test_unbound_workload_and_invalid_budget_refused(self):
        with self.assertRaises(ValueError):
            benchmark_evidence(MODEL, SAMPLES, workload=workload(samples_sha256="f" * 64),
                               provider=provider(), hardware=hardware(), repeats=2)
        for repeats in (1, 17, True, 2.0):
            with self.subTest(repeats=repeats), self.assertRaises(ValueError):
                benchmark_evidence(MODEL, SAMPLES, workload=workload(), provider=provider(),
                                   hardware=hardware(), repeats=repeats)
        for change in ({"workload_ref": ""}, {"representative": 1}, {"mlperf_tiny_applicable": "yes"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                benchmark_evidence(MODEL, SAMPLES, workload=workload(**change),
                                   provider=provider(), hardware=hardware(), repeats=2)
        for change in ({"runtime_version": ""}, {"provider_ref": ""}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                benchmark_evidence(MODEL, SAMPLES, workload=workload(), provider=provider(**change),
                                   hardware=hardware(), repeats=2)
        with self.assertRaises(ValueError):
            benchmark_evidence(MODEL, SAMPLES, workload=workload(), provider=provider(),
                               hardware=hardware(target=""), repeats=2)


if __name__ == "__main__":
    unittest.main()
