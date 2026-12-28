"""Validate bounded normalized profiling captures, not native trace decoding."""
# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
from .profiling_comparison import (_digest, _name, _quantity, MAX_SAMPLES,
                                   MAX_UNCERTAINTY_BUDGET_NS)


def _budget(identity, accumulated_ns):
    """Bound an accumulated uncertainty the way its two operands were bounded.

    Both addends passed `_quantity` individually, so the sum was the only quantity this module
    returned that no check ever saw: two per-event uncertainties near int64-max accumulate to
    2**64 - 2. Refuse rather than saturate -- saturating an uncertainty budget makes the claim
    *optimistic*, which is the wrong direction of error for a conservative measurement, and the
    native runtime refuses on exactly this addition (`zarc/rt_allocation.h:87`). The tighter
    Edition 6 ceiling is applied before any projected value enters a published timing field.
    """
    if accumulated_ns > MAX_UNCERTAINTY_BUDGET_NS:
        raise ValueError(
            f"accumulated uncertainty budget {accumulated_ns} ns for sample {identity} exceeds "
            f"the {MAX_UNCERTAINTY_BUDGET_NS} ns ceiling this report may carry")
    return _quantity(accumulated_ns)


def validate_capture(capture, raw, *, expected, sample_ids, max_uncertainty_ns):
    """Check explicit capture pins and a predeclared release/completion inventory.

    A caller must separately establish raw-to-normalized fidelity, clock
    calibration, independent instrument validity and actual build equivalence.
    """
    pins = {"provider", "provider_version", "clock_id", "image_sha256",
            "configuration_sha256", "workload_sha256", "raw_sha256"}
    if type(expected) is not dict or set(expected) != pins:
        raise ValueError("invalid expected capture identity")
    for key in pins:
        (_digest if key.endswith("sha256") else _name)(expected[key])
    if type(raw) is not bytes or not 0 < len(raw) <= 64 * 1024 * 1024 or sha256(raw).hexdigest() != expected["raw_sha256"]:
        raise ValueError("raw capture identity or size mismatch")
    if (type(capture) is not dict or set(capture) != pins | {"schema", "lost_events", "overflow", "events"}
            or capture["schema"] != "zarc.normalized-profiling-trace/1"
            or any(capture[key] != expected[key] for key in pins)):
        raise ValueError("capture identity mismatch")
    if _quantity(capture["lost_events"]) != 0 or capture["overflow"] is not False:
        raise ValueError("incomplete capture")
    if type(sample_ids) is not list or not 1 <= len(sample_ids) <= MAX_SAMPLES:
        raise ValueError("invalid expected sample inventory")
    ids = {_name(item) for item in sample_ids}
    if len(ids) != len(sample_ids):
        raise ValueError("duplicate expected sample")
    bound = _quantity(max_uncertainty_ns)
    events = capture["events"]
    if type(events) is not list or len(events) != 2 * len(ids):
        raise ValueError("incomplete event inventory")
    pending, completed = {}, {}
    previous = -1
    for index, event in enumerate(events):
        if type(event) is not dict or set(event) != {"sequence", "id", "kind", "timestamp_ns", "uncertainty_ns"}:
            raise ValueError("invalid event")
        if _quantity(event["sequence"]) != index:
            raise ValueError("sequence discontinuity")
        identity = _name(event["id"])
        timestamp, uncertainty = _quantity(event["timestamp_ns"]), _quantity(event["uncertainty_ns"])
        if identity not in ids or timestamp < previous or uncertainty > bound:
            raise ValueError("unknown sample, clock discontinuity or excessive uncertainty")
        previous = timestamp
        if event["kind"] == "release" and identity not in pending and identity not in completed:
            pending[identity] = timestamp, uncertainty
        elif event["kind"] == "completion" and identity in pending:
            start, start_uncertainty = pending.pop(identity)
            completed[identity] = {"id": identity, "elapsed_ns": _quantity(timestamp - start),
                                   "uncertainty_ns": _budget(identity, start_uncertainty + uncertainty)}
        else:
            raise ValueError("duplicate or unmatched event")
    if pending or set(completed) != ids:
        raise ValueError("incomplete sample inventory")
    return {"schema": "zarc.profiling-trace-review/1", "identity": dict(expected),
            "samples": [completed[item] for item in sorted(ids)],
            "normalized_inventory": "PASS", "raw_translation": "NOT ASSESSED",
            "instrument_calibration": "NOT ASSESSED", "acceptance": "NOT RUN"}
