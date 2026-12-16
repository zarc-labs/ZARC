"""Validate explicitly allocated heterogeneous virtual reference topologies.

This is a configuration admission candidate, not an execution provider. The
caller must supply independently selected catalog and topology digests. No
physical or product acceptance is inferred from configuration consistency.
"""
# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
import json
import re

MAX_ECUS = 64
MAX_NETWORKS = 128
MAX_CAPABILITIES = 128


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def exact(record, fields):
    require(type(record) is dict and set(record) == set(fields), "invalid record fields")


def identity(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value) is not None


def digest(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def fingerprint(record):
    return sha256(json.dumps(record, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()


def unique(values, maximum=MAX_CAPABILITIES, minimum=0):
    require(type(values) is list and minimum <= len(values) <= maximum
            and all(identity(v) for v in values), "invalid identity list")
    require(len(set(values)) == len(values), "duplicate identity")
    return set(values)


def indexed(rows, limit):
    require(type(rows) is list and 1 <= len(rows) <= limit, "invalid inventory size")
    result = {}
    for row in rows:
        require(type(row) is dict and identity(row.get("id")), "invalid inventory identity")
        require(row["id"] not in result, "duplicate inventory identity")
        result[row["id"]] = row
    return result


def validate_reference_topology(topology, catalog, *, expected_topology_sha256,
                                expected_catalog_sha256):
    """Check explicit allocations; do not infer native execution or authority.

    A catalog profile identifies a provider, processor, OS, target and firmware
    artifact plus scoped model capabilities and supported network protocols.
    Routes are explicit chains over networks and gateways; no automatic routing,
    protocol conversion, or real-device connectivity is performed.
    """
    exact(catalog, ("schema", "profiles", "protocols"))
    exact(topology, ("schema", "id", "catalog_sha256", "ecus", "networks", "routes"))
    require(catalog["schema"] == "zarc.virtual-profile-catalog/1"
            and topology["schema"] == "zarc.reference-topology/1"
            and identity(topology["id"]), "unsupported configuration schema")
    require(digest(expected_catalog_sha256) and fingerprint(catalog) == expected_catalog_sha256
            and topology["catalog_sha256"] == expected_catalog_sha256, "catalog identity mismatch")
    require(digest(expected_topology_sha256) and fingerprint(topology) == expected_topology_sha256,
            "topology identity mismatch")
    protocols = unique(catalog["protocols"], minimum=1)
    profiles = indexed(catalog["profiles"], MAX_ECUS)
    for profile in profiles.values():
        exact(profile, ("id", "provider", "processor", "os", "target", "firmware_sha256",
                        "capabilities", "protocols", "route_pairs"))
        require(all(identity(profile[k]) for k in ("provider", "processor", "os", "target"))
                and digest(profile["firmware_sha256"]), "invalid profile binding")
        unique(profile["capabilities"], minimum=1)
        supported = unique(profile["protocols"])
        require(supported <= protocols, "unallocated protocol")
        pairs = profile["route_pairs"]
        require(type(pairs) is list and len(pairs) <= MAX_NETWORKS, "invalid route pairs")
        seen_pairs = set()
        for pair in pairs:
            require(type(pair) is list and len(pair) == 2 and all(identity(x) for x in pair)
                    and set(pair) <= supported, "unsupported protocol route pair")
            require(tuple(pair) not in seen_pairs, "duplicate protocol route pair")
            seen_pairs.add(tuple(pair))
    ecus = indexed(topology["ecus"], MAX_ECUS)
    for ecu in ecus.values():
        exact(ecu, ("id", "profile", "capabilities"))
        require(identity(ecu["profile"]) and ecu["profile"] in profiles, "unallocated ECU profile")
        profile = profiles[ecu["profile"]]
        require(unique(ecu["capabilities"], minimum=1) <= set(profile["capabilities"]),
                "unsupported ECU capability")
    networks = indexed(topology["networks"], MAX_NETWORKS)
    for network in networks.values():
        exact(network, ("id", "protocol", "members"))
        require(identity(network["protocol"]) and network["protocol"] in protocols,
                "unallocated network protocol")
        members = unique(network["members"], MAX_ECUS, minimum=2)
        require(members <= set(ecus), "unknown network member")
        for member in members:
            require(network["protocol"] in profiles[ecus[member]["profile"]]["protocols"],
                    "ECU profile lacks network protocol")
    routes = indexed(topology["routes"], MAX_NETWORKS)
    for route in routes.values():
        exact(route, ("id", "source", "destination", "networks", "gateways"))
        source, destination = route["source"], route["destination"]
        require(identity(source) and identity(destination) and source in ecus and destination in ecus
                and source != destination, "invalid route endpoints")
        chain, gateways = route["networks"], route["gateways"]
        require(unique(chain, MAX_NETWORKS, minimum=1) <= set(networks), "unknown route network")
        require(unique(gateways, MAX_ECUS) <= set(ecus) and len(gateways) == len(chain) - 1
                and source not in gateways and destination not in gateways, "invalid gateway chain")
        require(source in networks[chain[0]]["members"]
                and destination in networks[chain[-1]]["members"], "unreachable route endpoint")
        for index, gateway in enumerate(gateways):
            left, right = networks[chain[index]], networks[chain[index + 1]]
            require(gateway in left["members"] and gateway in right["members"],
                    "gateway not attached to both networks")
            ecu = ecus[gateway]
            require("gateway" in ecu["capabilities"], "gateway capability not allocated")
            profile = profiles[ecu["profile"]]
            require([left["protocol"], right["protocol"]] in profile["route_pairs"],
                    "directed protocol route not allocated")
    attached = {member for network in networks.values() for member in network["members"]}
    require(attached == set(ecus), "ECU without allocated network")
    return {"schema": "zarc.reference-topology-check/1", "topology": topology["id"],
            "topology_sha256": expected_topology_sha256, "catalog_sha256": expected_catalog_sha256,
            "ecu_count": len(ecus), "network_count": len(networks), "route_count": len(routes),
            "provider_count": len({profiles[e["profile"]]["provider"] for e in ecus.values()}),
            "configuration_check": "PASS", "execution": "NOT RUN", "acceptance": "NOT RUN",
            "conformance": "C0", "authority": "CALLER_PINNED_NOT_AUTHENTICATED"}
