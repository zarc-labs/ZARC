# SPDX-License-Identifier: Apache-2.0
"""Reconcile a measured, single-line/single-processor transport window."""
from hashlib import sha256
import json
import re

LIMIT = (1 << 63) - 1
MAX_REQUESTS = 10000


def _fields(value, fields):
    if type(value) is not dict or set(value) != set(fields.split()):
        raise ValueError("unexpected or missing fields")


def _int(value, minimum=0, maximum=LIMIT):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("invalid bounded integer")
    return value


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True).encode("ascii")).hexdigest()


def _compare(lower, upper, threshold):
    if lower > threshold:
        return "EXCEEDED"
    return "WITHIN_BUDGET" if upper <= threshold else "UNAVAILABLE"


def evaluate_transport_budget(plan, capture):
    """Use measured wire bits, processing time and queue high water, not payload size.

    This selected scope is one serialized line and one serialized processor.
    Caller supplies the complete observation window and provenance identities;
    their authenticity and instrumentation calibration are not established here.
    """
    _fields(plan, "schema line_bps window_ns max_wire_permille max_processing_permille max_latency_ns queue_capacity max_offered")
    if plan["schema"] != "zarc.transport-budget/1":
        raise ValueError("unsupported budget schema")
    rate = _int(plan["line_bps"], 1)
    window = _int(plan["window_ns"], 1)
    wire_limit = _int(plan["max_wire_permille"], 0, 1000)
    cpu_limit = _int(plan["max_processing_permille"], 0, 1000)
    latency_limit = _int(plan["max_latency_ns"], 1)
    capacity = _int(plan["queue_capacity"], 1)
    max_offered = _int(plan["max_offered"], 1, MAX_REQUESTS)
    _fields(capture, "schema plan_sha256 source_commit evidence_sha256 window_uncertainty_ns wire_bits processing_ns queue_high_water offered requests")
    pin = _digest(plan)
    if (capture["schema"] != "zarc.transport-capture/1" or capture["plan_sha256"] != pin
            or type(capture["source_commit"]) is not str
            or not re.fullmatch(r"[0-9a-f]{40}", capture["source_commit"])
            or type(capture["evidence_sha256"]) is not str
            or not re.fullmatch(r"[0-9a-f]{64}", capture["evidence_sha256"])):
        raise ValueError("capture identity mismatch")
    uncertainty = _int(capture["window_uncertainty_ns"], 0, min(window - 1, LIMIT - window))
    shortest, longest = window - uncertainty, window + uncertainty
    bits = _int(capture["wire_bits"])
    processing = _int(capture["processing_ns"], 0, longest)
    high_water = _int(capture["queue_high_water"])
    offered = _int(capture["offered"], 0, max_offered)
    requests = capture["requests"]
    if type(requests) is not list or len(requests) > offered:
        raise ValueError("invalid request inventory")
    rows = {}
    for item in requests:
        _fields(item, "ordinal outcome latency_ns uncertainty_ns")
        ordinal = _int(item["ordinal"], 1, offered)
        if ordinal in rows or item["outcome"] not in ("ADMITTED", "REFUSED", "LOST", "UNKNOWN"):
            raise ValueError("ambiguous request classification")
        outcome = item["outcome"]
        if outcome in ("ADMITTED", "REFUSED"):
            nominal = _int(item["latency_ns"], 0, longest)
            error = _int(item["uncertainty_ns"], 0, LIMIT - nominal)
            low, high = max(0, nominal - error), nominal + error
            if low > longest:
                raise ValueError("latency outside captured window")
            verdict = _compare(low, high, latency_limit)
        else:
            if item["latency_ns"] is not None or item["uncertainty_ns"] is not None:
                raise ValueError("unobserved completion cannot have timing")
            low = high = None
            verdict = "EXCEEDED" if outcome == "LOST" else "UNAVAILABLE"
        rows[ordinal] = dict(ordinal=ordinal, outcome=outcome,
                             latency_bounds_ns=[low, high], status=verdict)
    missing = sorted(set(range(1, offered + 1)) - rows.keys())
    # Compare ratios with exact integer arithmetic: no rounding hides a limit.
    wire_num = bits * 10**12
    cpu_num = processing * 1000
    wire_status = _compare(wire_num, wire_num, wire_limit * rate * shortest)
    if wire_num <= wire_limit * rate * longest and wire_status == "EXCEEDED":
        wire_status = "UNAVAILABLE"
    cpu_status = _compare(cpu_num, cpu_num, cpu_limit * shortest)
    if cpu_num <= cpu_limit * longest and cpu_status == "EXCEEDED":
        cpu_status = "UNAVAILABLE"
    queue_status = "WITHIN_BUDGET" if high_water <= capacity else "EXCEEDED"
    states = [wire_status, cpu_status, queue_status] + [r["status"] for r in rows.values()]
    if missing or not offered:
        states.append("UNAVAILABLE")
    status = next((v for v in ("EXCEEDED", "UNAVAILABLE") if v in states), "WITHIN_BUDGET")
    return dict(schema="zarc.transport-budget-report/1", requirement="ZARC-CON-013",
                plan_sha256=pin, capture_sha256=_digest(capture),
                source_commit=capture["source_commit"], evidence_sha256=capture["evidence_sha256"],
                window_bounds_ns=[shortest, longest],
                wire_utilization_permille_bounds=[[wire_num, rate * longest], [wire_num, rate * shortest]],
                processing_utilization_permille_bounds=[[cpu_num, longest], [cpu_num, shortest]],
                wire_status=wire_status, processing_status=cpu_status,
                queue_high_water=high_water, queue_status=queue_status,
                offered=offered, missing_ordinals=missing,
                requests=[rows[i] for i in sorted(rows)], status=status,
                scope="CALLER_SUPPLIED_SINGLE_LINE_CAPTURE", acceptance="NOT RUN")


# Bound normalized export bytes before parsing; no instrument driver is implied.
MAX_CAPTURE_BYTES = 4 * 1024 * 1024


def _unique_capture_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate capture field")
        result[key] = value
    return result


def _reject_capture_constant(value):
    raise ValueError("nonfinite capture value")


def evaluate_capture_bytes(plan, raw, *, expected_evidence_sha256,
                           expected_source_commit):
    """Reconcile a normalized export against independently retained identities.

    The export uses the transport-capture/1 fields except evidence_sha256,
    which is derived from these exact bytes. The caller retains the expected
    digest and source revision outside the export. This binds the evaluator to
    the provided bytes; it does not authenticate the instrument, normalization
    procedure, clock or operator.
    """
    if (type(raw) is not bytes or not 1 <= len(raw) <= MAX_CAPTURE_BYTES
            or type(expected_evidence_sha256) is not str
            or not re.fullmatch(r"[0-9a-f]{64}", expected_evidence_sha256)
            or type(expected_source_commit) is not str
            or not re.fullmatch(r"[0-9a-f]{40}", expected_source_commit)):
        raise ValueError("invalid capture binding")
    if sha256(raw).hexdigest() != expected_evidence_sha256:
        raise ValueError("capture bytes differ from retained digest")
    try:
        capture = json.loads(raw.decode("utf-8"),
                             object_pairs_hook=_unique_capture_fields,
                             parse_constant=_reject_capture_constant)
    except (UnicodeError, RecursionError) as error:
        raise ValueError("invalid normalized capture encoding") from error
    _fields(capture, "schema plan_sha256 source_commit window_uncertainty_ns wire_bits processing_ns queue_high_water offered requests")
    if capture["source_commit"] != expected_source_commit:
        raise ValueError("capture source revision mismatch")
    result = evaluate_transport_budget(
        plan, {**capture, "evidence_sha256": expected_evidence_sha256})
    return {**result, "capture_byte_identity": "MATCH",
            "instrument_authentication": "NOT RUN",
            "normalization_review": "NOT RUN"}
