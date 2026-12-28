# SPDX-License-Identifier: Apache-2.0
"""The closed software-defined-vehicle architecture-class register.

OAIF 6.0.0 clause `OAIF2-085` demands that "each of the 29 software-defined-vehicle architecture
classes MUST be describable as a placement carrying its substrates, its timing ceiling, its
ownership boundary and the assumption a reader draws from it", and `governance/enforcement.json`
marks 085, 086 and 087 as `EXTERNAL` -- enforced by the consumer, not by the upstream reference
tool. This module is that enforcement for ZARC. It is an architecture position, not a runtime, a
deployer or a product claim.

The cardinality comes from the pinned specification; the *identities* do not. OAIF never enumerates
the classes (`specification/core.md` asserts the count and no OAIF artifact lists the names, so a
scan of every vendored JSON for a 29-element string array returns nothing), and its interface
schema carries no `substrate` or `host` key at all. The class list below is therefore ZARC's own,
drawn from the deployment classes in `docs/architecture/05-system-architecture.md` and the profile
catalogue in `docs/architecture/30-deployment-profiles.md`, and every entry cites an in-tree file
that already implements the position. Nothing here borrows a vocabulary from the contract that the
contract does not declare, and nothing declares a class the repository cannot point at.

Four fields are read from the vendored bytes at validate time rather than restated here: the timing
ceilings and the ownership scopes and isolation levels come from `schemas/interface.schema.json`,
and the admitted mode set comes from `schemas/profiles.json`. Restating them as literals would
allow this register to keep passing after the pinned edition changed underneath it.
"""
from __future__ import annotations

from typing import Any

from engineering.integration.oaif.conformance import CorpusError, authority, source_text

#: `specification/core.md` OAIF2-085 -- this is the only place the cardinality is stated, and
#: `class_cardinality()` re-reads it from the pinned bytes instead of trusting this name.
CARDINALITY_CLAUSE = "OAIF2-085"

TIMING_CLAUSE_PATH = "/properties/class/enum"
OWNERSHIP_CLAUSE_PATH = "/properties/scope/enum"
ISOLATION_CLAUSE_PATH = "/properties/isolation/enum"
MODE_CLAUSE_PATH = "/properties/profiles/items/enum"

#: ZARC-authored. The contract declares no substrate vocabulary, so this is stated as ours.
SUBSTRATES = ("mcu", "soc", "heterogeneous_soc", "accelerator", "host_partition", "companion",
              "fixture", "offboard", "simulated")

#: Which execution substrates can physically carry which guest substrates. A placement inside a
#: host whose substrate cannot hold the guest's is refused by OAIF2-086, so the relation is
#: asserted, not merely documented.
SUBSTRATE_HOLD: dict[str, tuple[str, ...]] = {
    "mcu": (),
    "accelerator": (),
    "simulated": (),
    "companion": ("mcu",),
    "soc": ("mcu", "accelerator", "host_partition"),
    "heterogeneous_soc": ("mcu", "soc", "accelerator", "host_partition"),
    "host_partition": ("accelerator", "mcu"),
    "offboard": ("simulated", "fixture", "host_partition", "offboard"),
    "fixture": ("mcu", "soc", "simulated", "companion"),
}

def _row(**kw: Any) -> dict[str, Any]:
    kw.setdefault("nests_into", ())
    kw.setdefault("reservation", "")
    return kw


#: The register. `assumption` is what a reader is entitled to infer, and OAIF2-085 refuses a class
#: that does not state one; `admits` is drawn from the contract's own profile vocabulary;
#: `evidence` names real in-tree bytes, which `class_exercisability` then grades; `reservation`
#: carries OAIF2-087's stated reason where a class sits inside a host with a looser ceiling.
ARCHITECTURE_CLASSES: tuple[dict[str, Any], ...] = (
    _row(id="reference_mcu", substrates=("mcu",), timing_ceiling="hard", ownership="vehicle",
         isolation="process", assumption="a single contracted image runs without a scheduler claim",
         admits=("embedded", "realtime", "safety", "diagnostics"),
         evidence=("src/runtime/core/src/native_app.c",)),
    _row(id="safety_supervisor", substrates=("mcu",), timing_ceiling="hard", ownership="vehicle",
         isolation="partition",
         assumption="reactions stay inside declared safe states and never inherit an AI proposal",
         reservation="reserved for a watchdog path whose host partition is sized for it",
         admits=("safety", "realtime", "diagnostics"), nests_into=("heterogeneous_compute",),
         evidence=("src/runtime/core/src/safety_monitor.c",)),
    _row(id="zone_controller", substrates=("soc", "mcu"), timing_ceiling="firm", ownership="vehicle",
         isolation="process",
         assumption="local I/O terminates here and forwarding obeys an end-to-end budget",
         admits=("embedded", "realtime", "streaming", "diagnostics"),
         evidence=("src/runtime/core/src/zonal_traffic.c", "src/engineering/platform/zonal_traffic.py")),
    _row(id="zone_gateway", substrates=("soc", "mcu"), timing_ceiling="firm", ownership="vehicle",
         isolation="process", assumption="cross-zone traffic is mediated, never silently merged",
         admits=("asynchronous", "streaming", "secure"), nests_into=("zone_controller",),
         evidence=("src/runtime/core/src/routing_map.c",)),
    _row(id="legacy_bus_node", substrates=("mcu",), timing_ceiling="firm", ownership="vehicle",
         isolation="shared",
         assumption="legacy framing keeps legacy behaviour; adaptation is explicit and lossy",
         admits=("embedded", "asynchronous"), nests_into=("zone_controller", "zone_gateway"),
         evidence=("src/runtime/core/src/isotp.c", "src/runtime/core/src/lin_schedule.c")),
    _row(id="someip_service_host", substrates=("soc",), timing_ceiling="soft", ownership="vehicle",
         isolation="process", assumption="service discovery is advertised, not assumed by a peer",
         admits=("distributed", "stateful", "asynchronous"), nests_into=("heterogeneous_compute",),
         evidence=("src/runtime/core/src/someip_service.c",)),
    _row(id="service_broker", substrates=("soc",), timing_ceiling="soft", ownership="vehicle",
         isolation="process",
         assumption="mediated traffic inherits the broker's quota, and the broker is external",
         admits=("distributed", "asynchronous", "streaming"), nests_into=("heterogeneous_compute",),
         evidence=("src/runtime/core/src/broker_lease.c",)),
    _row(id="heterogeneous_compute", substrates=("heterogeneous_soc",), timing_ceiling="soft",
         ownership="vehicle", isolation="partition",
         assumption="mixed criticality coexists under a partitioned budget, host-specific",
         admits=("hpc", "accelerated", "distributed", "safety", "ai"),
         evidence=("src/engineering/platform/model_resource_budget.py",)),
    _row(id="accelerator_job_host", substrates=("soc", "heterogeneous_soc"), timing_ceiling="soft",
         ownership="vehicle", isolation="process",
         assumption="accelerated work is admitted against a declared budget, not measured throughput",
         admits=("accelerated", "ai", "adaptive"), nests_into=("heterogeneous_compute",),
         evidence=("src/engineering/platform/inference_runtime.py",)),
    _row(id="hpc_guest_partition", substrates=("host_partition",), timing_ceiling="firm",
         ownership="vehicle", isolation="partition",
         assumption="isolation is substantiated by the host, so the claim is host-specific",
         reservation="reserved as a hard-allocated partition substantiated by the host",
         admits=("realtime", "safety", "stateful"), nests_into=("heterogeneous_compute",),
         evidence=("src/runtime/core/src/guest_lifecycle.c", "src/engineering/platform/isolation_budget.py")),
    _row(id="android_automotive_guest", substrates=("host_partition",), timing_ceiling="best_effort",
         ownership="vehicle", isolation="process",
         assumption="an AAOS guest carries no real-time or safety authority",
         admits=("stateless", "asynchronous", "diagnostics"), nests_into=("heterogeneous_compute",),
         evidence=("src/engineering/platform/vhal_backend.py",)),
    _row(id="cockpit_hmi", substrates=("soc",), timing_ceiling="best_effort", ownership="vehicle",
         isolation="shared", assumption="presentation may drop frames without changing a contract",
         admits=("stateless", "streaming", "adaptive"), nests_into=("heterogeneous_compute",),
         evidence=("src/engineering/platform/vhal_stream.py",)),
    _row(id="telemetry_exporter", substrates=("soc",), timing_ceiling="best_effort",
         ownership="edge", isolation="process",
         assumption="export is disclosure-controlled and the backend is external",
         admits=("distributed", "asynchronous", "stateful"),
         evidence=("src/runtime/core/src/telemetry_export.c",)),
    _row(id="update_manager", substrates=("soc",), timing_ceiling="soft", ownership="vehicle",
         isolation="partition",
         assumption="activation is staged and recovery depends on the product boot chain",
         admits=("secure", "stateful", "adaptive"), nests_into=("heterogeneous_compute",),
         evidence=("src/runtime/core/src/update_plan.c", "src/engineering/platform/signed_update_review.py")),
    _row(id="provisioning_authority", substrates=("soc",), timing_ceiling="soft", ownership="vehicle",
         isolation="partition",
         assumption="identity binding is recorded per unit; provider and audit stay product-owned",
         admits=("secure", "stateless", "diagnostics"),
         evidence=("src/runtime/core/src/security_lifecycle.c",
                   "src/engineering/platform/configuration_identity.py")),
    _row(id="time_sync_master", substrates=("mcu",), timing_ceiling="hard", ownership="vehicle",
         isolation="shared",
         assumption="timestamps are comparable only where this master is admitted by every peer",
         reservation="reserved as a fixed-cycle master independent of zone traffic",
         admits=("realtime", "distributed", "safety"), nests_into=("zone_controller",),
         evidence=("src/runtime/core/src/time_sync.c",)),
    _row(id="power_sequence_controller", substrates=("mcu",), timing_ceiling="hard",
         ownership="vehicle", isolation="process",
         assumption="shutdown ordering is enforced here, so a guest cannot promise its own drain",
         reservation="reserved as an always-on rail sequencer outside zone load",
         admits=("embedded", "realtime", "safety"), nests_into=("zone_controller",),
         evidence=("src/runtime/core/src/power_sequence.c", "src/engineering/platform/guest_shutdown.py")),
    _row(id="sensor_actor_domain", substrates=("mcu",), timing_ceiling="firm", ownership="vehicle",
         isolation="shared",
         assumption="samples and commands are bounded by freshness, not by a model's confidence",
         admits=("embedded", "realtime", "streaming", "safety"), nests_into=("zone_controller",),
         evidence=("src/runtime/core/src/sensor_sample.c", "src/runtime/core/src/actuator_service.c")),
    _row(id="redundant_observation_host", substrates=("soc",), timing_ceiling="hard",
         ownership="vehicle", isolation="partition",
         assumption="agreement between replicas is an observation policy, not a safety argument",
         reservation="reserved as a duplicated chain sized against the partition budget",
         admits=("safety", "stateful", "distributed"), nests_into=("heterogeneous_compute",),
         evidence=("src/runtime/core/src/redundant_observation.c",
                   "src/runtime/core/src/replica_observation.c")),
    _row(id="perception_compute", substrates=("accelerator", "soc"), timing_ceiling="firm",
         ownership="vehicle", isolation="process",
         assumption="perception output is typed and bounded, and never a direct physical authority",
         reservation="reserved against a declared accelerator slice budget",
         admits=("ai", "accelerated", "streaming", "adaptive"), nests_into=("heterogeneous_compute",),
         evidence=("src/engineering/platform/perception_traffic.py",)),
    _row(id="advisory_ai_host", substrates=("accelerator",), timing_ceiling="best_effort",
         ownership="vehicle", isolation="process",
         assumption="inference is advisory behind a policy gate; failure leaves independent functions",
         admits=("ai", "agent", "adaptive"), nests_into=("accelerator_job_host",),
         evidence=("src/runtime/core/src/advisory_inference.c", "src/runtime/core/src/ai_gate.c")),
    _row(id="model_registry_host", substrates=("soc",), timing_ceiling="best_effort",
         ownership="edge", isolation="partition",
         assumption="a model revision is approved as an artifact, which says nothing about its merit",
         admits=("ai", "stateful", "secure"), nests_into=("heterogeneous_compute",),
         evidence=("src/runtime/core/src/model_deploy.c",
                   "src/engineering/platform/model_revision_approval.py")),
    _row(id="diagnostic_session_host", substrates=("mcu",), timing_ceiling="soft",
         ownership="vehicle", isolation="shared",
         assumption="a tester reaches the vehicle only through a bounded session and the catalogued "
         "fault record, never the internal state behind it",
         admits=("diagnostics", "asynchronous"), nests_into=("zone_controller", "zone_gateway"),
         evidence=("src/runtime/core/src/doip.c", "src/runtime/core/src/diagnostic_catalog.c",
                   "src/engineering/platform/silicon_diagnostics.py")),
    _row(id="vehicle_state_arbiter", substrates=("mcu",), timing_ceiling="firm", ownership="vehicle",
         isolation="process",
         assumption="one owner holds each mode at a time, so a concurrent claim is refused",
         admits=("stateful", "safety", "embedded"), nests_into=("zone_controller",),
         evidence=("src/runtime/core/src/vehicle_mode.c", "src/engineering/platform/state_ownership.py")),
    _row(id="companion_link_node", substrates=("companion",), timing_ceiling="soft",
         ownership="local", isolation="shared",
         assumption="a linked companion obeys its own semantic contract and available link capacity",
         admits=("asynchronous", "stateless", "iot"),
         evidence=("src/engineering/platform/interoperability.py",)),
    _row(id="manufacturing_line_node", substrates=("fixture",), timing_ceiling="soft",
         ownership="local", isolation="process",
         assumption="end-of-line results describe the unit under test, not the type",
         admits=("diagnostics", "stateless"),
         evidence=("src/engineering/platform/physical_campaign.py",)),
    _row(id="offboard_exchange_host", substrates=("offboard",), timing_ceiling="best_effort",
         ownership="cloud", isolation="partition",
         assumption="an exchange is accepted by the recipient, and provenance survives the transfer",
         admits=("cloud", "distributed", "stateful"),
         evidence=("src/engineering/platform/supply_chain_statement.py",)),
    _row(id="agentic_orchestrator", substrates=("offboard",), timing_ceiling="best_effort",
         ownership="federated", isolation="partition",
         assumption="an orchestration is a plan over contracts, never an authority over a vehicle",
         admits=("agent", "ai", "adaptive", "cloud"), nests_into=("offboard_exchange_host",),
         evidence=("src/engineering/platform/intent_arbitration.py",)),
    _row(id="simulation_twin_host", substrates=("simulated",), timing_ceiling="best_effort",
         ownership="edge", isolation="shared",
         assumption="simulated evidence is tagged as simulated and never a physical correlation",
         admits=("simulation", "stateful", "adaptive", "diagnostics"),
         nests_into=("offboard_exchange_host", "manufacturing_line_node"),
         evidence=("src/engineering/platform/virtual_mobility.py", "src/engineering/simulation")),
)


def _enum_at(document: str, pointer: str) -> tuple[str, ...]:
    """Follow a JSON pointer inside a vendored schema and return the enum it declares."""
    import json

    node: Any = json.loads(source_text(document))
    for token in pointer.split("/")[1:]:
        key = token.replace("~1", "/").replace("~0", "~")
        if isinstance(node, list):
            node = node[int(key)]
        elif isinstance(node, dict) and key in node:
            node = node[key]
        else:
            raise CorpusError(f"{document}: no declaration at {pointer}")
    if not isinstance(node, list) or not all(isinstance(v, str) for v in node):
        raise CorpusError(f"{document}: {pointer} does not declare a string enum")
    return tuple(node)


def vocabularies() -> dict[str, tuple[str, ...]]:
    """The mode, ceiling, scope and isolation vocabularies the pinned contract actually declares."""
    schema = "schemas/interface.schema.json"
    return {
        "timing": _enum_at(schema, "/$defs/facets/properties/timing" + TIMING_CLAUSE_PATH),
        "ownership": _enum_at(schema, "/$defs/facets/properties/distribution" + OWNERSHIP_CLAUSE_PATH),
        "isolation": _enum_at(schema, "/$defs/facets/properties/adaptation" + ISOLATION_CLAUSE_PATH),
        "modes": _enum_at(schema, MODE_CLAUSE_PATH),
    }


def class_cardinality() -> int:
    """The count the pinned specification states, re-read from the vendored clause prose.

    `specification/core.md` is documented bytes under `docs/upstream/oaif-6.0.0/`, not executed bytes
    inside the package, so an installed wheel does not carry it. That is reported as an error rather
    than answered with a fallback literal: a silently defaulted cardinality would let this register
    claim a number the pinned edition no longer states.

    The prose is checked against its own `authority.json` digest before the number is taken from it.
    `conformance.verify_pinned_bytes()` walks `executed_paths` only, so without this leg the one
    figure this module inherits from upstream documentation would be the one figure nothing
    re-measures.
    """
    import hashlib
    import re

    from engineering.output_policy import checkout_root

    rel = "specification/core.md"
    prose = checkout_root(__file__) / "docs" / "upstream" / "oaif-6.0.0" / rel
    if not prose.is_file():
        raise CorpusError("the pinned specification prose is not readable here; the class "
                          "cardinality is only measurable from a checkout")
    record = authority()
    pinned = record["files"].get(rel)
    if rel not in record["documented_paths"] or pinned is None:
        raise CorpusError(f"{rel} is not declared as documented bytes in authority.json")
    data = prose.read_bytes()
    if len(data) != pinned["bytes"] or hashlib.sha256(data).hexdigest() != pinned["sha256"]:
        raise CorpusError(f"{rel} does not match the digest authority.json pins for it")
    found = re.search(r"[Ee]ach of the (\d+) software-defined-vehicle architecture classes",
                      data.decode("utf-8"))
    if found is None:
        raise CorpusError("the pinned specification prose no longer states an architecture-class count")
    return int(found.group(1))



def by_id() -> dict[str, dict[str, Any]]:
    return {row["id"]: row for row in ARCHITECTURE_CLASSES}


def class_order() -> list[str]:
    """A topological order of the containment relation, or a refusal if it is not a strict order.

    OAIF2-085 requires the placement relation to be a strict order so that no nesting chain loops
    back on itself; the order is computed here so the property is demonstrated rather than claimed.
    """
    rows = by_id()
    for row in rows.values():
        for parent in row["nests_into"]:
            if parent not in rows:
                raise CorpusError(f"{row['id']}: nests into an undeclared class {parent!r}")
    indegree = {key: 0 for key in rows}
    for row in rows.values():
        for parent in row["nests_into"]:
            indegree[row["id"]] += 1 if parent != row["id"] else 0
    ready = sorted(k for k, v in indegree.items() if v == 0)
    order: list[str] = []
    while ready:
        node = ready.pop(0)
        order.append(node)
        for row in rows.values():
            if node in row["nests_into"] and row["id"] != node:
                indegree[row["id"]] -= 1
                if indegree[row["id"]] == 0:
                    ready.append(row["id"])
                    ready.sort()
    if len(order) != len(rows):
        raise CorpusError("the class containment relation is not a strict order; a nesting chain "
                          f"loops through {sorted(set(rows) - set(order))}")
    return order


def validate_register() -> list[str]:
    """Refusals against the four attributes OAIF2-085 names, using the contract's own vocabularies."""
    lex = vocabularies()
    rows = by_id()
    bad: list[str] = []
    for row in ARCHITECTURE_CLASSES:
        where = row["id"]
        if not row["assumption"].strip():
            bad.append(f"{where}: no reader assumption stated, so the class cannot be admitted")
        if not row["substrates"] or not set(row["substrates"]) <= set(SUBSTRATES):
            bad.append(f"{where}: substrate inventory is empty or undeclared")
        if row["timing_ceiling"] not in lex["timing"]:
            bad.append(f"{where}: timing ceiling {row['timing_ceiling']!r} is not a declared class")
        if row["ownership"] not in lex["ownership"]:
            bad.append(f"{where}: ownership {row['ownership']!r} is not a declared scope")
        if row["isolation"] not in lex["isolation"]:
            bad.append(f"{where}: isolation {row['isolation']!r} is not a declared level")
        extra = set(row["admits"]) - set(lex["modes"])
        if extra:
            bad.append(f"{where}: admits undeclared profiles {sorted(extra)}")
        if not row["evidence"]:
            bad.append(f"{where}: cites no in-tree bytes")
        for index, parent in enumerate(row["nests_into"]):
            if parent == row["id"]:
                bad.append(f"{where}: nests into itself")
            elif parent in row["nests_into"][:index]:
                bad.append(f"{where}: declares {parent!r} as a host twice")
            elif parent not in rows:
                bad.append(f"{where}: nests into undeclared class {parent!r}")
            elif row["timing_ceiling"] != "best_effort" and \
                    lex["timing"].index(row["timing_ceiling"]) < \
                    lex["timing"].index(rows[parent]["timing_ceiling"]) and \
                    not row["reservation"].strip():
                bad.append(f"{where}: a {row['timing_ceiling']} placement sits inside the "
                           f"{rows[parent]['timing_ceiling']} class {parent!r} with no reservation")
    if len(rows) != len(ARCHITECTURE_CLASSES):
        bad.append("the register carries a duplicate class identity")
    for row in ARCHITECTURE_CLASSES:
        for parent in row["nests_into"]:
            host = rows.get(parent)
            if host is None:
                continue
            if not any(guest in SUBSTRATE_HOLD.get(host_substrate, ())
                       for host_substrate in host["substrates"] for guest in row["substrates"]):
                bad.append(f"{row['id']}: declares {parent!r} as a host no placement can realise, "
                           f"because no substrate of {parent} holds {list(row['substrates'])}")
    try:
        class_order()
    except CorpusError as exc:
        bad.append(str(exc))
    return bad


def class_exercisability() -> dict[str, dict[str, Any]]:
    """Grade each class by whether its cited bytes exist; presence of code is not execution.

    A class is `CODE_PRESENT` when every cited path resolves, `DECLARED_ONLY` otherwise. Neither
    state means supported or exercised -- OAIF2-088 reserves that for evidence this repository does
    not hold, so `supported` and `exercised` are constant `False` and are reported so a reader
    cannot misread a resolvable citation as a product claim.
    """
    from engineering.output_policy import checkout_root

    root = checkout_root(__file__)
    out: dict[str, dict[str, Any]] = {}
    for row in ARCHITECTURE_CLASSES:
        missing = [p for p in row["evidence"] if not (root / p).exists()]
        out[row["id"]] = {
            "implementation": "DECLARED_ONLY" if missing else "CODE_PRESENT",
            "missing_evidence": missing,
            "supported": False,
            "exercised": False,
        }
    return out


__all__ = ["ARCHITECTURE_CLASSES", "CARDINALITY_CLAUSE", "SUBSTRATE_HOLD", "SUBSTRATES",
           "by_id", "class_exercisability", "class_cardinality", "class_order", "validate_register",
           "vocabularies"]
