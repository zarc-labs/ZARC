# SPDX-License-Identifier: Apache-2.0
"""Draft OAIF negotiation adapters against the draft profile.

Two review negotiation models are provided:

- ``negotiate_compatibility`` models ``draft.oaif.compatibility/1``: endpoints
  declare exact ``(major, minor)`` revision pairs, offered and required
  features; the lexicographically greatest exact common revision is selected
  and the feature set is the intersection, with no fallback outside the
  intersection.
- ``negotiate_admission`` models ``draft.oaif.negotiated-admission/1``:
  endpoints declare a contract ID and supported exact revisions, each with a
  semantic digest, representation identifiers, offered and required features.
  A revision is eligible only when its registry digest agrees on both sides, a
  representation is shared, and every required feature is mutually offered.
  The greatest numerical revision is selected, then the lexicographically first
  shared representation. No implicit version conversion occurs.

Negotiation does not authenticate endpoints and grants no actuation authority.
No product or production admission follows. These are DRAFT, NON-NORMATIVE
review models operating on parsed values, not a standardized transport.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from engineering.integration.oaif_consumer.observation import (
    ENVELOPE_CONTRACT, admit_envelope,
)

_REVISION = re.compile(r"(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})")
_DIGEST = re.compile(r"[a-f0-9]{64}")
_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9._-]{0,63}")


def _identifier(value) -> bool:
    return isinstance(value, str) and _IDENTIFIER.fullmatch(value) is not None


def _revision_key(value):
    if not isinstance(value, str) or not _REVISION.fullmatch(value):
        return None
    parts = tuple(int(part) for part in value.split("."))
    return parts if all(part <= 65535 for part in parts) else None


def _tokens(value) -> bool:
    return (isinstance(value, list) and all(_identifier(x) for x in value)
            and len(set(value)) == len(value))


@dataclass(frozen=True)
class NegotiatedAdmission:
    """The contract, revision, digest, representation and features a successful
    negotiation owns. It carries no authentication or authority."""
    contract: str
    revision: str
    digest: str
    representation: str
    features: tuple


def _admission_endpoint(value):
    """Validate a negotiated-admission endpoint declaration, or return None."""
    if (not isinstance(value, dict) or set(value) != {"contract", "revisions"}
            or not isinstance(value["contract"], str) or not value["contract"]
            or not isinstance(value["revisions"], list) or not value["revisions"]):
        return None
    result = {}
    for row in value["revisions"]:
        if (not isinstance(row, dict)
                or set(row) != {"revision", "digest", "representations", "offered", "required"}):
            return None
        key = _revision_key(row["revision"])
        if (key is None or key in result
                or not isinstance(row["digest"], str) or not _DIGEST.fullmatch(row["digest"])
                or not all(_tokens(row[k]) for k in ("representations", "offered", "required"))
                or not row["representations"]
                or not set(row["required"]) <= set(row["offered"])):
            return None
        result[key] = row
    return result


def negotiate_admission(left, right, registry):
    """Negotiate a revision-specific admission; return ``(status, context)``.

    ``registry`` maps ``(contract, revision_string)`` to the admitted review
    digest pin. Statuses: ``INVALID`` (malformed endpoint), ``CONTRACT``
    (contract IDs differ), ``OK`` (with a :class:`NegotiatedAdmission`), or
    ``INCOMPATIBLE`` (no eligible revision).
    """
    left_endpoint, right_endpoint = _admission_endpoint(left), _admission_endpoint(right)
    if left_endpoint is None or right_endpoint is None:
        return "INVALID", None
    if left["contract"] != right["contract"]:
        return "CONTRACT", None
    contract = left["contract"]
    for key in sorted(left_endpoint.keys() & right_endpoint.keys(), reverse=True):
        a, b = left_endpoint[key], right_endpoint[key]
        pin = registry.get((contract, a["revision"]))
        if pin is None or a["digest"] != b["digest"] or a["digest"] != pin:
            continue
        representations = set(a["representations"]) & set(b["representations"])
        features = set(a["offered"]) & set(b["offered"])
        if representations and (set(a["required"]) | set(b["required"])) <= features:
            return "OK", NegotiatedAdmission(
                contract, a["revision"], pin, min(representations), tuple(sorted(features)))
    return "INCOMPATIBLE", None


def admit_with_context(context, record, registry):
    """Admit a record under a negotiated context; return a status string.

    This consumer supports the observation-envelope contract at revision
    ``1.0.0`` over the ``parsed-json`` representation with no features. Any
    other negotiated selection is ``UNSUPPORTED``; a stale digest or unknown
    contract/revision is ``INCOMPATIBLE``; otherwise the record is admitted by
    :func:`admit_envelope` yielding ``OK`` or ``INVALID``.
    """
    if (not isinstance(context, NegotiatedAdmission)
            or registry.get((context.contract, context.revision)) != context.digest):
        return "INCOMPATIBLE"
    if (context.contract != ENVELOPE_CONTRACT or context.revision != "1.0.0"
            or context.representation != "parsed-json" or context.features):
        return "UNSUPPORTED"
    return "OK" if admit_envelope(record) else "INVALID"


def _compatibility_endpoint(value):
    if (not isinstance(value, dict)
            or set(value) != {"contract", "revisions", "offered", "required"}):
        return False
    contract, revisions = value["contract"], value["revisions"]
    if not isinstance(contract, str) or not contract:
        return False
    if not isinstance(revisions, list) or not revisions:
        return False
    for revision in revisions:
        if (not isinstance(revision, list) or len(revision) != 2
                or not all(type(x) is int and 0 <= x <= 65535 for x in revision)):
            return False
    if len({tuple(r) for r in revisions}) != len(revisions):
        return False
    for key in ("offered", "required"):
        field = value[key]
        if not isinstance(field, list) or not all(_identifier(x) for x in field):
            return False
        if len(set(field)) != len(field):
            return False
    return set(value["required"]) <= set(value["offered"])


def negotiate_compatibility(left, right):
    """Negotiate ``draft.oaif.compatibility/1``; return ``(status, selection)``.

    Statuses: ``INVALID`` (malformed endpoint), ``INCOMPATIBLE`` (differing
    contract IDs, no common revision, or unmet required features), or ``OK``
    with ``{"revision": [major, minor], "features": [...]}``. The selected
    feature set is the intersection of offered features; identical version
    labels do not assert identical semantics.
    """
    if not _compatibility_endpoint(left) or not _compatibility_endpoint(right):
        return "INVALID", None
    common = {tuple(r) for r in left["revisions"]} & {tuple(r) for r in right["revisions"]}
    features = set(left["offered"]) & set(right["offered"])
    if (left["contract"] != right["contract"] or not common
            or not (set(left["required"]) | set(right["required"])) <= features):
        return "INCOMPATIBLE", None
    return "OK", {"revision": list(max(common)), "features": sorted(features)}


def consumer_endpoint(surface, contract, revision="1.0.0", *,
                      offered=("observation-admission",), required=()):
    """Declare the ZARC consumer endpoint for a draft contract from the surface.

    The semantic digest is the consumer-side SHA-256 of the draft schema file
    bytes. This is a DECLARED convention for review negotiation, not an OAIF
    registry admission; the returned declaration is DRAFT and NON-NORMATIVE.
    """
    if surface.get("status") != "AVAILABLE":
        return None, surface.get("reason")
    entry = surface.get("contracts", {}).get(contract, {})
    schema = entry.get("schema", {})
    if not schema.get("exists") or not schema.get("sha256"):
        return None, f"no schema digest on the draft surface for {contract}"
    return {
        "contract": contract,
        "revisions": [{
            "revision": revision,
            "digest": schema["sha256"],
            "representations": ["parsed-json"],
            "offered": list(offered),
            "required": list(required),
        }],
    }, None


def registry_pins(surface):
    """Build the ``(contract, revision) -> digest`` pin registry from the surface."""
    pins = {}
    if surface.get("status") != "AVAILABLE":
        return pins
    for contract, entry in surface.get("contracts", {}).items():
        schema = entry.get("schema", {})
        if schema.get("exists") and schema.get("sha256"):
            pins[(contract, "1.0.0")] = schema["sha256"]
    return pins


__all__ = [
    "NegotiatedAdmission", "negotiate_admission", "admit_with_context",
    "negotiate_compatibility", "consumer_endpoint", "registry_pins",
]