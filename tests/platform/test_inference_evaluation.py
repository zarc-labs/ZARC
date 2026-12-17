# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.platform.inference_evaluation import evaluate_repeated


class InferenceEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.model = {"version": "fixture", "weights": [2.0, -1.0], "bias": 1.0}
        self.samples = [{"input": [2.0, 3.0], "expected": 2.0}, {"input": [0, 1], "expected": 0}]

    def test_repeatable_actual_cpu(self):
        result = evaluate_repeated(self.model, self.samples, repeats=3, max_mean_absolute_error=0)
        report = result["report"]
        self.assertEqual(result, evaluate_repeated(self.model, self.samples, repeats=3, max_mean_absolute_error=0))
        self.assertEqual(report["fixture_result"], "PASS")
        self.assertEqual(report["runtime_version"], "2.13.0+cpu")
        self.assertEqual(len(set(report["prediction_sha256"])), 1)
        self.assertFalse(report["deployment_authority"])

    def test_quality_hold(self):
        self.samples[0]["expected"] = 10
        report = evaluate_repeated(self.model, self.samples, repeats=2, max_mean_absolute_error=1)["report"]
        self.assertEqual(report["caller_quality_check"], "FAIL")
        self.assertEqual(report["reference_comparison"], "PASS")
        self.assertEqual(report["fixture_result"], "HOLD")

    def test_invalid_budget_threshold_and_model(self):
        for repeats, quality in ((1, 0), (17, 0), (True, 0), (2, -1), (2, float("nan")), (2, True)):
            with self.assertRaises(ValueError):
                evaluate_repeated(self.model, self.samples, repeats=repeats, max_mean_absolute_error=quality)
        self.model["weights"] = [1]
        with self.assertRaises(ValueError):
            evaluate_repeated(self.model, self.samples, repeats=2, max_mean_absolute_error=0)

if __name__ == "__main__":
    unittest.main()
