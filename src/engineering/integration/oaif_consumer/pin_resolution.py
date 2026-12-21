# SPDX-License-Identifier: Apache-2.0
"""Pin-verified resolution of the OAIF 2.0.0 candidate authority (decision D3).

The consumer used to resolve its authority from a mutable sibling checkout:
``contracts.resolve_oaif_root`` tried ``../OAIF`` then ``../../OAIF``, and an
absent checkout answered a soft SKIP the caller degraded through. The bytes a
gate validated were therefore a function of local filesystem layout, and
absence degraded rather than failed -- a fail-open accounting path.

Decision 3 of
``docs/governance/oaif-2-0-0-migration-decision-2026-12-19.md`` replaces that:
"Consumption resolves from the pin, with digests verified, and a sibling
checkout is demoted to a cache that must pass digest verification. Absent or
mismatched content is an explicit unresolved failure. Silent degradation on
absence is removed."

This module is that resolver. The authority is
``docs/governance/oaif-2-0-0-candidate-pin.json``, which names one immutable
upstream revision and carries per-file SHA-256 digests for it. A sibling
checkout is never an authority here; it is a cache whose bytes are accepted
only when they hash to the digests the pin records. Every refusal is a *named
state* in the returned record. Nothing raises a bare exception for an absent or
wrong pin, because a crash is not an accounting record and a caller that
catches one cannot tell "no authority" from "broken resolver".

Scope limits, stated rather than implied:

* Only the 26 ``artifacts[]`` file-level SHA-256 digests are re-derived here,
  from bytes on disk. The 13 ``contract_digests[]`` semantic digests are NOT
  re-derived: they are canonical digests over restricted-YAML parses and need
  the dependency-free canonicalizer that decision 4 assigns as separate work.
  This module reports them as unverified with the count it read from the pin,
  so a caller can never mistake a file-digest pass for a semantic pass.
* The cache's git revision is NOT attested. A checkout can carry a stale HEAD
  and still hold the pinned bytes, or a correct HEAD and different bytes; the
  content digests are the authority, and claiming a revision match would be a
  second, unverified claim.
* Checkout *layout* classification (legacy / oaif200 / incomplete / absent)
  stays in ``contracts.py`` and is deliberately not re-implemented here. This
  module asks a narrower question: do the pinned bytes exist in the cache and
  do they match?

Stdlib only, by decision: no runtime dependency, so the consumer path cannot
drift by way of a package update. No network access occurs; every digest is
computed locally from bytes on disk.

Provenance: DELEGATED_AGENT_IMPLEMENTATION_2026-12-19. Agent-authored; no
reviewer, approver or review date is recorded and none was supplied.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from engineering.local_exchange.serialization import sha256_file

# The authority record, relative to the ZARC repository root, and the optional
# override a caller or test may use to point at a different record.
CANDIDATE_PIN_PATH = "docs/governance/oaif-2-0-0-candidate-pin.json"
CANDIDATE_PIN_ENVIRONMENT = "OAIF_CANDIDATE_PIN"
CANDIDATE_PIN_SCHEMA = "zarc.oaif-candidate-pin/1"

# Named resolution states. RESOLVED is the only served outcome; every other
# value is an explicit unresolved failure. The names are data so a caller can
# branch on them and a report can quote them without parsing prose.
RESOLVED = "RESOLVED"
UNRESOLVED_PIN_ABSENT = "UNRESOLVED_PIN_ABSENT"
UNRESOLVED_PIN_UNREADABLE = "UNRESOLVED_PIN_UNREADABLE"
UNRESOLVED_PIN_MALFORMED = "UNRESOLVED_PIN_MALFORMED"
UNRESOLVED_PIN_SCHEMA = "UNRESOLVED_PIN_SCHEMA_UNMATCHED"
UNRESOLVED_CACHE_ABSENT = "UNRESOLVED_CACHE_ABSENT"
UNRESOLVED_ARTIFACT_MISSING = "UNRESOLVED_ARTIFACT_MISSING"
UNRESOLVED_DIGEST_MISMATCH = "UNRESOLVED_DIGEST_MISMATCH"

UNRESOLVED_STATES = (
    UNRESOLVED_PIN_ABSENT,
    UNRESOLVED_PIN_UNREADABLE,
    UNRESOLVED_PIN_MALFORMED,
    UNRESOLVED_PIN_SCHEMA,
    UNRESOLVED_CACHE_ABSENT,
    UNRESOLVED_ARTIFACT_MISSING,
    UNRESOLVED_DIGEST_MISMATCH,
)

# The pin records consumer cutover as NOT_AUTHORIZED. Reading the pin is not a
# route to cutover and this resolver never grants it; the value is echoed so a
# resolved report still carries the refusal.
CONSUMER_CUTOVER = "NOT_AUTHORIZED"

# Why the semantic digests are not re-derived here. Named so an unverified
# count cannot be read as a passed check.
CONTRACT_DIGESTS_NOTE = (
    "contract_digests are canonical semantic digests over restricted-YAML "
    "parses and are NOT re-derived by this module; the dependency-free "
    "canonicalizer is separate migration decision 4 work")


def repository_root() -> Path:
    """Return the ZARC repository root (this file is at src/.../pin_resolution.py)."""
    return Path(__file__).resolve().parents[4]


# The digest used to verify a sibling checkout against the authority record is the
# canonical `sha256_file`, not a local copy of it. The copy here was byte-identical
# and was justified by a layering claim the committed model contradicts; see the
# note in `contracts.py`. Verification outcomes are unchanged -- same bytes in, same
# hex out -- because the two implementations were the same four statements.


def _record(state: str, reason, **extra) -> dict:
    """Build one resolution record. Every state carries a reason string."""
    record = {
        "state": state,
        "resolved": state == RESOLVED,
        "reason": reason,
        "pin_path": None,
        "pin_present": False,
        "revision": None,
        "candidate_version": None,
        "consumer_cutover": CONSUMER_CUTOVER,
        "cache_root": None,
        "artifact_count": 0,
        "verified_artifact_count": 0,
        "verified_paths": [],
        "mismatches": [],
        "missing_artifacts": [],
        "contract_digest_count": 0,
        "contract_digests_verified": False,
        "contract_digests_note": CONTRACT_DIGESTS_NOTE,
    }
    record.update(extra)
    return record


def candidate_pin_location(pin_path=None):
    """Return ``(location, origin)`` for the authority record.

    Precedence mirrors the rest of the consumer: an explicit argument, then
    ``OAIF_CANDIDATE_PIN``, then the committed path relative to the repository
    root. A relative location resolves against the repository root so the
    resolver never depends on the process working directory.
    """
    if pin_path is not None:
        location, origin = str(pin_path), "explicit"
    else:
        override = os.environ.get(CANDIDATE_PIN_ENVIRONMENT)
        if override:
            location, origin = override, CANDIDATE_PIN_ENVIRONMENT
        else:
            location, origin = CANDIDATE_PIN_PATH, "default"
    resolved = Path(location)
    if not resolved.is_absolute():
        resolved = repository_root() / resolved
    return resolved, origin


def load_candidate_pin(pin_path=None):
    """Load the authority record. Return ``(pin_or_None, state, reason, path)``.

    An absent, unreadable or malformed record is a named unresolved state, not
    an exception and never a silent fall back to a sibling checkout.
    """
    path, origin = candidate_pin_location(pin_path)
    if not path.is_file():
        return None, UNRESOLVED_PIN_ABSENT, (
            f"OAIF 2.0.0 candidate pin absent at {path} (resolved from "
            f"{origin}); consumption has no authority record and does not fall "
            f"back to a sibling checkout"), str(path)
    try:
        pin = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        return None, UNRESOLVED_PIN_UNREADABLE, (
            f"OAIF 2.0.0 candidate pin unreadable at {path}: {exc}"), str(path)
    except ValueError as exc:
        return None, UNRESOLVED_PIN_MALFORMED, (
            f"OAIF 2.0.0 candidate pin at {path} is not valid JSON: {exc}"), str(path)
    if not isinstance(pin, dict):
        return None, UNRESOLVED_PIN_MALFORMED, (
            f"OAIF 2.0.0 candidate pin at {path} must be a JSON object, got "
            f"{type(pin).__name__}"), str(path)
    if pin.get("schema") != CANDIDATE_PIN_SCHEMA:
        return None, UNRESOLVED_PIN_SCHEMA, (
            f"OAIF 2.0.0 candidate pin at {path} declares schema "
            f"{pin.get('schema')!r}, expected {CANDIDATE_PIN_SCHEMA!r}"), str(path)
    upstream = pin.get("upstream")
    if not isinstance(upstream, dict) or not upstream.get("revision"):
        return None, UNRESOLVED_PIN_MALFORMED, (
            f"OAIF 2.0.0 candidate pin at {path} names no upstream revision"), str(path)
    artifacts = pin.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts or not all(
            isinstance(entry, dict) and entry.get("path") and entry.get("sha256")
            for entry in artifacts):
        return None, UNRESOLVED_PIN_MALFORMED, (
            f"OAIF 2.0.0 candidate pin at {path} carries no usable artifacts[] "
            f"array of path/sha256 objects"), str(path)
    digests = pin.get("contract_digests")
    return pin, RESOLVED, None, str(path)


def verify_cache(cache_root, pin):
    """Verify a candidate cache against the pin's artifact digests.

    Returns ``(state, reason, findings)``. The cache is accepted only when
    every pinned artifact exists in it and hashes to the recorded SHA-256; a
    file holding different bytes is a mismatch failure, never a served result,
    and a size disagreement is a mismatch even if the digest line were to agree.
    """
    cache_root = Path(cache_root)
    findings = {"verified_paths": [], "mismatches": [], "missing_artifacts": []}
    if not cache_root.is_dir():
        return (UNRESOLVED_CACHE_ABSENT,
                f"OAIF candidate cache absent at {cache_root}; the pinned "
                f"revision is not resolved from a sibling checkout",
                findings)
    for entry in pin["artifacts"]:
        relative = entry["path"]
        target = cache_root / relative
        if not target.is_file():
            findings["missing_artifacts"].append(relative)
            continue
        actual = sha256_file(target)
        declared = entry["sha256"]
        if actual != declared:
            findings["mismatches"].append({
                "path": relative,
                "expected_sha256": declared,
                "actual_sha256": actual,
            })
            continue
        declared_size = entry.get("size")
        actual_size = target.stat().st_size
        if declared_size is not None and declared_size != actual_size:
            findings["mismatches"].append({
                "path": relative,
                "expected_sha256": declared,
                "actual_sha256": actual,
                "expected_size": declared_size,
                "actual_size": actual_size,
                "reason": "digest matches but the recorded size does not",
            })
            continue
        findings["verified_paths"].append(relative)
    if findings["mismatches"]:
        detail = ", ".join(f"{item['path']}" for item in findings["mismatches"])
        return (UNRESOLVED_DIGEST_MISMATCH,
                f"OAIF candidate cache at {cache_root} holds bytes that differ "
                f"from the pinned digests at {detail}; nothing is served from "
                f"it", findings)
    if findings["missing_artifacts"]:
        detail = ", ".join(findings["missing_artifacts"])
        return (UNRESOLVED_ARTIFACT_MISSING,
                f"OAIF candidate cache at {cache_root} does not carry "
                f"{len(findings['missing_artifacts'])} pinned artifact(s): "
                f"{detail}", findings)
    return RESOLVED, None, findings


def resolve_pin_verified_root(root=None, pin_path=None):
    """Resolve the OAIF authority from the pin, verifying digests.

    ``root`` is the sibling checkout, which is only ever a cache: it is accepted
    when it exists and every pinned artifact in it hashes to the pin's recorded
    SHA-256. ``pin_path`` overrides the authority record location.

    Returns one record whose ``state`` is ``RESOLVED`` or one of
    ``UNRESOLVED_STATES``. The record never raises for an absent, malformed or
    mismatched authority and never falls back to unverified sibling content.
    """
    pin, pin_state, pin_reason, pin_file = load_candidate_pin(pin_path)
    if pin is None:
        # Deliberately no sibling fallback: without the authority record there is
        # nothing to verify a cache against, so the cache stays unserved.
        return _record(pin_state, pin_reason,
                       cache_root=(None if root is None
                                   else str(Path(root).resolve())),
                       pin_present=False)
    digests = pin.get("contract_digests")
    cache_root = Path(root).resolve() if root is not None else repository_root()
    state, reason, findings = verify_cache(cache_root, pin)
    return _record(
        state, reason,
        pin_path=pin_file,
        pin_present=True,
        revision=pin["upstream"]["revision"],
        candidate_version=pin.get("candidate_version"),
        cache_root=str(cache_root),
        artifact_count=len(pin["artifacts"]),
        verified_artifact_count=len(findings["verified_paths"]),
        verified_paths=findings["verified_paths"],
        mismatches=findings["mismatches"],
        missing_artifacts=findings["missing_artifacts"],
        contract_digest_count=(len(digests)
                               if isinstance(digests, dict) else 0))


def describe_pin_authority(pin_path=None):
    """Report the authority record alone, without touching any checkout.

    Useful where the question is whether the record exists and what it pins,
    rather than whether a cache satisfies it.
    """
    pin, state, reason, path = load_candidate_pin(pin_path)
    if pin is None:
        return _record(state, reason, pin_path=path)
    digests = pin.get("contract_digests")
    authorization = pin.get("authorization")
    return _record(
        state, reason,
        pin_path=path,
        pin_present=True,
        revision=pin["upstream"]["revision"],
        candidate_version=pin.get("candidate_version"),
        artifact_count=len(pin["artifacts"]),
        contract_digest_count=(len(digests)
                               if isinstance(digests, dict) else 0),
        pin_status=pin.get("status"),
        consumer_cutover=((authorization or {}).get("consumer_cutover")
                          or CONSUMER_CUTOVER))


__all__ = [
    "CANDIDATE_PIN_PATH",
    "CANDIDATE_PIN_ENVIRONMENT",
    "CANDIDATE_PIN_SCHEMA",
    "CONSUMER_CUTOVER",
    "CONTRACT_DIGESTS_NOTE",
    "RESOLVED",
    "UNRESOLVED_PIN_ABSENT",
    "UNRESOLVED_PIN_UNREADABLE",
    "UNRESOLVED_PIN_MALFORMED",
    "UNRESOLVED_PIN_SCHEMA",
    "UNRESOLVED_CACHE_ABSENT",
    "UNRESOLVED_ARTIFACT_MISSING",
    "UNRESOLVED_DIGEST_MISMATCH",
    "UNRESOLVED_STATES",
    "repository_root",
    "candidate_pin_location",
    "load_candidate_pin",
    "verify_cache",
    "resolve_pin_verified_root",
    "describe_pin_authority",
]
