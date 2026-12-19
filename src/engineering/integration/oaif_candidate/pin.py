# SPDX-License-Identifier: Apache-2.0
"""The candidate pin record for the quarantined OAIF 2.0.0 consumer path.

Two pins exist in this repository and they are deliberately not interchangeable.
``docs/oaif-review-pin.json`` is the existing authorized REVIEW_ONLY pin against
OAIF 0.1.0-candidate.1 and it stays in force; ``docs/oaif-2.0.0-candidate-pin.json``
is the new additive candidate pin. Nothing in this module may be read as
supersession, approval, review or qualification, and it records no reviewer,
approver or review date because none exists.
"""
from __future__ import annotations

import json
from pathlib import Path

from engineering.integration.oaif_candidate.checkout import (
    CANDIDATE_COMMIT,
    CANDIDATE_PIN_FILENAME,
    CANDIDATE_VERSION,
    checkout_report,
    repository_root,
)

CANDIDATE_PIN_PATH = repository_root() / "docs" / CANDIDATE_PIN_FILENAME
PIN_SCHEMA = "oaif.consumer-candidate-pin/1"
PIN_STATUS = "CANDIDATE_NOT_AUTHORIZED_FOR_CONSUMER_CUTOVER"
ARTIFACT_SET_AGGREGATE = (
    "7ce9c92a800641dbd796aea259b66265ccbf78e0a8c45ec97d826074d7e0a595")
ARTIFACT_SET_AGGREGATE_CONSTRUCTION = (
    "sha256 over, for each of the 44 paths in sorted order, the forward-slash path bytes, "
    "one NUL, then the exact file bytes")
REQUIRED_GATE_DISPOSITIONS = {
    "normative_admission": "NOT_APPROVED",
    "consumer_cutover": "NOT_AUTHORIZED",
    "release_authorization": "NOT_GRANTED",
    "independent_review": "NOT_RUN",
    "rights_clearance": "NOT_RECORDED",
    "production_qualification": "NOT_RUN",
}


def load_candidate_pin(path=None) -> dict:
    """Read the candidate pin, refusing a silently-empty read."""
    path = Path(path or CANDIDATE_PIN_PATH)
    if not path.is_file():
        raise FileNotFoundError(f"candidate pin absent at {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema") != PIN_SCHEMA:
        raise ValueError(f"candidate pin at {path} is not a {PIN_SCHEMA} record")
    return payload


def pin_consistency(pin=None) -> dict:
    """Check the fields the consumer path depends on, without touching a checkout."""
    pin = pin or load_candidate_pin()
    breaches = []
    if pin.get("status") != PIN_STATUS:
        breaches.append(f"status is {pin.get('status')!r}, expected {PIN_STATUS!r}")
    if pin.get("candidate_commit") != CANDIDATE_COMMIT:
        breaches.append("candidate_commit does not equal the frozen review revision")
    if pin.get("candidate_version") != CANDIDATE_VERSION:
        breaches.append("candidate_version is not 2.0.0")
    if pin.get("normative_admission") is not False:
        breaches.append("normative_admission must be recorded false")
    if pin.get("consumer_cutover_authorized") is not False:
        breaches.append("consumer_cutover_authorized must be recorded false")
    relationship = pin.get("relationship_to_review_pin", {})
    if relationship.get("supersedes_existing_review_pin") is not False:
        breaches.append("the candidate pin must not supersede the review pin")
    if relationship.get("existing_review_pin_status") != "REVIEW_ONLY":
        breaches.append("the review pin status must stay recorded as REVIEW_ONLY")
    if pin.get("artifact_set_aggregate_sha256") != ARTIFACT_SET_AGGREGATE:
        breaches.append("artifact_set_aggregate_sha256 does not match the reproducible value")
    if pin.get("claims", {}).get("product_acceptance") != "NOT RUN":
        breaches.append("product acceptance must stay NOT RUN")
    return {"verdict": "CONSISTENT" if not breaches else "INCONSISTENT",
            "breaches": breaches}


def verify_candidate_pin(root=None) -> dict:
    """Compare the pin against a reachable checkout and the candidate's own gates.

    A checkout that is absent or at another revision yields a blocked verdict with
    the measured reason; it never yields a pass by omission.
    """
    pin = load_candidate_pin()
    report = checkout_report(root)
    result = {"pin": pin, "checkout": report, "verdict": "PIN_BLOCKED",
              "breaches": [], "reason": report.get("reason")}
    if report["status"] != "CANDIDATE_PRESENT_NOT_AUTHORIZED":
        return result
    breaches = []
    if report["revision"] not in ("UNAVAILABLE", CANDIDATE_COMMIT):
        breaches.append(f"checkout revision {report['revision']} differs from the pinned commit")
    artifact = report["artifact_set"]
    if artifact["verdict"] != "ARTIFACT_SET_MATCHES":
        breaches.append("artifact set bytes differ from the pinned values")
    if artifact["artifact_set_aggregate_sha256"] != ARTIFACT_SET_AGGREGATE:
        breaches.append("artifact set aggregate differs from the pinned value")
    gates = report["gates"]["gates"]
    for gate, expected in REQUIRED_GATE_DISPOSITIONS.items():
        if gates.get(gate) != expected:
            breaches.append(f"gate {gate} reads {gates.get(gate)!r}, pinned expectation "
                            f"is {expected!r}")
    result["breaches"] = breaches
    if not breaches and report["revision"] == CANDIDATE_COMMIT:
        result["verdict"] = "PIN_CANDIDATE_VERIFIED_NOT_AUTHORIZED"
    elif not breaches:
        result["verdict"] = "PIN_CONTENT_VERIFIED_REVISION_UNRESOLVED"
    result["reason"] = None if not breaches else "; ".join(breaches)
    return result


__all__ = ["ARTIFACT_SET_AGGREGATE", "ARTIFACT_SET_AGGREGATE_CONSTRUCTION",
           "CANDIDATE_COMMIT", "CANDIDATE_PIN_PATH", "CANDIDATE_VERSION", "PIN_SCHEMA",
           "PIN_STATUS", "REQUIRED_GATE_DISPOSITIONS", "load_candidate_pin",
           "pin_consistency", "verify_candidate_pin"]
