# SPDX-License-Identifier: Apache-2.0
"""Project pinned host measurements for offline OAIF review only."""
from base64 import b32encode
from copy import deepcopy
import re

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.host_resources import export_host_workload_evidence
from engineering.simulation.host_domain_observations import (
    MAX_COUNTER, NETWORK_FIELDS, _network_delta, _energy_delta,
)
# This module carries no revision literal of its own: the OAIF identity it
# projects comes from engineering.simulation.oaif_review, a historical
# attestation of that review base and not the current authority. The single
# authority record a future re-pin lands on is named by
# src/engineering/tooling/verification/oaif_revision_authority.py.
from engineering.simulation.oaif_review import _identifier, _integer, _result
from ._utilities import require_bounded_integer

CONTRACT = "draft.oaif.resource-measurement/1"


def _fields(value, fields):
    if type(value) is not dict or set(value) != set(fields):
        raise ValueError("unexpected host review fields")


def _uint(value, maximum=MAX_COUNTER):
    return require_bounded_integer(value, 0, maximum, 'invalid host counter or timestamp')



def _pin(value):
    if type(value) is not str or re.fullmatch(r"[a-f0-9]{64}", value) is None:
        raise ValueError("invalid review digest")
    return value


def _context(context, expected, report_pin, *, enclosure=False):
    fields = {"clock_domain", "epoch", "source_record_sha256"}
    if enclosure:
        fields |= {"enclosure_start_ns", "enclosure_end_ns"}
    _fields(context, fields)
    _pin(expected)
    if context["source_record_sha256"] != report_pin or sha256_object(context) != expected:
        raise ValueError("host review context digest mismatch")
    _identifier(context["clock_domain"])
    _identifier(context["epoch"])
    if enclosure:
        start = _integer(context["enclosure_start_ns"])
        end = _integer(context["enclosure_end_ns"])
        if start > end:
            raise ValueError("invalid declared capture enclosure")
    return context


def _measurement_id(kind, source_pin):
    # Full 256-bit identity, encoded in 52 ASCII characters. A pair belongs
    # to one source report only; unrelated captures cannot be joined by ID.
    return _identifier(kind + "-" + b32encode(bytes.fromhex(source_pin)).decode("ascii").lower().rstrip("="))


def _record(kind, pin, scope, quantity, unit, context, start, end, *, value=None, reason=None):
    start, end = _integer(start), _integer(end)
    if start > end or (value is None) == (reason is None):
        raise ValueError("invalid review interval or availability")
    record = {"contract": CONTRACT, "revision": "1.0.0",
              "measurement": _measurement_id(kind, pin),
              "scope": scope, "origin": "observed", "quantity": quantity, "unit": unit,
              "clock_domain": context["clock_domain"], "epoch": context["epoch"],
              "interval_start": start, "interval_end": end,
              "status": "unavailable" if value is None else "available"}
    if value is None:
        if reason not in ("unsupported", "not-observed", "invalid-source", "out-of-range"):
            raise ValueError("unrecognized review reason")
        record["reason"] = reason
    else:
        record["value"] = _integer(value)
    return record


def project_host_process_review(envelope, context, *, expected_record_sha256,
                                expected_context_sha256):
    """Project only traced Python allocation peak in a declared capture enclosure.

    The caller must supply a clock interval enclosing the entire tracing
    session; the producer does not record its absolute endpoints. This
    declaration is not verified physical timing. CPU and storage deltas
    and lifetime RSS are retained as source values, not portable counters.
    """
    envelope, context = deepcopy((envelope, context))
    pin = _pin(expected_record_sha256)
    evidence = export_host_workload_evidence(envelope)
    if evidence["record_sha256"] != pin:
        raise ValueError("host process source digest mismatch")
    context = _context(context, expected_context_sha256, pin, enclosure=True)
    source = envelope["record"]
    start, end = context["enclosure_start_ns"], context["enclosure_end_ns"]
    if _integer(source.get("wall_elapsed_ns")) > end - start:
        raise ValueError("declared enclosure shorter than workload interval")
    peak = _integer(source.get("peak_traced_python_bytes"))
    record = _record("python-peak", pin, "host-process", "memory-peak", "B",
                     context, start, end, value=peak)
    return _result(CONTRACT, [record], {
        "source_record_sha256": pin, "context_sha256": expected_context_sha256,
        "clock_identity": "CALLER_DECLARED_CAPTURE_ENCLOSURE",
    }, {"source_record": source, "context": context,
        "measurement_meaning": "TRACED_PYTHON_ALLOCATION_PEAK_ONLY",
        "interval_meaning": "CALLER_DECLARED_ENCLOSURE_NOT_EXACT_TRACE_ENDPOINTS",
        "nonprojected": ["process_cpu_ns", "process_storage_delta_bytes",
                         "process_lifetime_peak_rss_bytes"]})


def _snapshot_times(snapshot, fields):
    _fields(snapshot, fields | {"begin_ns", "end_ns"})
    begin, end = _integer(snapshot["begin_ns"]), _integer(snapshot["end_ns"])
    if begin > end:
        raise ValueError("invalid snapshot interval")
    return begin, end


def _network_snapshot(snapshot):
    times = _snapshot_times(snapshot, {"ifindex", "counters"})
    if not _uint(snapshot["ifindex"]):
        raise ValueError("invalid interface identity")
    _fields(snapshot["counters"], NETWORK_FIELDS)
    for value in snapshot["counters"].values():
        _uint(value)
    return times


def _energy_snapshot(snapshot):
    times = _snapshot_times(snapshot, {"resolved_domain", "range_uj", "energy_uj"})
    if type(snapshot["resolved_domain"]) is not str or not snapshot["resolved_domain"]:
        raise ValueError("invalid energy domain identity")
    maximum = _uint(snapshot["range_uj"])
    if not maximum or _uint(snapshot["energy_uj"]) >= maximum:
        raise ValueError("invalid energy snapshot range")
    return times


def project_host_domain_review(envelope, context, *, expected_record_sha256,
                               expected_context_sha256):
    """Project raw before/after counters, never a delta as a cumulative value."""
    envelope, context = deepcopy((envelope, context))
    _fields(envelope, {"record", "record_sha256"})
    pin = _pin(expected_record_sha256)
    source = envelope["record"]
    if (type(source) is not dict or source.get("schema") != "zarc.host-domain-observations/1"
            or source.get("acceptance") != "NOT RUN"
            or source.get("process_attribution") != "NOT AVAILABLE"
            or source.get("calibration") != "NOT VERIFIED"
            or source.get("counter_reset_absence") != "NOT VERIFIED"
            or source.get("measurement_origin") not in ("LINUX_SYSFS", "UNAVAILABLE")
            or envelope["record_sha256"] != pin or sha256_object(source) != pin):
        raise ValueError("invalid pinned host domain evidence")
    context = _context(context, expected_context_sha256, pin)
    start, end = _integer(source.get("workload_begin_ns")), _integer(source.get("workload_end_ns"))
    if start > end:
        raise ValueError("invalid workload interval")
    observations = source.get("observations")
    _fields(observations, {"network", "energy"})
    records = []
    pairs = []
    specs = {
        "network": ("WHOLE_INTERFACE", [("network-rx", "network-received", "B", "rx_bytes"),
                                        ("network-tx", "network-sent", "B", "tx_bytes")]),
        "energy": ("WHOLE_POWER_DOMAIN", [("energy", "energy", "uJ", "energy_uj")]),
    }
    for domain, (scope, metrics) in specs.items():
        row = observations[domain]
        _fields(row, {"scope", "selection", "status", "reason", "before", "after", "delta"})
        if row["scope"] != scope:
            raise ValueError("host domain scope mismatch")
        if row["status"] == "UNAVAILABLE":
            if row["delta"] is not None or not isinstance(row["reason"], str) or not row["reason"]:
                raise ValueError("inconsistent unavailable host domain")
            reason = ("not-observed" if row["selection"] is None else
                      "unsupported" if source["measurement_origin"] == "UNAVAILABLE" else
                      "invalid-source")
            for kind, quantity, unit, _ in metrics:
                records.append(_record(kind, pin, "host-domain", quantity, unit,
                                       context, start, end, reason=reason))
            continue
        if (row["status"] != "OBSERVED" or source["measurement_origin"] != "LINUX_SYSFS"
                or type(row["selection"]) is not str or not row["selection"]
                or row["reason"] is not None):
            raise ValueError("invalid observed host domain")
        before, after = row["before"], row["after"]
        if domain == "network":
            first, last = _network_snapshot(before), _network_snapshot(after)
            delta = _network_delta(before, after)
        else:
            first, last = _energy_snapshot(before), _energy_snapshot(after)
            power = _uint(source.get("declared_maximum_power_uw"))
            if not power:
                raise ValueError("missing positive energy bound")
            delta = _energy_delta(before, after, power)
        if not first[1] <= start <= end <= last[0] or delta != row["delta"]:
            raise ValueError("host domain interval or delta mismatch")
        for kind, quantity, unit, field in metrics:
            a = before["counters"][field] if domain == "network" else before[field]
            b = after["counters"][field] if domain == "network" else after[field]
            # Do not silently narrow large counters. An unavailable source is
            # distinct from an observed value outside the portable range.
            i = len(records)
            records.extend([
                _record(kind, pin, "host-domain", quantity, unit, context, *first, value=a),
                _record(kind, pin, "host-domain", quantity, unit, context, *last, value=b),
            ])
            pairs.append({"before_index": i, "after_index": i + 1,
                          "source_delta": b - a, "quantity": quantity})
    return _result(CONTRACT, records, {
        "source_record_sha256": pin, "context_sha256": expected_context_sha256,
        "clock_identity": "CALLER_DECLARED_LOCAL_DOMAIN",
    }, {"source_record": source, "context": context, "counter_pairs": pairs,
        "unavailable_interval_meaning": "REQUESTED_WORKLOAD_WINDOW",
        "process_attribution": "NOT AVAILABLE"})
