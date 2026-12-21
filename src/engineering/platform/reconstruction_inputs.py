# SPDX-License-Identifier: Apache-2.0
"""Versioned reconstruction-input ledger for a declared supported release.

The ledger records the legally accessible inputs needed to reconstruct a
selected release: toolchain, dependencies and build instructions, each with
its license, lawful-access status, expiry, archived digest and fallback
owner. A release without reconstructable inputs cannot be declared
supported. Actual reconstruction, reproducibility differences and lawful
restriction review remain external; this module declares no reconstruction.
"""
import hashlib
import json
import re

KINDS = ("toolchain", "dependency", "build-instruction")
ACCESS = ("AVAILABLE", "RESTRICTED", "UNAVAILABLE")
MAX_INPUTS = 1024
SCHEMA = "zarc.reconstruction-inputs/1"
REPORT_SCHEMA = "zarc.reconstruction-support/1"

IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
DIGEST = re.compile(r"[0-9a-f]{64}")


def _identity(value, field):
    if not isinstance(value, str) or IDENTITY.fullmatch(value) is None:
        raise ValueError(f"{field}: invalid identity")
    return value


def _digest(value, field):
    if not isinstance(value, str) or DIGEST.fullmatch(value) is None:
        raise ValueError(f"{field}: exact digest required")
    return value


def _positive_int(value, field):
    if type(value) is not int or not 0 < value < 2**63:
        raise ValueError(f"{field}: invalid positive integer")
    return value


def validate_ledger(ledger):
    """Validate the structural shape of a reconstruction-input ledger."""
    if not isinstance(ledger, dict) or set(ledger) != {"schema", "release_id", "inputs"}:
        raise ValueError("ledger: unsupported fields")
    if ledger["schema"] != SCHEMA:
        raise ValueError("ledger: unsupported schema")
    _identity(ledger["release_id"], "ledger.release_id")
    inputs = ledger["inputs"]
    if not isinstance(inputs, list) or not 1 <= len(inputs) <= MAX_INPUTS:
        raise ValueError("ledger: invalid input inventory")
    seen = set()
    normalized = []
    for item in inputs:
        if not isinstance(item, dict) or set(item) != {
                "input_id", "kind", "name", "version", "license", "lawful_access",
                "access_expiry_ms", "source_sha256", "fallback_owner"}:
            raise ValueError("ledger: invalid input fields")
        input_id = _identity(item["input_id"], "ledger.input_id")
        if input_id in seen:
            raise ValueError("ledger: duplicate input identity")
        seen.add(input_id)
        if item["kind"] not in KINDS:
            raise ValueError("ledger: unsupported input kind")
        if item["lawful_access"] not in ACCESS:
            raise ValueError("ledger: unsupported lawful-access status")
        expiry = item["access_expiry_ms"]
        if expiry is not None:
            _positive_int(expiry, "ledger.access_expiry_ms")
        normalized.append({"input_id": input_id, "kind": item["kind"],
                           "name": _identity(item["name"], "ledger.input.name"),
                           "version": _identity(item["version"], "ledger.input.version"),
                           "license": _identity(item["license"], "ledger.input.license"),
                           "lawful_access": item["lawful_access"],
                           "access_expiry_ms": expiry,
                           "source_sha256": _digest(item["source_sha256"], "ledger.input.source_sha256"),
                           "fallback_owner": _identity(item["fallback_owner"], "ledger.input.fallback_owner")})
    return {"schema": SCHEMA, "release_id": ledger["release_id"], "inputs": normalized}


def _unresolved(inputs, now_ms):
    reasons = []
    present = {item["kind"] for item in inputs}
    for kind in KINDS:
        if kind not in present:
            reasons.append(f"MISSING_{kind.upper().replace('-', '_')}_INPUT")
    for item in inputs:
        if item["lawful_access"] != "AVAILABLE":
            reasons.append(f"{item['input_id']}:LAWFUL_ACCESS_{item['lawful_access']}")
        if item["access_expiry_ms"] is not None and item["access_expiry_ms"] <= now_ms:
            reasons.append(f"{item['input_id']}:ACCESS_EXPIRED")
    return reasons


def assess_reconstruction(ledger, now_ms):
    """Assess declared inputs; unresolved inputs never become supported."""
    _positive_int(now_ms, "now_ms")
    validated = validate_ledger(ledger)
    reasons = _unresolved(validated["inputs"], now_ms)
    return {"schema": REPORT_SCHEMA, "release_id": validated["release_id"],
            "input_count": len(validated["inputs"]),
            "supported": not reasons, "unresolved": reasons,
            "scope": "declared input ledger only; reconstruction not executed",
            "acceptance": "NOT RUN"}


def declare_supported(ledger, now_ms):
    """Declare a release supported only when every input is reconstructable.

    A release with missing categories, restricted or unavailable lawful access,
    or expired access is refused; the refusal names every unresolved input.
    """
    report = assess_reconstruction(ledger, now_ms)
    if not report["supported"]:
        raise ValueError("release not supported: " + "; ".join(report["unresolved"]))
    encoded = json.dumps(ledger, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return {"schema": REPORT_SCHEMA, "release_id": report["release_id"],
            "input_count": report["input_count"], "supported": True,
            "ledger_sha256": hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
            "scope": report["scope"], "acceptance": "NOT RUN"}
