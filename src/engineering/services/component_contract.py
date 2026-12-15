# SPDX-License-Identifier: Apache-2.0
"""Placement-independent reusable component contract and composition admission."""
from engineering.local_exchange.serialization import sha256_object
from .composition import (validate_exact_fields as exact, is_valid_identifier as ident,
                          has_unique_identifiers as unique_ids, is_bounded_integer as bounded,
                          sort_dependencies)

MAX_COMPONENTS = 64
MAX_PORTS = 64
MAX_RUNNABLES = 64
RESOURCES = ("ram_bytes", "flash_bytes", "cpu_permille")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def descriptor(raw):
    exact(raw, ("schema", "id", "release", "ports", "runnables", "allocation",
                "resources", "lifecycle", "dependencies", "criticality",
                "failure_disposition", "state_schema_sha256", "maintainer"))
    require(raw["schema"] == "zarc.component-contract/1" and all(ident(raw[k]) for k in
            ("id", "release", "maintainer", "failure_disposition")) and
            digest(raw["state_schema_sha256"]), "invalid component identity or state contract")
    require(raw["criticality"] in ("noncritical", "critical") and
            unique_ids(raw["dependencies"]) and unique_ids(raw["resources"]),
            "invalid component policy")
    require(len(raw["dependencies"]) <= MAX_COMPONENTS and len(raw["resources"]) <= MAX_PORTS,
            "component inventory too large")
    exact(raw["allocation"], RESOURCES)
    require(all(bounded(raw["allocation"][k], 1000 if k == "cpu_permille" else 2**31-1)
                for k in RESOURCES), "invalid execution allocation")
    exact(raw["lifecycle"], ("start", "stop", "pause", "resume"))
    require(all(type(v) is int and 0 < v <= 2**31-1 for v in raw["lifecycle"].values()),
            "invalid lifecycle deadline")
    ports, runnables = raw["ports"], raw["runnables"]
    require(isinstance(ports, list) and len(ports) <= MAX_PORTS and
            isinstance(runnables, list) and 1 <= len(runnables) <= MAX_RUNNABLES,
            "invalid port or runnable inventory")
    by_port = {}
    for p in ports:
        exact(p, ("id", "direction", "type_sha256", "required"))
        require(ident(p["id"]) and p["id"] not in by_port and
                p["direction"] in ("in", "out") and digest(p["type_sha256"]) and
                type(p["required"]) is bool and (p["direction"] == "in" or not p["required"]),
                "invalid or duplicate typed port")
        by_port[p["id"]] = p
    seen = set()
    for r in runnables:
        exact(r, ("id", "trigger", "trigger_port", "period_ticks", "deadline_ticks", "execution_ticks"))
        require(ident(r["id"]) and r["id"] not in seen and
                all(type(r[k]) is int and 0 <= r[k] <= 2**31-1 for k in
                    ("period_ticks", "deadline_ticks", "execution_ticks")) and
                0 < r["execution_ticks"] <= r["deadline_ticks"], "invalid runnable allocation")
        if r["trigger"] == "periodic":
            require(r["trigger_port"] is None and r["period_ticks"] >= r["deadline_ticks"],
                    "invalid periodic trigger")
        elif r["trigger"] == "event":
            require(ident(r["trigger_port"]) and r["trigger_port"] in by_port and
                    by_port[r["trigger_port"]]["direction"] == "in" and r["period_ticks"] == 0,
                    "invalid event trigger")
        else:
            raise ValueError("unknown trigger")
        seen.add(r["id"])
    return by_port


def compose(contracts, bindings, implementations, budgets):
    """Admit an exact bounded candidate composition; no placement data in descriptors.

    Implementations bind independently supplied binary/source digests to the
    exact contract digest. Identity is not proof of implementation conformance.
    A replacement may change implementation bytes without changing the contract,
    routes, unrelated implementation digests or generic composition code.
    """
    require(isinstance(contracts, list) and 1 <= len(contracts) <= MAX_COMPONENTS,
            "invalid component inventory")
    exact(budgets, RESOURCES)
    require(all(bounded(budgets[k], 1000 if k == "cpu_permille" else 2**31-1)
                for k in RESOURCES), "invalid composition budget")
    by_id, ports, owners = {}, {}, {}
    total = dict.fromkeys(RESOURCES, 0)
    for c in contracts:
        p = descriptor(c)
        cid = c["id"]
        require(cid not in by_id, "duplicate component")
        by_id[cid], ports[cid] = c, p
        for resource in c["resources"]:
            require(resource not in owners, "conflicting exclusive resource")
            owners[resource] = cid
        for k in RESOURCES:
            total[k] += c["allocation"][k]
            require(total[k] <= budgets[k], "composition over budget")
    order = sort_dependencies({k: v["dependencies"] for k, v in by_id.items()})
    exact(implementations, by_id)
    for cid, binding in implementations.items():
        exact(binding, ("contract_sha256", "implementation_sha256", "maintainer"))
        require(binding["contract_sha256"] == sha256_object(by_id[cid]) and
                digest(binding["implementation_sha256"]) and ident(binding["maintainer"]),
                "implementation contract mismatch")
    require(isinstance(bindings, list) and len(bindings) <= MAX_COMPONENTS*MAX_PORTS,
            "invalid route inventory")
    inbound = set()
    for b in bindings:
        exact(b, ("source", "out", "destination", "in"))
        require(all(ident(b[k]) for k in b) and b["source"] in ports and
                b["destination"] in ports, "unknown route endpoint")
        source, dest = ports[b["source"]].get(b["out"]), ports[b["destination"]].get(b["in"])
        endpoint = (b["destination"], b["in"])
        require(source is not None and dest is not None and source["direction"] == "out" and
                dest["direction"] == "in" and source["type_sha256"] == dest["type_sha256"] and
                endpoint not in inbound, "incompatible or multiply driven port")
        inbound.add(endpoint)
    require(all((cid, pid) in inbound for cid, pp in ports.items() for pid, p in pp.items()
                if p["direction"] == "in" and p["required"]), "required input unconnected")
    return {"schema": "zarc.component-composition/1", "order": order, "resources": owners,
            "allocation": total, "contracts": {k: sha256_object(v) for k,v in sorted(by_id.items())},
            "implementations": {k: v["implementation_sha256"] for k,v in sorted(implementations.items())},
            "bindings_sha256": sha256_object(bindings), "configuration_check": "PASS",
            "implementation_conformance": "NOT ASSESSED", "acceptance": "NOT RUN"}
