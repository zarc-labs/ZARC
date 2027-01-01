# SPDX-License-Identifier: Apache-2.0
"""The Genesis zonal reference scenario runs, is deterministic, and cannot overstate itself.

Directive §10 asks ZARC for one integrated, hardware-free reference scenario. This suite is the
committed proof that `engineering.simulation.genesis_reference_scenario` is that scenario, and it
takes its expectations from three sources outside the module under test so a passing run cannot be
self-confirming:

* the pinned OAIF contract, read through `genesis_topology_identity.load_contract()` (the node
  inventory, the member declarations and the projection mappings all come from those bytes);
* the functional lab's own declared peripheral limits (`virtual_lab.LIMITS`);
* `virtual_lab_surface.refuse_hardware_claim`, whose refusal vocabulary is used here as a negative
  test rather than being restated.

Nothing in this file runs an emulator, a target, a bus or a build. Every observable asserted below is
a host software-model port value on a logical tick clock, and the suite asserts that the record says
so: `acceptance`/`product_acceptance` stay `NOT RUN`, the `live_demonstration` evidence slot stays
refused, and a record that *does* claim physical equivalence is refused on the way out.
"""
from pathlib import Path
import hashlib
import json
from operator import itemgetter
import subprocess
import tempfile
import unittest

from engineering.simulation import genesis_reference_scenario as ref
from engineering.simulation import genesis_topology_identity as gti
from engineering.simulation import virtual_lab as vlab
from engineering.simulation.virtual_lab_surface import HardwareClaimRefusal, refuse_hardware_claim

ROOT = Path(__file__).resolve().parents[1]
STUDIO_SNAPSHOT = ROOT / "tests/fixtures/genesis/studio-create-genesis-project-b60e3241d.json"


def head_commit():
    """The revision the evidence is attributed to, read from the checkout rather than assumed.

    `genesis_reference_scenario.run` refuses anything that is not a 40-hex commit, so a checkout
    without history fails here in the open instead of recording a synthetic attribution.
    """
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(ROOT),
                                   stderr=subprocess.DEVNULL).decode().strip()


def evidence_document():
    global _CACHE
    try:
        return _CACHE
    except NameError:
        _CACHE = ref.run(COMMIT, json.loads(STUDIO_SNAPSHOT.read_text(encoding="utf-8")))
        return _CACHE


COMMIT = head_commit()


class GenesisReferenceScenarioTests(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.result = evidence_document()

    # --- the scenario is integrated: declarations, components, interaction, evaluation ---

    def test_declared_nodes_and_ports_come_from_the_pinned_contract(self):
        contract = gti.load_contract()
        declared = [row["id"] for row in gti.declared_topology(contract)]
        self.assertEqual(declared, list(gti.DECLARED_NODES))
        self.assertEqual(self.result["identity"]["declared_nodes"], declared)
        self.assertEqual(sorted(self.result["signal_plan"]), sorted(ref.SIGNAL_PLAN))
        for node in declared:
            self.assertIn(node, ref.PORTS, "a declared node has no component in the scenario")

    def test_exercised_members_are_contract_declarations_not_invented_names(self):
        contract = gti.load_contract()
        services = {row["member"]: row for row in contract["service"]}
        rows = self.result["interface_declarations"]
        self.assertEqual(len(rows), len(ref.DECLARATIONS))
        for row in rows:
            service = services[row["member"]]
            self.assertEqual(service["provider"], row["provider"])
            self.assertTrue(service["authorized"] and not service["revoked"])
            self.assertEqual(service["supported"], row["supported"])
            self.assertNotIn(row["port"], ("PWM", "GPIO", "DAC", "CAN TX"),
                             "a declared member was bound to a physical actuation target name")
        mapped = [row["member"] for row in rows if row["projections"]]
        self.assertIn("speed", mapped)
        self.assertEqual(
            {(row["member"], row["projections"][0]["selector"]) for row in rows if row["projections"]},
            {("speed", "Vehicle.Speed"), ("frontLeftDistance", "291:0:16"),
             ("frontRightDistance", "292:0:16"), ("rearLeftWheelSpeed", "293:0:16"),
             ("rearRightWheelSpeed", "294:0:16"), ("requestDiagnostics", "1234:0001")})

    def test_component_interaction_is_observable_and_bounded(self):
        history = self.result["history"]
        self.assertEqual(len(history), ref.TICKS)
        self.assertEqual([row["tick"] for row in history], list(range(1, ref.TICKS + 1)))
        # Every driven value is inside the peripheral limit the lab itself declares.
        for row in history:
            for name, value in row["ports"].items():
                node, port = name.split("/", 1)
                kind = ref.PORTS[node][port]
                self.assertLessEqual(value, vlab.LIMITS[kind], name)
                self.assertIsInstance(value, int)
        # Cabin door state crossed into two other zones' lamp ports, one tick later.
        door = [row["tick"] for row in history if row["inputs"]["cabin/door"]]
        lamp = [row["tick"] for row in history if row["ports"]["rear-left/lamp"]]
        self.assertEqual(lamp, [tick + 1 for tick in door])
        self.assertTrue(all(row["ports"]["rear-left/lamp"] == row["ports"]["rear-right/lamp"]
                            for row in history))

    def test_engineering_evaluation_passes_with_observed_values(self):
        evaluation = self.result["evaluation"]
        self.assertEqual(evaluation["verdict"], "REFERENCE_MODEL_PASS")
        self.assertEqual(evaluation["passed"], evaluation["total"])
        self.assertEqual([check["verdict"] for check in evaluation["checks"]],
                         ["PASS"] * len(evaluation["checks"]))
        observed = {check["id"]: check["observed"] for check in evaluation["checks"]}
        self.assertEqual(observed["CHK-SUB-HEALTH"]["final_mask"], 63)
        self.assertEqual(observed["CHK-SUB-BRAKING"]["peak_demand"], 48000)
        self.assertEqual(observed["CHK-SUB-LIGHTING"]["peak_lamp_duty"], 6000)
        self.assertEqual(observed["CHK-SUB-THERMAL"]["peak_fan"], 10000)
        for check in evaluation["checks"]:
            self.assertTrue(check["expected"] and check["observed"],
                            "a check states no law or no observation: " + check["id"])

    # --- determinism ---

    def test_two_independent_runs_produce_identical_evidence(self):
        studio = json.loads(STUDIO_SNAPSHOT.read_text(encoding="utf-8"))
        second = ref.run(COMMIT, studio)
        self.assertEqual(second["evidence_digest"], self.result["evidence_digest"])
        self.assertEqual(second["transcript_sha256"], self.result["transcript_sha256"])
        self.assertEqual(second["scenario"]["definition_digest"],
                         self.result["scenario"]["definition_digest"])
        self.assertEqual(itemgetter(slice(0, None))(
            [row["ports"] for row in second["history"]]),
            [row["ports"] for row in self.result["history"]])

    def test_changing_the_source_commit_changes_the_evidence_not_the_model(self):
        studio = json.loads(STUDIO_SNAPSHOT.read_text(encoding="utf-8"))
        other = ref.run("0" * 40, studio)
        self.assertEqual(other["history"], self.result["history"])
        self.assertNotEqual(other["transcript_sha256"], self.result["transcript_sha256"])

    def test_a_bad_source_commit_is_refused_rather_than_recorded(self):
        studio = json.loads(STUDIO_SNAPSHOT.read_text(encoding="utf-8"))
        for commit in ("", "deadbeef", "Z" * 40, None):
            with self.assertRaises(ref.ScenarioRefusal):
                ref.run(commit, studio)

    # --- traceable evidence ---

    def test_journey_transcript_is_complete_simulated_and_digest_pinned(self):
        journey = self.result["journey"]
        self.assertEqual(journey["mode"], "simulated")
        self.assertEqual(journey["scenario"], ref.SCENARIO_ID)
        self.assertEqual(journey["source_commit"], COMMIT)
        self.assertEqual(journey["completed_steps"], list(ref.JOURNEY_STEPS[:-1]))
        self.assertEqual(set(journey["step_claim_classes"].values()), {"simulated"})
        self.assertEqual(journey["record_count"], ref.TICKS)
        self.assertEqual(journey["acceptance"], "NOT RUN")
        self.assertEqual(journey["product_acceptance"], "NOT RUN")
        self.assertEqual(journey["live_demonstration_evidence"], False)
        self.assertTrue(ref.HEX64.fullmatch(self.result["transcript_sha256"].split(":")[-1]))

    def test_simulated_steps_pin_the_parameter_snapshot_they_ran_against(self):
        digest = self.result["scenario"]["definition_digest"]
        self.assertEqual(digest, ref.pin(ref.scenario_definition()))
        recomputed = "sha256:" + hashlib.sha256(ref.canonical(ref.scenario_definition())).hexdigest()
        self.assertEqual(digest, recomputed)

    def test_subsystem_parameter_values_reach_the_pinned_snapshot(self):
        # Until 2027-01-01 `scenario_definition()` mapped each subsystem with `sorted(spec)`, and
        # over a dict that yields only the key names: the snapshot recorded which parameters a law
        # declares but never what they were set to, so two runs that closed different thresholds,
        # gains and ceilings could pin an identical digest. Both halves of every entry have to reach
        # the canonical bytes, and a tuple value has to become a plain array while keeping its items.
        definition = ref.scenario_definition()
        for member, spec in ref.SUBSYSTEMS.items():
            self.assertEqual(sorted(spec), sorted(definition["subsystems"][member]))
            for key, value in spec.items():
                self.assertEqual(definition["subsystems"][member][key],
                                 list(value) if isinstance(value, tuple) else value,
                                 f"{member}.{key} reaches the snapshot as a name only")
        original = {member: dict(spec) for member, spec in ref.SUBSYSTEMS.items()}
        try:
            ref.SUBSYSTEMS["thermal"]["threshold"] = original["thermal"]["threshold"] + 1
            self.assertNotEqual(ref.pin(ref.scenario_definition()),
                                self.result["scenario"]["definition_digest"],
                                "a subsystem threshold is not covered by the pinned parameter snapshot")
            ref.SUBSYSTEMS["thermal"]["threshold"] = original["thermal"]["threshold"]
            self.assertEqual(ref.pin(ref.scenario_definition()),
                             self.result["scenario"]["definition_digest"])
        finally:
            ref.SUBSYSTEMS.clear()
            ref.SUBSYSTEMS.update(original)

    def test_evidence_file_round_trips_to_the_pinned_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "evidence.json"
            code = ref.main(["--source-commit", COMMIT, "--out", str(out)])
            self.assertEqual(code, 0)
            written = out.read_bytes()
            document = json.loads(written.decode("utf-8"))
            self.assertEqual(document["evidence_digest"], self.result["evidence_digest"])
            self.assertEqual(document["evaluation"]["verdict"], "REFERENCE_MODEL_PASS")
            # The document is stable under its own digest excluding the field it adds last.
            restated = {key: value for key, value in document.items() if key != "evidence_digest"}
            self.assertEqual(ref.pin(restated), document["evidence_digest"])

    def test_requirement_trace_reports_the_register_status_it_found(self):
        trace = self.result["requirement_trace"]
        self.assertEqual([row["requirement"] for row in trace], sorted(ref.TRACE_REQUIREMENTS))
        for row in trace:
            self.assertIn(row["register_status"],
                          ("DRAFT", "APPROVED", "BASELINED", "ACCEPTED", "NOT-IN-REGISTER",
                           "REGISTER-ABSENT"))
        # The register is read, not asserted: a cited id that is not in the controlled register must
        # show up as NOT-IN-REGISTER rather than being quietly presented as an approved requirement.
        csv_rows = (ROOT / "docs/requirements/requirements.csv").read_text(encoding="utf-8-sig")
        for row in trace:
            if row["register_status"] != "NOT-IN-REGISTER":
                self.assertIn(row["requirement"], csv_rows)

    # --- the claims this scenario may never make ---

    def test_status_axes_and_execution_claims_stay_separate(self):
        self.assertEqual(self.result["axes"], {"operations": "SIMULATED",
                                               "terminal_result": "COMPLETED",
                                               "provider_health": "NOT RUN",
                                               "frontend_display_state": "NOT RENDERED"})
        self.assertEqual(self.result["native_ecu_execution"], "NOT RUN")
        self.assertEqual(self.result["physical_timing"], "NOT ASSERTED")
        self.assertEqual(self.result["acceptance"], "NOT RUN")
        self.assertEqual(self.result["product_acceptance"], "NOT RUN")
        self.assertEqual(self.result["final_observation"]["mode"], "FUNCTIONAL_MODEL")
        self.assertEqual(self.result["final_observation"]["clock"], "LOGICAL_TICK")

    def test_live_demonstration_slot_is_refused_for_a_simulated_run(self):
        self.assertTrue(self.result["slot_guard"]["live_demonstration_slot"].startswith("REFUSED:"))
        self.assertIn("MODE REFUSAL", self.result["slot_guard"]["live_demonstration_slot"])
        self.assertTrue(self.result["slot_guard"]["modeled_slot"]["admitted"])

    def test_hardware_guard_is_on_the_emit_path_and_still_refuses(self):
        forged = json.loads(json.dumps(self.result))
        forged["scope"] = "the reference model runs on real ECU hardware"
        with self.assertRaises(HardwareClaimRefusal):
            refuse_hardware_claim(forged)
        self.assertEqual(self.result["limits"], list(ref.LIMITS))
        self.assertTrue(any("no physical actuation path exists" in text for text in ref.LIMITS))

    def test_declared_member_types_and_ports_cannot_gain_an_actuation_surface(self):
        contract = gti.load_contract()
        self.assertTrue(ref.assert_synthetic_only(self.result["interface_declarations"], contract))
        tampered = [dict(self.result["interface_declarations"][0],
                         port="lamp", physical_actuation_path=True)]
        with self.assertRaises(ref.ScenarioRefusal):
            ref.assert_synthetic_only(tampered, contract)

    def test_the_scenario_definition_is_declared_not_executed(self):
        definition = ref.scenario_definition()
        self.assertEqual(definition["status"], "DEFINED")
        self.assertEqual(definition["acceptance"], "NOT RUN")
        self.assertEqual(definition["clock"], {"kind": "logical-step", "step_ms": 100,
                                               "ticks": ref.TICKS})
        for port, values in definition["signal_plan"].items():
            self.assertEqual(len(values), ref.TICKS)


class ScenarioRefusalTests(unittest.TestCase):
    """Refusals are results, never empty successes."""

    def test_a_member_the_contract_does_not_declare_refuses_the_run(self):
        original = dict(ref.DECLARATIONS)
        try:
            ref.DECLARATIONS["notADeclaredMember"] = ("cabin", "temperature")
            with self.assertRaises(ref.ScenarioRefusal):
                ref.interface_declarations(gti.load_contract())
        finally:
            ref.DECLARATIONS.clear()
            ref.DECLARATIONS.update(original)

    def test_a_signal_plan_of_the_wrong_length_refuses_before_any_run(self):
        original = list(ref.SIGNAL_PLAN["cabin/door"])
        try:
            ref.SIGNAL_PLAN["cabin/door"] = original[:-1]
            with self.assertRaises(ref.ScenarioRefusal):
                ref.run(COMMIT, json.loads(STUDIO_SNAPSHOT.read_text(encoding="utf-8")))
        finally:
            ref.SIGNAL_PLAN["cabin/door"] = original

    def test_module_stays_within_the_repository_module_bound(self):
        lines = Path(ref.__file__).read_text(encoding="utf-8").splitlines()
        self.assertLess(len(lines), 1000, "the reference scenario module crossed the 1000-line bound")


if __name__ == "__main__":
    unittest.main()
