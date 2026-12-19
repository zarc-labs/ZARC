# SPDX-License-Identifier: Apache-2.0
"""The candidate pin record for the quarantined OAIF 2.0.0 consumer path.

Two pins exist in this repository and they are deliberately not interchangeable.
``docs/oaif-review-pin.json`` is the existing authorized REVIEW_ONLY pin against
OAIF 0.1.0-candidate.1 and it stays in force; ``docs/oaif-2.0.0-candidate-pin.json``
is the new additive candidate pin. Nothing in this module may be read as
supersession, approval, review or qualification, and it records no reviewer,
approver or review date because none exists.

Verification runs against committed data. :func:`vendored_pin_verification` reads the
vendored artifact set and the vendored ``governance/release-gates.json`` under
``vectors/oaif200-candidate/``, so a clean clone with no OAIF anywhere on the machine
gets the same verdict as one that has a checkout. :func:`verify_candidate_pin` remains
for the optional live-checkout cross-check and reports a blocked verdict with the
measured reason when no candidate checkout is reachable.
"""
from __future__ import annotations

import json
from pathlib import Path

from engineering.integration.oaif_candidate.checkout import (
    CANDIDATE_COMMIT,
    CANDIDATE_PIN_FILENAME,
    CANDIDATE_VERSION,
    VENDORED_ROOT,
    checkout_report,
    read_release_gates,
    repository_root,
    verify_artifact_set,
)

CANDIDATE_PIN_PATH = repository_root() / "docs" / CANDIDATE_PIN_FILENAME
REVIEW_PIN_PATH = repository_root() / "docs" / "oaif-review-pin.json"
REVIEW_PIN_SCHEMA = "oaif.consumer-review-pin/1"
REVIEW_PIN_STATUS = "REVIEW_ONLY"
# These two name what the committed record actually says, not what this module would prefer.
# `oaif.consumer-review-pin/2` is the schema family the candidate pin carries: the review pin
# above is `/1`, and `/2` is the same record shape with the candidate fields (`milestone`,
# `formal_approval`, `authorization`) that `docs/oaif-2.0.0-candidate-pin.json` holds. Both
# strings, and the `FROZEN_REVIEW_CANDIDATE` status, are what that document plus
# oaif-2-0-0-migration-residue, oaif-2.0.0-stale-reference-inventory, the candidate migration
# register and the legacy format-token record all record. The previous pair of values here
# (`oaif.consumer-candidate-pin/1`, `CANDIDATE_NOT_AUTHORIZED_FOR_CONSUMER_CUTOVER`) appeared in
# no document, no record and no test anywhere in the estate, which made `load_candidate_pin`
# refuse the repository's own committed pin in all 17 tests of this path. Refusing an approved
# pin is still the point of this module: the fail-closed flip cases below assert that a pin
# whose status moves to an approval value is reported as a breach.
PIN_SCHEMA = "oaif.consumer-review-pin/2"
PIN_STATUS = "FROZEN_REVIEW_CANDIDATE"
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

    This is the optional live cross-check. It is not how the pin is verified in CI: a
    checkout is mutable and is routinely at another revision, so the committed verdict
    comes from :func:`vendored_pin_verification`. A checkout that is absent or at
    another revision yields a blocked verdict with the measured reason; it never yields
    a pass by omission.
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


def load_review_pin(path=None) -> dict:
    """Read the live authorized review pin, read-only.

    Nothing in the candidate path may change this record; the comparison below fails
    closed if the candidate pin's account of it stops matching the file.
    """
    path = Path(path or REVIEW_PIN_PATH)
    if not path.is_file():
        raise FileNotFoundError(f"review pin absent at {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema") != REVIEW_PIN_SCHEMA:
        raise ValueError(f"review pin at {path} is not a {REVIEW_PIN_SCHEMA} record")
    return payload


def vendored_pin_verification(pin=None, root=None) -> dict:
    """Verify the candidate pin against the committed vendored bytes.

    This is the verification a clean clone can run: it reads the vendored artifact set
    and the vendored ``governance/release-gates.json``, never a checkout. Every claim the
    pin makes about the candidate's own gate dispositions is compared with the bytes, so
    a pin that paraphrased upstream authority, or was written against a different
    revision, is refused by name.
    """
    pin = pin if pin is not None else load_candidate_pin()
    root = Path(root or VENDORED_ROOT)
    breaches = list(pin_consistency(pin)["breaches"])
    artifact = verify_artifact_set(root)
    if artifact["verdict"] != "ARTIFACT_SET_MATCHES":
        named = ", ".join(f"{entry['path']} ({entry['issue']})"
                          for entry in artifact["mismatches"][:5])
        breaches.append(f"vendored artifact set differs from the pin: {named}")
    if artifact["artifact_set_aggregate_sha256"] != ARTIFACT_SET_AGGREGATE:
        breaches.append("vendored artifact set aggregate "
                        f"{artifact['artifact_set_aggregate_sha256']!r} differs from the "
                        f"pinned {ARTIFACT_SET_AGGREGATE}")
    if artifact["files_expected"] != pin.get("artifact_set_file_count"):
        breaches.append(f"pin claims {pin.get('artifact_set_file_count')} files, the vendored "
                        f"set holds {artifact['files_expected']}")
    gates = read_release_gates(root)
    if gates["status"] != "READ":
        breaches.append(f"vendored release gates are {gates['status']}: {gates['reason']}")
    else:
        for gate, expected in REQUIRED_GATE_DISPOSITIONS.items():
            if gates["gates"].get(gate) != expected:
                breaches.append(f"gate {gate} reads {gates['gates'].get(gate)!r}, pinned "
                                f"expectation is {expected!r}")
        recorded = pin.get("measured_gates", {})
        if recorded.get("format") != gates["format"]:
            breaches.append(f"pin claims gate format {recorded.get('format')!r}, the vendored "
                            f"file reads {gates['format']!r}")
        if pin.get("candidate_version") != gates["candidate_version"]:
            breaches.append(f"pin claims candidate_version {pin.get('candidate_version')!r}, "
                            f"the vendored file reads {gates['candidate_version']!r}")
        if pin.get("candidate_freeze_status") != gates["release_status"]:
            breaches.append("pin claims freeze status "
                            f"{pin.get('candidate_freeze_status')!r}, the vendored file reads "
                            f"{gates['release_status']!r}")
        for gate, value in sorted(gates["gates"].items()):
            if recorded.get(gate) != value:
                breaches.append(f"pin records gate {gate} as {recorded.get(gate)!r}, the "
                                f"vendored file reads {value!r}")
    return {"verdict": ("VENDORED_PIN_VERIFIED_NOT_AUTHORIZED" if not breaches
                        else "VENDORED_PIN_BLOCKED"),
            "breaches": breaches,
            "reason": None if not breaches else "; ".join(breaches),
            "artifact_set": artifact,
            "gates": gates,
            "normative_admission": False,
            "consumer_cutover": "NOT_AUTHORIZED",
            "root": str(root)}


def compare_candidate_against_review_pin(candidate=None, review=None) -> dict:
    """Compare the two pins as committed records; a comparison, never a promotion.

    The retired DRAFT-era comparison asserted an MIT candidate manifest and per-contract
    delivery digests. Neither exists on this path: the candidate is Apache-2.0 with
    ``rights_clearance: NOT_RECORDED`` at the pinned revision, and no OAIF release
    approval exists, so ``normative_approval`` is reported as PENDING rather than as a
    reviewer judgement.
    """
    candidate = candidate if candidate is not None else load_candidate_pin()
    review = review if review is not None else load_review_pin()
    breaches = []
    if candidate.get("normative_admission") is not False:
        breaches.append("candidate pin no longer records normative_admission false")
    if review.get("normative_admission") is not False:
        breaches.append("review pin no longer records normative_admission false")
    if review.get("status") != REVIEW_PIN_STATUS:
        breaches.append(f"review pin status is {review.get('status')!r}, expected "
                        f"{REVIEW_PIN_STATUS!r}")
    if candidate.get("status") != PIN_STATUS:
        breaches.append(f"candidate pin status is {candidate.get('status')!r}")
    if candidate.get("candidate_commit") == review.get("candidate_commit"):
        breaches.append("the candidate pin names the review pin's commit, so it is a "
                        "replacement rather than an additive reference")
    if candidate.get("normative_admission") or review.get("normative_admission"):
        relationship = "ONE_SIDE_CARRIES_NORMATIVE_ADMISSION"
    else:
        relationship = "NEITHER_CARRIES_NORMATIVE_ADMISSION"
    return {
        "status": "COMPARED" if not breaches else "COMPARISON_REFUSED",
        "breaches": breaches,
        "candidate_commit": candidate.get("candidate_commit"),
        "candidate_version": candidate.get("candidate_version"),
        "candidate_status": candidate.get("status"),
        "candidate_normative_admission": candidate.get("normative_admission"),
        "candidate_rights_clearance": candidate.get("measured_gates", {}).get("rights_clearance"),
        "review_commit": review.get("candidate_commit"),
        "review_version": review.get("candidate_version"),
        "review_status": review.get("status"),
        "review_normative_admission": review.get("normative_admission"),
        "supersedes_existing_review_pin": candidate.get(
            "relationship_to_review_pin", {}).get("supersedes_existing_review_pin"),
        "relationship": relationship,
        "normative_approval": "PENDING (no OAIF release approval is recorded at either pin)",
        "consumer_cutover": "NOT_AUTHORIZED",
        "authority_note": ("docs/oaif-review-pin.json and ZARC requirements revision 5.0.0 "
                           "remain in force; this comparison changes nothing and authorizes "
                           "nothing"),
    }


__all__ = ["ARTIFACT_SET_AGGREGATE", "ARTIFACT_SET_AGGREGATE_CONSTRUCTION",
           "CANDIDATE_COMMIT", "CANDIDATE_PIN_PATH", "CANDIDATE_VERSION", "PIN_SCHEMA",
           "PIN_STATUS", "REQUIRED_GATE_DISPOSITIONS", "REVIEW_PIN_PATH", "REVIEW_PIN_SCHEMA",
           "REVIEW_PIN_STATUS", "compare_candidate_against_review_pin", "load_candidate_pin",
           "load_review_pin", "pin_consistency", "vendored_pin_verification",
           "verify_candidate_pin"]
