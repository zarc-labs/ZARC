"""Approval gate for a production model revision; never a deployment authority."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json

from .inference_input_quality import digest, identity, time_value


def _identity_sha256(value):
    """Canonical identity of a declared mapping; not a signature and not an approval."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode("utf-8")).hexdigest()


def _runtime_label(value):
    """A declared runtime label; the admitted fixture ids carry a slash, so no identifier regex."""
    return isinstance(value, str) and 0 < len(value) <= 80

SCHEMA = "zarc.model-revision-approval/1"
REVISION_FIELDS = ("schema", "model_id", "revision", "artifact_sha256", "change_type",
                   "change_impact_sha256", "retraining_record_sha256")
EVALUATION_FIELDS = ("schema", "model_sha256", "samples_sha256", "runtime", "repeat_count",
                     "prediction_sha256", "fixture_result", "deployment_authority", "acceptance")
MAX_REPEATS = 16


def _revision(revision):
    if not isinstance(revision, dict) or set(revision) != set(REVISION_FIELDS):
        raise ValueError("invalid model revision fields")
    if (revision["schema"] != "zarc.model-revision/1"
            or not identity(revision["model_id"]) or not identity(revision["revision"])
            or not digest(revision["artifact_sha256"])
            or not identity(revision["change_type"])
            or not digest(revision["change_impact_sha256"])):
        raise ValueError("invalid model revision identity")
    record = revision["retraining_record_sha256"]
    if revision["change_type"] == "retraining":
        if not digest(record):
            raise ValueError("retraining revision requires a versioned training record")
    elif record is not None:
        raise ValueError("non-retraining revision must not claim a training record")
    return dict(revision)


def approve_revision(revision, evaluation, *, policy, now_ms):
    """Hold an unevaluated revision and trace an approved one to its evidence.

    An unevaluated model revision fails approval. A revision that clears the declared
    gate is traced to its evaluation, change-impact and policy identities; the
    accountable-review reference is a declared identifier only, never a recorded human
    approval, and no deployment or recovery authority follows from this result.
    Deployment admission is governed by ZARC-ADOPT-061 and recovery by ZARC-ADOPT-062.
    """
    if not isinstance(policy, dict) or set(policy) != {
            "schema", "policy_ref", "model_id", "allowed_change_types",
            "approval_record_sha256", "independent_evaluator_ref"}:
        raise ValueError("invalid revision approval policy fields")
    if (policy["schema"] != "zarc.model-revision-policy/1"
            or not identity(policy["policy_ref"]) or not identity(policy["model_id"])
            or not isinstance(policy["allowed_change_types"], list) or not policy["allowed_change_types"]
            or not all(identity(v) for v in policy["allowed_change_types"])
            or not digest(policy["approval_record_sha256"])
            or not identity(policy["independent_evaluator_ref"])
            or not time_value(now_ms)):
        raise ValueError("invalid revision approval policy")
    revision = _revision(revision)
    if revision["model_id"] != policy["model_id"]:
        raise ValueError("revision does not belong to the governed model")
    if revision["change_type"] not in policy["allowed_change_types"]:
        raise ValueError("unadmitted change type for this revision")
    if evaluation is None:
        return _held(revision, policy, "HELD_UNEVALUATED", None)
    if not isinstance(evaluation, dict) or set(evaluation) != set(EVALUATION_FIELDS):
        raise ValueError("invalid evaluation record fields")
    if (not identity(evaluation["schema"]) or not digest(evaluation["samples_sha256"])
            or not _runtime_label(evaluation["runtime"])
            or type(evaluation["repeat_count"]) is not int or not 1 <= evaluation["repeat_count"] <= MAX_REPEATS
            or not isinstance(evaluation["prediction_sha256"], list) or not evaluation["prediction_sha256"]
            or not all(digest(v) for v in evaluation["prediction_sha256"])):
        raise ValueError("invalid evaluation content")
    if evaluation["model_sha256"] != revision["artifact_sha256"]:
        return _held(revision, policy, "REFUSED_IDENTITY_MISMATCH", evaluation)
    if evaluation["deployment_authority"] is not False or evaluation["acceptance"] != "NOT RUN":
        return _held(revision, policy, "REFUSED_AUTHORITY_CLAIM", evaluation)
    if evaluation["fixture_result"] != "PASS":
        return _held(revision, policy, "HELD_QUALITY_FAILURE", evaluation)
    trace = {"model_id": revision["model_id"], "revision": revision["revision"],
             "artifact_sha256": revision["artifact_sha256"], "change_type": revision["change_type"],
             "change_impact_sha256": revision["change_impact_sha256"],
             "retraining_record_sha256": revision["retraining_record_sha256"],
             "evaluation_sha256": _identity_sha256(evaluation),
             "policy_ref": policy["policy_ref"],
             "policy_sha256": _identity_sha256(policy)}
    return {"schema": SCHEMA, "state": "APPROVED_DECLARED_TRACE", "revision": revision["revision"],
            "trace": trace, "accountable_review": "DECLARED_REFERENCE_ONLY",
            "independent_review": "NOT RUN", "deployment_admission": "ZARC-ADOPT-061",
            "recovery_governance": "ZARC-ADOPT-062", "deployment_authority": False,
            "acceptance": "NOT RUN"}


def _held(revision, policy, state, evaluation):
    return {"schema": SCHEMA, "state": state, "revision": revision["revision"],
            "artifact_sha256": revision["artifact_sha256"],
            "evaluation_present": evaluation is not None,
            "policy_ref": policy["policy_ref"], "trace": None,
            "accountable_review": "DECLARED_REFERENCE_ONLY", "independent_review": "NOT RUN",
            "deployment_admission": "ZARC-ADOPT-061", "recovery_governance": "ZARC-ADOPT-062",
            "deployment_authority": False, "acceptance": "NOT RUN"}
