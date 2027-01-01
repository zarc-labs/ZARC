"""Bind a Genesis Studio topology to independently pinned virtual hardware.

Configuration-only handoff. No process is started and no artifact is loaded.
A route allocation does not establish a working transport or execution verdict.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path
import sys

from . import distributed_topology_build as distributed
from . import portable_topology_build as portable
from . import reference_topology as reference
from .lockstep_native_campaign import check_source, require

GENESIS_ZONES = frozenset({"front-left", "front-right", "rear-left", "rear-right", "cabin"})
GENESIS_NODES = GENESIS_ZONES | {"hpc"}


def bind(project, topology, catalog, revision, *, topology_sha256, catalog_sha256):
    """Resolve each cross-ECU service dependency to exactly one directed route.

    The reference topology validator decides model/profile compatibility.
    The Studio graph decides service allocation and declared connectivity.
    A discrepancy or ambiguous path is a refusal, never an inferred binding.
    """
    composition = distributed.plan(project, revision)
    checked = reference.validate_reference_topology(
        topology, catalog, expected_topology_sha256=topology_sha256,
        expected_catalog_sha256=catalog_sha256,
    )
    require(project["architecture"] == "zonal", "Genesis requires zonal architecture")
    nodes = {node["id"]: node for node in project["nodes"]}
    require(GENESIS_NODES <= set(nodes), "Genesis central computer or zone missing")
    require(all(nodes[node]["enabled"] for node in GENESIS_NODES),
            "Genesis baseline requires every reference compute node enabled")
    enabled = {node for node, row in nodes.items() if row["enabled"]}
    hardware = {node["id"]: node for node in topology["ecus"]}
    require(enabled == set(hardware), "Enabled project nodes and hardware allocation differ")
    profiles = {profile["id"]: profile for profile in catalog["profiles"]}
    for node in GENESIS_NODES:
        profile = profiles[hardware[node]["profile"]]
        expected = ("qemu", "linux") if node == "hpc" else ("renode", "zephyr")
        require((profile["provider"].lower(), profile["os"].lower()) == expected,
                "Incorrect Genesis runtime allocation: " + node)

    network_members = [set(network["members"]) for network in topology["networks"]]
    declared_links = {
        frozenset((link["from"], link["to"]))
        for link in project["links"]
        if link["kind"] == "network" and link["from"] in enabled and link["to"] in enabled
    }
    for link in declared_links:
        require(any(link <= members for members in network_members),
                "A declared network link has no allocated fabric")
    graph = {node: set() for node in enabled}
    for link in declared_links:
        left, right = link
        graph[left].add(right)
        graph[right].add(left)

    def connected(source, destination):
        pending, seen = [source], {source}
        while pending:
            current = pending.pop()
            if current == destination:
                return True
            for peer in graph[current] - seen:
                seen.add(peer)
                pending.append(peer)
        return False

    services = {service["id"]: service for service in project["services"]}
    require(set(service["ecu"] for service in services.values()) >= GENESIS_NODES,
            "Every Genesis compute node requires a service allocation")
    routes = {}
    for route in topology["routes"]:
        routes.setdefault((route["source"], route["destination"]), []).append(route)
    bindings = []
    for consumer in sorted(services.values(), key=lambda row: row["id"]):
        for dependency in sorted(consumer["requires"]):
            provider = services[dependency]
            source, destination = provider["ecu"], consumer["ecu"]
            if source == destination:
                continue
            if source not in enabled or destination not in enabled:
                bindings.append({
                    "provider": dependency, "consumer": consumer["id"],
                    "source": source, "destination": destination,
                    "state": "UNAVAILABLE_DISABLED_NODE", "route": None,
                })
                continue
            require(connected(source, destination), "No declared path for service dependency")
            candidates = routes.get((source, destination), [])
            require(len(candidates) == 1,
                    "Exactly one explicit directed route required for " + source + " -> " + destination)
            route = candidates[0]
            bindings.append({
                "provider": dependency, "consumer": consumer["id"],
                "source": source, "destination": destination,
                "state": "ALLOCATED_NOT_EXECUTED", "route": route["id"],
                "networks": list(route["networks"]), "gateways": list(route["gateways"]),
            })

    allocations = []
    for node in sorted(hardware):
        profile = profiles[hardware[node]["profile"]]
        allocations.append({
            "node": node, "profile": profile["id"], "provider": profile["provider"],
            "processor": profile["processor"], "os": profile["os"],
            "target": profile["target"], "firmware_sha256": profile["firmware_sha256"],
            "services": sorted(service["id"] for service in services.values()
                               if service["ecu"] == node),
        })
    return {
        "schema": "zarc.genesis-deployment-plan/1", "source_commit": revision,
        "architecture": project["architecture"], "kind": project["kind"],
        "hardware_check": checked, "allocations": allocations,
        "service_bindings": bindings, "local_composition": composition,
        "scope": "CONFIGURATION_ALLOCATION_ONLY",
        "network_execution": "NOT RUN", "deployment": "NOT RUN",
        "acceptance": "NOT RUN",
    }


def main():
    parser = argparse.ArgumentParser(prog=__name__, description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    for name in ("project", "topology", "catalog"):
        parser.add_argument("--" + name, type=Path, required=True)
        parser.add_argument("--" + name + "-sha256", required=True)
    args = parser.parse_args()
    try:
        check_source(args.source.resolve(strict=True), args.commit)
        _, project = portable.read_pinned(args.project, args.project_sha256)
        _, topology = portable.read_pinned(args.topology, args.topology_sha256)
        _, catalog = portable.read_pinned(args.catalog, args.catalog_sha256)
        # Input bytes have been checked against separate operator-supplied pins.
        result = bind(project, topology, catalog, args.commit,
                      topology_sha256=reference.fingerprint(topology),
                      catalog_sha256=reference.fingerprint(catalog))
        result["input_sha256"] = {
            "project": args.project_sha256, "topology": args.topology_sha256,
            "catalog": args.catalog_sha256,
        }
        check_source(args.source.resolve(strict=True), args.commit)
        print(json.dumps(result, sort_keys=True, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print("Genesis deployment allocation refused: " + str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
