# SPDX-License-Identifier: Apache-2.0
"""The Genesis zonal reference scenario: one deterministic, hardware-free integrated run.

Directive §10 asks ZARC to show a *reference implementation*, and the pieces of one already existed
in this repository without ever being wired into a single runnable thing:

* the pinned OAIF zonal declaration -- :mod:`engineering.simulation.genesis_topology_identity`
  reads ``edition6/genesis-zonal.json`` (25,288 bytes, blob ``83e8a3d5bf16``) and yields the six
  declared nodes plus each interface member's declaration row;
* the deterministic logical-tick ECU fabric -- :mod:`engineering.simulation.virtual_lab`
  (``FunctionalVehicleLab``), integer peripherals only, ``native_execution: NOT RUN``;
* the guided-journey evidence contract -- :mod:`engineering.simulation.genesis_journey`, which owns
  the nine steps, the four modes and the live-slot guard;
* the claim-class law and the outgoing hardware guard --
  :mod:`engineering.simulation.virtual_lab_surface.refuse_hardware_claim`.

Measured gap at BASE ``8d338adcf``: nothing called all four. ``simulation/virtual-lab/tests/
test_integrated_vehicle.py`` imported the stand-in model classes only; ``surface_report.py`` reads
declarations and never runs a model; ``genesis_journey.py`` replayed an *authored* fixture
(``tests/fixtures/genesis/recorded-six-node-journey.json`` says
``AUTHORED_DETERMINISTIC_TRANSCRIPT_NOT_EMULATOR_CAPTURE``); ``oaif6_genesis_main.py`` is an OAIF
host-interop campaign, not a vehicle. So this module wires them: it derives the ECU inventory and
its interface declarations from the pinned contract, drives six logical components through an
explicit signal plan on the functional lab's logical clock, evaluates named subsystem behaviours,
and emits a traceable journey transcript whose digests pin the exact bytes that produced it.

What this is **not**: it emulates no firmware, reads no bus, actuates nothing, and correlates no
physical timing. ``native_ecu_execution`` is ``NOT RUN``, ``physical_timing`` is ``NOT ASSERTED`` and
``acceptance``/``product_acceptance`` are ``NOT RUN`` on every record it emits. The observable
subsystem behaviour here is behaviour of a ZARC software model, claim class ``modeled``, and the
``simulated`` transcript mode it produces is refused for the ``live_demonstration`` evidence slot by
:func:`engineering.simulation.genesis_journey.guard_evidence_slot` -- that refusal is asserted by
the companion suite, not merely documented.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re

from .genesis_journey import (
    STEPS as JOURNEY_STEPS,
    append as journey_append,
    new_transcript,
    record as journey_record,
    report as journey_report,
    compare_declared_vs_observed,
    guard_evidence_slot,
    transcript_digest,
    JourneyRefusal,
)
from .genesis_topology_identity import (
    CONTRACT_BLOB,
    CONTRACT_BYTES,
    CONTRACT_RELATIVE,
    DECLARED_NODES,
    PHYSICAL_ACTUATION_TARGETS,
    STUDIO_COMMIT,
    SYNTHETIC_ACTUATION_MEMBERS,
    declared_topology,
    digest as artifact_digest,
    load_contract,
    studio_snapshot,
    synthetic_member_audit,
)
from .virtual_lab import FunctionalVehicleLab
from .virtual_lab_surface import refuse_hardware_claim

SCENARIO_SCHEMA = "zarc.genesis-reference-scenario/1"
SCENARIO_ID = "zarc.genesis-scenario/1"
EVALUATION_SCHEMA = "zarc.genesis-reference-evaluation/1"
TRANSCRIPT_SCENARIO = SCENARIO_ID

#: Studio revision the recorded six-node snapshot came from, taken from its owner module rather than
#: restated, so the two halves of this lane cannot drift into two different pins.
STUDIO_SNAPSHOT_COMMIT = STUDIO_COMMIT

#: The reference run: 12 logical steps of 100 ms. Bounded so the cost is a few milliseconds and the
#: digest is stable across machines -- every quantity below is an integer, so there is no floating
#: point re-association to make the run host-dependent.
STEP_MS = 100
TICKS = 12
CLOCK = {"kind": "logical-step", "step_ms": STEP_MS, "ticks": TICKS}

#: `FunctionalVehicleLab` only admits these ISA labels. The pinned contract declares `platform`
#: labels (`example-linux-hpc`, `example-zephyr-mcu`), which are not instruction-set names, so this
#: table is a ZARC-side selection recorded as data. It is a modelling choice, never a contract claim,
#: and `CHK-IDENTITY` prints both sides so a reader can see they differ.
ISA_SELECTION = {"central": "arm", "front-left": "arm", "front-right": "arm",
                 "rear-left": "riscv", "rear-right": "riscv", "cabin": "arm"}

#: Port name -> lab peripheral kind, per component. Every port is declared here before it is driven;
#: scheduling an undeclared port is a lab refusal, which is what makes the interaction inventory
#: auditable rather than implicit.
PORTS = {
    "central": {"speed": "adc", "brake_demand": "dac", "health_mask": "timer",
                "diagnostics": "timer"},
    "front-left": {"distance": "adc", "brake_feedback": "adc", "lamp": "pwm"},
    "front-right": {"distance": "adc", "lamp": "pwm"},
    "rear-left": {"wheel_speed": "adc", "lamp": "pwm"},
    "rear-right": {"wheel_speed": "adc", "lamp": "pwm"},
    "cabin": {"temperature": "adc", "door": "gpio", "fan": "pwm"},
}

#: The interface members this scenario exercises, and the component port that carries each one.
#: Every row must exist in the pinned contract's `service[]` with that provider, or the run refuses.
#: `speed`, `brakeRequest`, `brakeFeedback`, `warning` and `requestDiagnostics` are chosen because the
#: contract maps four of them onto Edition 6 projections (`mapping[]` rows), so the scenario carries
#: the declaration, the provider and the projection selector for each.
DECLARATIONS = {
    "speed": ("central", "speed"),
    "brakeRequest": ("central", "brake_demand"),
    "brakeFeedback": ("front-left", "brake_feedback"),
    "cabinTemperature": ("cabin", "temperature"),
    "doorOpen": ("cabin", "door"),
    "cabinFan": ("cabin", "fan"),
    "frontLeftDistance": ("front-left", "distance"),
    "frontRightDistance": ("front-right", "distance"),
    "rearLeftWheelSpeed": ("rear-left", "wheel_speed"),
    "rearRightWheelSpeed": ("rear-right", "wheel_speed"),
    "rearLeftLight": ("rear-left", "lamp"),
    "rearRightLight": ("rear-right", "lamp"),
    "zoneHealth": ("central", "health_mask"),
    "requestDiagnostics": ("central", "diagnostics"),
}

#: Deterministic stimulus, in integer engineering units. These are declared waveforms, not samples
#: from anything: a fixed ramp and a fixed pulse train. Index is the logical tick.
SIGNAL_PLAN = {
    "cabin/temperature": [22000, 23000, 24000, 25000, 26000, 27000, 28000, 29000,
                          30000, 30000, 29000, 28000],
    "cabin/door": [0, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0, 0],
    "central/speed": [0, 1000, 2500, 4000, 5500, 7000, 8000, 8000, 7500, 6000, 4000, 1500],
    "front-left/distance": [18000, 17000, 16000, 15000, 14000, 13000, 12000, 12000,
                            12000, 12000, 12000, 12000],
    "front-right/distance": [19000, 18500, 18000, 17500, 17000, 16500, 16000, 16000,
                             16000, 16000, 16000, 16000],
    "rear-left/wheel_speed": [0, 800, 2000, 3200, 4400, 5600, 6400, 6400, 6000, 4800, 3200, 1200],
    "rear-right/wheel_speed": [0, 780, 1980, 3180, 4380, 5580, 6380, 6380, 5980, 4780,
                               3180, 1180],
}

#: The closed-loop laws, as data. `threshold` is in the port's own engineering units, `output` is a
#: PWM duty in lab ticks (max 10000 per `virtual_lab.LIMITS`), `gain` scales the overshoot.
SUBSYSTEMS = {
    "thermal": {"law": "hysteresis-free monotone ramp", "member": "cabinTemperature",
                "actuator": "cabinFan", "threshold": 26000, "gain": 4, "output_max": 10000},
    "lighting": {"law": "door state broadcasts to both rear zone lamps", "member": "doorOpen",
                 "targets": ("rear-left", "rear-right"), "output": 6000},
    "braking": {"law": "demand scales with speed, feedback lags demand by one tick",
                "member": "brakeRequest", "feedback": "brakeFeedback", "lag_ticks": 1,
                "gain": 6},
    "health": {"law": "a zone counts healthy once its declared member has been driven",
               "member": "zoneHealth"},
}

#: Requirement trace. Every id is a real row in `docs/requirements/requirements.csv`; the register
#: status is read at run time rather than restated, so this cannot drift into a stale claim.
TRACE_REQUIREMENTS = ("ZARC-ADOPT-047", "ZARC-ENG-010", "ZARC-ENG-013", "ZARC-PL-023",
                      "ZARC-VER-005", "ZARC-ENG-009")

#: The limits a reader must see next to any result. ZARC-VER-005 asks for exactly this.
LIMITS = (
    "integer logical clock only; no CPU emulation, no firmware image, no emulator process",
    "declared waveforms; no sensor physics, no bus arbitration, no fault injection",
    "software-model actuation values on lab PWM/DAC ports; no physical actuation path exists",
    "host model of a ZARC interface contract; not OAIF conformance, not third-party qualification",
)

#: Per-step honesty notes carried into the transcript. The journey contract names a step
#: `inspect_emulator_outputs`; this scenario ran no emulator, so the note says so in the record
#: rather than letting a step name imply an observation that never happened.
STEP_NOTES = {
    "inspect_contract": "OAIF zonal declaration read from the vendored pinned contract bytes",
    "view_topology_six_node": "six logical nodes derived from the contract, not from an emulator",
    "select_authorized_synthetic_scenario": "scenario is this module's declared deterministic plan",
    "initiate_virtual_run": "FunctionalVehicleLab configured and started on a logical tick clock",
    "inspect_emulator_outputs": "NO EMULATOR RAN; lab peripheral port values observed on the host",
    "compare_declared_vs_observed": "declared contract nodes against observed model ports",
    "stop_or_reset_as_supported": "lab stopped; reset is supported by the functional lab",
    "replay": "a second identical run reproduces the same digests",
}

HEX64 = re.compile(r"[0-9a-f]{64}")


class ScenarioRefusal(ValueError):
    """A fixed reason why the reference scenario refused to run or to publish a result."""


def require(condition, reason):
    if not condition:
        raise ScenarioRefusal(reason)


def canonical(document):
    return json.dumps(document, sort_keys=True, separators=(",", ":"), allow_nan=False,
                      ensure_ascii=True).encode("utf-8")


def pin(document):
    return "sha256:" + hashlib.sha256(canonical(document)).hexdigest()


def _split(port):
    component, _, name = port.partition("/")
    return component, name


def subsystem_parameters(spec):
    """A subsystem's declared parameter *values*, in a stable order, for the scenario digest.

    `sorted(spec)` over a dict yields only its key names, which silently dropped every threshold,
    gain and output ceiling from `scenario_definition()`: two runs that closed different laws could
    then report an identical "parameter snapshot" digest. The digest is only worth pinning if it
    covers what the laws actually used, so both halves of each entry are carried, and a tuple value
    (`targets`) becomes a list so the canonical JSON is a plain array rather than a Python artifact.
    """
    return {key: (list(value) if isinstance(value, tuple) else value)
            for key, value in sorted(spec.items())}


def scenario_definition():
    """The full declared scenario, derived from this module's constants.

    Returned in canonical form so its digest is the digest of the scenario a run actually used, and
    so the committed test can pin the scenario's identity without re-listing any of it.
    """
    return {
        "schema": SCENARIO_SCHEMA,
        "id": SCENARIO_ID,
        "name": "Genesis zonal reference scenario: six logical ECUs, declared OAIF members, "
                "deterministic signal plan, four evaluated subsystems",
        "category": "INTEGRATION",
        "clock": deepcopy(CLOCK),
        "isa_selection": deepcopy(ISA_SELECTION),
        "ports": {node: dict(sorted(ports.items())) for node, ports in sorted(PORTS.items())},
        "declarations": {member: list(row) for member, row in sorted(DECLARATIONS.items())},
        "signal_plan": {key: list(values) for key, values in sorted(SIGNAL_PLAN.items())},
        "subsystems": {key: subsystem_parameters(value)
                       for key, value in sorted(SUBSYSTEMS.items())},
        "requirements": list(TRACE_REQUIREMENTS),
        "limits": list(LIMITS),
        "status": "DEFINED",
        "acceptance": "NOT RUN",
        "product_acceptance": "NOT RUN",
    }


def interface_declarations(contract):
    """Join the exercised members to their pinned OAIF declaration and projection rows.

    Refuses an exercised member that the contract does not declare for that provider, one that is
    revoked or not authorized, and one whose required access the scenario does not carry. This is
    the difference between a scenario that mentions interface names and one whose names are pinned.
    """
    services = {row["member"]: row for row in contract["service"]}
    audits = {row["name"]: row for row in contract["contract"]["members"]}
    projections = {}
    for row in contract["mapping"]:
        projections.setdefault(row["member"], []).append(
            {"target": row["target"], "edition": row["edition"], "selector": row["selector"],
             "datatype": row["datatype"], "unit": row["unit"]})
    rows = []
    for member, (node, port) in sorted(DECLARATIONS.items()):
        service = services.get(member)
        require(service is not None, "exercised member is not declared in the contract: " + member)
        require(service["provider"] == node,
                f"member {member} is provided by {service['provider']}, not {node}")
        require(service["authorized"] is True, "exercised member is not authorized: " + member)
        require(service["revoked"] is False, "exercised member is revoked: " + member)
        require(service["discovered"] is True, "exercised member is not discovered: " + member)
        audit = audits.get(member)
        require(audit is not None, "exercised member has no declaration row: " + member)
        rows.append({"member": member, "provider": node, "port": port,
                     "supported": sorted(service["supported"]),
                     "required": sorted(service["required"]),
                     "kind": audit["kind"], "type": audit["type"], "meaning": audit["meaning"],
                     "access": audit["access"], "unit": audit.get("unit"),
                     "wire": audit.get("wire"),
                     "physical_actuation_path": any(
                         marker in str(row["target"])
                         for row in projections.get(member, [])
                         for marker in PHYSICAL_ACTUATION_TARGETS),
                     "projections": projections.get(member, [])})
    require(len(rows) == len(DECLARATIONS), "declaration join lost a row")
    return rows


def build_lab(contract):
    """Configure the functional lab with exactly the six declared nodes."""
    nodes = declared_topology(contract)
    require([row["id"] for row in nodes] == list(DECLARED_NODES),
            "declared node inventory drifted from the pinned contract order")
    configuration = []
    for row in nodes:
        node = row["id"]
        ports = PORTS[node]
        require(ports, "a declared node has no ports: " + node)
        require(row["memory_bytes"] > 0, "declared memory is not positive: " + node)
        configuration.append({"id": node, "isa": ISA_SELECTION[node],
                              "memory_bytes": row["memory_bytes"], "peripherals": dict(ports)})
    lab = FunctionalVehicleLab()
    lab.configure(configuration)
    return lab, nodes


def drive(lab, nodes):
    """Apply the signal plan and each subsystem law, one logical tick at a time.

    Every tick schedules the stimulus for that tick *and* the policy outputs derived from what was
    observed at the end of the previous tick, so the loop is a genuine closed loop rather than a
    replay table. Ordering is part of the determinism contract: stimulus first in sorted port order,
    then the laws in sorted subsystem order, so two runs build identical queues regardless of
    dictionary history. The lab's own `schedule` refuses a port that was never declared, so an
    interaction absent from the inventory cannot happen silently.
    """
    history = []
    seen = {}
    delivered = set()
    previous_demand = 0
    thermal, lighting, braking = SUBSYSTEMS["thermal"], SUBSYSTEMS["lighting"], SUBSYSTEMS["braking"]
    for index in range(TICKS):
        tick = index + 1
        stimulus = {port: values[index] for port, values in sorted(SIGNAL_PLAN.items())}
        for port in sorted(SIGNAL_PLAN):
            component, name = _split(port)
            lab.schedule(tick, component, name, stimulus[port])
        temperature = seen.get("cabin/temperature", 0)
        door = seen.get("cabin/door", 0)
        speed = seen.get("central/speed", 0)
        fan = 0
        if temperature >= thermal["threshold"]:
            fan = min(thermal["output_max"], (temperature - thermal["threshold"]) * thermal["gain"])
        lab.schedule(tick, "cabin", "fan", fan)
        for zone in lighting["targets"]:
            lab.schedule(tick, zone, "lamp", lighting["output"] if door else 0)
        demand = min(65535, speed * braking["gain"])
        lab.schedule(tick, "central", "brake_demand", demand)
        lab.schedule(tick, "front-left", "brake_feedback", previous_demand)
        previous_demand = demand
        mask = 0
        for bit, node in enumerate(DECLARED_NODES):
            if node in delivered:
                mask |= 1 << bit
        lab.schedule(tick, "central", "health_mask", mask)
        lab.step()
        observation = lab.observe()
        history.append({"tick": tick, "logical_time_ms": tick * STEP_MS,
                        "inputs": stimulus,
                        "ports": {f"{node}/{port}": value
                                  for node, ports in sorted(observation["values"].items())
                                  for port, value in sorted(ports.items())}})
        seen = stimulus
        delivered = {row["id"] for row in nodes}
    return history


def evaluate(history, declarations):
    """Score the named subsystem behaviours against the run's own recorded history.

    Every check states its subject, its expected law and the observed integers it was judged on, so a
    reader can re-derive the verdict from `history` without re-running anything.
    """
    final = history[-1]
    threshold = SUBSYSTEMS["thermal"]["threshold"]
    output_max = SUBSYSTEMS["thermal"]["output_max"]
    gain = SUBSYSTEMS["thermal"]["gain"]
    lamps = (final["ports"]["rear-left/lamp"], final["ports"]["rear-right/lamp"])
    rear_lamps = [(row["ports"]["rear-left/lamp"], row["ports"]["rear-right/lamp"])
                  for row in history]
    door_open_ticks = [row["tick"] for row in history if row["inputs"]["cabin/door"]]
    lamp_ticks = [row["tick"] for row in history if row["ports"]["rear-left/lamp"]]
    demand = [row["ports"]["central/brake_demand"] for row in history]
    feedback = [row["ports"]["front-left/brake_feedback"] for row in history]
    temperatures = [row["inputs"]["cabin/temperature"] for row in history]
    fans = [row["ports"]["cabin/fan"] for row in history]
    above = [value for value, temp in zip(fans, temperatures) if temp >= threshold]
    below_ok = all(value == 0 for value, temp in zip(fans, temperatures) if temp < threshold)
    monotone = all(left <= right for left, right in zip(above[:-1], above[1:]))
    identical = all(left == right for left, right in rear_lamps)
    checks = [
        {"id": "CHK-SUB-THERMAL", "subsystem": "thermal",
         "expected": "fan duty stays zero below the declared threshold and rises monotonically, "
                     "clamped at the declared maximum, at and above it",
         "observed": {"threshold": threshold, "peak_temperature": max(temperatures),
                      "fan_at_final_tick": fans[-1], "peak_fan": max(fans),
                      "zero_below_threshold": below_ok, "monotone_above_threshold": monotone},
         "pass": max(fans) == min(output_max, (max(temperatures) - threshold) * gain)
         and max(fans) > 0 and below_ok and monotone},
        {"id": "CHK-SUB-LIGHTING", "subsystem": "lighting",
         "expected": "the cabin door state reaches both rear zone lamps exactly one logical tick "
                     "later at an identical duty on both sides",
         "observed": {"door_open_ticks": door_open_ticks, "lamp_ticks": lamp_ticks,
                      "final_lamp_duties": list(lamps),
                      "peak_lamp_duty": max(pair[0] for pair in rear_lamps),
                      "both_lamps_identical": identical},
         "pass": bool(door_open_ticks) and lamp_ticks == [tick + 1 for tick in door_open_ticks]
         and identical and max(pair[0] for pair in rear_lamps) == SUBSYSTEMS["lighting"]["output"]},
        {"id": "CHK-SUB-BRAKING", "subsystem": "braking",
         "expected": "front-left brake feedback equals the central demand exactly one tick earlier "
                     "at every tick after the first",
         "observed": {"peak_demand": max(demand),
                      "lag_verified_ticks": sum(1 for index in range(1, len(demand))
                                                if feedback[index] == demand[index - 1]),
                      "ticks_compared": len(demand) - 1},
         "pass": max(demand) > 0 and all(feedback[index] == demand[index - 1]
                                        for index in range(1, len(demand)))},
        {"id": "CHK-SUB-HEALTH", "subsystem": "health",
         "expected": "the central health mask reaches every declared node by the final tick",
         "observed": {"final_mask": final["ports"]["central/health_mask"],
                      "declared_nodes": len(DECLARED_NODES),
                      "expected_mask": (1 << len(DECLARED_NODES)) - 1},
         "pass": final["ports"]["central/health_mask"] == (1 << len(DECLARED_NODES)) - 1},
        {"id": "CHK-DECL-BOUND", "subsystem": "oaif-declarations",
         "expected": "every exercised member is declared, discovered, authorized, not revoked and "
                     "provider-matched, and none carries a physical actuation path",
         "observed": {"declared": len(declarations), "exercised": len(DECLARATIONS),
                      "with_projection_mapping": sum(1 for row in declarations if row["projections"]),
                      "with_physical_actuation_path": sum(1 for row in declarations
                                                          if row["physical_actuation_path"])},
         "pass": len(declarations) == len(DECLARATIONS)
         and not any(row["physical_actuation_path"] for row in declarations)},
    ]
    for row in checks:
        row["verdict"] = "PASS" if row["pass"] else "FAIL"
    return checks


def run(source_commit, studio_record):
    """Execute the reference scenario end to end and return its evidence document.

    `source_commit` is required rather than defaulted: an evidence record that does not say which
    revision produced it is not traceable, and this module will not guess one.
    """
    require(re.fullmatch(r"[0-9a-f]{40}", str(source_commit)) is not None,
            "a 40-hex source commit is required for traceable evidence")
    contract = load_contract()
    for port, values in SIGNAL_PLAN.items():
        require(len(values) == TICKS, "signal plan length must equal the tick count: " + port)
        require(all(type(value) is int and 0 <= value <= 65535 for value in values),
                "signal plan values must be bounded integers: " + port)
    nodes = declared_topology(contract)
    declarations = interface_declarations(contract)
    synthetic = {row["member"]: row for row in synthetic_member_audit(contract)}
    require(all(row["physical_actuation_path"] is False for row in synthetic.values()),
            "a simulation-only member gained a physical actuation path")
    definition = scenario_definition()
    parameter_digest = pin(definition)
    lab, nodes = build_lab(contract)
    lab.start()
    history = drive(lab, nodes)
    checks = evaluate(history, declarations)
    observation = lab.stop()
    passed = sum(1 for row in checks if row["verdict"] == "PASS")
    verdict = "REFERENCE_MODEL_PASS" if passed == len(checks) else "REFERENCE_MODEL_FAIL"

    transcript = new_transcript("simulated", scenario=TRANSCRIPT_SCENARIO,
                                source_commit=source_commit,
                                clock={"kind": "logical-step", "step_ms": STEP_MS})
    evidence = {"claim_class": "simulated", "parameter_digest": parameter_digest,
                "ticks": TICKS, "nodes": [row["id"] for row in nodes],
                "model": "engineering.simulation.virtual_lab.FunctionalVehicleLab"}
    for step in JOURNEY_STEPS[:-1]:
        if step == "compare_declared_vs_observed":
            observed = {row["id"]: {"present": True, "tick": history[-1]["tick"],
                                     "ports": {name: value for name, value
                                               in sorted(history[-1]["ports"].items())
                                               if name.startswith(row["id"] + "/")}}
                        for row in nodes}
            comparison = compare_declared_vs_observed(transcript, nodes, observed)
            journey_append(transcript, step, dict(evidence, comparison=comparison["counts"],
                                                  step_note=STEP_NOTES[step]))
            evidence["comparison"] = comparison["counts"]
        else:
            journey_append(transcript, step, dict(evidence, step_note=STEP_NOTES[step]))
    for row in history:
        journey_record(transcript, "MODEL_TICK",
                       {"tick": row["tick"], "logical_time_ms": row["logical_time_ms"],
                        "source": "genesis-reference-scenario"})
    identity = {"nodes": nodes, "unsupported": [], "authorization": {"independent_review": "NOT_RUN"}}
    journey = journey_report(transcript, identity_report=identity, slot="modeled")
    slot_guard = {"modeled_slot": guard_evidence_slot(transcript, "modeled"),
                  "live_demonstration_slot": "REFUSED_BY_MODE_GUARD"}
    try:
        guard_evidence_slot(transcript, "live_demonstration")
    except JourneyRefusal as refusal:
        slot_guard["live_demonstration_slot"] = "REFUSED: " + str(refusal)
    else:
        raise ScenarioRefusal("a simulated transcript was admitted to the live demonstration slot")

    result = {
        "schema": EVALUATION_SCHEMA,
        "scenario": {"id": SCENARIO_ID, "name": definition["name"],
                     "definition_digest": parameter_digest, "clock": deepcopy(CLOCK)},
        "identity": {
            "contract_path": CONTRACT_RELATIVE,
            "contract_bytes_pinned": CONTRACT_BYTES,
            "contract_blob_pinned": CONTRACT_BLOB,
            "contract_identity_check": "load_contract asserted byte count, format oaif/6.0.0 and blob",
            "contract_document_digest": artifact_digest(canonical(contract)),
            "declared_interface_members": len(synthetic),
            "studio_commit": STUDIO_SNAPSHOT_COMMIT,
            "studio_snapshot_digest": studio_snapshot(studio_record)["recorded_digest"],
            "declared_nodes": [row["id"] for row in nodes],
            "isa_selection": {"contract_field": "platform (label only)",
                              "lab_field": "isa (selected by ZARC)",
                              "mapping": deepcopy(ISA_SELECTION)}},
        "interface_declarations": declarations,
        "signal_plan": {key: list(values) for key, values in sorted(SIGNAL_PLAN.items())},
        "history": history,
        "final_observation": deepcopy(observation),
        "evaluation": {"checks": checks, "passed": passed, "total": len(checks),
                       "verdict": verdict,
                       "verdict_meaning": "the software model reproduced the declared behaviour; "
                                          "this is claim class modeled, not an executed product result"},
        "journey": journey,
        "slot_guard": slot_guard,
        "transcript_sha256": transcript_digest(transcript),
        "requirement_trace": [{"requirement": row, "register_status": status}
                              for row, status in sorted(requirement_statuses().items())],
        "limits": list(LIMITS),
        "axes": {"operations": "SIMULATED", "terminal_result": "COMPLETED",
                 "provider_health": "NOT RUN", "frontend_display_state": "NOT RENDERED"},
        "native_ecu_execution": "NOT RUN", "physical_timing": "NOT ASSERTED",
        "acceptance": "NOT RUN", "product_acceptance": "NOT RUN",
        "scope": "HOST_SOFTWARE_MODEL_ONLY_NOT_HARDWARE_NOT_HIL_NOT_EMULATOR",
    }
    refuse_hardware_claim(result)
    assert_synthetic_only(declarations, contract)
    result["evidence_digest"] = pin(result)
    return result


def assert_synthetic_only(declarations, contract):
    """Every exercised member stays contract-typed, contract-accessed and free of actuation.

    The admitted type names are read out of the contract rather than hardcoded here, so a re-vendor
    that renames a type has to be dealt with instead of silently passing a stale literal list.
    """
    declared = {row["name"] for row in contract["contract"]["types"]}
    declared |= {row["type"] for row in contract["contract"]["members"]}
    for row in declarations:
        require(row["member"] not in SYNTHETIC_ACTUATION_MEMBERS
                or row["physical_actuation_path"] is False,
                "an actuation-marked member carries a physical path: " + row["member"])
        require(row["access"] in ("read", "invoke") and row["access"] in row["supported"],
                "exercised member access is not one the contract supports: " + row["member"])
        require(row["type"] in declared,
                "exercised member type is not declared by the contract: " + row["member"])
        for target in PHYSICAL_ACTUATION_TARGETS:
            require(target not in str(row["port"]),
                    "a lab port is named after a physical actuation target: " + row["port"])
    return True


def requirement_statuses():
    """Read the controlled register for the cited requirement ids, or report them as unread."""
    from engineering.output_policy import checkout_root
    import csv
    path = checkout_root(__file__) / "docs" / "requirements" / "requirements.csv"
    if not path.is_file():
        return {row: "REGISTER-ABSENT" for row in TRACE_REQUIREMENTS}
    found = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row.get("ID") in TRACE_REQUIREMENTS:
                found[row["ID"]] = row.get("Status", "UNKNOWN")
    for row in TRACE_REQUIREMENTS:
        found.setdefault(row, "NOT-IN-REGISTER")
    return found


def main(argv=None):
    """Emit the reference scenario's evidence document as JSON, or refuse with a fixed reason."""
    import argparse
    import sys
    from pathlib import Path

    from engineering.output_policy import checkout_root

    parser = argparse.ArgumentParser(description="Run the ZARC Genesis zonal reference scenario")
    parser.add_argument("--source-commit", required=True,
                        help="40-hex revision the evidence is attributed to")
    parser.add_argument("--studio-snapshot", type=Path,
                        default=checkout_root(__file__)
                        / "tests" / "fixtures" / "genesis"
                        / "studio-create-genesis-project-b60e3241d.json",
                        help="recorded six-node Studio architecture snapshot")
    parser.add_argument("--out", type=Path, help="write the evidence document here")
    parser.add_argument("--summary", action="store_true",
                        help="print only the verdict block instead of the whole document")
    options = parser.parse_args(argv)
    try:
        record = json.loads(options.studio_snapshot.read_text(encoding="utf-8"))
        result = run(options.source_commit, record)
    except (ScenarioRefusal, JourneyRefusal, ValueError, OSError) as error:
        print("Genesis reference scenario refused: " + str(error), file=sys.stderr)
        return 2
    document = result["evaluation"] if options.summary else result
    text = json.dumps(document, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False)
    if options.out is not None:
        options.out.parent.mkdir(parents=True, exist_ok=True)
        options.out.write_text(text + "\n", encoding="utf-8")
        print("Genesis reference scenario evidence: " + str(options.out))
    else:
        print(text)
    return 0 if result["evaluation"]["verdict"] == "REFERENCE_MODEL_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
