"""Deterministic proposal gate; no actuation, execution, or self-approval authority."""
# SPDX-License-Identifier: Apache-2.0
from engineering.local_exchange.serialization import sha256_object
from .composition import validate_exact_fields, is_bounded_integer, is_valid_identifier

ALLOWED={"recommend-test","recommend-review","recommend-documentation"}
def gate(proposal, registry, *, now_ms, authorized, minimum_confidence_permille=800):
    validate_exact_fields(proposal,("model_id","model_sha256","input_sha256","kind","created_ms","expires_ms","confidence_permille","domain","target","proposed_value"))
    p=proposal
    if not is_bounded_integer(now_ms) or not is_bounded_integer(minimum_confidence_permille,1000):
        raise ValueError("invalid policy time or confidence")
    if not all(is_valid_identifier(p[k]) for k in ("model_id","kind","domain","target")) or not all(is_bounded_integer(p[k]) for k in ("created_ms","expires_ms")) or not is_bounded_integer(p["confidence_permille"],1000):
        raise ValueError("invalid proposal")
    if any(not isinstance(p[k],str) or len(p[k])!=64 or any(c not in "0123456789abcdef" for c in p[k]) for k in ("model_sha256","input_sha256")):
        raise ValueError("invalid proposal provenance")
    if not isinstance(p["proposed_value"],str) or len(p["proposed_value"])>256:
        raise ValueError("proposal outside bounded advisory format")
    model=registry.get(p["model_id"])
    reasons=[]
    if authorized is not True: reasons.append("UNAUTHORIZED")
    if not model or model.get("digest")!=p["model_sha256"] or model.get("domain")!=p["domain"]: reasons.append("MODEL_NOT_ADMITTED")
    if p["kind"] not in ALLOWED: reasons.append("FORBIDDEN_AUTHORITY")
    # Validity windows are half-open [created_ms, expires_ms): a record is
    # current strictly before its expiry instant (matches the approval gate).
    if not p["created_ms"]<=now_ms<p["expires_ms"]: reasons.append("STALE_OR_FUTURE")
    if p["confidence_permille"]<minimum_confidence_permille: reasons.append("LOW_CONFIDENCE")
    return {"schema":"zarc.advisory-decision/1","proposal_sha256":sha256_object(p),
            "decision":"REJECT" if reasons else "REVIEW_CANDIDATE","reasons":reasons,
            "execution_authority":False,"acceptance_authority":False,"acceptance":"NOT RUN"}


# ZARC-ENG-023: preflight review only; never invokes an external AI provider.
DATA_CLASSES = ("PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED")
MAX_ITEMS = 256


def review_external_ai_inputs(policy, request, approval, *, expected_policy_sha256,
                              expected_request_sha256, expected_approval_sha256,
                              now_ms):
    """Review independently pinned metadata; do not send or read artifact contents."""
    from copy import deepcopy

    def require(ok, reason):
        if not ok:
            raise ValueError(reason)

    def fields(obj, keys):
        return type(obj) is dict and set(obj) == set(keys)

    def pin(value):
        return (type(value) is str and len(value) == 64
                and all(c in "0123456789abcdef" for c in value))

    def ids(values):
        return (type(values) is list and 1 <= len(values) <= MAX_ITEMS
                and all(is_valid_identifier(x) for x in values)
                and len(set(values)) == len(values))

    def timestamp(value):
        return is_bounded_integer(value, 2**63 - 1)

    require(timestamp(now_ms), "invalid review time")
    require(fields(policy, ("schema", "tool", "tool_version", "locations", "purposes",
                            "permitted_classes", "reviewers", "retention_limit_days",
                            "training_allowed"))
            and policy["schema"] == "zarc.external-ai-policy/1"
            and all(is_valid_identifier(policy[k]) for k in ("tool", "tool_version"))
            and all(ids(policy[k]) for k in ("locations", "purposes", "reviewers"))
            and ids(policy["permitted_classes"])
            and set(policy["permitted_classes"]) <= set(DATA_CLASSES) - {"RESTRICTED"}
            and is_bounded_integer(policy["retention_limit_days"], 365)
            and type(policy["training_allowed"]) is bool, "invalid AI data policy")
    require(fields(request, ("schema", "tool", "tool_version", "location", "purpose",
                             "requester", "retention_days", "training", "items"))
            and request["schema"] == "zarc.external-ai-request/1"
            and all(is_valid_identifier(request[k]) for k in
                    ("tool", "tool_version", "location", "purpose", "requester"))
            and is_bounded_integer(request["retention_days"], 365)
            and type(request["training"]) is bool
            and type(request["items"]) is list and 1 <= len(request["items"]) <= MAX_ITEMS,
            "invalid AI request")
    seen = set()
    for item in request["items"]:
        require(fields(item, ("id", "sha256", "classification", "owner"))
                and is_valid_identifier(item["id"]) and is_valid_identifier(item["owner"])
                and pin(item["sha256"]) and item["classification"] in DATA_CLASSES,
                "invalid artifact classification")
        require(item["id"] not in seen, "duplicate artifact identity")
        seen.add(item["id"])
    require(pin(expected_policy_sha256) and pin(expected_request_sha256)
            and sha256_object(policy) == expected_policy_sha256
            and sha256_object(request) == expected_request_sha256,
            "policy or request digest mismatch")

    reasons = []
    for key in ("tool", "tool_version"):
        if request[key] != policy[key]:
            reasons.append("TOOL_IDENTITY_MISMATCH")
            break
    if request["location"] not in policy["locations"]:
        reasons.append("LOCATION_NOT_PERMITTED")
    if request["purpose"] not in policy["purposes"]:
        reasons.append("PURPOSE_NOT_PERMITTED")
    if request["retention_days"] > policy["retention_limit_days"]:
        reasons.append("RETENTION_EXCEEDS_POLICY")
    if request["training"] and not policy["training_allowed"]:
        reasons.append("TRAINING_NOT_PERMITTED")
    items = []
    for item in request["items"]:
        allowed = item["classification"] in policy["permitted_classes"]
        items.append({"id": item["id"], "sha256": item["sha256"],
                      "classification": item["classification"], "owner": item["owner"],
                      "eligibility": "CANDIDATE" if allowed else "EXCLUDED"})
    if any(item["eligibility"] == "EXCLUDED" for item in items):
        reasons.append("RESTRICTED_OR_UNALLOCATED_DATA")
    if approval is None:
        require(expected_approval_sha256 is None, "approval pin without approval")
        reasons.append("APPROVAL_MISSING")
    else:
        require(fields(approval, ("schema", "policy_sha256", "request_sha256",
                                  "reviewer", "decision", "created_ms", "expires_ms"))
                and approval["schema"] == "zarc.external-ai-review/1"
                and pin(approval["policy_sha256"]) and pin(approval["request_sha256"])
                and is_valid_identifier(approval["reviewer"])
                and approval["decision"] in ("ALLOW_REVIEW", "DENY")
                and timestamp(approval["created_ms"]) and timestamp(approval["expires_ms"])
                and approval["created_ms"] < approval["expires_ms"], "invalid approval record")
        require(pin(expected_approval_sha256) and sha256_object(approval) == expected_approval_sha256,
                "approval digest mismatch")
        if (approval["policy_sha256"] != expected_policy_sha256
                or approval["request_sha256"] != expected_request_sha256):
            reasons.append("APPROVAL_SCOPE_MISMATCH")
        if (approval["reviewer"] not in policy["reviewers"]
                or approval["reviewer"] == request["requester"]):
            reasons.append("REVIEWER_NOT_ALLOCATED")
        if not approval["created_ms"] <= now_ms < approval["expires_ms"]:
            reasons.append("APPROVAL_NOT_CURRENT")
        if approval["decision"] != "ALLOW_REVIEW":
            reasons.append("APPROVAL_DENIED")
    result = {"schema": "zarc.external-ai-eligibility/1", "policy_sha256": expected_policy_sha256,
              "request_sha256": expected_request_sha256, "approval_sha256": expected_approval_sha256,
              "tool": request["tool"], "tool_version": request["tool_version"],
              "location": request["location"], "purpose": request["purpose"],
              "reviewed_at_ms": now_ms, "items": items, "approval": deepcopy(approval),
              "decision": "HOLD" if reasons else "ELIGIBLE_FOR_AUTHORIZED_REVIEW",
              "reasons": reasons, "transfer_authority": False,
              "approval_authenticity": "NOT VERIFIED", "acceptance": "NOT RUN"}
    result["report_sha256"] = sha256_object(result)
    return result
