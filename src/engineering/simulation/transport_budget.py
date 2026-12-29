# SPDX-License-Identifier: Apache-2.0
"""Reconcile a measured, single-line/single-processor transport window."""
from hashlib import sha256
import json
import re
from ._utilities import require_bounded_integer

LIMIT = (1 << 63) - 1
MAX_REQUESTS = 10000


def _fields(value, fields):
    if type(value) is not dict or set(value) != set(fields.split()):
        raise ValueError("unexpected or missing fields")


def _int(value, minimum=0, maximum=LIMIT):
    return require_bounded_integer(value, minimum, maximum, 'invalid bounded integer')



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


def _ceil_div(numerator, denominator):
    return -((-numerator) // denominator)


def budget_provisioning(plan, capture):
    """Document measured latency and utilization against budget, then derive the
    queue overhead this capture sustains.

    Line capacity, processing and queue overhead are budgeted together: the
    minimum line rate and window the measured traffic needs under the declared
    permille budgets, the worst-case queue dwell implied by the measured high
    water and the slowest bounded request latency, and the capacity headroom,
    are all exact integer arithmetic over the uncertainty-shortened window so
    provisioning can never be rounded into compliance. The capture remains
    caller-supplied; instrument calibration and authenticity are NOT RUN.
    """
    result = evaluate_transport_budget(plan, capture)
    window = plan["window_ns"]
    shortest = window - capture["window_uncertainty_ns"]
    bits, processing = capture["wire_bits"], capture["processing_ns"]
    high_water, capacity = capture["queue_high_water"], plan["queue_capacity"]
    wire_limit, cpu_limit = plan["max_wire_permille"], plan["max_processing_permille"]
    if wire_limit > 0:
        # Same units identity the report publishes at wire_utilization_permille_bounds:
        # utilization_permille = wire_bits * 10**12 / (line_bps * window_ns), because
        # bits / (line_bps * window_ns * 1e-9) * 1000 == bits * 10**12 / (line_bps *
        # window_ns). Solving that for the rate at the uncertainty-shortened window gives
        # the minimum admissible line rate. The factor here was 10**3 -- the report's own
        # numerator is 10**12 -- which made minimum_line_bps 1e9 times too small and the
        # "line rate below the derived minimum" guard below unreachable.
        minimum_line_bps = _ceil_div(bits * 10**12, wire_limit * shortest)
    else:
        minimum_line_bps = 1 if bits == 0 else None
    if cpu_limit > 0:
        # Not the same factor as above and not a defect: the processor denominator is a
        # duration in ns, so processing_permille = processing_ns * 1000 / window_ns, which
        # is the `cpu_num = processing * 1000` numerator the report uses. Solving for the
        # window gives processing_ns * 1000 / cpu_limit.
        minimum_window_ns = _ceil_div(processing * 1000, cpu_limit)
    else:
        minimum_window_ns = 1 if processing == 0 else None
    bounded = [row["latency_bounds_ns"][1] for row in result["requests"]
               if row["latency_bounds_ns"][0] is not None]
    per_slot = max(bounded) if bounded else None
    if high_water == 0:
        dwell_ns = 0
    else:
        dwell_ns = high_water * per_slot if per_slot is not None else None
    shortfalls = []
    if result["status"] == "EXCEEDED":
        shortfalls.append("measured capture exceeded its budget")
    if high_water > capacity:
        shortfalls.append("queue high water exceeds provisioned capacity")
    if minimum_line_bps is None:
        shortfalls.append("zero wire budget with measured traffic")
    elif minimum_line_bps > plan["line_bps"]:
        shortfalls.append("line rate below the derived minimum")
    if minimum_window_ns is None:
        shortfalls.append("zero processing budget with measured work")
    elif minimum_window_ns > window:
        shortfalls.append("window below the derived minimum")
    if dwell_ns is not None and dwell_ns > plan["max_latency_ns"]:
        shortfalls.append("queue dwell exceeds the latency budget")
    if shortfalls:
        status = "SHORTFALL"
    elif result["status"] == "UNAVAILABLE" or dwell_ns is None:
        status = "UNAVAILABLE"
    else:
        status = "PROVISIONED"
    return dict(schema="zarc.transport-provisioning/1", requirement="ZARC-CON-013",
                plan_sha256=result["plan_sha256"], capture_sha256=result["capture_sha256"],
                source_commit=result["source_commit"], evidence_sha256=result["evidence_sha256"],
                window_bounds_ns=result["window_bounds_ns"],
                measured=dict(wire_bits=bits, processing_ns=processing,
                              queue_high_water=high_water, offered=capture["offered"]),
                derived=dict(minimum_line_bps=minimum_line_bps,
                             minimum_window_ns=minimum_window_ns,
                             per_slot_latency_bound_ns=per_slot,
                             queue_worst_case_dwell_ns=dwell_ns,
                             queue_headroom_slots=capacity - high_water),
                budget=dict(line_bps=plan["line_bps"], window_ns=window,
                            queue_capacity=capacity, max_latency_ns=plan["max_latency_ns"],
                            max_wire_permille=wire_limit, max_processing_permille=cpu_limit),
                shortfalls=shortfalls, status=status,
                capture_status=result["status"],
                scope="CALLER_SUPPLIED_MEASURED_CAPTURE",
                instrument_authentication="NOT RUN", acceptance="NOT RUN")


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
