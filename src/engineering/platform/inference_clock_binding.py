"""Bind a declared clock-quality record to the bounded input-quality assessment."""
# SPDX-License-Identifier: Apache-2.0
from .inference_input_quality import assess_inputs, digest, identity, time_value

SCHEMA = "zarc.inference-input-quality-clock/1"
CLOCK_SCHEMA = "zarc.input-clock-declaration/1"
SYNCHRONIZATION_STATES = ("SYNCHRONIZED", "UNSYNCHRONIZED", "UNAVAILABLE")


def assess_with_declared_clock(policy, observations, *, clock, now_ms):
    """Report input quality only when the declared time basis is trustworthy.

    The underlying assessment trusts a caller-supplied clock; an age computed from
    an unsynchronized or unavailable time basis is not evidence of freshness. This
    wrapper refuses to turn such an age into a VALID verdict and instead reports the
    features unavailable. It authenticates nothing, holds no clock and grants no
    inference or deployment authority.
    """
    if not isinstance(clock, dict) or set(clock) != {
            "schema", "clock_ref", "source", "synchronization_state", "trust_anchor", "max_age_ms"}:
        raise ValueError("invalid clock declaration fields")
    if (clock["schema"] != CLOCK_SCHEMA or not identity(clock["clock_ref"])
            or not identity(clock["source"]) or not digest(clock["trust_anchor"])
            or clock["synchronization_state"] not in SYNCHRONIZATION_STATES
            or not time_value(clock["max_age_ms"]) or not time_value(now_ms)):
        raise ValueError("invalid clock declaration")
    if clock["synchronization_state"] == "SYNCHRONIZED":
        report = assess_inputs(policy, observations, now_ms=now_ms)
        return {"schema": SCHEMA, "clock_ref": clock["clock_ref"],
                "clock_source": clock["source"],
                "synchronization_state": clock["synchronization_state"],
                "trust_anchor": clock["trust_anchor"], "quality": report["quality"],
                "features": report["features"], "source_authentication": report["source_authentication"],
                "inference_execution": report["inference_execution"],
                "clock_quality": "DECLARED_SYNCHRONIZED", "deployment_authority": False,
                "acceptance": "NOT RUN"}
    rows = []
    for name in sorted(policy, key=str):
        rows.append({"feature": name, "declared_source": policy[name].get("source")
                     if isinstance(policy[name], dict) else None,
                     "unit": policy[name].get("unit") if isinstance(policy[name], dict) else None,
                     "preprocessing_sha256": policy[name].get("preprocessing_sha256")
                     if isinstance(policy[name], dict) else None,
                     "age_ms": None, "quality": "UNAVAILABLE",
                     "reasons": ["CLOCK_QUALITY_UNAVAILABLE"]})
    return {"schema": SCHEMA, "clock_ref": clock["clock_ref"], "clock_source": clock["source"],
            "synchronization_state": clock["synchronization_state"],
            "trust_anchor": clock["trust_anchor"], "quality": "UNAVAILABLE", "features": rows,
            "source_authentication": "NOT VERIFIED", "inference_execution": "NOT RUN",
            "clock_quality": "DECLARED_" + clock["synchronization_state"],
            "deployment_authority": False, "acceptance": "NOT RUN"}
