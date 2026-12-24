# SPDX-License-Identifier: Apache-2.0
import os
import platform
import unittest
from unittest.mock import patch

from engineering.platform.inference_provider import (
    AdvisoryProvider, FAILURE_CLASSES, admit_model, _worker)
from engineering.platform.virtual_mobility import digest


def limits(**changes):
    record = {"schema": "zarc.accelerator-limits/1", "max_concurrent_jobs": 1,
              "buffer_budget_bytes": 4096, "completion_timeout_ms": 10000}
    return {**record, **changes}


class InferenceProviderTests(unittest.TestCase):
    def setUp(self):
        self.model = {"version": "fixture-1", "weights": [2, 3], "bias": 1}
        self.samples = [{"input": [1, 2], "expected": 9}]
        self.manifest = {"schema": "zarc.linear-model-admission/1", "model_id": "linear",
                         "model_version": "fixture-1", "model_sha256": digest(self.model),
                         "input_width": 2, "input_schema": "linear-vector/1",
                         "output_schema": "linear-scalar/1", "preprocessing": "identity/1",
                         "precision": "float64", "runtime": "python-reference",
                         "runtime_version": platform.python_version(), "provenance_sha256": "a"*64}
        self.provider = AdvisoryProvider()

    def start(self):
        return self.provider.start(self.model, self.manifest,
                                   expected_manifest_sha256=digest(self.manifest),
                                   limits=limits())

    def evaluate(self, **changes):
        args = dict(expected_samples_sha256=digest(self.samples), timeout_ms=10000, validity_ms=10000)
        return self.provider.evaluate(self.samples, **{**args, **changes})

    def test_declared_limits_admission_and_enforcement(self):
        for bad in ({"schema": "zarc.accelerator-limits/2"}, {"max_concurrent_jobs": 2},
                    {"max_concurrent_jobs": 0}, {"buffer_budget_bytes": 0},
                    {"buffer_budget_bytes": 65537}, {"completion_timeout_ms": 0},
                    {"completion_timeout_ms": 60001}, {"buffer_budget_bytes": "4096"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.provider.start(self.model, self.manifest,
                                    expected_manifest_sha256=digest(self.manifest),
                                    limits=limits(**bad))
        with self.assertRaises(TypeError):
            self.provider.start(self.model, self.manifest,
                                expected_manifest_sha256=digest(self.manifest))

    def test_buffer_budget_and_completion_cap_refusals(self):
        self.start()
        self.provider.stop()
        self.provider.start(self.model, self.manifest,
                            expected_manifest_sha256=digest(self.manifest),
                            limits=limits(buffer_budget_bytes=1))
        self.assertEqual(self.evaluate()["reason"], "BUFFER_BUDGET_EXCEEDED")
        self.provider.stop()
        self.provider.start(self.model, self.manifest,
                            expected_manifest_sha256=digest(self.manifest),
                            limits=limits(completion_timeout_ms=100))
        with self.assertRaisesRegex(ValueError, "completion timeout"):
            self.evaluate(timeout_ms=10000)

    def test_reset_reports_defined_outcome_and_withdraws_provider(self):
        self.start()
        self.assertEqual(self.evaluate()["decision"], "ADVISORY_EVALUATION")
        result = self.provider.reset()
        self.assertEqual(result["decision"], "RESET")
        self.assertEqual(result["reset_count"], 1)
        self.assertFalse(result["execution_authority"])
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(self.provider.observe()["reason"], "PROVIDER_UNAVAILABLE")
        self.assertEqual(self.evaluate()["reason"], "PROVIDER_UNAVAILABLE")
        self.assertEqual(self.provider.reset()["reset_count"], 2)
        self.assertEqual(self.start(), 2)
        self.assertEqual(self.provider.observe()["reason"], "NO_CURRENT_OUTPUT")

    def test_artifact_admission_refuses_incompatible_metadata(self):
        for changes in ({"input_width": 3}, {"precision": "float32"}, {"runtime_version": "wrong"},
                        {"model_sha256": "b"*64}, {"preprocessing": "other"},
                        {"model_version": "wrong"}, {"runtime": "unknown"}):
            manifest = {**self.manifest, **changes}
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                admit_model(self.model, manifest, expected_manifest_sha256=digest(manifest))
        with self.assertRaisesRegex(ValueError, "manifest digest"):
            admit_model(self.model, self.manifest, expected_manifest_sha256="b"*64)

    def test_real_reference_worker_and_restart(self):
        self.assertEqual(self.provider.observe()["reason"], "PROVIDER_UNAVAILABLE")
        first = self.start()
        with self.assertRaises(ValueError):
            self.start()
        result = self.evaluate()
        self.assertEqual(result["decision"], "ADVISORY_EVALUATION")
        self.assertEqual(result["evaluation"]["mean_absolute_error"], 0)
        self.assertEqual(result["provider_epoch"], first)
        self.assertFalse(result["execution_authority"])
        result["evaluation"]["mean_absolute_error"] = 99
        self.assertEqual(self.provider.observe()["evaluation"]["mean_absolute_error"], 0)
        self.provider.stop()
        self.assertEqual(self.provider.observe()["reason"], "PROVIDER_UNAVAILABLE")
        self.assertEqual(self.start(), first + 1)
        self.assertEqual(self.provider.observe()["reason"], "NO_CURRENT_OUTPUT")

    def test_refusal_clears_previous_result(self):
        self.start()
        self.assertEqual(self.evaluate()["decision"], "ADVISORY_EVALUATION")
        with patch("engineering.platform.inference_provider._execute", return_value=("TIMEOUT", None)):
            self.assertEqual(self.evaluate()["reason"], "TIMEOUT")
        self.assertEqual(self.provider.observe()["reason"], "NO_CURRENT_OUTPUT")
        with patch("engineering.platform.inference_provider._execute", return_value=("COMPLETED", {})):
            self.assertEqual(self.evaluate()["reason"], "PROVIDER_OUTPUT_MISMATCH")
        with self.assertRaisesRegex(ValueError, "sample identity"):
            self.evaluate(expected_samples_sha256="b"*64)
        self.assertEqual(self.provider.observe()["reason"], "NO_CURRENT_OUTPUT")

    def test_cuda_admission_and_no_cpu_substitution(self):
        self.manifest.update(runtime="pytorch-cuda", runtime_version="2.10.0+cu128")
        self.start()
        report={"model_sha256":digest(self.model),"samples_sha256":digest(self.samples),
                "runtime_version":"2.10.0+cu128","runtime":"PyTorch",
                "reference_comparison":"PASS","device":"cpu"}
        with patch("engineering.platform.inference_provider._execute", return_value=("COMPLETED",report)):
            self.assertEqual(self.evaluate()["reason"],"PROVIDER_OUTPUT_MISMATCH")
        with patch("engineering.platform.inference_provider._execute", return_value=("PROVIDER_FAILED",None)):
            self.assertEqual(self.evaluate()["reason"],"PROVIDER_FAILED")
        self.assertEqual(self.provider.observe()["reason"],"NO_CURRENT_OUTPUT")
        bad={**self.manifest,"runtime_version":"2.13.0+cpu"}
        with self.assertRaises(ValueError):
            admit_model(self.model,bad,expected_manifest_sha256=digest(bad))

    def test_real_cuda_worker_when_explicitly_allocated(self):
        version=os.environ.get("ZARC_CUDA_RUNTIME_VERSION")
        if not version:
            self.skipTest("No explicit pinned CUDA execution profile")
        self.manifest.update(runtime="pytorch-cuda",runtime_version=version)
        self.start()
        report=self.evaluate(timeout_ms=60000)
        self.assertEqual(report["decision"],"ADVISORY_EVALUATION",report)
        self.assertEqual(report["evaluation"]["device"],"cuda:0")
        self.assertEqual(report["evaluation"]["reference_comparison"],"PASS")
        self.assertAlmostEqual(report["evaluation"]["predictions"][0],9.0)
        self.assertFalse(report["execution_authority"])
        self.provider.stop()
        self.assertEqual(self.provider.observe()["reason"],"PROVIDER_UNAVAILABLE")

    def test_expired_output_withdrawn_and_busy_refusal(self):
        self.start()
        result = self.evaluate()
        with patch("engineering.platform.inference_provider.time.monotonic_ns",
                   return_value=result["valid_until_monotonic_ns"]):
            self.assertEqual(self.provider.observe()["reason"], "EXPIRED")
        self.assertEqual(self.provider.observe()["reason"], "NO_CURRENT_OUTPUT")
        self.provider._lock.acquire()
        try:
            self.assertEqual(self.evaluate()["reason"], "BUSY")
            with self.assertRaisesRegex(ValueError, "busy"):
                self.provider.stop()
        finally:
            self.provider._lock.release()

class WorkerCauseTests(unittest.TestCase):
    """The child handler must carry the caught exception out, not collapse it to None."""
    samples = [{"input": [1, 2], "expected": 9}]

    class StubConnection:
        def __init__(self):
            self.sent = []
            self.closed = False

        def send(self, payload):
            self.sent.append(payload)

        def close(self):
            self.closed = True

    def test_two_injected_failures_are_distinguishable(self):
        rejected = self.StubConnection()
        _worker(rejected, "python-reference",
                {"version": "fixture-1", "weights": [], "bias": 1}, self.samples, "0")
        unavailable = self.StubConnection()
        with patch("engineering.platform.inference_runtime.evaluate_cpu",
                   side_effect=ImportError("No module named 'torch'")):
            _worker(unavailable, "pytorch-cpu",
                    {"version": "fixture-1", "weights": [2], "bias": 1}, self.samples, "2.13.0+cpu")
        self.assertEqual([call[0] for call in (rejected.sent[0], unavailable.sent[0])],
                         ["PROVIDER_FAILED", "PROVIDER_FAILED"])
        shape, import_failure = rejected.sent[0][1], unavailable.sent[0][1]
        self.assertEqual(
            (shape["classification"], shape["exception_type"]),
            ("evaluation-rejected", "ValueError"))
        self.assertEqual(
            (import_failure["classification"], import_failure["exception_type"]),
            ("runtime-import-failed", "ImportError"))
        self.assertNotEqual(shape, import_failure)
        for record in (shape, import_failure):
            self.assertIn(record["classification"], FAILURE_CLASSES)
            self.assertTrue(record["message"])
            self.assertLessEqual(len(record["message"]), 256)
            self.assertEqual(set(record), {"classification", "exception_type", "message"})
        self.assertTrue(rejected.closed and unavailable.closed)

    def test_refusal_carries_the_reported_cause(self):
        model = {"version": "fixture-1", "weights": [2, 3], "bias": 1}
        manifest = {"schema": "zarc.linear-model-admission/1", "model_id": "linear",
                    "model_version": "fixture-1", "model_sha256": digest(model),
                    "input_width": 2, "input_schema": "linear-vector/1",
                    "output_schema": "linear-scalar/1", "preprocessing": "identity/1",
                    "precision": "float64", "runtime": "python-reference",
                    "runtime_version": platform.python_version(), "provenance_sha256": "a" * 64}
        provider = AdvisoryProvider()
        provider.start(model, manifest, expected_manifest_sha256=digest(manifest), limits=limits())
        cause = {"classification": "memory-exhausted", "exception_type": "MemoryError",
                 "message": "CUDA out of memory"}
        with patch("engineering.platform.inference_provider._execute",
                   return_value=("PROVIDER_FAILED", cause)):
            refusal = provider.evaluate(self.samples,
                                        expected_samples_sha256=digest(self.samples),
                                        timeout_ms=10000, validity_ms=10000)
        self.assertEqual(refusal["reason"], "PROVIDER_FAILED")
        self.assertEqual(refusal["provider_failure"], cause)
        self.assertFalse(refusal["execution_authority"])
        self.assertEqual(refusal["acceptance"], "NOT RUN")
        # A cause-less transport failure keeps the previous refusal shape.
        with patch("engineering.platform.inference_provider._execute",
                   return_value=("PROVIDER_FAILED", None)):
            self.assertEqual(provider.evaluate(self.samples,
                                               expected_samples_sha256=digest(self.samples),
                                               timeout_ms=10000, validity_ms=10000),
                             {"decision": "UNAVAILABLE", "reason": "PROVIDER_FAILED",
                              "execution_authority": False, "acceptance": "NOT RUN"})


if __name__ == "__main__":
    unittest.main()
