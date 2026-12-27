# SPDX-License-Identifier: Apache-2.0
"""Member availability advertisement for a pinned OAIF interface declaration.

OAIF makes availability an explicit obligation on the provider side
(``specification/core.md``): "A member omitting availability is required" and "An omitted
optional member MUST be advertised unavailable and MUST NOT be offered as a partially
conforming implementation". This module turns that into a consumer-side disposition a ZARC
caller can branch on. It never reports a partial conformance, and a blocked outcome is
terminal: the record carries ``conformance_claim: NONE`` so nothing downstream can read an
approval out of it.
"""
from __future__ import annotations

from engineering.integration.oaif.contracts import validate_declaration

BLOCKED = "REQUIRED_MAPPING_BLOCKED"
REVIEW = "REVIEW_REQUIRED"
SUPPORTED = "SUPPORTED_DECLARATION"


def member_availability(document: dict, name: str) -> str:
    """Return the declared availability, applying the ``required`` default."""
    member = document["members"][name]
    return member.get("availability", "required")


def advertise(document: dict, supported_members) -> dict:
    """Advertise which contract members a provider actually supports.

    ``supported_members`` is the provider's own claim; names outside the contract
    are refused rather than dropped, because dropping them would let a stale
    provider declaration read as conformance.
    """
    admission = validate_declaration(document, kind="interface")
    if admission["status"] in ("REFUSED", "INVALID"):
        return {"status": "INVALID_DECLARATION",
                "admission": admission["status"],
                "errors": admission["errors"],
                "unknown_members": [],
                "blocked_required_members": [],
                "unavailable_members": [],
                "advertised": {},
                "conformance_claim": "NONE",
                "partial_conformance": False,
                "release_eligibility": "BLOCKED"}
    declared = set(document["members"])
    claimed = set(supported_members)
    unknown = sorted(claimed - declared)
    if unknown:
        return {"status": "INVALID_MEMBER_DECLARATION",
                "unknown_members": unknown,
                "blocked_required_members": [],
                "unavailable_members": sorted(declared),
                "advertised": {},
                "conformance_claim": "NONE",
                "partial_conformance": False,
                "release_eligibility": "BLOCKED"}
    unavailable = sorted(declared - claimed)
    blocked = [name for name in unavailable
               if member_availability(document, name) == "required"]
    degraded = [name for name in unavailable if name not in blocked]
    advertised = {name: ("unavailable" if name in unavailable else "available")
                  for name in sorted(declared)}
    status = BLOCKED if blocked else (REVIEW if degraded else SUPPORTED)
    return {
        "status": status,
        "contract": document["id"],
        "version": document["version"],
        "advertised": advertised,
        "blocked_required_members": blocked,
        "unavailable_optional_members": degraded,
        "unknown_members": [],
        "conformance_claim": "NONE",
        "partial_conformance": False,
        "profile_selection_is_certification": False,
        "runtime_conformance": "NOT_ASSESSED",
        "release_eligibility": "BLOCKED",
    }


__all__ = ["BLOCKED", "REVIEW", "SUPPORTED", "advertise", "member_availability"]
