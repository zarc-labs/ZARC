"""Pure candidate deployment/recovery state machine; no flashing or external device access."""
# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass, replace
from .composition import is_bounded_integer

@dataclass(frozen=True)
class State:
    active_digest:str
    active_counter:int
    pending_digest:str|None=None
    pending_counter:int|None=None
    previous_digest:str|None=None
    previous_counter:int|None=None
    phase:str="READY"

def valid_digest(value):
    return isinstance(value,str) and len(value)==64 and all(c in "0123456789abcdef" for c in value)

def stage(state, digest, counter, *, signature_verified, compatible, maintenance_authorized):
    # Signature verification is an external provider precondition, not implemented here.
    if state.phase!="READY" or not all(x is True for x in (signature_verified,compatible,maintenance_authorized)):
        raise ValueError("update not admitted")
    if not valid_digest(digest) or not is_bounded_integer(counter) or counter<=state.active_counter:
        raise ValueError("invalid digest or rollback counter")
    return replace(state,pending_digest=digest,pending_counter=counter,phase="STAGED")

def activate(state, observed_digest):
    if state.phase!="STAGED" or observed_digest!=state.pending_digest:
        raise ValueError("activation identity mismatch")
    return replace(state,previous_digest=state.active_digest,previous_counter=state.active_counter,phase="HEALTH_PENDING")

def health(state, *, healthy, observed_digest, recovery_digest=None):
    if state.phase!="HEALTH_PENDING" or observed_digest!=state.pending_digest or type(healthy) is not bool:
        raise ValueError("health evidence not applicable")
    if healthy:
        return State(state.pending_digest,state.pending_counter)
    if recovery_digest!=state.previous_digest:
        return replace(state,phase="RECOVERY_BLOCKED")
    # Retain the prior accepted image and counter; the candidate was never accepted.
    return State(state.previous_digest,state.previous_counter)


# ZARC-PL-025: selected release inventory and deployment-unit policy.
# These are explicit host admission contracts, not installation authority.
ARTIFACT_KINDS = ("firmware", "bootloader", "provider", "configuration", "calibration", "model", "engineering-tool", "conformance-kit")
REPLACEMENT_MODES = ("whole-image", "multi-image", "isolated-module", "data-only", "vendor-service")
ACTIVATION_MODES = ("boot", "maintenance", "offline", "service")
RECOVERY_MODES = ("previous-version", "known-good-image", "restore-data", "vendor-recovery", "hold-unavailable")
MAX_ARTIFACTS = 4096


def reconcile_deployment_units(inventory, policy, *, expected_inventory_sha256,
                               expected_policy_sha256):
    """Bind all declared release artifacts to exactly one owned deployment unit.

    Inputs are caller-retained, separately pinned release records. A successful
    result establishes internal consistency only, not lawful approval, actual
    artifact availability, native loading support or deployment authority.
    """
    from copy import deepcopy
    from .composition import is_valid_identifier, has_unique_identifiers
    from engineering.local_exchange.serialization import sha256_object

    def require(condition, reason):
        if not condition:
            raise ValueError(reason)

    def fields(value, expected):
        return isinstance(value, dict) and set(value) == set(expected)

    def identifier(value):
        return is_valid_identifier(value)

    require(fields(inventory, ("schema", "release", "artifacts"))
            and inventory["schema"] == "zarc.release-artifacts/1"
            and identifier(inventory["release"]), "invalid release inventory")
    require(fields(policy, ("schema", "release", "inventory_sha256", "units"))
            and policy["schema"] == "zarc.deployment-units/1"
            and policy["release"] == inventory["release"], "invalid deployment policy")
    require(valid_digest(expected_inventory_sha256)
            and valid_digest(expected_policy_sha256)
            and policy["inventory_sha256"] == expected_inventory_sha256,
            "invalid external inventory or policy pin")
    artifacts, units = inventory["artifacts"], policy["units"]
    require(isinstance(artifacts, list) and 1 <= len(artifacts) <= MAX_ARTIFACTS
            and isinstance(units, list) and 1 <= len(units) <= len(artifacts),
            "invalid inventory size")
    by_id = {}
    for item in artifacts:
        require(fields(item, ("id", "kind", "sha256", "target"))
                and identifier(item["id"]) and item["kind"] in ARTIFACT_KINDS
                and valid_digest(item["sha256"]) and identifier(item["target"]),
                "invalid artifact declaration")
        require(item["id"] not in by_id, "duplicate artifact identity")
        by_id[item["id"]] = item

    assigned, unit_ids = {}, set()
    for unit in units:
        require(fields(unit, ("id", "owner", "target", "artifacts", "replacement",
                              "activation", "recovery", "constraints", "decision_ref"))
                and all(identifier(unit[key]) for key in ("id", "owner", "target", "decision_ref"))
                and unit["replacement"] in REPLACEMENT_MODES
                and unit["activation"] in ACTIVATION_MODES
                and unit["recovery"] in RECOVERY_MODES,
                "invalid unit or missing owner/policy")
        require(unit["id"] not in unit_ids, "duplicate deployment unit")
        unit_ids.add(unit["id"])
        members, constraints = unit["artifacts"], unit["constraints"]
        require(isinstance(members, list) and 1 <= len(members) <= len(artifacts)
                and has_unique_identifiers(members), "invalid unit membership")
        require(isinstance(constraints, list) and 1 <= len(constraints) <= 64
                and has_unique_identifiers(constraints), "explicit constraints required")
        require(all(member in by_id for member in members), "unknown artifact")
        require(all(member not in assigned for member in members), "artifact assigned twice")
        require(all(by_id[member]["target"] == unit["target"] for member in members),
                "artifact target mismatch")
        if unit["replacement"] == "data-only":
            require(all(by_id[member]["kind"] in ("configuration", "calibration", "model")
                        for member in members), "executable artifact in data-only unit")
            require(unit["activation"] in ("maintenance", "offline")
                    and unit["recovery"] in ("restore-data", "hold-unavailable"),
                    "incompatible data-only lifecycle")
        if unit["replacement"] == "multi-image":
            require(sum(by_id[m]["kind"] in ("firmware", "bootloader") for m in members) >= 2,
                    "multi-image unit requires multiple images")
        if unit["replacement"] == "whole-image":
            require(sum(by_id[m]["kind"] in ("firmware", "bootloader") for m in members) == 1,
                    "whole-image unit requires exactly one image")
        if unit["replacement"] == "vendor-service":
            require(unit["recovery"] in ("vendor-recovery", "hold-unavailable"),
                    "vendor unit requires explicit vendor recovery or hold")
        for member in members:
            assigned[member] = unit["id"]
    require(set(assigned) == set(by_id), "unassigned release artifact")
    require(sha256_object(inventory) == expected_inventory_sha256
            and sha256_object(policy) == expected_policy_sha256, "release record digest mismatch")
    report = {"schema": "zarc.deployment-unit-reconciliation/1",
              "release": inventory["release"], "inventory_sha256": expected_inventory_sha256,
              "policy_sha256": expected_policy_sha256,
              "artifacts": [dict(deepcopy(by_id[key]), deployment_unit=assigned[key])
                            for key in sorted(by_id)],
              "units": sorted(deepcopy(units), key=lambda row: row["id"]),
              "result": "CONSISTENT_DECLARATION", "deployment_authority": False,
              "dynamic_loading_authority": False, "acceptance": "NOT RUN"}
    report["report_sha256"] = sha256_object(report)
    return report
