# SPDX-License-Identifier: Apache-2.0
"""Observe selected Linux host cores, current thread and thermal sensors.

No ECU, remote process, scheduler control or physical calibration authority.
All observations cover a single trusted synchronous host invocation.
"""
import re
import sys
import time
from pathlib import Path

from engineering.local_exchange.serialization import sha256_object

PROC_STAT = Path("/proc/stat")
THERMAL_ROOT = Path("/sys/class/thermal")
CPU_FIELDS = ("user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal")
MAX_SAFE = (1 << 53) - 1
MAX_CLOCK_NS = (1 << 64) - 1


def _uint(v):
    return type(v) is int and 0 <= v <= MAX_SAFE


def _selection(values, limit, maximum):
    if (type(values) not in (tuple, list) or len(values) > limit
            or any(not _uint(v) or v > maximum for v in values)
            or len(set(values)) != len(values)):
        raise ValueError("invalid explicit host observation allocation")
    return tuple(sorted(values))


def _cpu_snapshot(cores):
    with PROC_STAT.open("rb") as stream:
        raw = stream.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("host CPU counter inventory exceeds limit")
    rows = {}
    selected = set(cores)
    for line in raw.splitlines():
        fields = line.split()
        if not fields or not re.fullmatch(rb"cpu[0-9]{1,6}", fields[0]):
            continue
        core = int(fields[0][3:])
        if core not in selected:
            continue
        if core in rows or len(fields) < 9 or any(
                not re.fullmatch(rb"[0-9]{1,16}", v) for v in fields[1:9]):
            raise ValueError("invalid host CPU counter line")
        counters = dict(zip(CPU_FIELDS, map(int, fields[1:9])))
        if not all(_uint(v) for v in counters.values()):
            raise ValueError("unsafe host CPU counter")
        rows[core] = counters
    return rows


def _cpu_delta(before, after):
    if before is None or after is None:
        raise ValueError("selected core missing at sampling boundary")
    values = {k: after[k] - before[k] for k in CPU_FIELDS}
    if min(values.values()) < 0:
        raise ValueError("counter decreased; continuity not established")
    total = sum(values.values())
    if not 0 < total <= MAX_SAFE:
        raise ValueError("no elapsed accounting ticks or unsafe total")
    # Guest time is already included in user/nice. Steal is not execution.
    active = sum(values[k] for k in ("user", "nice", "system", "irq", "softirq"))
    return {"ticks": values, "total_ticks": total, "active_ticks": active}


def _small_text(path):
    with path.open("rb") as stream:
        raw = stream.read(129)
    if len(raw) > 128:
        raise ValueError("invalid thermal sensor field")
    return raw.decode("ascii").strip()


def _thermal_snapshot(zone):
    folder = THERMAL_ROOT / ("thermal_zone%d" % zone)
    first = _small_text(folder / "type")
    raw = _small_text(folder / "temp")
    last = _small_text(folder / "type")
    if (first != last or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", first)
            or not re.fullmatch(r"-?[0-9]{1,7}", raw)):
        raise ValueError("invalid or changed thermal sensor identity")
    value = int(raw)
    if not -273150 <= value <= 1000000:
        raise ValueError("thermal sensor value outside supported range")
    return {"type": first, "temperature_millicelsius": value}


def _capture(call, *args):
    try:
        return call(*args), None
    except (OSError, ValueError, RuntimeError) as exc:
        return None, str(exc)[:160] if type(exc) is ValueError else type(exc).__name__


def measure_host_processors(workload, *, cores=(), thermal_zones=(), workload_id,
                            source_commit, configuration_sha256):
    """Measure whole selected host cores and only the calling thread.

    Linux /proc/stat counters include all workloads on a core. Two point
    samples cannot prove hotplug/reset absence. Thermal values are driver
    readings, not maxima or calibrated temperatures. Current-thread and
    process CPU clocks include measurement overhead; no per-task ECU claim.
    """
    cores = _selection(cores, 64, 4095)
    zones = _selection(thermal_zones, 16, 4095)
    if not callable(workload):
        raise ValueError("trusted callable workload required")
    if not isinstance(workload_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", workload_id):
        raise ValueError("invalid workload identity")
    for value, size in ((source_commit, 40), (configuration_sha256, 64)):
        if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{%d}" % size, value):
            raise ValueError("invalid declared revision")
    linux = sys.platform == "linux"

    def snapshot():
        begin = time.monotonic_ns()
        cpus, reason = (_capture(_cpu_snapshot, cores) if linux else (None, "unsupported platform")) if cores else ({}, None)
        thermals = {zone: (_capture(_thermal_snapshot, zone) if linux else (None, "unsupported platform"))
                    for zone in zones}
        end = time.monotonic_ns()
        return begin, end, cpus, reason, thermals

    before = snapshot()
    start = time.monotonic_ns()
    process_start = time.process_time_ns()
    thread_clock = getattr(time, "thread_time_ns", None)
    thread_start = thread_clock() if thread_clock else None
    error = None
    try:
        workload()
    except Exception as exc:
        error = type(exc).__name__
    thread_end = thread_clock() if thread_clock else None
    process_end = time.process_time_ns()
    stop = time.monotonic_ns()
    after = snapshot()
    clocks = [before[0], before[1], start, stop, after[0], after[1]]
    clock_valid = (all(type(v) is int and 0 <= v <= MAX_CLOCK_NS for v in clocks)
                   and clocks == sorted(clocks))
    clock_reason = None if clock_valid else "invalid or discontinuous host monotonic clock"
    # Absolute nanoseconds are decimal strings in schema v2, so JavaScript
    # consumers can parse exact values with BigInt even beyond 2**53 - 1.
    windows = [str(v) for v in clocks] if clock_valid else [None] * 6
    process_ns = process_end - process_start
    thread_ns = None if thread_start is None else thread_end - thread_start
    process_valid = _uint(process_ns)
    thread_valid = thread_ns is not None and _uint(thread_ns)
    cpus = []
    for core in cores:
        a = (before[2] or {}).get(core)
        b = (after[2] or {}).get(core)
        delta, reason = None, clock_reason or before[3] or after[3]
        if reason is None:
            delta, reason = _capture(_cpu_delta, a, b)
        cpus.append({"core": core, "before": a, "after": b, "delta": delta,
                     "status": "OBSERVED" if delta is not None else "UNAVAILABLE", "reason": reason})
    thermals = []
    for zone in zones:
        a, e1 = before[4][zone]
        b, e2 = after[4][zone]
        reason = clock_reason or e1 or e2
        if a is not None and b is not None and a["type"] != b["type"]:
            reason = "thermal sensor type changed"
        thermals.append({"zone": zone, "before": a, "after": b,
                         "status": "OBSERVED" if reason is None else "UNAVAILABLE", "reason": reason})
    record = {
        "schema": "zarc.host-processor-observations/2",
        "scope": "HOST_ONLY",
        "workload_id": workload_id,
        "declared_source_commit": source_commit,
        "declared_configuration_sha256": configuration_sha256,
        "workload_result": "FAILED" if error else "COMPLETED",
        "workload_error": error,
        "clock": "HOST_MONOTONIC_NS",
        "clock_encoding": "UINT64_DECIMAL_STRING",
        "clock_status": "OBSERVED" if clock_valid else "UNAVAILABLE",
        "clock_reason": clock_reason,
        "before_window_ns": windows[:2],
        "workload_window_ns": windows[2:4],
        "after_window_ns": windows[4:],
        "process_cpu_ns": process_ns if process_valid else None,
        "process_cpu_reason": None if process_valid else "invalid or discontinuous process CPU clock",
        "calling_thread_cpu_ns": thread_ns if thread_valid else None,
        "calling_thread_cpu_reason": (None if thread_valid else "thread clock unavailable" if thread_ns is None
                                      else "invalid or discontinuous thread CPU clock"),
        "cores": cpus,
        "thermal_zones": thermals,
        "core_scope": "WHOLE_HOST_CORE_ACCOUNTING",
        "thermal_scope": "TWO_DRIVER_POINT_SAMPLES",
        "calibration": "NOT VERIFIED",
        "counter_continuity": "NOT VERIFIED",
        "target_attribution": "NOT AVAILABLE",
        "acceptance": "NOT RUN",
    }
    return {"record": record, "record_sha256": sha256_object(record)}
