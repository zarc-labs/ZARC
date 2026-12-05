"""Deterministic proposal gate; no actuation, execution, or self-approval authority."""
# SPDX-License-Identifier: MIT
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
    if not p["created_ms"]<=now_ms<=p["expires_ms"]: reasons.append("STALE_OR_FUTURE")
    if p["confidence_permille"]<minimum_confidence_permille: reasons.append("LOW_CONFIDENCE")
    return {"schema":"zarc.advisory-decision/1","proposal_sha256":sha256_object(p),
            "decision":"REJECT" if reasons else "REVIEW_CANDIDATE","reasons":reasons,
            "execution_authority":False,"acceptance_authority":False,"acceptance":"NOT RUN"}
