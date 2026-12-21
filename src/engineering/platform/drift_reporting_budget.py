"""Drift replay bounded by an allocated reporting delay and retention budget."""
# SPDX-License-Identifier: Apache-2.0
from .inference_input_quality import digest, identity, time_value
from .model_drift import summarize_drift

SCHEMA = "zarc.drift-reporting-budget/1"
BUDGET_SCHEMA = "zarc.drift-reporting-budget-allocation/1"
MAX_BOUND = (1 << 63) - 1


def _bounded(value):
    return type(value) is int and 0 <= value <= MAX_BOUND


def replay_distribution_change(policy, samples, *, budget, now_ms):
    """Replay a benign distribution change inside an allocated reporting envelope.

    The deviation summary comes from the bounded observation-only drift candidate;
    this wrapper adds the two bounds the obligation asks for -- the delay inside
    which a configured deviation must be reported, and the retention/processing
    budget the replay may consume. No sample is retained, no model is modified and
    no authority is granted; model modification stays with ZARC-ADOPT-068.
    """
    if not isinstance(budget, dict) or set(budget) != {
            "schema", "budget_ref", "max_reporting_delay_ms", "max_retained_samples",
            "max_processed_samples", "approval_record_sha256"}:
        raise ValueError("invalid drift reporting budget fields")
    if (budget["schema"] != BUDGET_SCHEMA or not identity(budget["budget_ref"])
            or not digest(budget["approval_record_sha256"])
            or not _bounded(budget["max_reporting_delay_ms"])
            or not _bounded(budget["max_retained_samples"])
            or not _bounded(budget["max_processed_samples"])
            or not time_value(now_ms)):
        raise ValueError("invalid drift reporting budget")
    if not isinstance(samples, list):
        raise ValueError("invalid replay inventory")
    if len(samples) > budget["max_retained_samples"]:
        raise ValueError("replay exceeds the approved retention bound")
    if len(samples) > budget["max_processed_samples"]:
        raise ValueError("replay exceeds the approved processing bound")
    timestamps = [row["timestamp_ms"] for row in samples
                  if isinstance(row, dict) and time_value(row.get("timestamp_ms"))]
    summary = summarize_drift(policy, samples, now_ms=now_ms)
    delay = (now_ms - max(timestamps)) if timestamps else None
    within_delay = delay is not None and delay <= budget["max_reporting_delay_ms"]
    if not within_delay:
        state = "REPORTING_DELAY_EXCEEDED"
    elif summary["state"] == "UNAVAILABLE":
        state = "UNAVAILABLE"
    elif summary["state"] == "DEVIATION":
        state = "DEVIATION_REPORTED_WITHIN_BOUND"
    else:
        state = "WITHIN_DECLARED_LIMIT"
    return {"schema": SCHEMA, "budget_ref": budget["budget_ref"],
            "model_sha256": summary["model_sha256"], "feature": summary["feature"],
            "unit": summary["unit"], "drift_state": summary["state"], "state": state,
            "valid_samples": summary["valid_samples"],
            "unavailable_samples": summary["unavailable_samples"],
            "mean_delta_numerator": summary["mean_delta_numerator"],
            "mean_delta_denominator": summary["mean_delta_denominator"],
            "reporting_delay_ms": delay,
            "max_reporting_delay_ms": budget["max_reporting_delay_ms"],
            "retention_bound": budget["max_retained_samples"],
            "processing_bound": budget["max_processed_samples"],
            "samples_retained": False, "model_modified": False,
            "source_authentication": summary["source_authentication"],
            "deployment_authority": False, "acceptance": "NOT RUN"}
