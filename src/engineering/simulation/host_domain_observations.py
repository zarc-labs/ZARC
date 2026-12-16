# SPDX-License-Identifier: Apache-2.0
"""Read Linux interface and power-domain counters around a local workload."""
import re
import sys
import time
from pathlib import Path

from engineering.local_exchange.serialization import sha256_object

NETWORK_ROOT = Path("/sys/class/net")
POWER_ROOT = Path("/sys/class/powercap")
MAX_COUNTER = (1 << 64) - 1
NETWORK_FIELDS = ("rx_bytes", "tx_bytes", "rx_packets", "tx_packets",
                  "rx_dropped", "tx_dropped", "rx_errors", "tx_errors")


def _uint_file(path):
    with path.open("rb") as stream:
        raw = stream.read(65)
    if len(raw) > 64 or not re.fullmatch(rb"[0-9]+\n?", raw):
        raise ValueError("invalid counter")
    value = int(raw)
    if not 0 <= value <= MAX_COUNTER:
        raise ValueError("counter exceeds supported range")
    return value


def _network_snapshot(root, name):
    folder = root / name
    begin = time.monotonic_ns()
    index = _uint_file(folder / "ifindex")
    counters = {field: _uint_file(folder / "statistics" / field) for field in NETWORK_FIELDS}
    if not index or _uint_file(folder / "ifindex") != index:
        raise ValueError("interface identity changed during sampling")
    return {"begin_ns": begin, "end_ns": time.monotonic_ns(), "ifindex": index,
            "counters": counters}


def _energy_snapshot(root, domain):
    folder = root / domain
    begin = time.monotonic_ns()
    identity = folder.resolve(strict=True)
    maximum = _uint_file(folder / "max_energy_range_uj")
    energy = _uint_file(folder / "energy_uj")
    if not maximum or energy >= maximum or folder.resolve(strict=True) != identity:
        raise ValueError("invalid energy domain sample")
    return {"begin_ns": begin, "end_ns": time.monotonic_ns(),
            "resolved_domain": str(identity), "range_uj": maximum, "energy_uj": energy}


def _capture(call, *args):
    try:
        return call(*args), None
    except (OSError, ValueError, RuntimeError) as exc:
        return None, type(exc).__name__


def _network_delta(before, after):
    if before["ifindex"] != after["ifindex"]:
        raise ValueError("interface identity changed")
    deltas = {key: after["counters"][key] - before["counters"][key] for key in NETWORK_FIELDS}
    if min(deltas.values()) < 0:
        raise ValueError("counter decreased; reset or rollover not distinguishable")
    return deltas


def _energy_delta(before, after, max_power_uw):
    if (before["resolved_domain"] != after["resolved_domain"]
            or before["range_uj"] != after["range_uj"]):
        raise ValueError("energy domain changed")
    # Use the outer sampling window, not just callback elapsed time. The
    # caller-declared maximum must bound possible energy strictly below the
    # counter range to rule out complete unobserved rollovers.
    outer_ns = after["end_ns"] - before["begin_ns"]
    inner_ns = after["begin_ns"] - before["end_ns"]
    if inner_ns <= 0 or outer_ns < inner_ns:
        raise ValueError("sampling clock interval invalid")
    if max_power_uw * outer_ns >= before["range_uj"] * 10**9:
        raise ValueError("energy rollover ambiguity under declared power bound")
    delta = after["energy_uj"] - before["energy_uj"]
    if delta < 0:
        # A reset and a rollover cannot be distinguished by this interface.
        raise ValueError("energy decreased; reset or rollover not distinguishable")
    if delta * 10**9 > max_power_uw * outer_ns:
        raise ValueError("energy exceeds declared power bound")
    return {"energy_delta_uj": delta, "interval_lower_ns": inner_ns,
            "interval_upper_ns": outer_ns,
            "average_power_lower_uw": delta * 10**9 // outer_ns,
            "average_power_upper_uw": (delta * 10**9 + inner_ns - 1) // inner_ns}


def measure_host_domains(workload, *, interface=None, energy_domain=None,
                         maximum_power_uw=None, workload_id, source_commit,
                         configuration_sha256):
    """Measure one trusted synchronous invocation, without hardware control.

    Network data covers the entire selected interface, not the current
    process. Energy covers the entire selected power domain, not the callback
    or a vehicle controller. Linux counter reads are sequential, not atomic.
    The provider and power bound are selected by the caller; neither their
    calibration nor counter-reset absence is independently verified.
    """
    if not callable(workload):
        raise ValueError("trusted callable workload required")
    if interface is not None and (not isinstance(interface, str)
                                  or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,14}", interface)):
        raise ValueError("invalid selected interface")
    if energy_domain is not None and (not isinstance(energy_domain, str)
                                      or not re.fullmatch(r"[A-Za-z0-9_-]+(?::[0-9]+){1,3}", energy_domain)
                                      or len(energy_domain) > 64):
        raise ValueError("invalid selected energy domain")
    if energy_domain is not None and (type(maximum_power_uw) is not int
                                      or not 1 <= maximum_power_uw <= MAX_COUNTER):
        raise ValueError("declared upper power bound required")
    if energy_domain is None and maximum_power_uw is not None:
        raise ValueError("power bound without selected domain")
    if not isinstance(workload_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", workload_id):
        raise ValueError("invalid workload identity")
    for value, size in ((source_commit, 40), (configuration_sha256, 64)):
        if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{%d}" % size, value):
            raise ValueError("invalid declared revision")
    domains = {}
    if interface is not None:
        domains["network"] = (_network_snapshot, NETWORK_ROOT, interface)
    if energy_domain is not None:
        domains["energy"] = (_energy_snapshot, POWER_ROOT, energy_domain)

    def sample():
        return {key: (_capture(*args) if sys.platform == "linux" else (None, "unsupported platform"))
                for key, args in domains.items()}

    before = sample()
    start = time.monotonic_ns()
    error = None
    try:
        workload()
    except Exception as exc:
        error = type(exc).__name__
    end = time.monotonic_ns()
    after = sample()
    observations = {}
    for key in ("network", "energy"):
        scope = "WHOLE_INTERFACE" if key == "network" else "WHOLE_POWER_DOMAIN"
        selection = interface if key == "network" else energy_domain
        row = {"scope": scope, "selection": selection, "status": "UNAVAILABLE",
               "reason": "not allocated", "before": None, "after": None, "delta": None}
        if key in domains:
            first, e1 = before[key]
            last, e2 = after[key]
            row.update(before=first, after=last, reason=e1 or e2)
            if first is not None and last is not None:
                try:
                    if not first["end_ns"] <= start <= end <= last["begin_ns"]:
                        raise ValueError("sampling interval does not enclose workload")
                    delta = (_network_delta(first, last) if key == "network"
                             else _energy_delta(first, last, maximum_power_uw))
                    row.update(status="OBSERVED", reason=None, delta=delta)
                except ValueError as exc:
                    row["reason"] = str(exc)
        observations[key] = row
    report = {"schema": "zarc.host-domain-observations/1", "workload_id": workload_id,
              "declared_source_commit": source_commit, "declared_configuration_sha256": configuration_sha256,
              "workload_result": "FAILED" if error else "COMPLETED", "workload_error": error,
              "workload_begin_ns": start, "workload_end_ns": end,
              "declared_maximum_power_uw": maximum_power_uw, "observations": observations,
              "measurement_origin": "LINUX_SYSFS" if sys.platform == "linux" else "UNAVAILABLE",
              "calibration": "NOT VERIFIED", "counter_reset_absence": "NOT VERIFIED",
              "process_attribution": "NOT AVAILABLE", "acceptance": "NOT RUN"}
    return {"record": report, "record_sha256": sha256_object(report)}
