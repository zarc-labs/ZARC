# SPDX-License-Identifier: MIT
"""Fixed host reference campaign; no accelerator, vehicle, or deployment authority."""
import hashlib
import json
import platform
import resource
import statistics
import time
from pathlib import Path

from engineering.platform import virtual_mobility as reference

MODEL = {"version": "rk3588-benign-linear/1", "weights": [2, -1], "bias": 1}
SAMPLES = [{"input": [2, 3], "expected": 2}, {"input": [0, 1], "expected": 0},
           {"input": [-2, -3], "expected": 0}, {"input": [3, 0], "expected": 7}]
MODEL_PIN = "93d5809fda010929e471c3f896a3978abbbba8f047804f493212631e7b49ffd1"
SAMPLES_PIN = "5bf5cfccd995a852f63d88fe3c2fa1e1c98eedf462dfbc53d360c95fb42ea238"
WARMUP = 16
COUNT = 100
# Exact small integer arithmetic: zero error for this declared workload only.
ERROR_LIMIT = 0


def require(ok, message):
    if not ok:
        raise ValueError(message)


def evaluate(index):
    row = SAMPLES[index % len(SAMPLES)]
    result = reference.evaluate_model(MODEL, [row])
    require(result["model_sha256"] == MODEL_PIN and
            result["samples_sha256"] == reference.digest([row]) and
            result["sample_count"] == 1 and
            result["mean_absolute_error"] == ERROR_LIMIT and
            result["deployment_authority"] is False, "reference mismatch")
    return result["mean_absolute_error"]


def run():
    require(platform.system() == "Linux", "selected Linux host required")
    require(reference.digest(MODEL) == MODEL_PIN and reference.digest(SAMPLES) == SAMPLES_PIN,
            "fixture digest mismatch")
    for index in range(WARMUP):
        evaluate(index)
    rows = []
    for index in range(COUNT):
        start = time.perf_counter_ns()
        error = evaluate(index)
        elapsed = time.perf_counter_ns() - start
        require(elapsed >= 0, "monotonic clock regression")
        rows.append({"index": index, "sample_index": index % len(SAMPLES),
                     "elapsed_ns": elapsed, "absolute_error": error})
    durations = sorted(row["elapsed_ns"] for row in rows)
    # Nearest-rank percentiles. Include complete evaluation and checks.
    return {"schema": "zarc.rk3588-host-reference-candidate/1",
            "scope": "PYTHON_LINEAR_REFERENCE_HOST_ONLY",
            "model_sha256": MODEL_PIN, "corpus_sha256": SAMPLES_PIN,
            "model": MODEL, "corpus": SAMPLES, "preprocessing": "identity/1",
            "precision": "python-math-fsum", "runtime": platform.python_version(),
            "host": {"system": platform.system(), "release": platform.release(),
                     "machine": platform.machine()},
            "source_sha256": hashlib.sha256(Path(reference.__file__).read_bytes()).hexdigest(),
            "warmup_count": WARMUP, "measured_count": COUNT,
            "latency": {"scope": "evaluator including validation", "unit": "ns",
                        "p50": durations[49], "p95": durations[94], "max": durations[-1]},
            "process_peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
            "rss_scope": "WHOLE_PROCESS_PEAK", "fixture_storage_bytes": 181,
            "error_limit": ERROR_LIMIT, "rows": rows,
            "host_reference_result": "PASS_SCOPED", "deadline": "NOT ALLOCATED",
            "energy": "NOT RUN", "physical_rk3588": "NOT RUN",
            "tflite": "NOT RUN", "teflon_rocket": "NOT RUN", "rknn": "NOT RUN",
            "delegation": "NOT RUN", "provider_fault_campaign": "NOT RUN",
            "deployment_authority": False, "acceptance": "NOT RUN"}


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
