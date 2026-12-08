"""Reproducible, bounded evaluation of declarative linear CPU fixtures."""
import math
import platform
from .inference_runtime import evaluate_cpu
from .virtual_mobility import digest, evaluate_model


def evaluate_repeated(model, samples, *, repeats, max_mean_absolute_error):
    if type(repeats) is not int or not 2 <= repeats <= 16:
        raise ValueError("repeat count outside selected budget")
    if (type(max_mean_absolute_error) not in (int, float)
            or not 0 <= max_mean_absolute_error <= 10**14 or not math.isfinite(max_mean_absolute_error)):
        raise ValueError("invalid caller quality threshold")
    reference = evaluate_model(model, samples)
    results = [evaluate_cpu(model, samples) for _ in range(repeats)]
    predictions = [digest(r["predictions"]) for r in results]
    reproducible = len(set(predictions)) == 1
    correspondence = all(r["reference_comparison"] == "PASS" and
                         r["model_sha256"] == reference["model_sha256"] and
                         r["samples_sha256"] == reference["samples_sha256"] for r in results)
    quality = (reference["mean_absolute_error"] <= max_mean_absolute_error and
               all(r["runtime_mean_absolute_error"] <= max_mean_absolute_error for r in results))
    report = {"schema": "zarc.inference-evaluation.v1", "model_sha256": reference["model_sha256"],
              "samples_sha256": reference["samples_sha256"], "sample_count": reference["sample_count"],
              "runtime": results[0]["runtime"], "runtime_version": results[0]["runtime_version"],
              "device": results[0]["device"], "python_version": platform.python_version(),
              "machine": platform.machine(), "repeat_count": repeats, "prediction_sha256": predictions,
              "reference_mean_absolute_error": reference["mean_absolute_error"],
              "runtime_mean_absolute_errors": [r["runtime_mean_absolute_error"] for r in results],
              "caller_max_mean_absolute_error": max_mean_absolute_error,
              "repeatability": "PASS" if reproducible else "FAIL",
              "reference_comparison": "PASS" if correspondence else "FAIL",
              "caller_quality_check": "PASS" if quality else "FAIL",
              "fixture_result": "PASS" if reproducible and correspondence and quality else "HOLD",
              "human_review": "NOT RUN", "cross_platform_reproducibility": "NOT RUN",
              "deployment_authority": False, "acceptance": "NOT RUN"}
    return {"report": report, "sha256": digest(report)}
