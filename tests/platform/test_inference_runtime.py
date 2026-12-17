# SPDX-License-Identifier: Apache-2.0
import importlib.util
import unittest
from engineering.platform.inference_runtime import evaluate_cpu


@unittest.skipUnless(importlib.util.find_spec("torch"), "optional PyTorch runtime missing")
class InferenceRuntimeTests(unittest.TestCase):
    def test_upstream_cpu_linear(self):
        import torch
        if str(torch.__version__) != "2.13.0+cpu":
            self.skipTest("optional pinned CPU runtime missing")
        result = evaluate_cpu({"version": "fixture", "weights": [2, -1], "bias": 1},
                              [{"input": [3, 2], "expected": 5}, {"input": [0, 0], "expected": 1}])
        self.assertEqual(result["predictions"], [5.0, 1.0])
        self.assertEqual(result["reference_comparison"], "PASS")
        self.assertEqual(result["runtime_mean_absolute_error"], 0)
        self.assertFalse(result["deployment_authority"])

    def test_invalid_input_rejected_before_execution(self):
        with self.assertRaises(ValueError):
            evaluate_cpu({"version": "fixture", "weights": [1], "bias": 0},
                         [{"input": [float("nan")], "expected": 0}])

if __name__ == "__main__":
    unittest.main()
