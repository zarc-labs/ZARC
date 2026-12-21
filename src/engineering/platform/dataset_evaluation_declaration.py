"""Dataset declaration, held-out split and blocked reproduction of evaluation metrics."""
# SPDX-License-Identifier: Apache-2.0
from .inference_input_quality import digest, identity, numeric, time_value

SCHEMA = "zarc.dataset-evaluation-declaration/1"
REPRODUCTION_SCHEMA = "zarc.held-out-reproduction/1"
TOLERANCE_SCHEMA = "zarc.held-out-tolerance/1"
MAX_IDENTITIES = 512


def _identities(values):
    return (isinstance(values, list) and 1 <= len(values) <= MAX_IDENTITIES
            and all(identity(v) for v in values) and len(set(values)) == len(values))


def _texts(values, maximum=32):
    return (isinstance(values, list) and 1 <= len(values) <= maximum
            and all(isinstance(v, str) and v.strip() for v in values))


def declare_dataset(declaration, *, policy, now_ms):
    """Record one declared dataset with rights, provenance, split and coverage.

    The representative and held-out splits must be disjoint and the declared
    subgroups and operating conditions must cover the policy's required coverage.
    Limitations must be stated. Nothing here executes a model, holds a dataset or
    reproduces an independent run; the split and the rights record are declared.
    """
    if not isinstance(policy, dict) or set(policy) != {
            "schema", "policy_ref", "approved_licenses", "required_coverage"}:
        raise ValueError("invalid dataset policy fields")
    if (policy["schema"] != "zarc.dataset-policy/1" or not identity(policy["policy_ref"])
            or not _identities(policy["approved_licenses"])
            or not _identities(policy["required_coverage"])):
        raise ValueError("invalid dataset policy")
    if not isinstance(declaration, dict) or set(declaration) != {
            "schema", "dataset_ref", "producer", "license", "source_sha256",
            "rights_record_sha256", "representative_samples", "holdout_samples",
            "subgroups", "operating_conditions", "limitations"}:
        raise ValueError("invalid dataset declaration fields")
    if (declaration["schema"] != SCHEMA or not identity(declaration["dataset_ref"])
            or not identity(declaration["producer"])
            or not digest(declaration["source_sha256"])
            or not digest(declaration["rights_record_sha256"])):
        raise ValueError("invalid dataset identity")
    if not _identities(declaration["representative_samples"]) or not _identities(declaration["holdout_samples"]):
        raise ValueError("invalid split inventory")
    overlap = set(declaration["representative_samples"]) & set(declaration["holdout_samples"])
    reasons = []
    if overlap:
        reasons.append("SPLIT_NOT_DISJOINT")
    if declaration["license"] not in policy["approved_licenses"]:
        reasons.append("DATASET_RIGHTS_NOT_APPROVED")
    if not _texts(declaration["subgroups"]) or not _texts(declaration["operating_conditions"]):
        reasons.append("COVERAGE_NOT_DECLARED")
    else:
        missing = [item for item in policy["required_coverage"]
                   if item not in set(declaration["subgroups"]) | set(declaration["operating_conditions"])]
        if missing:
            reasons.append("REQUIRED_COVERAGE_GAP")
    if not _texts(declaration["limitations"]):
        reasons.append("LIMITATIONS_NOT_DECLARED")
    if not reasons:
        if not time_value(now_ms):
            raise ValueError("invalid dataset review time")
    return {"schema": SCHEMA, "dataset_ref": declaration["dataset_ref"],
            "producer": declaration["producer"], "license": declaration["license"],
            "source_sha256": declaration["source_sha256"],
            "rights_record_sha256": declaration["rights_record_sha256"],
            "representative_count": len(declaration["representative_samples"]),
            "holdout_count": len(declaration["holdout_samples"]),
            "split_disjoint": not overlap, "subgroups": list(declaration["subgroups"]),
            "operating_conditions": list(declaration["operating_conditions"]),
            "limitations": list(declaration["limitations"]), "declaration_reasons": reasons,
            "state": "DECLARED" if not reasons else "HELD_INCOMPLETE_DATASET_DECLARATION",
            "independent_reproduction": "NOT RUN", "dataset_retained": False,
            "deployment_authority": False, "acceptance": "NOT RUN"}


def reproduce_held_out(declaration, predictions, *, reference_predictions, tolerance, now_ms):
    """Compare one run against the declared independent reference and block a failure.

    Both result sets are caller-supplied; this module does not execute anything and
    does not claim an independent run. A failed criterion blocks the result instead
    of being averaged away, and the declared subgroup and operating-condition
    limitations are carried into the report.
    """
    if not isinstance(declaration, dict) or declaration.get("schema") != SCHEMA:
        raise ValueError("held-out reproduction requires a declared dataset")
    if declaration["state"] != "DECLARED":
        raise ValueError("held-out reproduction requires a complete dataset declaration")
    if not isinstance(tolerance, dict) or set(tolerance) != {
            "schema", "approval_ref", "max_mean_absolute_error", "max_absolute_error"}:
        raise ValueError("invalid held-out tolerance fields")
    if (tolerance["schema"] != TOLERANCE_SCHEMA or not identity(tolerance["approval_ref"])
            or not tolerance["approval_ref"].strip()
            or not numeric(tolerance["max_mean_absolute_error"])
            or tolerance["max_mean_absolute_error"] < 0
            or not numeric(tolerance["max_absolute_error"]) or tolerance["max_absolute_error"] < 0):
        raise ValueError("unapproved held-out tolerance")
    if not isinstance(predictions, list) or not predictions or not all(numeric(v) for v in predictions):
        raise ValueError("invalid reproduction predictions")
    if (not isinstance(reference_predictions, list)
            or len(reference_predictions) != len(predictions)
            or not all(numeric(v) for v in reference_predictions)):
        raise ValueError("reference predictions are not bound to the reproduction")
    absolute = [abs(a - b) for a, b in zip(predictions, reference_predictions)]
    mean = sum(absolute) / len(absolute)
    highest = max(absolute)
    within = mean <= tolerance["max_mean_absolute_error"] and highest <= tolerance["max_absolute_error"]
    return {"schema": REPRODUCTION_SCHEMA, "dataset_ref": declaration["dataset_ref"],
            "sample_count": len(predictions), "mean_absolute_difference": mean,
            "max_absolute_difference": highest, "tolerance": dict(tolerance),
            "subgroup_limitations": list(declaration["subgroups"]),
            "operating_condition_limitations": list(declaration["operating_conditions"]),
            "state": "REPRODUCED" if within else "NOT_REPRODUCED_OUTSIDE_TOLERANCE",
            "criteria_blocked": not within, "independent_run": "CALLER_SUPPLIED",
            "execution": "NOT RUN", "deployment_authority": False, "acceptance": "NOT RUN"}
