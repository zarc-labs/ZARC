"""Bounded observation-only input quality check for synthetic inference fixtures."""
# SPDX-License-Identifier: Apache-2.0
import math
import re


MAX_FEATURES = 64
MAX_TIME = 2**63 - 1
MAX_MAGNITUDE = 10**12


def identity(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value) is not None


def digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def time_value(value):
    return type(value) is int and 0 <= value <= MAX_TIME


def numeric(value):
    return type(value) in (int, float) and -MAX_MAGNITUDE <= value <= MAX_MAGNITUDE and math.isfinite(value)


def assess_inputs(policy, observations, *, now_ms):
    """Report feature quality without running inference or authorizing action.

    Policy, source identity and shared logical clock are caller-declared.
    A product must independently approve and authenticate these inputs.
    """
    if (not time_value(now_ms) or not isinstance(policy, dict)
            or not 1 <= len(policy) <= MAX_FEATURES or not isinstance(observations, dict)
            or len(observations) > MAX_FEATURES or not observations.keys() <= policy.keys()):
        raise ValueError("invalid input inventory or observation time")
    rows = []
    for name in sorted(policy, key=str):
        rule = policy[name]
        if (not identity(name) or not isinstance(rule, dict) or set(rule) != {
                "source", "unit", "preprocessing_sha256", "max_age_ms", "minimum", "maximum"}
                or not identity(rule["source"]) or not identity(rule["unit"])
                or not digest(rule["preprocessing_sha256"]) or not time_value(rule["max_age_ms"])
                or not numeric(rule["minimum"]) or not numeric(rule["maximum"])
                or rule["minimum"] > rule["maximum"]):
            raise ValueError("invalid caller feature policy")
        sample = observations.get(name)
        age = None
        reasons = []
        if sample is None:
            reasons.append("MISSING")
        elif not isinstance(sample, dict) or set(sample) != {
                "source", "unit", "preprocessing_sha256", "timestamp_ms", "quality", "value"}:
            reasons.append("INVALID_OBSERVATION")
        else:
            if sample["source"] != rule["source"]:
                reasons.append("SOURCE_MISMATCH")
            if sample["unit"] != rule["unit"]:
                reasons.append("UNIT_MISMATCH")
            if sample["preprocessing_sha256"] != rule["preprocessing_sha256"]:
                reasons.append("PREPROCESSING_MISMATCH")
            if not time_value(sample["timestamp_ms"]) or sample["timestamp_ms"] > now_ms:
                reasons.append("INVALID_TIME")
            else:
                age = now_ms - sample["timestamp_ms"]
                if age > rule["max_age_ms"]:
                    reasons.append("STALE")
            if sample["quality"] != "VALID":
                reasons.append("SOURCE_QUALITY_UNAVAILABLE")
            value = sample["value"]
            if not numeric(value):
                reasons.append("INVALID_VALUE")
            elif not rule["minimum"] <= value <= rule["maximum"]:
                reasons.append("OUT_OF_SCOPE")
        rows.append({"feature": name, "declared_source": rule["source"],
                     "unit": rule["unit"], "preprocessing_sha256": rule["preprocessing_sha256"],
                     "age_ms": age, "quality": "UNAVAILABLE" if reasons else "VALID",
                     "reasons": reasons})
    return {"schema": "zarc.inference-input-quality/1", "features": rows,
            "quality": "VALID" if all(row["quality"] == "VALID" for row in rows) else "UNAVAILABLE",
            "source_authentication": "NOT VERIFIED", "inference_execution": "NOT RUN",
            "deployment_authority": False, "acceptance": "NOT RUN"}
