# SPDX-License-Identifier: Apache-2.0
"""Actual current-process host measurements, separate from ECU evidence."""
import hashlib
import json
import platform
import re
import sys
import time
import tracemalloc


MAX_SAMPLES = 10000


def _storage_counters():
    """Linux process-accounted storage bytes, not logical application I/O."""
    if sys.platform != "linux":
        return None
    try:
        with open("/proc/self/io", encoding="ascii") as stream:
            fields = dict(line.strip().split(": ", 1) for line in stream)
        counters = {key: int(fields[key]) for key in ("read_bytes", "write_bytes")}
        return counters if all(value >= 0 for value in counters.values()) else None
    except (OSError, ValueError, KeyError):
        return None


def _resident_peak():
    """Linux ru_maxrss is a lifetime peak in KiB, not workload-only memory."""
    if sys.platform != "linux":
        return None
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    except (ImportError, OSError):
        return None


def measure_host_workload(workload, *, samples, deadline_ns, workload_id,
                          source_commit, configuration_sha256):
    """Measure a trusted, synchronous local workload in a dedicated host process.

    No subprocess execution, preemption, physical clock, or target qualification.
    Callbacks must return. Process counters include instrumentation and other
    process threads; use a dedicated process for reproducibility.
    """
    if not callable(workload):
        raise ValueError("trusted callable workload required")
    if type(samples) is not int or not 1 <= samples <= MAX_SAMPLES:
        raise ValueError("invalid sample count")
    if type(deadline_ns) is not int or not 1 <= deadline_ns <= 2**63 - 1:
        raise ValueError("invalid candidate deadline")
    if not isinstance(workload_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", workload_id):
        raise ValueError("invalid workload identity")
    for value, size in ((source_commit, 40), (configuration_sha256, 64)):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{%d}" % size, value):
            raise ValueError("invalid declared source or configuration identity")
    if tracemalloc.is_tracing():
        raise ValueError("exclusive allocation tracing required")
    storage_before = _storage_counters()
    rows = []
    tracemalloc.start()
    try:
        wall_start = time.perf_counter_ns()
        cpu_start = time.process_time_ns()
        for index in range(samples):
            start = time.perf_counter_ns()
            error = None
            try:
                workload(index)
            except Exception as exc:
                error = type(exc).__name__
            end = time.perf_counter_ns()
            rows.append({"index": index, "release_ns": start - wall_start,
                         "completion_ns": end - wall_start,
                         "elapsed_ns": end - start,
                         "deadline_missed": end - start > deadline_ns,
                         "outcome": "FAILED" if error else "COMPLETED",
                         "error_type": error})
            if error:
                break
        cpu_ns = time.process_time_ns() - cpu_start
        wall_ns = time.perf_counter_ns() - wall_start
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    storage_after = _storage_counters()
    storage = None
    if storage_before is not None and storage_after is not None:
        deltas = {key: storage_after[key] - storage_before[key] for key in storage_before}
        if all(value >= 0 for value in deltas.values()):
            storage = deltas
    resident = _resident_peak()
    misses = sum(row["deadline_missed"] for row in rows)
    failed = sum(row["outcome"] == "FAILED" for row in rows)
    report = {
        "schema": "zarc.host-resource-measurement/1",
        "scope": "CURRENT_HOST_PROCESS",
        "workload_id": workload_id,
        "declared_source_commit": source_commit,
        "declared_configuration_sha256": configuration_sha256,
        "source_identity_verification": "CALLER_DECLARED",
        "python_version": platform.python_version(),
        "machine": platform.machine(),
        "system": platform.system(),
        "monotonic_clock_resolution_seconds": time.get_clock_info("perf_counter").resolution,
        "process_clock_resolution_seconds": time.get_clock_info("process_time").resolution,
        "requested_samples": samples, "recorded_samples": len(rows),
        "completed_samples": len(rows) - failed, "failed_samples": failed,
        "unexecuted_samples": samples - len(rows),
        "candidate_deadline_ns": deadline_ns, "deadline_misses": misses,
        "max_elapsed_ns": max(row["elapsed_ns"] for row in rows),
        "wall_elapsed_ns": wall_ns, "process_cpu_ns": cpu_ns,
        "peak_traced_python_bytes": peak, "process_lifetime_peak_rss_bytes": resident,
        "process_storage_delta_bytes": storage, "samples": rows,
        "host_result": "HOLD" if failed or misses else "PASS",
        "unavailable": {"network": "no allocated process network instrumentation",
                        "power": "no allocated power instrument",
                        "queue_occupancy": "no allocated queue sampler",
                        "ecu_memory": "host memory is not target memory",
                        "update_status": "no update campaign measured",
                        "physical_timing_uncertainty": "no calibrated physical instrument",
                        **({"process_storage": "platform counters unavailable"} if storage is None else {}),
                        **({"process_rss": "platform counter unavailable"} if resident is None else {})},
        "limitations": ["Timing includes host scheduling and measurement overhead.",
                        "Python allocation peak excludes native allocations.",
                        "Process CPU and storage counters include all threads.",
                        "RSS is the lifetime peak, not incremental workload memory."],
        "acceptance": "NOT RUN",
    }
    encoded = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return {"record": report, "record_sha256": hashlib.sha256(encoded).hexdigest()}


def export_host_workload_evidence(envelope):
    """Preserve the producer's exact canonical record bytes for offline tools.

    Python and JavaScript can format floating-point clock resolutions
    differently. The portable envelope carries the original hashed text,
    not a recomputed cross-language serialization. The digest is integrity
    evidence only: an independent pin and source review remain necessary.
    """
    if (type(envelope) is not dict or set(envelope) != {"record", "record_sha256"}
            or type(envelope["record"]) is not dict
            or envelope["record"].get("schema") != "zarc.host-resource-measurement/1"
            or envelope["record"].get("scope") != "CURRENT_HOST_PROCESS"
            or envelope["record"].get("acceptance") != "NOT RUN"):
        raise ValueError("invalid host workload evidence")
    record_json = json.dumps(envelope["record"], sort_keys=True, separators=(",", ":"),
                             allow_nan=False)
    encoded = record_json.encode("utf-8")
    if len(encoded) > 2 * 1024 * 1024:
        raise ValueError("host workload evidence exceeds portable limit")
    pin = hashlib.sha256(encoded).hexdigest()
    if pin != envelope["record_sha256"]:
        raise ValueError("host workload record digest mismatch")
    return {"schema": "zarc.host-resource-evidence/1", "record_json": record_json,
            "record_sha256": pin}
