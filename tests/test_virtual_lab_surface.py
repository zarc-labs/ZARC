# SPDX-License-Identifier: Apache-2.0
"""Regression suite for the virtual-lab surface map: vocabulary, refusals, claim-class separation.

Expected values come from independent sources, never from the module under test: the pinned scenario
schema (`simulation/virtual-lab/scenarios/scenario-schema.json`), the committed records it reads, the
governance benchmark register whose rows its provider families cite, well-known SHA-256 vectors, and
the mandate's own four-axis / four-class law. Where a value *is* restated inside the module (the
lifecycle tuples, the provider variant set) the test asserts the restatement still matches the owner,
which is the drift the module claims to catch.

Nothing here runs an emulator, a provider, a build or a scenario. `surface_record` reads files.
"""
from pathlib import Path
import json
import re
import shutil
import tempfile
import unittest

from engineering.simulation import virtual_lab_surface as vls

ROOT = Path(__file__).resolve().parents[1]


def load(relative, root=ROOT):
    return json.loads((root / relative).read_text(encoding="utf-8"))


def scratch_copy(relative, mutate):
    """A throwaway repository fragment with one committed record altered.

    Used to reach the refusal paths without editing a tracked record: the modules take the root
    explicitly, so a probe root can carry a poisoned copy at the same relative path.
    """
    directory = Path(tempfile.mkdtemp(prefix="zarc-genesis2-"))
    target = directory / Path(relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    document = load(relative)
    mutate(document)
    target.write_text(json.dumps(document), encoding="utf-8")
    return directory


class VocabularyTests(unittest.TestCase):
    def test_claim_classes_are_the_four_the_mandate_names(self):
        # Product requirement, not a module constant: the four classes are the law this lane must
        # enforce, so a rename or a fifth "partially executed" class has to fail here.
        self.assertEqual(vls.CLAIM_CLASSES,
                         ("platform_description", "modeled", "executed", "unavailable"))
        self.assertEqual(len(set(vls.CLAIM_CLASSES)), len(vls.CLAIM_CLASSES))

    def test_claim_classes_do_not_drift_from_the_genesis_half_of_the_lane(self):
        # Drift guard between two restatements of the same law, promised by the module docstring.
        from engineering.simulation import genesis_topology_identity as gti
        self.assertEqual(gti.CLAIM_CLASSES, vls.CLAIM_CLASSES)

    def test_scenario_vocabulary_equals_the_pinned_schema_enum(self):
        properties = load("simulation/virtual-lab/scenarios/scenario-schema.json")["properties"]
        self.assertEqual(sorted(vls.SCENARIO_CATEGORIES), sorted(properties["category"]["enum"]))
        self.assertEqual(vls.SCENARIO_ID.pattern, "SCN-[A-Z]+-\\d{3}")
        self.assertEqual(properties["id"]["pattern"], "^" + vls.SCENARIO_ID.pattern + "$")
        # The non-run set is exactly the schema enum minus the two run verdicts.
        self.assertEqual(sorted(set(properties["status"]["enum"]) - set(vls.SCENARIO_STATUSES)),
                         ["FAIL", "PASS"])

    def test_run_statuses_and_admitted_statuses_are_disjoint(self):
        self.assertFalse(set(vls.SCENARIO_STATUSES) & set(vls.SCENARIO_RUN_STATUSES))
        for asserted in ("PASS", "FAIL", "EXECUTED", "VERIFIED", "QUALIFIED"):
            self.assertIn(asserted, vls.SCENARIO_RUN_STATUSES)

    def test_clock_kinds_are_the_three_declared_dialects(self):
        self.assertEqual(vls.CLOCK_KINDS,
                         ("logical-step", "virtual-monotonic", "independent-provider-clocks"))
        contract = load("src/engineering/integration/oaif/contract/edition6/genesis-zonal.json")
        extension = {row["id"]: row for row in contract["extensions"]}
        # The contract is the source of the second dialect; read it here, not through the module.
        self.assertEqual(extension["oaif.clock/1"]["value"], "virtual-monotonic")
        self.assertTrue(extension["oaif.clock/1"]["required"])

    def test_lifecycle_map_still_matches_the_orchestrator_that_owns_it(self):
        text = (ROOT / "simulation" / "virtual-lab" / "orchestration"
                / "lab_orchestration.py").read_text(encoding="utf-8")
        for stage in vls.LIFECYCLE_STAGES:
            self.assertIn('"%s"' % stage, text,
                          "mapped stage is not declared by its owner: " + stage)
        record = vls.run_lifecycle(ROOT)
        self.assertEqual(record["stages"], list(vls.LIFECYCLE_STAGES))
        self.assertEqual(record["verbs"], list(vls.LIFECYCLE_VERBS))
        self.assertEqual(record["fixed_logical_step_ms"], 10)  # STEP_MS declared by the owner file
        self.assertEqual(record["claim_class"], "platform_description")
        self.assertEqual(record["run_state_without_an_injected_hook"], "NOT RUN")

    def test_replay_sources_are_named_files_that_exist(self):
        for name, locator in vls.REPLAY_SOURCES.items():
            self.assertTrue((ROOT / locator).is_file(),
                            "mapped replay source is absent: %s -> %s" % (name, locator))
        inventory = vls.replay_source_inventory(ROOT)
        self.assertTrue(all(row["locator_present"] for row in inventory["sources"]))
        self.assertFalse(any(row["re_derives_values"] for row in inventory["sources"]))
        self.assertFalse(any(row["can_satisfy_live_slot"] for row in inventory["sources"]))
        self.assertTrue(inventory["no_source_upgrades_recorded_to_live"])


class DigestTests(unittest.TestCase):
    def test_digest_matches_published_sha256_vectors(self):
        # Independently checked vectors, not values read back out of the implementation.
        self.assertEqual(vls.digest(b""),
                         "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
        self.assertEqual(vls.digest(b"abc"),
                         "sha256:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_digest_refuses_anything_that_is_not_bytes(self):
        for wrong in ("abc", 1, None, ["x"]):
            with self.subTest(value=type(wrong).__name__):
                with self.assertRaises(vls.SurfaceRefusal):
                    vls.digest(wrong)

    def test_read_json_requires_a_regular_bounded_file(self):
        with self.assertRaises(vls.SurfaceRefusal):
            vls._read_json(ROOT, "simulation/virtual-lab/models/does-not-exist.json")
        with self.assertRaises(vls.SurfaceRefusal):
            vls._read_json(ROOT, "simulation")  # a directory is not a committed record
        document, raw = vls._read_json(ROOT, vls.SURFACES["evidence_claims"])
        self.assertEqual(len(raw), (ROOT / vls.SURFACES["evidence_claims"]).stat().st_size)
        self.assertIn("retention_summary", document)


class HardwareClaimGuardTests(unittest.TestCase):
    def test_benign_language_passes(self):
        for benign in ("virtual bench description only",
                       "the model reproduces a logical tick grid on the host",
                       "no hardware-in-the-loop claim is made",
                       "the bench states INDEPENDENT_PROVIDER_CLOCKS"):
            with self.subTest(text=benign):
                self.assertEqual(vls.refuse_hardware_claim(benign), benign)

    def test_unqualified_claims_are_refused_wherever_they_sit(self):
        cases = {
            "$.note": {"note": "HIL confirmed"},
            "$.rows[0].limit": {"rows": [{"limit": "runs on real hardware"}]},
            "$.deep.deeper": {"deep": {"deeper": "production-ready"}},
            "$.act": {"act": "the harness actuates the real brake"},
            "$.equiv": {"equiv": "the bench verified hardware equivalence"},
            "$.<key>": {"runs on real hardware": True},  # a key is an outgoing string too
        }
        for where, record in cases.items():
            with self.subTest(record=str(record)):
                with self.assertRaises(vls.HardwareClaimRefusal) as caught:
                    vls.refuse_hardware_claim(record)
                self.assertIn(where, str(caught.exception))

    def test_a_key_position_claim_is_refused_and_plain_hardware_mention_is_not(self):
        # Positive control for the key scan: mentioning hardware without asserting parity stays
        # publishable, so the refusal above is the guard working, not a guard that rejects everything.
        self.assertEqual(vls.refuse_hardware_claim({"status": "no hardware was used"}),
                         {"status": "no hardware was used"})
        with self.assertRaises(vls.HardwareClaimRefusal):
            vls.refuse_hardware_claim({"runs on real hardware": "documented"})

    def test_hardware_refusal_is_catchable_as_a_surface_refusal(self):
        self.assertTrue(issubclass(vls.HardwareClaimRefusal, vls.SurfaceRefusal))
        with self.assertRaises(vls.SurfaceRefusal):
            vls.refuse_hardware_claim({"x": "the bench verified hardware equivalence"})

    def test_a_model_limit_carrying_a_hardware_claim_refuses_the_outgoing_record(self):
        # The refusal path the module docstring promises is reachable: inject the sentence into the
        # data the map copies through, then apply the guard the way surface_record does.
        directory = scratch_copy(vls.SURFACES["model_catalog"],
                                 lambda d: d["entries"][0].__setitem__("note",
                                                                      "runs on real hardware"))
        try:
            record = vls.model_catalog(directory)
            self.assertIn("runs on real hardware",
                          [row["limit"] for row in record["entries"]])
            with self.assertRaises(vls.HardwareClaimRefusal):
                vls.refuse_hardware_claim(record)
        finally:
            shutil.rmtree(directory, ignore_errors=True)

    def test_surface_record_publishes_no_hardware_claim_over_the_real_records(self):
        # Measured at this revision: none of the pass-through committed strings trips the guard, so
        # publishing the map is a pass, not an exception. If a record ever gains such wording the
        # map refuses rather than emitting it.
        self.assertIsInstance(vls.surface_record(ROOT), dict)


class RecordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = vls.surface_record(ROOT)

    def test_record_declares_itself_virtual_and_unaccepted(self):
        self.assertEqual(self.record["schema"], "zarc.virtual-lab-surface/1")
        self.assertEqual(self.record["status"], "VIRTUAL_SOFTWARE_ONLY")
        self.assertEqual(self.record["acceptance"], "NOT RUN")
        self.assertEqual(self.record["product_acceptance"], "NOT RUN")
        self.assertEqual(self.record["authorization"],
                         {"independent_review": "NOT_RUN", "consumer_cutover": "NOT_AUTHORIZED"})
        self.assertTrue(self.record["hardware_claim"].startswith("UNAVAILABLE"))

    def test_the_four_axes_are_named_and_not_collapsed(self):
        self.assertEqual(self.record["axes_kept_separate"],
                         ["operations", "terminal_result", "provider_health",
                          "frontend_display_state"])
        self.assertEqual(len(set(self.record["axes_kept_separate"])), 4)

    def test_every_mapped_surface_is_present(self):
        for key in ("model_catalog", "os_profile_catalog", "capability_records", "scenario_catalog",
                    "run_lifecycle", "simulation_clock", "replay_sources", "providers",
                    "evidence_register"):
            self.assertIn(key, self.record)
        self.assertEqual(sorted(self.record["claim_class_order"]), sorted(vls.CLAIM_CLASSES))
        self.assertEqual(len(self.record["unsupported"]), 4)
        for row in self.record["unsupported"]:
            self.assertEqual(row["claim_class"], "unavailable")
            self.assertTrue(row["reason"])

    def test_no_row_anywhere_in_the_record_claims_execution(self):
        text = json.dumps(self.record, sort_keys=True)
        # Positive control: the token exists in the record as a key name and as the enum value
        # "unavailable", so a bare substring search proves nothing on its own. The load-bearing
        # check is the per-row walk below.
        self.assertIn("executed", text)
        offenders = [path for node, path in walk_rows(self.record)
                     if node.get("claim_class") == "executed" or node.get("executed") == "executed"]
        self.assertEqual(offenders, [])

    def test_evidence_register_states_the_measured_zero_bindings(self):
        register = self.record["evidence_register"]
        source = load(vls.SURFACES["evidence_claims"])
        self.assertEqual(register["in_tree_artifact_bindings"],
                         source["retention_summary"]["in_tree_artifact_bindings"])
        self.assertEqual(register["in_tree_artifact_bindings"], 0)
        self.assertEqual(register["external_ci_run_bindings"],
                         source["retention_summary"]["external_ci_run_bindings"])
        # 2 -> 3: the third is the verify-native-core binding on run 52522792804, merged with the
        # bus-campaign claim. Measured from the register's own `bindings` list, all three with
        # retention "external" and a run URL. The zero limbs below stay pinned, and this equality
        # is added rather than substituted so a register that disagrees with its source still fails.
        self.assertEqual(register["external_ci_run_bindings"], 3)
        self.assertEqual(register["reproducible_in_tree_bindings"], 0)
        self.assertEqual(register["bindings_with_artifact_digests"], 0)
        self.assertEqual(register["claim_count"], len(source["claims"]))
        self.assertEqual(register["unresolved_blockers"], source["unresolved_blockers"])
        self.assertEqual(register["claim_class"], "platform_description")
        self.assertEqual(register["executed"], "unavailable")

    def test_scenario_catalog_counts_come_from_disk(self):
        directory = ROOT / vls.SURFACES["scenario_directory"]
        files = sorted(p for p in directory.glob("*.json") if p.name != "scenario-schema.json")
        documents = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in files}
        catalog = self.record["scenario_catalog"]
        self.assertEqual(catalog["counts"]["total"], len(files))
        self.assertEqual(sum(catalog["counts"]["by_category"].values()), len(files))
        self.assertEqual({row["file"] for row in catalog["scenarios"]}, set(documents))
        self.assertEqual(catalog["acceptance"], "NOT RUN")
        for row in catalog["scenarios"]:
            source = documents[row["file"]]
            self.assertEqual(row["claim_class"], "platform_description")
            self.assertIn(row["status"], vls.SCENARIO_STATUSES)
            self.assertEqual(row["requirements"], source["requirements"])
            self.assertEqual(row["step_count"], len(source["steps"]))
            self.assertEqual(row["id"], source["id"])
            self.assertEqual(row["record_digest"],
                             vls.digest((directory / row["file"]).read_bytes()))

    def test_model_and_os_rows_stay_below_executed(self):
        source = load(vls.SURFACES["model_catalog"])
        rows = {row["model"]: row for row in self.record["model_catalog"]["entries"]}
        self.assertEqual(len(rows), len(source["entries"]))
        for entry in source["entries"]:
            self.assertIn(rows[entry["path"]]["claim_class"], ("modeled", "platform_description"))
            self.assertEqual(rows[entry["path"]]["executed"], "unavailable")
        self.assertEqual(self.record["model_catalog"]["acceptance"], "NOT RUN")
        for profile in self.record["os_profile_catalog"]["profiles"]:
            self.assertIn("NOT RUN", profile["state"])
            self.assertEqual(profile["claim_class"], "platform_description")
            self.assertEqual(profile["executed"], "unavailable")
        # Measured: no capability row is ESTABLISHED at this revision, so nothing is modeled here.
        self.assertEqual(self.record["capability_records"]["summary"]["established"], 0)
        self.assertGreater(self.record["capability_records"]["summary"]["described_only"], 0)

    def test_clock_record_refuses_to_claim_a_common_clock(self):
        clock = self.record["simulation_clock"]
        self.assertFalse(clock["common_clock_across_providers"])
        self.assertTrue(clock["refusal"].startswith("NO COMMON VIRTUAL CLOCK"))
        self.assertEqual(clock["logical_step"]["step_ms"], 10)
        self.assertEqual(clock["logical_step"]["claim_class"], "modeled")
        self.assertEqual(clock["virtual_monotonic"]["claim_class"], "platform_description")
        contract = load(vls.SURFACES["genesis_contract"])
        uncertainties = {row["uncertainty_ns"] for row in contract["timing"]}
        self.assertEqual(len(uncertainties), 1)
        self.assertEqual(clock["virtual_monotonic"]["uncertainty_ns"], uncertainties.pop())
        self.assertEqual(sorted(clock["virtual_monotonic"]["timed_members"]),
                         sorted(row["member"] for row in contract["timing"]))


class ProviderFamilyTests(unittest.TestCase):
    def test_the_three_families_stay_separate(self):
        inventory = vls.provider_inventory(ROOT)
        families = {row["family"] for row in inventory["providers"]}
        self.assertEqual(families, {"zarc-owned", "external-open-source", "proprietary-external"})
        overlap = ((set(inventory["zarc_owned"]) & set(inventory["external_open_source"]))
                   | (set(inventory["zarc_owned"]) & set(inventory["proprietary_external"])))
        self.assertFalse(overlap)
        for row in inventory["providers"]:
            self.assertFalse(row["can_produce_hardware_claim"])
            self.assertIn(row["max_claim_class"], ("modeled", "platform_description"))
            if row["family"] == "proprietary-external":
                self.assertFalse(row["source_readable_in_this_tree"])

    def test_proprietary_names_are_transcribed_from_the_benchmark_register(self):
        # Independent check of the citation the module makes: each name must really be a row in
        # docs/governance/master-task-register.csv, which is where the module says it got them.
        text = (ROOT / "docs" / "governance" / "master-task-register.csv").read_text(
            encoding="utf-8", errors="replace")
        proprietary = [name for name, kind in vls.EXTERNAL_PROVIDER_KINDS.items()
                       if kind == "proprietary-external"]
        self.assertEqual(len(proprietary), 11)
        self.assertIn("Vector CANoe", proprietary)
        for name in proprietary:
            self.assertIn(name, text, "proprietary provider is not in the cited register: " + name)
        self.assertIn("ZL-ST-TASK-BEN-001", text)
        self.assertIn("PHASE 3", text)
        self.assertEqual(vls.PROVIDER_REGISTER_CITATION.split()[0],
                         "docs/governance/master-task-register.csv")

    def test_variant_set_drift_is_refused(self):
        from engineering.simulation import provider
        self.assertEqual(sorted(provider.VARIANTS), ["baseline", "revised"])
        original = dict(provider.VARIANTS)
        try:
            provider.VARIANTS = dict(original, extra=1)
            with self.assertRaises(vls.SurfaceRefusal):
                vls.provider_inventory(ROOT)
        finally:
            provider.VARIANTS = original
        self.assertEqual(sorted(vls.provider_inventory(ROOT)["variants"]), ["baseline", "revised"])

    def test_software_only_providers_are_the_documented_set(self):
        self.assertEqual(vls.SOFTWARE_ONLY_PROVIDERS,
                         ("functional-lab", "recorded", "renode", "qemu", "native", "silkit",
                          "lockstep"))
        inventory = vls.provider_inventory(ROOT)
        self.assertIn("functional-lab", inventory["zarc_owned"])
        # silkit/renode/qemu are software-only *and* external, so they must not appear as zarc-owned.
        for name in ("silkit", "renode", "qemu"):
            self.assertNotIn(name, inventory["zarc_owned"])
        self.assertEqual(sorted(vls.PROVIDER_FAMILY_BASIS),
                         ["external-open-source", "proprietary-external", "zarc-owned"])


class ClaimClassSeparationTests(unittest.TestCase):
    def test_flags_are_computed_not_declared(self):
        clean = {"a": {"claim_class": "modeled", "executed": "unavailable"}}
        result = vls.claim_class_evidence(clean, "modeled")
        self.assertFalse(result["blended_with_other_classes"])
        self.assertTrue(result["separation_enforced"])
        self.assertEqual(result["blend_paths"], [])
        self.assertEqual(result["count"], 1)

    def test_a_row_that_asserts_a_run_below_executed_is_a_blend(self):
        blended = {"rows": [{"claim_class": "platform_description", "executed": "executed"}]}
        result = vls.claim_class_evidence(blended, "executed")
        self.assertTrue(result["blended_with_other_classes"])
        self.assertFalse(result["separation_enforced"])
        self.assertEqual(result["blend_paths"], ["$.rows[0]"])

    def test_the_surface_record_itself_carries_no_blend(self):
        record = vls.surface_record(ROOT)
        for claim_class in vls.CLAIM_CLASSES:
            result = vls.claim_class_evidence(record, claim_class)
            self.assertFalse(result["blended_with_other_classes"],
                             "blend in " + claim_class + ": " + str(result["blend_paths"]))
            self.assertTrue(result["separation_enforced"])
            self.assertEqual(result["claim_class"], claim_class)
        # Positive control on the walk: the classes really do have rows.
        self.assertGreater(vls.claim_class_evidence(record, "platform_description")["count"], 0)

    def test_unknown_claim_class_is_refused(self):
        with self.assertRaises(vls.SurfaceRefusal):
            vls.claim_class_evidence({}, "partially_executed")


class DriftRefusalTests(unittest.TestCase):
    def test_lifecycle_verb_drift_refuses(self):
        original = vls.LIFECYCLE_VERBS
        try:
            vls.LIFECYCLE_VERBS = original + ("teleport",)
            with self.assertRaises(vls.SurfaceRefusal) as caught:
                vls.run_lifecycle(ROOT)
            self.assertIn("verb set drifted", str(caught.exception))
        finally:
            vls.LIFECYCLE_VERBS = original

    def test_missing_surface_refuses_rather_than_returning_a_partial_map(self):
        with self.assertRaises(vls.SurfaceRefusal):
            vls.model_catalog(ROOT / "no-such-root")
        with self.assertRaises(vls.SurfaceRefusal):
            vls.surface_record(ROOT / "no-such-root")

    def test_evidence_register_refuses_if_a_binding_becomes_reproducible(self):
        # The map must not keep reporting executed evidence as unavailable once the register really
        # changes; this pins that the guard reads the register rather than returning a constant.
        directory = scratch_copy(vls.SURFACES["evidence_claims"], lambda d: d["bindings"].append(
            {"id": "probe", "reproducible_in_tree": True, "artifact_digests": ["sha256:" + "0" * 64]}))
        try:
            with self.assertRaises(vls.SurfaceRefusal) as caught:
                vls.evidence_register(directory)
            self.assertIn("reproducible in-tree binding", str(caught.exception))
        finally:
            shutil.rmtree(directory, ignore_errors=True)

    def test_os_profile_claiming_a_run_is_refused(self):
        directory = scratch_copy(vls.SURFACES["os_profiles"],
                                 lambda d: d["profiles"][0].__setitem__("state", "BOOTED PASS"))
        try:
            with self.assertRaises(vls.SurfaceRefusal):
                vls.os_profile_catalog(directory)
        finally:
            shutil.rmtree(directory, ignore_errors=True)

    def test_scenario_asserting_a_run_status_is_refused(self):
        relative = "simulation/virtual-lab/scenarios/" + sorted(
            p.name for p in (ROOT / vls.SURFACES["scenario_directory"]).glob("*.json")
            if p.name != "scenario-schema.json")[0]
        directory = scratch_copy(relative, lambda d: d.__setitem__("status", "PASS"))
        try:
            with self.assertRaises(vls.SurfaceRefusal):
                vls.scenario_catalog(directory)
        finally:
            shutil.rmtree(directory, ignore_errors=True)


def walk_rows(node, path="$"):
    if isinstance(node, dict):
        yield node, path
        for key, value in node.items():
            for pair in walk_rows(value, path + "." + str(key)):
                yield pair
    elif isinstance(node, list):
        for index, value in enumerate(node):
            for pair in walk_rows(value, path + "[" + str(index) + "]"):
                yield pair


class SurfaceCoverageTests(unittest.TestCase):
    """The actuation / physical-deployment boundary, kept explicit rather than implied."""

    def test_every_named_surface_is_declared_read_or_not(self):
        self.assertEqual(sorted(vls.SURFACE_STATE), sorted(vls.SURFACES))
        read = [key for key, state in vls.SURFACE_STATE.items() if state == "read"]
        self.assertEqual(len(read), 8)
        self.assertEqual(sorted(read), sorted([
            "capability_records", "evidence_claims", "genesis_contract", "model_catalog",
            "os_profiles", "scenario_directory", "scenario_schema", "topology"]))

    def test_the_physical_inventory_is_out_of_scope_and_unread(self):
        # Mandate boundary: real actuation and physical deployment are not this lane's to describe.
        state = vls.SURFACE_STATE["hardware_inventory"]
        self.assertTrue(state.startswith("OUT OF SCOPE"))
        self.assertIn("actuation", state)
        self.assertNotIn("hardware_inventory", vls.surface_record(ROOT))
        self.assertNotIn("ecu_instances", vls.surface_record(ROOT))
        self.assertNotIn("peripheral_models", vls.surface_record(ROOT))

    def test_the_record_publishes_its_own_coverage_statement(self):
        record = vls.surface_record(ROOT)
        self.assertEqual(record["surface_coverage"], dict(vls.SURFACE_STATE))
        self.assertIn("not a platform, hardware or HIL qualification", record["scope"])
        for row in record["unsupported"]:
            self.assertNotEqual(row["claim_class"], "executed")

    def test_no_dead_format_constants_survive_in_the_module(self):
        # The module shipped two regexes (PIN, HEX64) that nothing referenced. Dead vocabulary in a
        # claim map is worse than none: a reader assumes the digest dialect is enforced somewhere.
        text = (ROOT / "src" / "engineering" / "simulation"
                / "virtual_lab_surface.py").read_text(encoding="utf-8")
        for name in ("PIN", "HEX64"):
            self.assertEqual(len(re.findall(r"\b%s\b" % name, text)), 0, name + " is still declared")
        self.assertTrue(vls.digest(b"abc").startswith("sha256:"))


if __name__ == "__main__":
    unittest.main()
