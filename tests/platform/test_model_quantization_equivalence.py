# SPDX-License-Identifier: Apache-2.0
"""Reference-versus-quantized equivalence on a pinned sample set; no target conversion."""
from copy import deepcopy
import unittest

from engineering.platform.model_quantization_equivalence import (
    dequantize_linear, evaluate_conversion_equivalence, quantize_linear)
from engineering.platform.virtual_mobility import digest

MODEL = {"version": "1", "weights": [2, 3], "bias": 1}
SAMPLES = [{"input": [1, 2], "expected": 9}, {"input": [0, 1], "expected": 4}]


class ModelQuantizationEquivalenceTests(unittest.TestCase):
    def setUp(self):
        self.conversion = {"schema": "zarc.model-quantization/1", "model_sha256": digest(MODEL),
                           "bits": 8, "scale": 0.5, "zero_point": 0,
                           "conversion_record_sha256": "c" * 64}
        self.tolerance = {"schema": "zarc.conversion-tolerance/1", "approval_ref": "tol-a",
                          "max_mean_absolute_error": 0.5, "max_absolute_error": 1.0,
                          "max_task_flip_rate": 0.0}

    def compare(self, conversion=None, tolerance=None, accelerated=None):
        return evaluate_conversion_equivalence(MODEL, SAMPLES,
                                               conversion=self.conversion if conversion is None else conversion,
                                               tolerance=self.tolerance if tolerance is None else tolerance,
                                               accelerated=accelerated)

    def test_reference_and_quantized_within_declared_tolerance(self):
        report = self.compare()
        self.assertEqual(report["state"], "WITHIN_TOLERANCE")
        self.assertEqual(report["sample_count"], 2)
        self.assertEqual(report["reference_mean_absolute_error"], 0)
        self.assertLessEqual(report["quantized_mean_absolute_error"], 0.5)
        self.assertLessEqual(report["max_absolute_error"], 1.0)
        self.assertEqual(report["task_level_proxy"], "SIGN_AGREEMENT")
        self.assertEqual(report["accelerated_comparison"], "NOT RUN")
        self.assertEqual(report["performance_tradeoff"], "NOT MEASURED")
        self.assertEqual(report["target_conversion"], "NOT RUN")
        self.assertEqual(report["independent_reproduction"], "NOT RUN")
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        quantized = quantize_linear(MODEL, self.conversion)
        self.assertEqual(quantized["weights"], [4, 6])
        self.assertEqual(quantized["bias"], 2)
        self.assertEqual(dequantize_linear(quantized)["weights"], [2.0, 3.0])

    def test_outside_tolerance_is_rejected_not_averaged_away(self):
        coarse = dict(self.conversion, scale=8.0)
        report = evaluate_conversion_equivalence(MODEL, SAMPLES, conversion=coarse,
                                                 tolerance=self.tolerance)
        self.assertEqual(report["state"], "OUTSIDE_TOLERANCE")
        self.assertGreater(report["quantized_mean_absolute_error"], self.tolerance["max_mean_absolute_error"])
        # A conversion whose mean error still passes is rejected by the per-sample bound.
        rounded = dict(self.conversion, scale=1.5)
        partial = evaluate_conversion_equivalence(MODEL, SAMPLES, conversion=rounded,
                                                  tolerance=dict(self.tolerance, max_absolute_error=0.4))
        self.assertEqual(partial["state"], "OUTSIDE_TOLERANCE")
        self.assertLessEqual(partial["quantized_mean_absolute_error"], self.tolerance["max_mean_absolute_error"])
        self.assertGreater(partial["max_absolute_error"], 0.4)
        self.assertGreaterEqual(partial["accuracy_tradeoff_mean_absolute_error"], 0)

    def test_accelerated_comparison_is_bound_and_energy_stays_unmeasured(self):
        accelerated = {"schema": "zarc.accelerated-comparison/1", "runtime": "PyTorch",
                       "runtime_version": "2.13.0+cpu", "device": "cpu",
                       "predictions": [9.0, 4.0], "latency_ns": 1200, "peak_memory_bytes": 4096}
        report = self.compare(accelerated=accelerated)
        self.assertEqual(report["accelerated_comparison"], "REPORTED")
        self.assertEqual(report["accelerated_mean_absolute_error"], 0)
        self.assertEqual(report["performance_tradeoff"]["latency_ns"], 1200)
        self.assertEqual(report["performance_tradeoff"]["peak_memory_bytes"], 4096)
        self.assertEqual(report["performance_tradeoff"]["energy_per_inference"], "NOT MEASURED")
        for change in ({"predictions": [9.0]}, {"latency_ns": -1}, {"peak_memory_bytes": True},
                       {"runtime": ""}, {"schema": "other"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.compare(accelerated=dict(accelerated, **change))

    def test_invalid_conversion_and_tolerance_refused(self):
        for change in ({"bits": 4}, {"scale": 0}, {"scale": float("nan")}, {"zero_point": True},
                       {"model_sha256": "f" * 64}, {"conversion_record_sha256": "short"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.compare(conversion=dict(self.conversion, **change))
        for change in ({"approval_ref": " "}, {"max_mean_absolute_error": -1},
                       {"max_absolute_error": float("inf")}, {"max_task_flip_rate": 2}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.compare(tolerance=dict(self.tolerance, **change))
        untouched = deepcopy((MODEL, SAMPLES, self.conversion, self.tolerance))
        self.compare()
        self.assertEqual((MODEL, SAMPLES, self.conversion, self.tolerance), untouched)


if __name__ == "__main__":
    unittest.main()
