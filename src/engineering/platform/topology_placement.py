# SPDX-License-Identifier: Apache-2.0
"""Declared vehicle-topology placement for a versioned application composition.

The topology kinds, zone ownership and component requirements are caller-declared
engineering inputs. This module evaluates a declared assignment against those
declarations and reports migration limits; it performs no deployment, no physical
execution and grants no product authority. Customer-variant packaging isolation is
a separate record (local_exchange.customer_builds).
"""
import re

TOPOLOGY_KINDS = ("standalone", "zonal", "hybrid")
MAX_ZONES = 64
MAX_COMPONENTS = 256
MAX_RESOURCES = 512
SCHEMA_TOPOLOGY = "zarc.vehicle-topology/1"
SCHEMA_COMPOSITION = "zarc.application-composition/1"

IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


def _identity(value, field):
    if not isinstance(value, str) or IDENTITY.fullmatch(value) is None:
        raise ValueError(f"{field}: invalid identity")
    return value


def _unique(values, field):
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values) \
            or len(set(values)) != len(values):
        raise ValueError(f"{field}: invalid inventory")
    return list(values)


def validate_topology(topology):
    """Validate a declared topology; kind and ownership are caller-declared."""
    if not isinstance(topology, dict) or set(topology) != {"schema", "topology_id", "kind", "zones"}:
        raise ValueError("topology: unsupported fields")
    if topology["schema"] != SCHEMA_TOPOLOGY:
        raise ValueError("topology: unsupported schema")
    _identity(topology["topology_id"], "topology.topology_id")
    if topology["kind"] not in TOPOLOGY_KINDS:
        raise ValueError("topology: unadmitted kind")
    zones = topology["zones"]
    if not isinstance(zones, list) or not 1 <= len(zones) <= MAX_ZONES:
        raise ValueError("topology: invalid zone inventory")
    seen = set()
    normalized = []
    for zone in zones:
        if not isinstance(zone, dict) or set(zone) != {"zone_id", "owner", "domain"}:
            raise ValueError("topology: invalid zone fields")
        zone_id = _identity(zone["zone_id"], "topology.zone_id")
        if zone_id in seen:
            raise ValueError("topology: duplicate zone")
        seen.add(zone_id)
        normalized.append({"zone_id": zone_id,
                           "owner": _identity(zone["owner"], "topology.zone.owner"),
                           "domain": _identity(zone["domain"], "topology.zone.domain")})
    return {"schema": SCHEMA_TOPOLOGY, "topology_id": topology["topology_id"],
            "kind": topology["kind"], "zones": normalized}


def validate_composition(composition):
    """Validate a versioned application composition; ownership is explicit per component."""
    if not isinstance(composition, dict) or set(composition) != {
            "schema", "composition_id", "components"}:
        raise ValueError("composition: unsupported fields")
    if composition["schema"] != SCHEMA_COMPOSITION:
        raise ValueError("composition: unsupported schema")
    _identity(composition["composition_id"], "composition.composition_id")
    components = composition["components"]
    if not isinstance(components, list) or not 1 <= len(components) <= MAX_COMPONENTS:
        raise ValueError("composition: invalid component inventory")
    seen = set()
    normalized = []
    for component in components:
        if not isinstance(component, dict) or set(component) != {
                "component_id", "owner", "required_domain", "exclusive_resources"}:
            raise ValueError("composition: invalid component fields")
        component_id = _identity(component["component_id"], "composition.component_id")
        if component_id in seen:
            raise ValueError("composition: duplicate component")
        seen.add(component_id)
        required = component["required_domain"]
        if required is not None:
            _identity(required, "composition.required_domain")
        normalized.append({"component_id": component_id,
                           "owner": _identity(component["owner"], "composition.owner"),
                           "required_domain": required,
                           "exclusive_resources": _unique(component["exclusive_resources"],
                                                           "composition.exclusive_resources")})
    if len({r for c in normalized for r in c["exclusive_resources"]}) > MAX_RESOURCES:
        raise ValueError("composition: resource inventory exceeded")
    return {"schema": SCHEMA_COMPOSITION, "composition_id": composition["composition_id"],
            "components": normalized}


def evaluate_placement(composition, topology, assignments):
    """Assign declared components to topology zones and report migration limits.

    Assignments are caller-declared engineering choices. A component may only be
    placed where its declared physical ownership and required execution domain are
    satisfied, and exclusive resources may not be claimed twice inside one zone.
    Migration limits state which zones can host each component; cross-topology
    migration requires re-evaluation against the target topology declaration.
    """
    comp = validate_composition(composition)
    topo = validate_topology(topology)
    if not isinstance(assignments, dict) or set(assignments) != {c["component_id"] for c in comp["components"]}:
        raise ValueError("placement: missing or unknown component assignment")
    zones = {z["zone_id"]: z for z in topo["zones"]}
    placements = []
    claimed = {}
    conflicts = []
    for component in comp["components"]:
        zone_id = assignments[component["component_id"]]
        _identity(zone_id, "placement.zone_id")
        zone = zones.get(zone_id)
        if zone is None:
            raise ValueError("placement: unknown zone")
        if component["required_domain"] is not None and zone["domain"] != component["required_domain"]:
            raise ValueError("placement: required domain not satisfied")
        for resource in component["exclusive_resources"]:
            owner = claimed.get((zone_id, resource))
            if owner is not None and owner != component["component_id"]:
                conflicts.append({"zone_id": zone_id, "resource": resource,
                                  "components": sorted([owner, component["component_id"]])})
            claimed[(zone_id, resource)] = component["component_id"]
        placements.append({"component_id": component["component_id"], "zone_id": zone_id,
                           "domain": zone["domain"], "component_owner": component["owner"],
                           "zone_owner": zone["owner"]})
    if conflicts:
        raise ValueError("placement: exclusive resource conflict: " + str(conflicts))
    migration_limits = []
    for component in comp["components"]:
        satisfying = sorted(z["zone_id"] for z in topo["zones"]
                            if component["required_domain"] is None
                            or z["domain"] == component["required_domain"])
        pinned = component["required_domain"] is not None
        migration_limits.append({"component_id": component["component_id"],
                                 "required_domain": component["required_domain"],
                                 "satisfying_zones": satisfying,
                                 "pinned": pinned,
                                 "migration": "DOMAIN_PINNED" if pinned else "DOMAIN_PORTABLE"})
    return {"schema": "zarc.topology-placement/1",
            "topology_id": topo["topology_id"], "topology_kind": topo["kind"],
            "composition_id": comp["composition_id"],
            "placements": placements, "migration_limits": migration_limits,
            "scope": "declared engineering placement only",
            "deployment_authority": False, "acceptance": "NOT RUN"}
