"""Detached synthetic recipient review decisions, never product acceptance."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json
from pathlib import Path

from engineering.services.trust import (
    MAX_KEY, MAX_RECORD, SIGNATURE_BYTES, read_exact, sign_development, verify_detached,
)
from .serialization import canonical_bytes, sha256_object

ACTIONS = {"DEFERRED", "RETEST_REQUIRED", "REVIEW_COMPLETE_SYNTHETIC"}
DECISION_SCHEMA = "synthetic.one-to-many-recipient-decision/1"


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _identifier(value):
    return isinstance(value, str) and 1 <= len(value) <= 80 and all(
        c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in value
    )


def _digest(value):
    return isinstance(value, str) and len(value) == 64 and all(
        c in "0123456789abcdef" for c in value
    )


def prepare_decision(review: dict, *, expected_recipient: str,
                     reviewer_id: str, action: str, rationale: str) -> dict:
    """Prepare an explicit local development action, not an acceptance decision."""
    _require(isinstance(review, dict)
             and review.get("schema") == "synthetic.one-to-many-recipient-review/1"
             and review.get("review_checks") == "PASS"
             and review.get("recipient_decision") == "NOT_RECORDED"
             and review.get("acceptance") == "NOT RUN"
             and review.get("conformance") == "C0",
             "invalid or already decided review")
    _require(_identifier(expected_recipient)
             and review.get("recipient_id") == expected_recipient
             and _identifier(review.get("configuration_id"))
             and _identifier(reviewer_id),
             "review identity mismatch")
    _require(_digest(review.get("source_record_sha256"))
             and _digest(review.get("source_manifest_sha256"))
             and _digest(review.get("profile_sha256")), "missing review provenance")
    _require(isinstance(action, str) and action in ACTIONS, "unsupported synthetic action")
    _require(isinstance(rationale, str) and 1 <= len(rationale.strip()) <= 1024
             and rationale == rationale.strip(), "explicit bounded rationale required")
    if action == "REVIEW_COMPLETE_SYNTHETIC":
        _require(review.get("review_required") is False
                 and review.get("reference_equivalence") == "MATCHED LOCAL SYNTHETIC SOURCE",
                 "unresolved or unverified review cannot be completed")
    return {
        "schema": DECISION_SCHEMA,
        "recipient_id": expected_recipient,
        "configuration_id": review["configuration_id"],
        "reviewer_id": reviewer_id,
        "review_sha256": sha256_object(review),
        "source_record_sha256": review["source_record_sha256"],
        "source_manifest_sha256": review["source_manifest_sha256"],
        "profile_sha256": review["profile_sha256"],
        "action": action,
        "rationale": rationale,
        "authority": "SYNTHETIC_DEVELOPMENT_ONLY",
        "acceptance": "NOT RUN",
        "conformance": "C0",
    }


def sign_decision(decision: dict, private_key: Path) -> bytes:
    """Caller supplies and controls the development key; no keys are persisted."""
    return sign_development(canonical_bytes(decision), private_key)


def verify_decision(data: bytes, signature: bytes, public_pem: bytes, *,
                    trusted_key_sha256: str, expected_recipient: str,
                    expected_reviewer: str, expected_review_sha256: str,
                    review: dict) -> dict:
    """Verify exact bytes against a separately configured synthetic reviewer pin.

    Key ownership and authority must be established outside this function.
    This verifies a development action only, never supplier evidence acceptance.
    """
    proof = verify_detached(data, signature, public_pem, trusted_key_sha256)
    _require(_digest(expected_review_sha256)
             and sha256_object(review) == expected_review_sha256,
             "review does not match expected pin")
    try:
        decision = json.loads(data)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("invalid decision JSON") from exc
    _require(isinstance(decision, dict), "invalid decision object")
    expected = prepare_decision(
        review, expected_recipient=expected_recipient, reviewer_id=expected_reviewer,
        action=decision.get("action"), rationale=decision.get("rationale"))
    _require(canonical_bytes(expected) == data,
             "signed decision differs from expected review scope")
    return {
        "schema": "synthetic.one-to-many-decision-verification/1",
        "decision": expected,
        "signature": proof["signature"],
        "trusted_key_sha256": proof["trusted_key_sha256"],
        "signed_record_sha256": proof["signed_record_sha256"],
        "independent_organization": "NOT VERIFIED",
        "acceptance": "NOT RUN",
        "conformance": "C0",
    }


def verify_decision_files(decision_path: Path, signature_path: Path,
                          public_key_path: Path, **context) -> dict:
    """Read bounded, regular files through the existing trust provider."""
    return verify_decision(read_exact(decision_path, MAX_RECORD),
                           read_exact(signature_path, SIGNATURE_BYTES),
                           read_exact(public_key_path, MAX_KEY), **context)
