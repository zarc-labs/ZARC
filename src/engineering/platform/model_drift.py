"""Bounded observation-only summary of synthetic model monitoring samples."""
# SPDX-License-Identifier: Apache-2.0
from .inference_input_quality import digest, identity, time_value

MAX_SAMPLES = 256
MAX_MAGNITUDE = 1_000_000


def bounded_integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def summarize_drift(policy, samples, *, now_ms):
    """Compare one fixed-point feature mean with a caller-declared reference.

    This candidate retains no samples, runs no inference and grants no authority.
    """
    required = {"model_sha256", "feature", "unit", "reference_mean",
                "max_mean_shift", "min_samples", "max_samples", "max_age_ms"}
    if (not isinstance(policy, dict) or set(policy) != required
            or not digest(policy["model_sha256"]) or not identity(policy["feature"])
            or not identity(policy["unit"])
            or not bounded_integer(policy["reference_mean"], -MAX_MAGNITUDE, MAX_MAGNITUDE)
            or not bounded_integer(policy["max_mean_shift"], 0, 2 * MAX_MAGNITUDE)
            or not bounded_integer(policy["min_samples"], 1, MAX_SAMPLES)
            or not bounded_integer(policy["max_samples"], policy["min_samples"], MAX_SAMPLES)
            or not time_value(policy["max_age_ms"]) or not time_value(now_ms)
            or not isinstance(samples, list) or len(samples) > policy["max_samples"]):
        raise ValueError("invalid monitoring policy or sample inventory")
    previous = None
    valid = invalid = total = 0
    for sample in samples:
        if (not isinstance(sample, dict) or set(sample) != {
                "model_sha256", "feature", "unit", "timestamp_ms", "quality", "value"}
                or sample["model_sha256"] != policy["model_sha256"]
                or sample["feature"] != policy["feature"] or sample["unit"] != policy["unit"]
                or not time_value(sample["timestamp_ms"])
                or sample["timestamp_ms"] > now_ms
                or (previous is not None and sample["timestamp_ms"] <= previous)):
            raise ValueError("invalid monitoring sample identity or time")
        previous = sample["timestamp_ms"]
        if (now_ms - previous > policy["max_age_ms"] or sample["quality"] != "VALID"
                or not bounded_integer(sample["value"], -MAX_MAGNITUDE, MAX_MAGNITUDE)):
            invalid += 1
            continue
        valid += 1
        total += sample["value"]
    deviation = abs(total - policy["reference_mean"] * valid) if valid else None
    if invalid or valid < policy["min_samples"]:
        state = "UNAVAILABLE"
    elif deviation > policy["max_mean_shift"] * valid:
        state = "DEVIATION"
    else:
        state = "WITHIN_DECLARED_LIMIT"
    return {"schema": "zarc.model-drift-summary/1", "model_sha256": policy["model_sha256"],
            "feature": policy["feature"], "unit": policy["unit"], "valid_samples": valid,
            "unavailable_samples": invalid, "mean_delta_numerator": deviation,
            "mean_delta_denominator": valid, "state": state,
            "source_authentication": "NOT VERIFIED", "deployment_authority": False,
            "acceptance": "NOT RUN"}
