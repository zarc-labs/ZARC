"""Provenance and validity of one admitted advisory output; never a physical state."""
# SPDX-License-Identifier: Apache-2.0
from .inference_input_quality import digest, identity, numeric, time_value

SCHEMA = "zarc.advisory-output-provenance/1"
OUTPUT_FIELDS = ("schema", "advisory_ref", "provider_ref", "model_id", "model_sha256",
                 "created_at", "expires_at", "confidence", "uncertainty_metric",
                 "input_sha256", "semantics", "restart_epoch")
ALLOCATION_FIELDS = ("schema", "allocation_ref", "kind", "runtime", "budget_cpu_ns")
ALLOCATION_KINDS = ("LOCAL_RUNTIME", "EXTERNAL_HOST")
ADVISORY_SEMANTICS = "ADVISORY"


def _text(value):
    """A declared runtime label; the admitted fixture ids carry a slash."""
    return isinstance(value, str) and 0 < len(value) <= 80


def _bounded(value, maximum):
    return type(value) is int and 0 <= value <= maximum


def assess_advisory_output(output, *, policy, now_ms, allocations):
    """Mark one advisory output usable or unusable under the declared policy.

    Every boundary the obligation names is reported as a reason rather than silently
    accepted: missing identity, low confidence, expired output, version mismatch and
    provider restart. The local runtime and the external host allocation are recorded
    separately and never merged. A consumer decision here is not a confirmation of
    physical state and grants no execution, acceptance or physical authority.
    """
    if not isinstance(policy, dict) or set(policy) != {
            "schema", "policy_ref", "model_id", "model_sha256", "runtime", "min_confidence",
            "max_age_ms", "advisory_semantics", "expected_restart_epoch"}:
        raise ValueError("invalid advisory output policy fields")
    if (policy["schema"] != "zarc.advisory-output-policy/1" or not identity(policy["policy_ref"])
            or not identity(policy["model_id"]) or not digest(policy["model_sha256"])
            or not _text(policy["runtime"])
            or not numeric(policy["min_confidence"]) or not 0 <= policy["min_confidence"] <= 1
            or not _bounded(policy["max_age_ms"], (1 << 63) - 1)
            or policy["advisory_semantics"] != ADVISORY_SEMANTICS
            or not _bounded(policy["expected_restart_epoch"], (1 << 63) - 1)
            or not time_value(now_ms)):
        raise ValueError("invalid advisory output policy")
    if not isinstance(output, dict) or set(output) != set(OUTPUT_FIELDS):
        raise ValueError("invalid advisory output fields")
    if (output["schema"] != "zarc.advisory-output/1" or not identity(output["advisory_ref"])
            or not digest(output["input_sha256"])):
        raise ValueError("invalid advisory output identity")
    if not isinstance(allocations, list) or not allocations:
        raise ValueError("invalid allocation inventory")
    seen = {}
    for row in allocations:
        if not isinstance(row, dict) or set(row) != set(ALLOCATION_FIELDS):
            raise ValueError("invalid allocation fields")
        if (row["schema"] != "zarc.runtime-allocation/1" or not identity(row["allocation_ref"])
                or row["kind"] not in ALLOCATION_KINDS or not _text(row["runtime"])
                or not _bounded(row["budget_cpu_ns"], (1 << 63) - 1) or row["kind"] in seen):
            raise ValueError("invalid or duplicate runtime allocation")
        seen[row["kind"]] = dict(row)
    if set(seen) != set(ALLOCATION_KINDS):
        raise ValueError("local runtime and external host allocations must both be recorded")
    reasons = []
    if not identity(output["provider_ref"]) or not identity(output["model_id"]):
        reasons.append("MISSING_IDENTITY")
    if not digest(output["model_sha256"]):
        reasons.append("MISSING_MODEL_IDENTITY")
    if output["model_id"] != policy["model_id"] or output["model_sha256"] != policy["model_sha256"]:
        reasons.append("VERSION_MISMATCH")
    if not numeric(output["confidence"]) or not 0 <= output["confidence"] <= 1:
        reasons.append("INVALID_CONFIDENCE")
    elif output["confidence"] < policy["min_confidence"]:
        reasons.append("LOW_CONFIDENCE")
    if not identity(output["uncertainty_metric"]):
        reasons.append("MISSING_UNCERTAINTY_METRIC")
    if not time_value(output["created_at"]) or output["created_at"] > now_ms:
        reasons.append("INVALID_TIME")
    else:
        if now_ms - output["created_at"] > policy["max_age_ms"]:
            reasons.append("STALE")
        if output["expires_at"] <= now_ms:
            reasons.append("EXPIRED")
    if output["semantics"] != ADVISORY_SEMANTICS:
        reasons.append("NON_ADVISORY_SEMANTICS")
    if not _bounded(output["restart_epoch"], (1 << 63) - 1):
        reasons.append("INVALID_RESTART_EPOCH")
    elif output["restart_epoch"] != policy["expected_restart_epoch"]:
        reasons.append("PROVIDER_RESTART")
    usable = not reasons
    return {"schema": SCHEMA, "advisory_ref": output["advisory_ref"],
            "provider_ref": output["provider_ref"] if identity(output["provider_ref"]) else None,
            "model_id": output["model_id"], "model_sha256": output["model_sha256"],
            "confidence": output["confidence"], "uncertainty_metric": output["uncertainty_metric"],
            "semantics": output["semantics"], "consumer_decision": "USABLE" if usable else "UNUSABLE",
            "unusable_reasons": reasons, "restart_epoch": output["restart_epoch"],
            "allocations": {"LOCAL_RUNTIME": seen["LOCAL_RUNTIME"], "EXTERNAL_HOST": seen["EXTERNAL_HOST"]},
            "allocations_recorded_separately": True,
            "confirmed_physical_state": False, "execution_authority": False,
            "acceptance_authority": False, "physical_authority": False,
            "deployment_authority": False, "independent_review": "NOT RUN",
            "acceptance": "NOT RUN"}
