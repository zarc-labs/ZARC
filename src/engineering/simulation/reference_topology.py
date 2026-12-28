"""Validate explicitly allocated heterogeneous virtual reference topologies.

This is a configuration admission candidate, not an execution provider. The
caller must supply independently selected catalog and topology digests. No
physical or product acceptance is inferred from configuration consistency.
"""
# SPDX-License-Identifier: Apache-2.0
import re

from engineering.local_exchange.serialization import sha256_object

MAX_ECUS = 64
MAX_NETWORKS = 128
MAX_CAPABILITIES = 128


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def exact(record, fields):
    require(type(record) is dict and set(record) == set(fields), f"record is {type(record).__name__}: invalid record fields; expected exactly the keys {sorted(fields)}")


def identity(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value) is not None


def digest(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def fingerprint(record):
    return sha256_object(record)


def unique(values, maximum=MAX_CAPABILITIES, minimum=0):
    require(type(values) is list and minimum <= len(values) <= maximum
            and all(identity(v) for v in values), f"identity list is {type(values).__name__} of {len(values) if type(values) is list else 0} entries: invalid identity list; expected {minimum}..{maximum} IDENTITY names")
    require(len(set(values)) == len(values), f"identity list of {len(values)} names: duplicate identity; expected each name once")
    return set(values)


def indexed(rows, limit):
    require(type(rows) is list and 1 <= len(rows) <= limit, f"inventory rows are {type(rows).__name__} of {len(rows) if type(rows) is list else 0}: invalid inventory size; expected a list of 1..{limit} rows")
    result = {}
    for row in rows:
        require(type(row) is dict and identity(row.get("id")), f"inventory row is {type(row).__name__}: invalid inventory identity; expected an object whose id matches IDENTITY")
        require(row["id"] not in result, f"inventory row id {row['id']}: duplicate inventory identity; expected each id once")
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
            and identity(topology["id"]), f"catalog.schema {catalog['schema']!r}, topology.schema {topology['schema']!r}, topology.id {topology['id']!r}: unsupported configuration schema; expected zarc.virtual-profile-catalog/1, zarc.reference-topology/1 and an IDENTITY topology id")
    require(digest(expected_catalog_sha256) and fingerprint(catalog) == expected_catalog_sha256
            and topology["catalog_sha256"] == expected_catalog_sha256, f"catalog fingerprint {fingerprint(catalog)}, topology.catalog_sha256 {topology['catalog_sha256']!r} against the pin {expected_catalog_sha256!r}: catalog identity mismatch; expected the pinned 64-hex fingerprint in both")
    require(digest(expected_topology_sha256) and fingerprint(topology) == expected_topology_sha256,
            f"topology fingerprint {fingerprint(topology)} against the pin {expected_topology_sha256!r}: topology identity mismatch; expected a 64-hex digest equal to the pinned fingerprint")
    protocols = unique(catalog["protocols"], minimum=1)
    profiles = indexed(catalog["profiles"], MAX_ECUS)
    for profile in profiles.values():
        exact(profile, ("id", "provider", "processor", "os", "target", "firmware_sha256",
                        "capabilities", "protocols", "route_pairs"))
        require(all(identity(profile[k]) for k in ("provider", "processor", "os", "target"))
                and digest(profile["firmware_sha256"]), f"profile {profile['id']}.provider/processor/os/target/firmware_sha256: invalid profile binding; expected an IDENTITY in each name and a 64-hex firmware_sha256")
        unique(profile["capabilities"], minimum=1)
        supported = unique(profile["protocols"])
        require(supported <= protocols, f"profile {profile['id']} protocols {sorted(supported - protocols)}: unallocated protocol; expected only the catalog protocols {sorted(protocols)}")
        pairs = profile["route_pairs"]
        require(type(pairs) is list and len(pairs) <= MAX_NETWORKS, f"profile {profile['id']}.route_pairs is {type(pairs).__name__} of {len(pairs) if type(pairs) is list else 0}: invalid route pairs; expected a list of at most {MAX_NETWORKS}")
        seen_pairs = set()
        for pair in pairs:
            require(type(pair) is list and len(pair) == 2 and all(identity(x) for x in pair)
                    and set(pair) <= supported, "unsupported protocol route pair")
            require(tuple(pair) not in seen_pairs, "duplicate protocol route pair")
            seen_pairs.add(tuple(pair))
    ecus = indexed(topology["ecus"], MAX_ECUS)
    for ecu in ecus.values():
        exact(ecu, ("id", "profile", "capabilities"))
        require(identity(ecu["profile"]) and ecu["profile"] in profiles, f"ecu {ecu['id']}.profile {ecu['profile']!r}: unallocated ECU profile; expected an IDENTITY name of a catalog profile")
        profile = profiles[ecu["profile"]]
        require(unique(ecu["capabilities"], minimum=1) <= set(profile["capabilities"]),
                f"ecu {ecu['id']}.capabilities outside profile {ecu['profile']}: unsupported ECU capability; expected a unique non-empty subset of {sorted(profile['capabilities'])}")
    networks = indexed(topology["networks"], MAX_NETWORKS)
    for network in networks.values():
        exact(network, ("id", "protocol", "members"))
        require(identity(network["protocol"]) and network["protocol"] in protocols,
                f"network {network['id']}.protocol {network['protocol']!r}: unallocated network protocol; expected an IDENTITY name of a catalog protocol")
        members = unique(network["members"], MAX_ECUS, minimum=2)
        require(members <= set(ecus), f"network {network['id']}.members outside the ECUs: unknown network member; expected 2..{MAX_ECUS} ids declared in topology.ecus")
        for member in members:
            require(network["protocol"] in profiles[ecus[member]["profile"]]["protocols"],
                    "ECU profile lacks network protocol")
    routes = indexed(topology["routes"], MAX_NETWORKS)
    for route in routes.values():
        exact(route, ("id", "source", "destination", "networks", "gateways"))
        source, destination = route["source"], route["destination"]
        require(identity(source) and identity(destination) and source in ecus and destination in ecus
                and source != destination, f"route {route['id']}.source/destination {source!r}/{destination!r}: invalid route endpoints; expected two distinct ids declared in topology.ecus")
        chain, gateways = route["networks"], route["gateways"]
        require(unique(chain, MAX_NETWORKS, minimum=1) <= set(networks), f"route {route['id']}.networks {chain!r}: unknown route network; expected 1..{MAX_NETWORKS} ids declared in topology.networks")
        require(unique(gateways, MAX_ECUS) <= set(ecus) and len(gateways) == len(chain) - 1
                and source not in gateways and destination not in gateways, f"route {route['id']}.gateways {gateways!r} for the chain {chain!r}: invalid gateway chain; expected ECUs of the topology, one fewer gateway than networks and neither endpoint a gateway")
        require(source in networks[chain[0]]["members"]
                and destination in networks[chain[-1]]["members"], f"route {route['id']} chain {chain[0]!r}/{chain[-1]!r} members: unreachable route endpoint; expected the source on the first network and the destination on the last")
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
