# SPDX-License-Identifier: Apache-2.0
"""Explicit reuse contracts for engineering evidence and artifacts (ZARC-EVD-002).

A reusable engineering artifact is only reusable under an explicit contract
naming its identity, permitted scope, validity window and invalidation
triggers. Reuse is refused -- never silently assumed -- whenever identity,
scope, validity or triggers do not hold. Cross-configuration reuse is always
refused here, consistent with the one-to-many delivery rule that supplier
evidence is not a permission to reuse across OEM configurations.

This module decides contract conformance offline. It is not a legal
authorization, it does not certify a product, and independent organizational
adoption of reused artifacts remains a separate gate.
"""

from __future__ import annotations

import re

from .serialization import sha256_object

REUSE_CONTRACT_SCHEMA = "zarc.evidence-reuse-contract/1"
REUSE_REQUEST_SCHEMA = "zarc.evidence-reuse-request/1"
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,119}")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _identifier(value) -> bool:
    return isinstance(value, str) and IDENT.fullmatch(value) is not None


def _exact(value: dict, keys, message: str) -> None:
    _require(isinstance(value, dict) and set(value) == set(keys), message)


def _nonempty_list(value, maximum=256) -> bool:
    return (isinstance(value, list) and 1 <= len(value) <= maximum
            and all(_identifier(item) for item in value)
            and len(set(value)) == len(value))


def validate_reuse_contract(document) -> dict:
    """Validate a zarc.evidence-reuse-contract/1 record.

    All four contract dimensions the requirement names -- identity, scope,
    validity and invalidation triggers -- must be present and explicit.
    """
    _exact(document, ("schema", "contract_id", "evidence_id", "supplier", "recipient",
                      "scope", "validity", "invalidation_triggers"),
           "invalid reuse-contract shape")
    _require(document["schema"] == REUSE_CONTRACT_SCHEMA, "invalid reuse-contract schema")
    _require(_identifier(document["contract_id"]), "invalid contract id")
    _require(_identifier(document["evidence_id"]), "invalid evidence id")
    _require(_identifier(document["supplier"]) and _identifier(document["recipient"]),
             "invalid contract parties")
    _require(document["supplier"] != document["recipient"],
             "supplier and recipient must be distinct parties")

    scope = document["scope"]
    _exact(scope, ("configuration_ids", "profiles", "requirement_ids"), "invalid scope shape")
    _require(_nonempty_list(scope["configuration_ids"]), "scope must name configurations")
    _require(_nonempty_list(scope["profiles"]), "scope must name profiles")
    _require(_nonempty_list(scope["requirement_ids"]), "scope must name requirements")

    validity = document["validity"]
    _exact(validity, ("valid_from", "valid_until"), "invalid validity shape")
    for field_name in ("valid_from", "valid_until"):
        _require(isinstance(validity[field_name], str)
                 and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",
                                 validity[field_name]) is not None,
                 f"validity {field_name} must be a UTC timestamp")
    _require(validity["valid_from"] <= validity["valid_until"],
             "validity window is inverted")

    triggers = document["invalidation_triggers"]
    _require(_nonempty_list(triggers), "invalidation triggers must be explicit and non-empty")
    return dict(document)


def validate_reuse_request(document) -> dict:
    """Validate a zarc.evidence-reuse-request/1 record."""
    _exact(document, ("schema", "request_id", "evidence_id", "recipient",
                      "configuration_id", "profile", "requirement_ids",
                      "invalidated", "triggered", "as_utc"),
           "invalid reuse-request shape")
    _require(document["schema"] == REUSE_REQUEST_SCHEMA, "invalid reuse-request schema")
    _require(_identifier(document["request_id"]), "invalid request id")
    _require(_identifier(document["evidence_id"]), "invalid evidence id")
    _require(_identifier(document["recipient"]), "invalid recipient")
    _require(_identifier(document["configuration_id"]), "invalid configuration id")
    _require(_identifier(document["profile"]), "invalid profile")
    _require(_nonempty_list(document["requirement_ids"], maximum=64),
             "request must name the requirements it reuses the artifact for")
    _require(isinstance(document["invalidated"], bool), "invalidated flag must be explicit")
    _require(isinstance(document["triggered"], list)
             and all(_identifier(item) for item in document["triggered"]),
             "triggered list must be explicit")
    _require(isinstance(document["as_utc"], str)
             and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",
                             document["as_utc"]) is not None,
             "as_utc must be a UTC timestamp")
    return dict(document)


def assess_reuse(contract: dict, request: dict) -> dict:
    """Decide REUSED or REFUSED against the contract; never a silent reuse.

    Every refusal names its reasons. A REUSED decision binds the contract and
    request identities by digest so the decision record is tamper-evident.
    """
    contract = validate_reuse_contract(contract)
    request = validate_reuse_request(request)

    reasons: list[str] = []
    if request["evidence_id"] != contract["evidence_id"]:
        reasons.append("IDENTITY_MISMATCH")
    if request["recipient"] != contract["recipient"]:
        reasons.append("RECIPIENT_MISMATCH")
    scope = contract["scope"]
    if request["configuration_id"] not in scope["configuration_ids"]:
        reasons.append("CONFIGURATION_OUT_OF_SCOPE")
    if request["profile"] not in scope["profiles"]:
        reasons.append("PROFILE_OUT_OF_SCOPE")
    uncovered = sorted(set(request["requirement_ids"]) - set(scope["requirement_ids"]))
    if uncovered:
        reasons.append("REQUIREMENTS_OUT_OF_SCOPE:" + ",".join(uncovered))
    if request["invalidated"]:
        reasons.append("EVIDENCE_INVALIDATED")
    validity = contract["validity"]
    if not validity["valid_from"] <= request["as_utc"] <= validity["valid_until"]:
        reasons.append("OUTSIDE_VALIDITY_WINDOW")
    fired = sorted(set(request["triggered"]) & set(contract["invalidation_triggers"]))
    if fired:
        reasons.append("INVALIDATION_TRIGGER_FIRED:" + ",".join(fired))

    decision = "REFUSED" if reasons else "REUSED"
    return {
        "schema": "zarc.evidence-reuse-decision/1",
        "decision_id": f"REUSE-{sha256_object({'contract': contract['contract_id'], 'request': request['request_id']})[:16].upper()}",
        "contract_id": contract["contract_id"],
        "contract_sha256": sha256_object(contract),
        "request_id": request["request_id"],
        "evidence_id": request["evidence_id"],
        "decision": decision,
        "reasons": reasons,
        "cross_configuration_reuse_authorized": False,
        "limitations": [
            "Contract conformance only; not a legal authorization or a product certification.",
            "Reused artifacts still require recipient-side re-verification under ZARC-VER-006.",
        ],
    }