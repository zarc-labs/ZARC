"""Offline, default-denied observation catalog for a declared configuration."""
# SPDX-License-Identifier: Apache-2.0
from engineering.local_exchange.serialization import sha256_object
from .composition import validate_exact_fields, is_valid_identifier
from .deployment import valid_digest

KINDS = ("component", "service", "resource", "interface", "deployment_unit")
STATES = ("READY", "DEGRADED", "UNAVAILABLE", "UNKNOWN", "STOPPED")
CLASSES = ("public", "engineering", "restricted")


def observation_catalog(inventory, observations, policy, *, profile, expected_inventory_sha256,
                        expected_policy_sha256, principal):
    if (not isinstance(inventory, list) or not 1 <= len(inventory) <= 4096
            or not valid_digest(expected_inventory_sha256)
            or sha256_object(inventory) != expected_inventory_sha256):
        raise ValueError("inventory identity mismatch")
    validate_exact_fields(policy, ("profile", "grants"))
    if (not is_valid_identifier(profile) or policy["profile"] != profile
            or not valid_digest(expected_policy_sha256)
            or sha256_object(policy) != expected_policy_sha256
            or not isinstance(policy["grants"], dict)):
        raise ValueError("authorization basis mismatch")
    if not is_valid_identifier(principal):
        raise ValueError("invalid principal")
    for identity, grants in policy["grants"].items():
        if (not is_valid_identifier(identity) or not isinstance(grants, list)
                or any(c not in CLASSES for c in grants) or len(set(grants)) != len(grants)):
            raise ValueError("invalid grants")
    allowed = policy["grants"].get(principal, [])
    allocated = {}
    for item in inventory:
        validate_exact_fields(item, ("kind", "id", "classification"))
        key = (item["kind"], item["id"])
        if (key[0] not in KINDS or not is_valid_identifier(key[1])
                or item["classification"] not in CLASSES or key in allocated):
            raise ValueError("invalid or duplicate allocation")
        allocated[key] = item["classification"]
    if not isinstance(observations, list) or len(observations) > len(allocated):
        raise ValueError("invalid observation inventory")
    seen = {}
    for row in observations:
        validate_exact_fields(row, ("kind", "id", "state", "validity", "source_sha256"))
        key = (row["kind"], row["id"])
        if (key not in allocated or key in seen or row["state"] not in STATES
                or row["validity"] not in ("VALID", "STALE", "INVALID", "UNKNOWN")
                or not valid_digest(row["source_sha256"])):
            raise ValueError("invalid, duplicate or unallocated observation")
        seen[key] = row
    descriptors = []
    denied = 0
    for key, classification in sorted(allocated.items()):
        if classification not in allowed:
            denied += 1
            continue
        row = seen.get(key)
        visible = {"kind": key[0], "id": key[1], "classification": classification}
        if row is None:
            visible.update(state="UNKNOWN", validity="UNKNOWN", source_sha256=None,
                           visibility="NO_OBSERVATION")
        else:
            visible.update(state=row["state"] if row["validity"] == "VALID" else "UNKNOWN",
                           validity=row["validity"], source_sha256=row["source_sha256"],
                           visibility="OBSERVED")
        descriptors.append(visible)
    return {"profile": profile, "inventory_sha256": expected_inventory_sha256,
            "authorization_basis_sha256": expected_policy_sha256, "principal": principal,
            "allocated_count": len(allocated), "denied_count": denied,
            "denied_visibility": "PROTECTED_DETAILS_WITHHELD" if denied else "NONE",
            "descriptors": descriptors, "network_required": False, "acceptance": "NOT RUN"}
