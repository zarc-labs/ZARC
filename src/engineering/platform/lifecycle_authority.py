"""Validate explicit ownership of each declared physical resource in every lifecycle phase."""
# SPDX-License-Identifier: Apache-2.0
import re

PHASES = ("reset", "boot", "admission", "operation", "maintenance", "shutdown")
MAX_RESOURCES = 1024
MAX_OWNERS = 256


def _identity(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,127}", value):
        raise ValueError("invalid authority identity")
    return value


def validate_lifecycle_authority(matrix, *, expected_resources, expected_configuration_sha256):
    """Require one named authority per resource and phase and every permitted handoff.

    The admitted configuration supplies the independently reviewed resource
    inventory; the matrix cannot establish that the inventory is exhaustive.
    References identify decisions but do not authenticate them.
    """
    if not isinstance(expected_configuration_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_configuration_sha256):
        raise ValueError("exact configuration identity required")
    if not isinstance(expected_resources, (tuple, list)) or not 1 <= len(expected_resources) <= MAX_RESOURCES:
        raise ValueError("invalid expected resource inventory")
    expected = {_identity(item) for item in expected_resources}
    if len(expected) != len(expected_resources):
        raise ValueError("duplicate expected resource")
    if not isinstance(matrix, dict) or set(matrix) != {"schema", "configuration_sha256", "owners", "resources"}:
        raise ValueError("invalid authority matrix")
    if matrix["schema"] != "zarc.lifecycle-authority/1" or matrix["configuration_sha256"] != expected_configuration_sha256:
        raise ValueError("schema or configuration mismatch")
    owners = matrix["owners"]
    if not isinstance(owners, list) or not 1 <= len(owners) <= MAX_OWNERS:
        raise ValueError("invalid owner inventory")
    owner_set = {_identity(owner) for owner in owners}
    if len(owner_set) != len(owners):
        raise ValueError("duplicate owner")
    rows = matrix["resources"]
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise ValueError("resource inventory mismatch")
    seen, report = set(), []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "authority", "handoffs"}:
            raise ValueError("invalid resource row")
        identity = _identity(row["id"])
        if identity not in expected or identity in seen:
            raise ValueError("unknown or duplicate resource")
        seen.add(identity)
        authority = row["authority"]
        if not isinstance(authority, dict) or set(authority) != set(PHASES):
            raise ValueError("incomplete or unknown lifecycle phase")
        for value in authority.values():
            if _identity(value) not in owner_set:
                raise ValueError("unknown authority owner")
        # A selected lifecycle can exit to shutdown from each phase, and
        # operation and maintenance can alternate. Reset is the next cycle.
        edges = set(zip(PHASES[:-1], PHASES[1:]))
        edges.update((phase, "shutdown") for phase in PHASES[:-1])
        edges.update({("maintenance", "operation"), ("operation", "reset"),
                      ("shutdown", "reset"), ("boot", "reset"), ("maintenance", "reset"),
                      ("admission", "reset")})
        required = {(a,b) for a,b in edges if authority[a] != authority[b]}
        handoffs = row["handoffs"]
        if not isinstance(handoffs, list) or len(handoffs) != len(required):
            raise ValueError("missing or extra ownership handoff")
        found = set()
        for handoff in handoffs:
            if not isinstance(handoff, dict) or set(handoff) != {"from_phase", "to_phase", "release_owner", "acquire_owner", "decision_ref"}:
                raise ValueError("invalid ownership handoff")
            a,b = _identity(handoff["from_phase"]), _identity(handoff["to_phase"])
            if (a,b) not in required or (a,b) in found:
                raise ValueError("unexpected or duplicate handoff")
            if handoff["release_owner"] != authority[a] or handoff["acquire_owner"] != authority[b]:
                raise ValueError("handoff ownership mismatch")
            _identity(handoff["decision_ref"])
            found.add((a,b))
        report.append({"id": identity, "authority": {phase: authority[phase] for phase in PHASES},
                       "handoff_count": len(found)})
    return {"schema": "zarc.lifecycle-authority-validation/1",
            "configuration_sha256": expected_configuration_sha256,
            "resources": sorted(report, key=lambda row: row["id"]),
            "validation": "VALID", "approval_authenticity": "NOT ASSESSED",
            "physical_enforcement": "NOT RUN", "acceptance": "NOT RUN"}
