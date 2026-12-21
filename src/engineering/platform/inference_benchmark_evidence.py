"""Host-measured benchmark evidence for the declared linear fixture; never a formal result."""
# SPDX-License-Identifier: Apache-2.0
import math
import time
import tracemalloc

from .inference_input_quality import digest, identity, numeric
from .virtual_mobility import evaluate_model

SCHEMA = "zarc.inference-benchmark-evidence/1"
WORKLOAD_SCHEMA = "zarc.benchmark-workload/1"
PROVIDER_SCHEMA = "zarc.benchmark-provider/1"
HARDWARE_SCHEMA = "zarc.benchmark-hardware/1"
MIN_REPEATS = 2
MAX_REPEATS = 16


def _text(value):
    return isinstance(value, str) and 0 < len(value) <= 80


def benchmark_evidence(model, samples, *, workload, provider, hardware, repeats):
    """Report accuracy, latency, peak memory and energy per inference on one host.

    Latency and peak memory are measured on the caller's host with the standard
    timing and allocation tracers; energy per inference is not measured here and is
    reported as such rather than estimated. The workload, provider and hardware
    identities are caller-declared and must be independently approved. No formal
    benchmark result is claimed and no target measurement is inferred.
    """
    if not isinstance(workload, dict) or set(workload) != {
            "schema", "workload_ref", "samples_sha256", "representative",
            "mlperf_tiny_applicable", "submission_rules_met"}:
        raise ValueError("invalid benchmark workload fields")
    if (workload["schema"] != WORKLOAD_SCHEMA or not identity(workload["workload_ref"])
            or not digest(workload["samples_sha256"]) or type(workload["representative"]) is not bool
            or type(workload["mlperf_tiny_applicable"]) is not bool
            or type(workload["submission_rules_met"]) is not bool):
        raise ValueError("invalid benchmark workload allocation")
    if not isinstance(provider, dict) or set(provider) != {
            "schema", "provider_ref", "runtime", "runtime_version", "device"}:
        raise ValueError("invalid benchmark provider fields")
    if (provider["schema"] != PROVIDER_SCHEMA or not identity(provider["provider_ref"])
            or not _text(provider["runtime"]) or not _text(provider["runtime_version"])
            or not _text(provider["device"])):
        raise ValueError("invalid benchmark provider allocation")
    if not isinstance(hardware, dict) or set(hardware) != {
            "schema", "hardware_ref", "target", "machine"}:
        raise ValueError("invalid benchmark hardware fields")
    if (hardware["schema"] != HARDWARE_SCHEMA or not identity(hardware["hardware_ref"])
            or not identity(hardware["target"]) or not _text(hardware["machine"])):
        raise ValueError("invalid benchmark hardware allocation")
    if type(repeats) is not int or not MIN_REPEATS <= repeats <= MAX_REPEATS:
        raise ValueError("repeat count outside the declared benchmark budget")
    reference = evaluate_model(model, samples)
    if reference["samples_sha256"] != workload["samples_sha256"]:
        raise ValueError("benchmark workload is not bound to the pinned sample set")
    latencies, peaks, errors = [], [], []
    for _ in range(repeats):
        tracemalloc.start()
        started = time.perf_counter_ns()
        measured = evaluate_model(model, samples)
        latencies.append(time.perf_counter_ns() - started)
        peaks.append(tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
        errors.append(measured["mean_absolute_error"])
    mean_latency = math.fsum(latencies) / len(latencies)
    variance = math.fsum((value - mean_latency) ** 2 for value in latencies) / len(latencies)
    mean_error = math.fsum(errors) / len(errors)
    if not all(numeric(value) and value >= 0 for value in latencies + peaks + errors):
        raise ValueError("invalid benchmark measurement")
    return {"schema": SCHEMA, "workload_ref": workload["workload_ref"],
            "provider_ref": provider["provider_ref"], "hardware_ref": hardware["hardware_ref"],
            "model_sha256": reference["model_sha256"], "samples_sha256": reference["samples_sha256"],
            "sample_count": reference["sample_count"], "repeat_count": repeats,
            "runtime": provider["runtime"], "runtime_version": provider["runtime_version"],
            "device": provider["device"], "target": hardware["target"], "machine": hardware["machine"],
            "accuracy_mean_absolute_error": mean_error,
            "reference_mean_absolute_error": reference["mean_absolute_error"],
            "latency_ns": {"mean": mean_latency, "min": min(latencies), "max": max(latencies),
                           "variance": variance, "samples": latencies},
            "peak_memory_bytes": {"max": max(peaks), "samples": peaks},
            "energy_per_inference_millijoules": "NOT MEASURED",
            "measurement_scope": "HOST_PROXY", "representative_workload": workload["representative"],
            "mlperf_tiny_applicable": workload["mlperf_tiny_applicable"],
            "mlperf_tiny_result": "NOT APPLICABLE" if not workload["mlperf_tiny_applicable"]
            else "NOT SUBMITTED",
            "submission_rules_met": workload["submission_rules_met"],
            "formal_benchmark_claim": False, "target_measurement": "NOT RUN",
            "independent_reproduction": "NOT RUN", "human_review": "NOT RUN",
            "deployment_authority": False, "acceptance": "NOT RUN"}
