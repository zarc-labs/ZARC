# SPDX-License-Identifier: Apache-2.0
"""Bounded collection of finite, source-owned diagnostic captures and clock bounds."""
from itertools import combinations
from hashlib import sha256
from copy import deepcopy
from engineering.local_exchange.serialization import sha256_object, canonical_bytes
from engineering.platform.oci_layout import json_object
from engineering.services.composition import is_valid_identifier
from engineering.services.diagnostic_identity import reconcile_records

MAX_RECORDS = 16384
MAX_LINE = 2048
MAX_CAPTURE_BYTES = MAX_RECORDS * MAX_LINE
MAX_GROUP_SOURCES = 32
MAX_ALLOCATED_SPANS = 16384
MAX_TIME = 2**63 - 1
MAX_SOURCES = 256

CONTROL_BUDGET_SCHEMA = "zarc.diagnostic-control-budget/1"
CONTROL_BUDGET_FIELDS = {"schema", "max_capture_bytes", "max_records",
                         "max_spans", "max_sources"}
CONTROL_BUDGET_LIMITS = {"max_capture_bytes": MAX_CAPTURE_BYTES,
                         "max_records": MAX_RECORDS,
                         "max_spans": MAX_ALLOCATED_SPANS,
                         "max_sources": MAX_SOURCES}
CONTROL_BUDGET_METRICS = (("max_capture_bytes", "aggregate_capture_bytes"),
                          ("max_records", "record_count"),
                          ("max_spans", "allocated_spans"),
                          ("max_sources", "sources"))


def integer(x, low, high):
    return type(x) is int and low <= x <= high


def collect(captures, allocation, *, allocation_sha256, clocks, clocks_sha256):
    """Collect newline-delimited records from finite captures, never raw device access.

    Capture owners explicitly report loss (None means unknown). Clock anchors are
    independently pinned calibration inputs, not evidence that a clock was measured.
    A clock interval is valid only in its declared source epoch and validity window.
    """
    if (type(captures) is not dict or len(captures) > 256 or
            type(clocks) is not list or len(clocks) > 4096):
        raise ValueError("invalid collection or calibration identity")
    if (type(allocation) is not dict or not 1 <= len(allocation) <= 4096 or
            any(type(sources) is not list or not 1 <= len(sources) <= MAX_GROUP_SOURCES
                for sources in allocation.values()) or
            sum(map(len, allocation.values())) > MAX_ALLOCATED_SPANS):
        raise ValueError("correlation allocation budget exceeded")
    anchors = {}
    identifiers = {"source", "epoch", "reference_domain", "reference_epoch"}
    fields = identifiers | {"local_ms", "reference_ms", "uncertainty_ms",
                            "drift_ppm", "valid_from_ms", "valid_until_ms"}
    for anchor in clocks:
        if (type(anchor) is not dict or set(anchor) != fields or
                not all(is_valid_identifier(anchor[k]) for k in identifiers) or
                not all(integer(anchor[k], 0, MAX_TIME) for k in fields -
                        identifiers - {"drift_ppm"}) or
                not integer(anchor["drift_ppm"], 0, 1000000) or
                not anchor["valid_from_ms"] <= anchor["local_ms"] <= anchor["valid_until_ms"]):
            raise ValueError("invalid clock anchor")
        key = (anchor["source"], anchor["epoch"])
        if key in anchors:
            raise ValueError("duplicate clock anchor")
        anchors[key] = anchor
    if sha256_object(clocks) != clocks_sha256:
        raise ValueError("clock calibration identity mismatch")
    rows, losses = [], {}
    total_bytes = 0
    for source, capture in captures.items():
        if (not is_valid_identifier(source) or type(capture) is not dict or
                set(capture) != {"data", "lost"} or type(capture["data"]) is not bytes or
                len(capture["data"]) > MAX_RECORDS * MAX_LINE or
                not (capture["lost"] is None or integer(capture["lost"], 0, MAX_TIME))):
            raise ValueError("invalid source capture")
        data = capture["data"]
        total_bytes += len(data)
        if total_bytes > MAX_CAPTURE_BYTES:
            raise ValueError("aggregate capture budget exceeded")
        if data and not data.endswith(b"\n"):
            raise ValueError("truncated capture")
        losses[source] = capture["lost"]
        for line in data.splitlines():
            if not 1 <= len(line) <= MAX_LINE or len(rows) >= MAX_RECORDS:
                raise ValueError("collection budget exceeded")
            record = json_object(line)
            if record.get("source") != source:
                raise ValueError("capture source mismatch")
            rows.append(record)
    result = reconcile_records(rows, allocation, expected_allocation_sha256=allocation_sha256)
    for group in result["correlations"]:
        expected = allocation[group["correlation_id"]]
        group["loss_by_source"] = {s: losses.get(s) for s in expected}
        intervals = dict.fromkeys(expected)
        references = dict.fromkeys(expected)
        for record in group["records"]:
            source, epoch = record["source"], record["epoch"]
            anchor = anchors.get((source, epoch))
            local = record["monotonic_timestamp_ms"]
            if (anchor is None or record["quality"] != "VALID" or
                    record["clock_synchronization"] != "SYNCHRONIZED" or
                    not anchor["valid_from_ms"] <= local <= anchor["valid_until_ms"]):
                intervals[source] = None
                continue
            delta = local - anchor["local_ms"]
            error = anchor["uncertainty_ms"] + (abs(delta) * anchor["drift_ppm"] + 999999) // 1000000
            center = anchor["reference_ms"] + delta
            intervals[source] = [center - error, center + error] if 0 <= center - error <= center + error <= MAX_TIME else None
            if intervals[source] is not None:
                references[source] = (anchor["reference_domain"], anchor["reference_epoch"])
        group["reference_intervals_ms"] = intervals
        group["reference_identity_by_source"] = {
            s: None if ref is None else {"domain": ref[0], "epoch": ref[1]}
            for s, ref in references.items()
        }
        identities = {ref for ref in references.values() if ref is not None}
        group["reference_consistency"] = ("MISMATCH" if len(identities) > 1 else
            "UNAVAILABLE" if None in references.values() else "COMMON_DECLARED_REFERENCE")
        group["precedence"] = []
        complete = (group["complete"] and all(losses.get(s) == 0 for s in expected)
                    and all(intervals.get(s) is not None for s in expected)
                    and group["reference_consistency"] == "COMMON_DECLARED_REFERENCE")
        if complete:
            for a, b in combinations(sorted(intervals), 2):
                if intervals[a][1] < intervals[b][0]:
                    group["precedence"].append([a, b])
                elif intervals[b][1] < intervals[a][0]:
                    group["precedence"].append([b, a])
        group["distributed_time_order_verified"] = bool(
            complete and len(expected) >= 2 and
            len(group["precedence"]) == len(expected) * (len(expected) - 1) // 2)
    result["clock_calibration_sha256"] = clocks_sha256
    result["clock_evidence"] = "CALLER_PINNED_CALIBRATION"
    return result


def evaluate_control_budget(captures, allocation, *, budget):
    """Measure allocated control-budget consumption of finite collection inputs.

    The acceptance requires that allocated control budgets remain satisfied
    without arbitrary memory or raw-device access. The budget is a
    caller-declared ceiling (bounded by the repository's hard memory limits);
    measured consumption is counted from the same finite caller-retained
    captures collect accepts: aggregate capture bytes, record count, allocated
    correlation spans and source count. Nothing is read from a device, and no
    capture content is interpreted here — content-level refusal stays with
    collect. Satisfied budgets are reported, not claimed as acceptance.
    """
    if (type(budget) is not dict or set(budget) != CONTROL_BUDGET_FIELDS or
            budget["schema"] != CONTROL_BUDGET_SCHEMA or
            not all(integer(budget[k], 1, CONTROL_BUDGET_LIMITS[k])
                    for k in CONTROL_BUDGET_LIMITS)):
        raise ValueError("invalid control budget declaration")
    if (type(captures) is not dict or not 1 <= len(captures) <= MAX_SOURCES or
            any(not is_valid_identifier(source) or type(capture) is not dict or
                    set(capture) != {"data", "lost"} or
                    type(capture["data"]) is not bytes
                    for source, capture in captures.items())):
        raise ValueError("invalid source captures")
    if (type(allocation) is not dict or not 1 <= len(allocation) <= 4096 or
            any(type(sources) is not list or not 1 <= len(sources) <= MAX_GROUP_SOURCES
                for sources in allocation.values()) or
            sum(map(len, allocation.values())) > MAX_ALLOCATED_SPANS):
        raise ValueError("correlation allocation budget exceeded")
    measured = {"sources": len(captures),
                "aggregate_capture_bytes": sum(len(c["data"]) for c in captures.values()),
                "record_count": sum(len(c["data"].splitlines()) for c in captures.values()),
                "allocated_spans": sum(len(sources) for sources in allocation.values())}
    exceeded = sorted(cap for cap, metric in CONTROL_BUDGET_METRICS
                      if measured[metric] > budget[cap])
    return {"schema": CONTROL_BUDGET_SCHEMA,
            "scope": "FINITE_CALLER_RETAINED_CAPTURES_ONLY",
            "budget": deepcopy(budget),
            "measured": measured,
            "hard_limits": deepcopy(CONTROL_BUDGET_LIMITS),
            "exceeded": exceeded,
            "budget_satisfied": not exceeded,
            "raw_device_access": "NOT PERFORMED — finite caller-retained captures only",
            "arbitrary_memory_access": "NOT PERFORMED — bounded byte counting only",
            "collection_validation": "DELEGATED TO collect",
            "acceptance": "NOT RUN"}


def collect_evidence(captures, allocation, *, allocation_sha256, clocks, clocks_sha256):
    """Export finite metadata and explicit clock intervals for offline inspection.

    No raw payload, active diagnostic access or calibration authentication.
    Capture digests identify the bytes consumed by collect; the raw captures
    must be retained separately for independent review. An independent record
    pin is required at the consuming tool.
    """
    captures = deepcopy(captures)
    allocation = deepcopy(allocation)
    clocks = deepcopy(clocks)
    result = collect(captures, allocation, allocation_sha256=allocation_sha256,
                     clocks=clocks, clocks_sha256=clocks_sha256)
    record = {
        "schema": "zarc.diagnostic-collection-evidence/1",
        "scope": "FINITE_METADATA_ONLY",
        "allocation": allocation,
        "clock_anchors": clocks,
        "capture_sources": {source: {"sha256": sha256(c["data"]).hexdigest(),
                                     "lost": c["lost"]}
                            for source, c in captures.items()},
        "collection": result,
        "raw_translation": "NOT VERIFIED",
        "instrument_calibration": "NOT VERIFIED",
        "acceptance": "NOT RUN",
    }
    encoded = canonical_bytes(record)
    if len(encoded) > 2 * 1024 * 1024:
        raise ValueError("portable diagnostic evidence exceeds size limit")
    return {"record": record, "record_sha256": sha256(encoded).hexdigest()}
