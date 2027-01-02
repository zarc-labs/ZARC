# SPDX-License-Identifier: Apache-2.0
"""Regression suite for scenario creation, parameter snapshots and run comparison.

Three sources of expectation, none of them the module under test: the pinned scenario schema and the
committed scenario corpus, the controlled requirement registers, and the mandate's product rules (four
status axes stay separate; no in-tree artifact binding exists at this revision, so no record produced
here may claim executed). Where a value is restated in the module it is checked against its owner file.

Nothing is executed: no scenario runs, no provider starts, no file is written into the tree.
"""
from contextlib import redirect_stdout, redirect_stderr
import ast
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from engineering.simulation import scenario_snapshot as snap
from engineering.simulation import virtual_lab_surface as vls

ROOT = Path(__file__).resolve().parents[1]
PARENT = "SCN-FUNC-002"
REPORT_PATH = ROOT / "simulation" / "virtual-lab" / "surface_report.py"


def load_report():
    spec = importlib.util.spec_from_file_location("surface_report_probe", REPORT_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["surface_report_probe"] = module
    spec.loader.exec_module(module)
    return module


def committed(scenario_id):
    directory = ROOT / vls.SURFACES["scenario_directory"]
    for path in sorted(directory.glob("*.json")):
        if path.name == "scenario-schema.json":
            continue
        document = json.loads(path.read_text(encoding="utf-8"))
        if document.get("id") == scenario_id:
            return document, path
    raise AssertionError("no committed scenario with id " + scenario_id)


def draft_steps():
    return [{"action": "Issue the stimulus", "expected": "The zone reports the echo"},
            {"action": "Stop the node", "expected": "The session reports stopped",
             "observation": {"kind": "uart-line", "artifact": "console.log"}}]


def make_draft(scenario_id="SCN-FUNC-900", **overrides):
    arguments = dict(scenario_id=scenario_id, name="Genesis draft under test",
                     category="FUNCTIONAL", requirements=["ZARC-ADOPT-002"],
                     description="A draft authored to pin the refusal paths of create_scenario.",
                     steps=draft_steps())
    arguments.update(overrides)
    return snap.create_scenario(ROOT, PARENT, **arguments)


class RefusalVocabularyTests(unittest.TestCase):
    def test_refusal_classes_are_related_and_named(self):
        self.assertTrue(issubclass(snap.SnapshotRefusal, vls.SurfaceRefusal))
        self.assertTrue(issubclass(vls.HardwareClaimRefusal, vls.SurfaceRefusal))
        self.assertEqual(snap.refusal_kinds(), (vls.SurfaceRefusal, vls.HardwareClaimRefusal))

    def test_check_raises_the_named_refusal(self):
        with self.assertRaises(snap.SnapshotRefusal):
            snap.check(False, "because")
        self.assertIsNone(snap.check(True, "because"))

    def test_canonical_bytes_are_stable_and_ascii(self):
        text = snap.canonical({"b": 1, "a": [1, 2]})
        self.assertEqual(text, '{"a":[1,2],"b":1}')
        self.assertEqual(text, snap.canonical(json.loads(text)))


    def test_canonical_rejects_nonfinite_nested_numbers(self):
        for value in (float("nan"), float("inf"), -float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                snap.canonical({"measurements": [value]})

    def test_parameter_digest_binds_each_input_document(self):
        input_paths = ("scenario_schema", "model_catalog", "capability_records",
                       "os_profiles", "topology", "genesis_contract")
        current = {vls.SURFACES[key]: vls.digest(key.encode()) for key in input_paths}
        scenario_raw = {"id": PARENT, "steps": [], "requirements": []}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            orchestration = root / "simulation/virtual-lab/orchestration/lab_orchestration.py"
            orchestration.parent.mkdir(parents=True)
            orchestration.write_bytes(b"STEP_MS = 10\n")
            with patch.object(snap, "load_scenario", return_value=(
                    scenario_raw, vls.digest(b"scenario"), "fixture.json")), \
                 patch.object(snap, "_load", side_effect=lambda root, relative: ({}, current[relative])), \
                 patch.object(snap, "toolchain_pins", return_value={"pins": {"fixture": "1"}}):
                baseline = snap.parameter_snapshot(root, PARENT)
                self.assertEqual(baseline, snap.parameter_snapshot(root, PARENT))
                for key in input_paths:
                    relative = vls.SURFACES[key]
                    with self.subTest(input=key):
                        saved = current[relative]
                        current[relative] = vls.digest(b"changed " + key.encode())
                        changed = snap.parameter_snapshot(root, PARENT)
                        self.assertNotEqual(baseline["parameter_digest"], changed["parameter_digest"])
                        self.assertFalse(snap.compare_snapshots(baseline, changed)["identical"])
                        current[relative] = saved
                orchestration.write_bytes(b"STEP_MS = 10\n# alternate lifecycle\n")
                changed = snap.parameter_snapshot(root, PARENT)
                self.assertNotEqual(baseline["parameter_digest"], changed["parameter_digest"])
                self.assertEqual(baseline["clock_step_ms"], changed["clock_step_ms"])

class CreateScenarioTests(unittest.TestCase):
    def test_draft_is_inherited_capped_and_unwritten(self):
        source, path = committed(PARENT)
        draft = make_draft()
        self.assertEqual(draft["schema"], snap.CREATION_SCHEMA)
        self.assertEqual(draft["status"], "DEFINED")
        self.assertIn(draft["status"], snap.DRAFT_STATUSES)
        self.assertIs(draft["draft"], True)
        self.assertEqual(draft["run_state"], "NOT RUN")
        self.assertEqual(draft["acceptance"], "NOT RUN")
        self.assertEqual(draft["claim_class"], "platform_description")
        self.assertEqual(draft["evidence"], {"execution_log": [], "observations": [],
                                             "artifacts": []})
        self.assertEqual(draft["provenance"]["derivation"], "AUTHORED_DRAFT_NOT_RUN")
        self.assertEqual(draft["provenance"]["derived_from"], path.name)
        self.assertEqual(draft["provenance"]["parent_digest"], vls.digest(path.read_bytes()))
        self.assertIn("requirement_registers", draft["provenance"])
        # Inheritance is real: omitted ECU/network surfaces come from the parent, not from thin air.
        self.assertEqual(draft["ecus"], source["ecus"])
        self.assertEqual(draft["networks"], source["networks"])
        self.assertEqual(draft["pass_criteria"], source["pass_criteria"])
        self.assertNotIn(str(path), json.dumps(draft))  # absolute paths must not leak into records

    def test_explicit_surfaces_override_the_parent(self):
        draft = make_draft(ecus=["ECU-X-1"], networks=["NET-Y-1"], preconditions=["explicit"])
        self.assertEqual(draft["ecus"], ["ECU-X-1"])
        self.assertEqual(draft["networks"], ["NET-Y-1"])
        self.assertEqual(draft["preconditions"], ["explicit"])

    def test_id_must_be_inside_the_schema_dialect(self):
        for wrong in ("SCN-FUNC-90", "scn-func-900", "SCN-1-900", "", "SCN-FUNC-9000"):
            with self.subTest(scenario_id=wrong):
                with self.assertRaises(snap.SnapshotRefusal):
                    make_draft(scenario_id=wrong)

    def test_draft_id_may_not_collide_with_a_committed_scenario(self):
        with self.assertRaises(snap.SnapshotRefusal) as caught:
            make_draft(scenario_id=PARENT)
        self.assertIn("collides", str(caught.exception))

    def test_category_must_be_in_the_pinned_schema_enum(self):
        schema = json.loads((ROOT / vls.SURFACES["scenario_schema"]).read_text(encoding="utf-8"))
        for category in schema["properties"]["category"]["enum"]:
            self.assertIn(category, snap.CATEGORIES)
        with self.assertRaises(snap.SnapshotRefusal):
            make_draft(category="BENCHMARKED")

    def test_requirement_citations_resolve_against_the_registers_not_an_invented_pattern(self):
        # The committed corpus cites 3-digit ids (ZARC-ADOPT-002); an earlier revision of this module
        # demanded 4-6 digits and therefore refused every real citation.
        ids, digests = snap.requirement_authority(ROOT)
        sample = sorted(ids)[0]
        self.assertTrue(make_draft(requirements=[sample])["requirements"] == [sample])
        for wrong in ("ZARC-NOPE-9999", "REQ-001", "ZARC-ADOPT-002 ", ""):
            with self.subTest(citation=wrong):
                with self.assertRaises(snap.SnapshotRefusal):
                    make_draft(requirements=[wrong])
        self.assertEqual(sorted(digests), sorted(p for p, _ in snap.REQUIREMENT_REGISTERS))
        for digest in digests.values():
            self.assertTrue(digest.startswith("sha256:"))

    def test_an_empty_requirement_list_is_refused(self):
        with self.assertRaises(snap.SnapshotRefusal):
            make_draft(requirements=[])

    def test_name_and_description_are_bounded(self):
        with self.assertRaises(snap.SnapshotRefusal):
            make_draft(name="ab")
        with self.assertRaises(snap.SnapshotRefusal):
            make_draft(name="x" * 121)
        with self.assertRaises(snap.SnapshotRefusal):
            make_draft(description="too short")

    def test_every_step_needs_an_action_and_an_expectation(self):
        for steps in ([], [{"action": "do"},], [{"expected": "observed"}], ["plain string"],
                      [{"action": "a", "expected": "b", "observation": {"kind": "uart-line"}}],
                      [{"action": "a", "expected": "b", "observation": {"artifact": "x"}}]):
            with self.subTest(steps=steps):
                with self.assertRaises(snap.SnapshotRefusal):
                    make_draft(steps=steps)

    def test_a_draft_with_no_ecu_or_network_anywhere_is_refused(self):
        original = snap.load_scenario
        try:
            snap.load_scenario = lambda root, scenario_id: ({"id": scenario_id, "category":
                                                             "FUNCTIONAL", "ecus": [],
                                                             "networks": []}, "sha256:" + "0" * 64,
                                                            "synthetic-parent.json")
            with self.assertRaises(snap.SnapshotRefusal):
                make_draft()
        finally:
            snap.load_scenario = original

    def test_hardware_language_in_a_draft_field_is_refused(self):
        with self.assertRaises(vls.HardwareClaimRefusal):
            make_draft(name="Runs on real hardware")

    def test_the_parent_must_be_committed(self):
        with self.assertRaises(snap.SnapshotRefusal):
            snap.create_scenario(ROOT, "SCN-FUNC-999", scenario_id="SCN-FUNC-901",
                                 name="orphan", category="FUNCTIONAL",
                                 requirements=["ZARC-ADOPT-002"], description="x" * 20,
                                 steps=draft_steps())


class MergeDraftTests(unittest.TestCase):
    def test_a_valid_draft_is_reported_unpersisted(self):
        draft = make_draft()
        result = snap.merge_draft(ROOT, draft)
        self.assertTrue(result["valid"])
        self.assertFalse(result["written_to_disk"])
        self.assertEqual(result["status"], "DEFINED")
        self.assertEqual(result["target_path"],
                         vls.SURFACES["scenario_directory"] + "/scn-func-900.json")
        self.assertTrue(result["digest"].startswith("sha256:"))
        self.assertEqual(result["bytes"], len(snap.canonical(draft).encode("utf-8")))

    def test_refusals(self):
        cases = []
        draft = make_draft()
        cases.append((dict(draft, schema="other"), "a scenario draft is required"))
        cases.append((dict(draft, draft=False), "only a draft"))
        cases.append((dict(draft, id=PARENT), "now collides"))
        cases.append((dict(draft, name=""), "missing a schema-required field"))
        cases.append((dict(draft, status="PASS"), "cannot leave this module carrying a run status"))
        cases.append((dict(draft, evidence={"execution_log": ["x"], "observations": [],
                                            "artifacts": []}), "cannot carry evidence"))
        cases.append((dict(draft, requirements=["ZARC-NOPE-9999"]), "does not resolve"))
        cases.append((dict(draft, steps=[{"action": "a"}]), "no expectation"))
        for mutated, phrase in cases:
            with self.subTest(phrase=phrase):
                with self.assertRaises(snap.SnapshotRefusal) as caught:
                    snap.merge_draft(ROOT, mutated)
                self.assertIn(phrase, str(caught.exception))


class ParameterSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = snap.parameter_snapshot(ROOT, PARENT)

    def test_it_digests_the_whole_input_surface(self):
        expected = {"scenario", "scenario_schema", "model_scope", "capability_register",
                    "os_profiles", "topology", "genesis_contract", "lifecycle_owner"}
        self.assertEqual(set(self.snapshot["digests"]), expected)
        for name, value in self.snapshot["digests"].items():
            self.assertTrue(value.startswith("sha256:") and len(value) == 71, name)
        self.assertTrue(snap.digest_key_ok(self.snapshot))

    def test_digests_match_the_files_they_name(self):
        # Recomputed here from the committed records, so a hash of the wrong file is caught.
        for key, relative in (("scenario_schema", vls.SURFACES["scenario_schema"]),
                              ("model_scope", vls.SURFACES["model_catalog"]),
                              ("capability_register", vls.SURFACES["capability_records"]),
                              ("os_profiles", vls.SURFACES["os_profiles"]),
                              ("topology", vls.SURFACES["topology"]),
                              ("genesis_contract", vls.SURFACES["genesis_contract"])):
            with self.subTest(key=key):
                self.assertEqual(self.snapshot["digests"][key],
                                 vls.digest((ROOT / relative).read_bytes()))

    def test_the_logical_step_comes_from_the_owner_not_from_a_constant(self):
        text = (ROOT / "simulation" / "virtual-lab" / "orchestration"
                / "lab_orchestration.py").read_text(encoding="utf-8")
        self.assertEqual(self.snapshot["clock_step_ms"],
                         int(re.search(r"^STEP_MS\s*=\s*(\d+)", text, re.MULTILINE).group(1)))
        self.assertEqual(self.snapshot["clock_step_ms"], 10)

    def test_the_snapshot_itself_claims_nothing(self):
        self.assertEqual(self.snapshot["run_state"], "NOT RUN")
        self.assertEqual(self.snapshot["acceptance"], "NOT RUN")
        self.assertEqual(self.snapshot["claim_class"], "platform_description")
        self.assertEqual(self.snapshot["unsupported"][0]["claim_class"], "unavailable")
        self.assertEqual(self.snapshot["provider_variants"], ["baseline", "revised"])
        self.assertEqual(self.snapshot["status"], committed(PARENT)[0]["status"])

    def test_snapshotting_is_deterministic(self):
        again = snap.parameter_snapshot(ROOT, PARENT)
        self.assertEqual(snap.canonical(self.snapshot), snap.canonical(again))

    def test_an_unknown_scenario_is_refused(self):
        with self.assertRaises(snap.SnapshotRefusal):
            snap.parameter_snapshot(ROOT, "SCN-FUNC-999")

    def test_snapshot_document_hashes_the_canonical_bytes(self):
        document = snap.snapshot_document(self.snapshot)
        expected = hashlib.sha256(snap.canonical(self.snapshot).encode("utf-8")).hexdigest()
        self.assertEqual(document["snapshot_sha256"], expected)
        self.assertEqual(document["bytes"], len(snap.canonical(self.snapshot).encode("utf-8")))
        self.assertEqual(document["run_state"], "NOT RUN")
        self.assertEqual(document["claim_class"], "platform_description")

    def test_snapshot_document_refuses_a_foreign_object(self):
        with self.assertRaises(snap.SnapshotRefusal):
            snap.snapshot_document({"schema": "other"})


class ComparisonSymmetryTests(unittest.TestCase):
    """Pure synthetic inputs keep these comparison regressions independent of a provider."""

    def snapshot(self):
        return {"schema": snap.SNAPSHOT_SCHEMA, "scenario_id": PARENT,
                "digests": {"scenario": "sha256:" + "a" * 64},
                "parameter_digest": "sha256:" + "b" * 64,
                "provider": "functional-lab", "provider_variant": "baseline",
                "clock_step_ms": 10}

    def record(self, observations):
        return {"run_id": "RUN-SYNTHETIC", "scenario_id": PARENT,
                "parameters": self.snapshot(), "observations": observations,
                "retention": "none", "claim_class": "platform_description",
                "provider": "functional-lab", "provider_variant": "baseline",
                "clock_step_ms": 10}

    def test_digest_addition_and_removal_are_both_parameter_changes(self):
        before, after = self.snapshot(), self.snapshot()
        value = "sha256:" + "c" * 64
        after["digests"]["extra_model"] = value
        added = snap.compare_snapshots(before, after)
        removed = snap.compare_snapshots(after, before)
        self.assertFalse(added["comparable"])
        self.assertFalse(removed["comparable"])
        self.assertEqual(added["differences"]["digests.extra_model"],
                         {"before": None, "after": value})
        self.assertEqual(removed["differences"]["digests.extra_model"],
                         {"before": value, "after": None})
        self.assertTrue(snap.compare_snapshots(after, after)["comparable"])

    def test_literal_absence_marker_is_not_a_missing_observation(self):
        missing = self.record([])
        present = self.record([{"name": "reading", "value": "<absent>"}])
        added = snap.compare_runs(ROOT, missing, present)["observation_differences"]["reading"]
        removed = snap.compare_runs(ROOT, present, missing)["observation_differences"]["reading"]
        self.assertEqual(added, {"before": "<absent>", "after": "<absent>",
                                 "before_present": False, "after_present": True})
        self.assertEqual(removed, {"before": "<absent>", "after": "<absent>",
                                   "before_present": True, "after_present": False})
        self.assertEqual(snap.compare_runs(ROOT, present, present)["observation_differences"], {})

    def test_present_observations_keep_the_existing_diff_shape(self):
        left = self.record([{"name": "reading", "value": 7}])
        right = self.record([{"name": "reading", "value": 8}])
        result = snap.compare_runs(ROOT, left, right)["observation_differences"]
        self.assertEqual(result, {"reading": {"before": 7, "after": 8}})


class ToolchainPinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pins = snap.toolchain_pins(ROOT)

    def test_pins_are_read_from_the_declared_owner(self):
        text = (ROOT / ".github" / "workflows" / "verify-renode.yml").read_text(encoding="utf-8")
        self.assertIn("renode-1.17.1.linux-portable.tar.gz", text)
        self.assertEqual(self.pins["pins"]["renode"], "1.17.1")
        self.assertIn("nucleo_h743zi", text)
        self.assertEqual(self.pins["pins"]["board"], "nucleo_h743zi")
        self.assertEqual(self.pins["pin_owner"], ".github/workflows/verify-renode.yml")

    def test_keys_the_owner_does_not_declare_are_reported_as_not_found(self):
        # Measured: verify-renode.yml owns only the Renode release and the board. The Zephyr revision,
        # SDK, Buildroot and SIL Kit live in other workflow files, so this must say so rather than
        # silently presenting a complete pin set.
        missing = [key for key, value in self.pins["pins"].items()
                   if value == "NOT FOUND IN verify-renode.yml"]
        self.assertEqual(sorted(missing), ["buildroot", "silkit", "zephyr", "zephyr_sdk"])

    def test_the_unification_gap_is_derived_from_the_census(self):
        duplicates = sorted(p.relative_to(ROOT).as_posix()
                            for p in (ROOT / ".github" / "workflows").glob("*.yml")
                            if "renode-1.17.1.linux-portable.tar.gz" in p.read_text(encoding="utf-8"))
        self.assertEqual(self.pins["renode_pin_duplicates_in_workflows"], duplicates)
        self.assertGreaterEqual(len(duplicates), 2)
        self.assertFalse(self.pins["single_machine_readable_pin_record"])
        self.assertEqual(self.pins["in_tree_artifact_bindings"], 0)
        self.assertEqual(self.pins["claim_class"], "platform_description")

    def test_a_missing_pin_owner_is_refused(self):
        with self.assertRaises(snap.SnapshotRefusal):
            snap.toolchain_pins(ROOT / "no-such-root")


class CompareSnapshotsTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = snap.parameter_snapshot(ROOT, PARENT)

    def test_identical_parameterization_is_comparable(self):
        result = snap.compare_snapshots(self.snapshot, snap.parameter_snapshot(ROOT, PARENT))
        self.assertTrue(result["identical"])
        self.assertTrue(result["comparable"])
        self.assertEqual(result["differences"], {})

    def test_a_digest_move_is_reported_as_a_parameter_difference(self):
        for field, key in (("scenario", "digests.scenario"),
                           ("lifecycle_owner", "digests.lifecycle_owner")):
            with self.subTest(field=field):
                other = json.loads(snap.canonical(self.snapshot))
                other["digests"][field] = "sha256:" + "f" * 64
                result = snap.compare_snapshots(self.snapshot, other)
                self.assertFalse(result["comparable"])
                self.assertIn(key, result["differences"])

    def test_a_toolchain_move_is_reported_per_key(self):
        other = json.loads(snap.canonical(self.snapshot))
        other["toolchain"]["renode"] = "1.99.0"
        result = snap.compare_snapshots(self.snapshot, other)
        self.assertIn("toolchain.renode", result["differences"])

    def test_foreign_and_partial_operands_are_refused(self):
        with self.assertRaises(snap.SnapshotRefusal):
            snap.compare_snapshots({"schema": "x"}, self.snapshot)
        other = json.loads(snap.canonical(self.snapshot))
        other["scenario_id"] = "SCN-FUNC-900"
        with self.assertRaises(snap.SnapshotRefusal):
            snap.compare_snapshots(self.snapshot, other)
        partial = {"schema": snap.SNAPSHOT_SCHEMA, "scenario_id": PARENT, "toolchain": {}}
        with self.assertRaises(snap.SnapshotRefusal) as caught:
            snap.compare_snapshots(partial, partial)
        self.assertIn("digest map", str(caught.exception))


class RunRecordTests(unittest.TestCase):
    def setUp(self):
        self.record = snap.run_record_template(ROOT, PARENT, run_id="RUN-GENESIS-001")

    def test_the_template_keeps_the_four_axes_separate_and_unrun(self):
        for key in ("operations_state", "terminal_result", "provider_health", "display_state"):
            self.assertIn(key, self.record)
            self.assertEqual(self.record[key], "NOT RUN", key)
        self.assertEqual(len({self.record["operations_state"]}), 1)
        self.assertEqual(self.record["retention"], "none")
        self.assertIsNone(self.record["binding"])
        self.assertEqual(self.record["claim_class"], "platform_description")
        self.assertEqual(self.record["observations"], [])

    def test_run_id_dialect_is_enforced_by_the_validator(self):
        # run_record_template does not validate the id itself; the record validator is the gate, so
        # the refusal is pinned there.
        for wrong in ("x", " RUN", "", "r" * 130):
            with self.subTest(run_id=wrong):
                with self.assertRaises(snap.SnapshotRefusal):
                    snap._validate_run_record(ROOT, dict(self.record, run_id=wrong), "probe")
        self.assertRegex(self.record["run_id"], snap.RUN_ID)

    def test_the_template_is_a_valid_record(self):
        self.assertIs(snap._validate_run_record(ROOT, self.record, "probe"), self.record)

    def test_an_executed_claim_cannot_be_invented_from_thin_air(self):
        source = json.loads((ROOT / vls.SURFACES["evidence_claims"]).read_text(encoding="utf-8"))
        binding = source["bindings"][0]

        ladder = []
        unbound = dict(self.record, claim_class="executed")
        ladder.append((unbound, "no retention binding"))
        phantom = dict(unbound, retention="in_tree", binding="not-a-real-binding")
        ladder.append((phantom, "not in the evidence register"))
        wrong_revision = dict(phantom, binding=binding["id"], retention="external",
                              revision="0" * 40)
        ladder.append((wrong_revision, "does not match the register"))
        # The register spells retention "external"; this module's older vocabulary said
        # "external_ci_run". Both must normalise to the same thing, so the failure below is the
        # in-tree artifact check and not a spelling mismatch.
        alias = dict(phantom, binding=binding["id"], retention="external_ci_run",
                    revision=binding["revision"])
        ladder.append((alias, "no in-tree artifact digests"))
        for mutated, phrase in ladder:
            with self.subTest(phrase=phrase):
                with self.assertRaises(snap.SnapshotRefusal) as caught:
                    snap._validate_run_record(ROOT, mutated, "probe")
                self.assertIn(phrase, str(caught.exception))

    def test_record_fields_outside_the_vocabulary_are_refused(self):
        for mutated in (dict(self.record, retention="mailbox"),
                        dict(self.record, claim_class="quasi_executed"),
                        dict(self.record, scenario_id="SCN-FUNC-999"),
                        dict(self.record, parameters={}),
                        dict(self.record, observations="none")):
            with self.subTest(keys=sorted(set(mutated) - set(self.record)) or "mutated"):
                with self.assertRaises(snap.SnapshotRefusal):
                    snap._validate_run_record(ROOT, mutated, "probe")

    def test_compare_runs_reports_nothing_as_executed_and_keeps_axes_apart(self):
        other = snap.run_record_template(ROOT, PARENT, run_id="RUN-GENESIS-002")
        result = snap.compare_runs(ROOT, self.record, other)
        self.assertEqual(result["schema"], snap.COMPARISON_SCHEMA)
        self.assertEqual(result["verdict"], "NOT RUN")
        self.assertEqual(result["run_state"], "NOT RUN")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["product_acceptance"], "NOT RUN")
        self.assertTrue(result["parameters_identical"])
        self.assertTrue(result["comparable_as_behavioural_delta"])
        self.assertIsNone(result["incomparable_reason"])
        self.assertEqual(sorted(result["axes"]),
                         ["frontend_display_state", "operations", "provider_health",
                          "terminal_result"])
        self.assertEqual(set(result["axes"].values()), {"NOT RUN"})
        self.assertEqual(result["authorization"],
                         {"independent_review": "NOT_RUN", "release_authorization": "NOT_GRANTED"})
        self.assertIn("virtual software-only comparison", result["scope"])

    def test_observation_and_field_differences_are_separated(self):
        other = snap.run_record_template(ROOT, PARENT, run_id="RUN-GENESIS-002")
        before = dict(self.record, observations=[{"name": "tick", "value": 1}])
        other = dict(other, observations=[{"name": "tick", "value": 2}])
        result = snap.compare_runs(ROOT, before, other)
        self.assertIn("tick", result["observation_differences"])
        self.assertEqual(result["parameter_differences"], {})
        # A provider label stamped on the record after the fact is a record difference, not a
        # parameterisation difference; the snapshot still says what it was taken against.
        provider_swap = dict(other, provider="renode")
        with self.assertRaises(snap.SnapshotRefusal):
            snap.compare_runs(ROOT, before, provider_swap)

    def test_a_run_against_another_provider_is_not_comparable_as_a_behavioural_delta(self):
        # Regression pin: provider and variant used to be constants inside the snapshot, so
        # COMPARABILITY_FIELDS claimed to compare a provider it could not see and two different
        # providers came out "identical".
        renode = snap.run_record_template(ROOT, PARENT, run_id="RUN-GENESIS-003",
                                          provider_name="renode")
        result = snap.compare_runs(ROOT, self.record, renode)
        self.assertIn("provider", result["parameter_differences"])
        self.assertFalse(result["parameters_identical"])
        self.assertFalse(result["comparable_as_behavioural_delta"])
        self.assertIsNotNone(result["incomparable_reason"])

    def test_a_record_whose_snapshot_disagrees_with_it_is_refused(self):
        other = snap.run_record_template(ROOT, PARENT, run_id="RUN-GENESIS-002")
        for mutated in (dict(other, scenario_id="SCN-FUNC-900"),
                        dict(other, provider="qemu"),
                        dict(other, provider_variant="revised")):
            with self.subTest(keys=sorted(mutated)):
                with self.assertRaises(snap.SnapshotRefusal):
                    snap._validate_run_record(ROOT, mutated, "probe")

    def test_an_undeclared_provider_variant_is_refused_at_the_snapshot(self):
        with self.assertRaises(snap.SnapshotRefusal):
            snap.parameter_snapshot(ROOT, PARENT, variant="twice-as-good")
        with self.assertRaises(snap.SnapshotRefusal):
            snap.parameter_snapshot(ROOT, PARENT, provider_name="x")
        snapshot = snap.parameter_snapshot(ROOT, PARENT, provider_name="renode", variant="revised")
        self.assertEqual(snapshot["provider"], "renode")
        self.assertEqual(snapshot["provider_variant"], "revised")
        self.assertNotEqual(snapshot["parameter_digest"],
                            snap.parameter_snapshot(ROOT, PARENT)["parameter_digest"])

    def test_a_hardware_claim_in_an_observation_refuses_the_comparison(self):
        other = snap.run_record_template(ROOT, PARENT, run_id="RUN-GENESIS-002")
        poisoned = dict(self.record,
                        observations=[{"name": "note", "value": "runs on real hardware"}])
        with self.assertRaises(vls.HardwareClaimRefusal):
            snap.compare_runs(ROOT, poisoned, other)

    def test_the_two_operands_must_be_the_same_scenario(self):
        other = snap.run_record_template(ROOT, PARENT, run_id="RUN-GENESIS-002")
        with self.assertRaises(snap.SnapshotRefusal):
            snap.compare_runs(ROOT, self.record, dict(other, scenario_id="SCN-FUNC-900"))

    def test_the_unbound_executed_guard_refuses_either_operand_not_only_both(self):
        # The comparison-level guard sits behind the record validator, which already refuses an
        # unbound executed claim at this revision, so it cannot be reached through the public API.
        # Its shape is therefore pinned structurally: the historical form used OR, which only fired
        # when both operands claimed executed, i.e. it failed open for a single executed operand.
        tree = ast.parse((ROOT / "src" / "engineering" / "simulation"
                          / "scenario_snapshot.py").read_text(encoding="utf-8"))
        function = next(node for node in tree.body
                        if isinstance(node, ast.FunctionDef) and node.name == "compare_runs")
        guards = [call for call in ast.walk(function)
                  if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "check"
                  and call.args and isinstance(call.args[0], ast.BoolOp)
                  and all(isinstance(operand, ast.Compare) for operand in call.args[0].values)
                  and any("executed" in ast.dump(operand) for operand in call.args[0].values)]
        self.assertEqual(len(guards), 1, "expected exactly one executed-claim guard in compare_runs")
        self.assertIsInstance(guards[0].args[0].op, ast.And,
                              "the executed-claim guard must conjoin both sides; a disjunction "
                              "lets a single executed operand through")


class ObservationMapTests(unittest.TestCase):
    def test_named_objects_are_keyed_by_name(self):
        rows = [{"name": "a", "value": 1}, {"name": "b", "value": 2}]
        self.assertEqual(snap._observation_map(rows), {"a": 1, "b": 2})

    def test_scalars_are_keyed_by_position(self):
        self.assertEqual(snap._observation_map([1, 2]), {"0": 1, "1": 2})

    def test_empty_is_an_empty_map(self):
        self.assertEqual(snap._observation_map([]), {})

    def test_an_unnamed_object_or_a_duplicate_name_is_refused(self):
        with self.assertRaises(snap.ObservationMismatch):
            snap._observation_map([{"value": 1}])
        with self.assertRaises(snap.ObservationMismatch):
            snap._observation_map([1, {"name": "x", "value": 1}])
        with self.assertRaises(snap.SnapshotRefusal):
            snap._observation_map([{"name": "x", "value": 1}, {"name": "x", "value": 2}])


class ConsumerReachabilityTests(unittest.TestCase):
    """The modules are reachable from a command, not only from these tests."""

    @classmethod
    def setUpClass(cls):
        cls.report = load_report()

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = self.report.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_the_report_entry_point_emits_the_surface_record(self):
        code, out, _ = self.run_cli([])
        self.assertEqual(code, 0)
        document = json.loads(out)
        self.assertEqual(document["schema"], "zarc.virtual-lab-surface/1")
        self.assertEqual(document["axes"]["operations"], "RECORD_EMITTED")
        for axis in ("terminal_result", "provider_health"):
            self.assertEqual(document["axes"][axis], "NOT RUN")
        self.assertEqual(document["axes"]["frontend_display_state"], "NOT RENDERED")
        self.assertEqual(document["acceptance"], "NOT RUN")
        self.assertNotIn(str(ROOT), out)

    def test_it_emits_snapshots_and_refusals_as_exits_not_as_empty_success(self):
        code, out, _ = self.run_cli(["--scenario", PARENT])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["schema"], snap.SNAPSHOT_SCHEMA)
        code, out, _ = self.run_cli(["--scenario", PARENT, "--snapshot-document"])
        self.assertEqual(code, 0)
        self.assertIn("snapshot_sha256", json.loads(out)["snapshot"])
        code, _, err = self.run_cli(["--scenario", "SCN-FUNC-999"])
        self.assertEqual(code, 2)
        self.assertIn("refused", err)
        code, _, err = self.run_cli(["--compare", "missing-a.json", "missing-b.json"])
        self.assertEqual(code, 2)

    def test_documented_snapshot_alias_preserves_scenario_output(self):
        for suffix in ([], ["--snapshot-document"]):
            with self.subTest(suffix=suffix):
                canonical = self.run_cli(["--scenario", PARENT, *suffix])
                alias = self.run_cli(["--snapshot", PARENT, *suffix])
                self.assertEqual(canonical[0], 0)
                self.assertEqual(alias, canonical)

    def test_a_draft_is_validated_without_being_written(self):
        directory = Path(tempfile.mkdtemp(prefix="zarc-genesis2-draft-"))
        try:
            path = directory / "draft.json"
            path.write_text(json.dumps(make_draft()), encoding="utf-8")
            code, out, _ = self.run_cli(["--draft", str(path)])
            self.assertEqual(code, 0)
            document = json.loads(out)
            self.assertTrue(document["valid"])
            self.assertFalse(document["written_to_disk"])
            self.assertEqual(document["axes"]["operations"], "DRAFT_VALIDATED")
        finally:
            shutil.rmtree(directory, ignore_errors=True)

    def test_derived_output_may_not_land_in_a_tracked_source_directory(self):
        code, _, err = self.run_cli(["--out", str(ROOT / "simulation" / "probe.json")])
        self.assertEqual(code, 2)
        self.assertIn("refused", err)
        self.assertFalse((ROOT / "simulation" / "probe.json").exists())

    def test_axes_helper_names_four_distinct_axes(self):
        axes = self.report.axes("RECORD_EMITTED")
        self.assertEqual(sorted(axes), ["frontend_display_state", "operations",
                                        "provider_health", "terminal_result"])
        self.assertEqual(axes["operations"], "RECORD_EMITTED")
        self.assertEqual(axes["terminal_result"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
