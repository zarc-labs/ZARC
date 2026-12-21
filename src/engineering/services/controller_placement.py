# SPDX-License-Identifier: Apache-2.0
"""Candidate multi-controller composition and declared resource ownership."""
from copy import deepcopy
import re

from engineering.local_exchange.serialization import sha256_object
from .composition import is_valid_identifier, resolve_service_configuration, sort_dependencies


MAX_CONTROLLERS = 32
MAX_COMPONENTS = 256
MAX_RESOURCES = 512
RELOCATION_ALLOCATION_SCHEMA = "zarc.relocation-allocation/1"
MAX_TIMING_BUDGET_MS = 60000


class PlacementRejection(ValueError):
    def __init__(self, constraint, reason):
        super().__init__(reason)
        self.constraint = constraint


def _require(condition, constraint, reason):
    if not condition:
        raise PlacementRejection(constraint, reason)


def _fields(value, keys, constraint):
    _require(isinstance(value, dict) and set(value) == set(keys),
             constraint, "unexpected or missing fields")


def _inventory(value, maximum, constraint, *, empty=False):
    _require(isinstance(value, dict) and (0 if empty else 1) <= len(value) <= maximum
             and all(is_valid_identifier(key) for key in value), constraint, "invalid inventory")


def _identifiers(values, maximum):
    return (isinstance(values, list) and 1 <= len(values) <= maximum
            and all(is_valid_identifier(v) for v in values) and len(values) == len(set(values)))


def resolve_controller_placement(topology):
    """Resolve the same per-controller service manifests and global assignments.

    Cross-controller dependencies are allocation declarations only. A shared
    resource requires a named broker and pinned arbitration policy; actual
    physical enforcement and independent policy approval remain external.
    """
    _fields(topology, ("schema", "controllers", "bindings", "resources",
                       "allowed_placements", "cross_dependencies"), "topology")
    _require(topology["schema"] == "zarc.controller-placement/1", "topology.schema", "unsupported schema")
    controllers = topology["controllers"]
    resources = topology["resources"]
    allowed = topology["allowed_placements"]
    bindings = topology["bindings"]
    _inventory(controllers, MAX_CONTROLLERS, "controllers")
    _inventory(resources, MAX_RESOURCES, "resources", empty=True)
    _inventory(allowed, MAX_COMPONENTS, "allowed_placements")
    _fields(bindings, controllers, "bindings")
    resolved, components, dependencies = {}, {}, {}
    claims = {key: set() for key in resources}
    for controller, manifest in sorted(controllers.items()):
        try:
            result = resolve_service_configuration(manifest)
        except (ValueError, TypeError) as exc:
            detail = getattr(exc, "source_constraint", "composition")
            raise PlacementRejection(f"controllers.{controller}.{detail}", str(exc)) from exc
        resolved[controller] = result
        local = bindings[controller]
        _inventory(local, MAX_RESOURCES, f"bindings.{controller}", empty=True)
        for alias, physical in local.items():
            _require(is_valid_identifier(physical) and physical in resources,
                     f"bindings.{controller}.{alias}", "unknown physical resource")
        for service in manifest["services"]:
            if not service["selected"]:
                continue
            identity = service["id"]
            _require(identity not in components and len(components) < MAX_COMPONENTS,
                     f"components.{identity}", "duplicate or excessive selected component")
            destinations = allowed.get(identity)
            _require(_identifiers(destinations, MAX_CONTROLLERS)
                     and set(destinations) <= set(controllers) and controller in destinations,
                     f"allowed_placements.{identity}", "component placement outside declared authority")
            components[identity] = controller
            dependencies[identity] = list(service["dependencies"])
        for alias, owner in result["resources"].items():
            _require(alias in local, f"bindings.{controller}.{alias}", "selected resource lacks physical allocation")
            claims[local[alias]].add(owner)
    _require(set(allowed) == set(components), "allowed_placements",
             "placement authority must name each selected component exactly once")
    edges = topology["cross_dependencies"]
    _require(isinstance(edges, list) and len(edges) <= MAX_RESOURCES, "cross_dependencies", "invalid dependency inventory")
    seen = set()
    for edge in edges:
        _require(isinstance(edge, list) and len(edge) == 2 and
                 all(is_valid_identifier(v) and v in components for v in edge),
                 "cross_dependencies", "unresolved declared dependency")
        consumer, provider = edge
        _require(consumer != provider and tuple(edge) not in seen,
                 "cross_dependencies", "self or duplicate dependency")
        seen.add(tuple(edge))
        if provider not in dependencies[consumer]:
            dependencies[consumer].append(provider)
    try:
        order = sort_dependencies(dependencies)
    except ValueError as exc:
        raise PlacementRejection("cross_dependencies", str(exc)) from exc
    assignments = {}
    for physical, policy in sorted(resources.items()):
        constraint = f"resources.{physical}"
        _require(isinstance(policy, dict), constraint, "invalid resource policy")
        if policy.get("mode") == "exclusive":
            _fields(policy, ("mode", "owner"), constraint)
            owner = policy["owner"]
            _require(is_valid_identifier(owner) and claims[physical] == {owner},
                     constraint, "exclusive resource has missing or conflicting owner")
            assignments[physical] = {"mode": "exclusive", "owner": owner}
        elif policy.get("mode") == "arbitrated":
            _fields(policy, ("mode", "broker", "participants", "policy_sha256"), constraint)
            broker, participants, pin = policy["broker"], policy["participants"], policy["policy_sha256"]
            _require(_identifiers(participants, MAX_COMPONENTS) and len(participants) >= 2
                     and is_valid_identifier(broker) and broker in participants
                     and claims[physical] == set(participants)
                     and isinstance(pin, str) and re.fullmatch(r"[0-9a-f]{64}", pin) is not None,
                     constraint, "incomplete declared arbitration or participant mismatch")
            assignments[physical] = {"mode": "arbitrated", "broker": broker,
                                     "participants": sorted(participants), "policy_sha256": pin}
        else:
            raise PlacementRejection(constraint, "unknown ownership mode")
    return {"schema": "zarc.resolved-controller-placement/1", "topology_sha256": sha256_object(topology),
            "controllers": resolved, "components": dict(sorted(components.items())),
            "dependency_order": order, "resource_assignments": assignments,
            "authority": "CALLER_DECLARED_NOT_AUTHENTICATED",
            "physical_arbitration": "NOT RUN", "deployment_authority": False, "acceptance": "NOT RUN"}


def _relocation_allocation(proposal_id, allocations, baseline):
    """Validate one approved relocation allocation before a move is reviewed.

    The record pins the state-transfer plan, the timing budget, the recovery
    controller and the authority approval reference by digest. The approval
    reference is caller-declared, not authenticated, and this review never
    activates a relocation.
    """
    constraint = f"relocation_allocation.{proposal_id}"
    _require(isinstance(allocations, dict) and proposal_id in allocations,
             constraint, "approved relocation allocation missing")
    record = allocations[proposal_id]
    _require(isinstance(record, dict) and set(record) == {
        "schema", "state_transfer_sha256", "timing_budget_ms",
        "recovery_controller", "recovery_sha256", "approval_reference", "approval_sha256"},
        constraint, "invalid relocation allocation fields")
    _require(record["schema"] == RELOCATION_ALLOCATION_SCHEMA,
             constraint, "unsupported relocation allocation schema")
    for field in ("state_transfer_sha256", "recovery_sha256", "approval_sha256"):
        _require(isinstance(record[field], str)
                 and re.fullmatch(r"[0-9a-f]{64}", record[field]) is not None,
                 constraint, "relocation allocation digest pin required")
    _require(type(record["timing_budget_ms"]) is int
             and 1 <= record["timing_budget_ms"] <= MAX_TIMING_BUDGET_MS,
             constraint, "invalid relocation timing budget")
    _require(is_valid_identifier(record["recovery_controller"])
             and record["recovery_controller"] in baseline["controllers"],
             constraint, "unknown relocation recovery controller")
    _require(isinstance(record["approval_reference"], str)
             and 1 <= len(record["approval_reference"]) <= 128,
             constraint, "invalid relocation approval reference")
    return deepcopy(record)


def review_controller_moves(topology, proposals, relocation_allocations):
    """Trial optional component moves without applying them or altering policy.

    Every proposal requires an approved relocation allocation (state-transfer
    plan, timing budget, recovery allocation and authority approval record)
    before it can be reviewed as a candidate. Activation is never granted by
    this review: deployment_authority remains false and the allocation's
    approval reference is caller-declared, not authenticated.
    """
    baseline = deepcopy(topology)
    admitted = resolve_controller_placement(baseline)
    _require(isinstance(proposals, list) and 1 <= len(proposals) <= MAX_COMPONENTS,
             "proposals", "invalid proposal inventory")
    identities = [p.get("proposal_id") if isinstance(p, dict) else None for p in proposals]
    _require(_identifiers(identities, MAX_COMPONENTS), "proposals", "invalid or duplicate proposal identity")
    _require(isinstance(relocation_allocations, dict),
             "relocation_allocations", "invalid relocation allocation inventory")
    results = []
    for proposal in proposals:
        entry = {"proposal_id": proposal["proposal_id"], "decision": "REJECTED"}
        try:
            _fields(proposal, ("proposal_id", "component", "destination"), "proposal")
            allocation = _relocation_allocation(proposal["proposal_id"], relocation_allocations, baseline)
            component, destination = proposal["component"], proposal["destination"]
            _require(is_valid_identifier(component) and component in admitted["components"],
                     "proposal.component", "unknown component")
            _require(is_valid_identifier(destination) and destination in baseline["controllers"],
                     "proposal.destination", "unknown controller")
            source = admitted["components"][component]
            _require(destination != source and destination in baseline["allowed_placements"][component],
                     f"allowed_placements.{component}", "proposed placement outside declared authority")
            trial = deepcopy(baseline)
            origin = trial["controllers"][source]["services"]
            target = trial["controllers"][destination]["services"]
            service = next(item for item in origin if item["id"] == component and item["selected"])
            _require(not service["mandatory"], f"controllers.{source}.services.{component}.mandatory",
                     "mandatory component cannot move under this policy")
            origin.remove(service)
            target.append(service)
            resolved = resolve_controller_placement(trial)
        except PlacementRejection as exc:
            entry.update(source_constraint=exc.constraint, reason=str(exc))
        else:
            entry.update(decision="VALID_CANDIDATE", resolved_configuration=resolved,
                         relocation_allocation=allocation, activation="NOT GRANTED",
                         authority="CALLER_DECLARED_NOT_AUTHENTICATED")
        results.append(entry)
    return {"schema": "zarc.controller-placement-review/1", "admitted_configuration": admitted,
            "placements": results, "deployment_authority": False, "acceptance": "NOT RUN"}
