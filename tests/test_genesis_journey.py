# SPDX-License-Identifier: Apache-2.0
"""Guided Studio Genesis journey: mode separation, the recorded/live guard, deterministic replay.

Expected values come from the pinned contract (`edition6/genesis-zonal.json`, blob
`83e8a3d5bf16ad705ac4ff8dd81f36a819704eb9`), the recorded Studio revision `b60e3241d...` and the
mandate's own requirement that recorded mode cannot stand in for live evidence. None of them is
read back out of the module under test.

Nothing here runs an emulator. The recorded fixture is authored, deterministic, offline-viewing
material, and the tests below exist chiefly to prove it cannot be mistaken for a demonstration.
"""
from hashlib import sha256
import json
from pathlib import Path
import unittest

from engineering.simulation import genesis_journey as gj

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "genesis"
JOURNEY_FIXTURE = FIXTURES / "recorded-six-node-journey.json"
CAPTURE_FIXTURE = FIXTURES / "recorded-central-uart-capture.txt"
STUDIO_FIXTURE = FIXTURES / "studio-create-genesis-project-b60e3241d.json"

# Pinned by measurement on the day the fixture was authored; re-publish with the fixture, never by
# loosening the assertion.
JOURNEY_FIXTURE_SHA256 = ("ce8cb0a14fabb20d808557c3c09c988844e9ae3049fb967340bef58431cff870")
CAPTURE_FIXTURE_SHA256 = "7f7027312505dbc2236eb53a9f6fc31615afbd303316f85b476088f918acbcf3"
CAPTURE_FIXTURE_BYTES = 1888
CONTRACT_SHA256 = "sha256:dac1e2f2fb8bfe8514e64c590b6610566df05a6fd31eec7be30e13542a4b5dc6"
SOURCE_COMMIT = "a4e693abd132edc0f1161f75acec21f623c41ba2"

# Measured once on the recorded fixture at the revision above; the point of a pin is that it is a
# constant the test does not recompute, so a transcript that changes shape moves this value.
RECORDED_JOURNEY_TRANSCRIPT_DIGEST = "sha256:e80598529f5c712aba6cf24f3eba8ea8ab58bdd0ffd85c9418203fdb7121188e"


def rekeyed(value):
    """Same content, every mapping's key order reversed and every list preserved."""
    if isinstance(value, dict):
        return {key: rekeyed(value[key]) for key in reversed(list(value))}
    if isinstance(value, list):
        return [rekeyed(item) for item in value]
    return value

# The nine guided steps, in the mandate's order, transcribed rather than imported.
EXPECTED_STEPS = (
    "inspect_contract",
    "view_topology_six_node",
    "select_authorized_synthetic_scenario",
    "initiate_virtual_run",
    "inspect_emulator_outputs",
    "compare_declared_vs_observed",
    "stop_or_reset_as_supported",
    "replay",
    "report",
)


def pin(raw):
    return "sha256:" + sha256(raw).hexdigest()


def fixture_pair():
    raw = JOURNEY_FIXTURE.read_bytes()
    return gj.load_fixture(raw, pin(raw))


def fresh(mode, clock_kind="virtual-monotonic"):
    return gj.new_transcript(mode, scenario="zarc.genesis-six-node-virtual-boot",
                             source_commit=SOURCE_COMMIT,
                             clock={"kind": clock_kind, "step_ns": 100000000})


def advance(transcript, up_to=None, parameter_digest=None):
    """Walk a transcript forward, one admitted step at a time."""
    evidence_for = {
        "inspect_contract": {"claim_class": transcript["mode"], "contract_sha256": CONTRACT_SHA256},
        "view_topology_six_node": {"claim_class": transcript["mode"], "node_count": 6},
        "select_authorized_synthetic_scenario": {"claim_class": transcript["mode"]},
        "initiate_virtual_run": {"claim_class": transcript["mode"]},
        "inspect_emulator_outputs": {"claim_class": transcript["mode"]},
        "compare_declared_vs_observed": {"claim_class": transcript["mode"]},
        "stop_or_reset_as_supported": {"claim_class": transcript["mode"]},
        "replay": {"claim_class": transcript["mode"]},
    }
    stop_at = up_to or "replay"
    for step in EXPECTED_STEPS[:EXPECTED_STEPS.index(stop_at) + 1]:
        if step in {row["step"] for row in transcript["steps"]}:
            continue
        evidence = dict(evidence_for[step])
        if transcript["mode"] == "recorded":
            evidence.update({"provenance": "recorded", "artifact_sha256": CONTRACT_SHA256})
        if transcript["mode"] == "simulated":
            evidence.update({"parameter_digest": parameter_digest or pin(b"parameters")})
        if transcript["mode"] == "live":
            evidence.update({"tool_versions": {"renode": "captured"}, "artifact_sha256": CONTRACT_SHA256})
        gj.append(transcript, step, evidence)
    return transcript


class ContractShapeTests(unittest.TestCase):
    def test_the_journey_has_nine_ordered_steps_and_four_modes(self):
        self.assertEqual(gj.STEPS, EXPECTED_STEPS)
        self.assertEqual(gj.MODES, ("declared", "simulated", "recorded", "live"))
        self.assertEqual(gj.EVIDENCE_SLOTS,
                         ("platform_description", "modeled", "recorded_viewing",
                          "live_demonstration"))

    def test_fixture_modes_exclude_live_by_construction(self):
        self.assertNotIn("live", gj.FIXTURE_MODES)
        self.assertEqual(gj.FIXTURE_MODES, ("declared", "simulated", "recorded"))

    def test_scenarios_are_an_admission_vocabulary_not_a_default(self):
        for scenario in gj.AUTHORIZED_SCENARIOS:
            self.assertIn("zarc.genesis", scenario)
        with self.assertRaises(gj.JourneyRefusal):
            gj.new_transcript("simulated", scenario="zarc.production-vehicle-brake",
                              source_commit=SOURCE_COMMIT, clock={"kind": "logical-step"})
        with self.assertRaises(gj.JourneyRefusal):
            gj.new_transcript("simulated", scenario="zarc.genesis-scenario/1",
                              source_commit=SOURCE_COMMIT, clock={"kind": "wall-clock"})

    def test_a_transcript_without_an_explicit_clock_is_refused(self):
        with self.assertRaises(gj.JourneyRefusal):
            gj.new_transcript("simulated", scenario="zarc.genesis-scenario/1",
                              source_commit=SOURCE_COMMIT, clock={})

    def test_studio_creation_statement_is_carried_verbatim(self):
        self.assertEqual(gj.STUDIO_CREATION_STATEMENT,
                         "Genesis architecture created. Deployment and native execution are not "
                         "yet observed.")
        record = json.loads(STUDIO_FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(record["ui_statement_verbatim"], gj.STUDIO_CREATION_STATEMENT)


class StepOrderingTests(unittest.TestCase):
    def test_steps_may_not_be_skipped(self):
        transcript = fresh("simulated")
        with self.assertRaises(gj.JourneyRefusal):
            gj.append(transcript, "inspect_emulator_outputs",
                      {"claim_class": "simulated", "parameter_digest": pin(b"p")})

    def test_steps_may_not_be_repeated(self):
        transcript = advance(fresh("simulated"), up_to="inspect_contract")
        with self.assertRaises(gj.JourneyRefusal):
            gj.append(transcript, "inspect_contract",
                      {"claim_class": "simulated", "parameter_digest": pin(b"p")})

    def test_a_step_may_not_carry_a_foreign_mode(self):
        transcript = fresh("simulated")
        with self.assertRaises(gj.JourneyRefusal):
            gj.append(transcript, "inspect_contract", {"claim_class": "live"})

    def test_a_simulated_step_without_a_parameter_snapshot_is_refused(self):
        transcript = fresh("simulated")
        with self.assertRaises(gj.JourneyRefusal):
            gj.append(transcript, "inspect_contract", {"claim_class": "simulated"})

    def test_a_live_step_must_carry_captured_tool_versions(self):
        transcript = fresh("live")
        with self.assertRaises(gj.JourneyRefusal) as caught:
            gj.append(transcript, "inspect_contract", {"claim_class": "live",
                                                       "artifact_sha256": CONTRACT_SHA256})
        self.assertIn("captured tool versions", str(caught.exception))
        gj.append(transcript, "inspect_contract",
                  {"claim_class": "live", "tool_versions": {"renode": "captured"},
                   "artifact_sha256": CONTRACT_SHA256})
        self.assertEqual(transcript["steps"][0]["step"], "inspect_contract")

    def test_validate_step_sequence_accepts_a_wellformed_transcript_and_rejects_a_gap(self):
        transcript = advance(fresh("simulated"), up_to="replay")
        self.assertEqual(len(gj.validate_step_sequence(transcript)), 8)
        broken = advance(fresh("simulated"), up_to="replay")
        del broken["steps"][3]
        with self.assertRaises(gj.JourneyRefusal):
            gj.validate_step_sequence(broken)


class RecordedLiveGuardTests(unittest.TestCase):
    """The mandate's protected property, asserted as behaviour rather than stated as prose."""

    def test_slot_admission_table_is_exactly_the_documented_policy(self):
        self.assertEqual(gj.SLOT_ADMISSION, {
            "platform_description": ("declared",),
            "modeled": ("simulated", "live"),
            "recorded_viewing": ("recorded", "live"),
            "live_demonstration": ("live",),
        })

    def test_a_recorded_transcript_cannot_fill_the_live_demonstration_slot(self):
        transcript = advance(fresh("recorded"), up_to="replay")
        with self.assertRaises(gj.JourneyRefusal) as caught:
            gj.guard_evidence_slot(transcript, "live_demonstration")
        message = str(caught.exception)
        self.assertIn("MODE REFUSAL", message)
        self.assertIn("recorded", message)
        self.assertIn("offline viewing", message)

    def test_a_simulated_model_run_cannot_fill_the_live_slot_either(self):
        transcript = advance(fresh("simulated"), up_to="replay")
        with self.assertRaises(gj.JourneyRefusal):
            gj.guard_evidence_slot(transcript, "live_demonstration")

    def test_a_declared_transcript_cannot_fill_anything_but_platform_description(self):
        transcript = gj.new_transcript("declared", scenario="zarc.genesis-scenario/1",
                                       source_commit=SOURCE_COMMIT,
                                       clock={"kind": "virtual-monotonic"})
        gj.append(transcript, "inspect_contract", {"claim_class": "declared"})
        self.assertTrue(gj.guard_evidence_slot(transcript, "platform_description")["admitted"])
        for slot in ("modeled", "recorded_viewing", "live_demonstration"):
            with self.subTest(slot=slot):
                with self.assertRaises(gj.JourneyRefusal):
                    gj.guard_evidence_slot(transcript, slot)

    def test_only_a_live_transcript_fills_the_live_slot_and_none_fills_two_at_once(self):
        live = advance(fresh("live"), up_to="replay")
        self.assertEqual(gj.guard_evidence_slot(live, "live_demonstration"),
                         {"slot": "live_demonstration", "mode": "live", "admitted": True,
                          "refusal": None})
        self.assertEqual(gj.slot_matrix()["live_demonstration"]["admits"], ["live"])
        self.assertEqual(gj.slot_matrix()["live_demonstration"]["refusal"],
                         "RECORDED_IS_NOT_LIVE_EVIDENCE")
        self.assertEqual(gj.slot_matrix()["platform_description"]["admits"], ["declared"])

    def test_an_unknown_slot_or_mode_refuses_rather_than_defaults_open(self):
        transcript = advance(fresh("recorded"), up_to="inspect_contract")
        with self.assertRaises(gj.JourneyRefusal):
            gj.guard_evidence_slot(transcript, "anything_goes")
        with self.assertRaises(gj.JourneyRefusal):
            gj.guard_evidence_slot({"mode": "asserted-by-commitment"}, "live_demonstration")
        with self.assertRaises(gj.JourneyRefusal):
            gj.guard_evidence_slot({}, "live_demonstration")


class RecordedFixtureTests(unittest.TestCase):
    def test_fixture_is_pinned_labelled_recorded_and_denies_live_status(self):
        raw = JOURNEY_FIXTURE.read_bytes()
        document, transcript = gj.load_fixture(raw, pin(raw))
        # Both sides in the spelling `pin()` produces. `load_fixture` demands the scheme-prefixed
        # form (`PIN = sha256:[0-9a-f]{64}` in genesis_journey.py) and `pin()` returns it, while the
        # constant is the bare measured hex in the same style as CAPTURE_FIXTURE_SHA256 two lines
        # below it. All 64 digits remain asserted; only the comparison is now like-for-like.
        self.assertEqual(pin(raw), "sha256:" + JOURNEY_FIXTURE_SHA256)
        self.assertIs(document["recorded"], True)
        self.assertIs(document["live_demonstration_evidence"], False)
        self.assertEqual(transcript["mode"], "recorded")

    def test_fixture_sidecar_digests_are_real_and_verifiable(self):
        document, _ = fixture_pair()
        sidecars = {row["path"]: row for row in document["sidecars"]}
        self.assertEqual(sorted(sidecars),
                         ["tests/fixtures/genesis/recorded-central-uart-capture.txt"])
        capture = CAPTURE_FIXTURE.read_bytes()
        self.assertEqual(sha256(capture).hexdigest(), CAPTURE_FIXTURE_SHA256)
        self.assertEqual(len(capture), CAPTURE_FIXTURE_BYTES)
        declared = sidecars["tests/fixtures/genesis/recorded-central-uart-capture.txt"]
        self.assertEqual(declared["sha256"], CAPTURE_FIXTURE_SHA256)
        self.assertEqual(declared["bytes"], CAPTURE_FIXTURE_BYTES)
        self.assertIs(declared["recorded"], True)

    def test_fixture_step_sequence_satisfies_the_same_law_as_the_mutation_path(self):
        _, transcript = fixture_pair()
        self.assertEqual(gj.validate_step_sequence(transcript), list(EXPECTED_STEPS[:-1]))

    def test_fixture_records_the_declared_six_node_vocabulary(self):
        document, transcript = fixture_pair()
        authored = document["authored_from"]
        self.assertEqual(authored["contract_git_blob"],
                         "83e8a3d5bf16ad705ac4ff8dd81f36a819704eb9")
        self.assertEqual(authored["contract_sha256"], CONTRACT_SHA256)
        steps = {row["step"]: row["evidence"] for row in transcript["steps"]}
        topology = steps["view_topology_six_node"]
        self.assertEqual(topology["node_count"], 6)
        self.assertEqual(topology["contract_ids"],
                         ["central", "front-left", "front-right", "rear-left", "rear-right", "cabin"])
        self.assertEqual(topology["studio_ids"],
                         ["hpc", "front-left", "front-right", "rear-left", "rear-right", "cabin"])
        self.assertEqual(topology["alias"], {"central": "hpc"})
        self.assertEqual((topology["star_edges"], topology["zone_to_zone_edges"]), (5, 0))
        self.assertIs(steps["select_authorized_synthetic_scenario"]["physical_actuation_connected"],
                      False)

    def test_fixture_carries_the_unavailable_states_instead_of_smoothing_them_over(self):
        _, transcript = fixture_pair()
        steps = {row["step"]: row["evidence"] for row in transcript["steps"]}
        comparison = steps["compare_declared_vs_observed"]
        self.assertEqual((comparison["match"], comparison["mismatch"],
                          comparison["absent_provider"]), (5, 0, 1))
        self.assertEqual(comparison["absent_provider_node"], "rear-right")
        self.assertIs(comparison["axes_blended"], False)
        stop = steps["stop_or_reset_as_supported"]
        self.assertIs(stop["reset_supported"], False)
        self.assertIn("RESET UNSUPPORTED", stop["refusal"])
        self.assertEqual(transcript["clock"]["common_across_providers"], False)

    def test_a_fixture_claiming_live_status_is_refused_before_it_is_read(self):
        raw = JOURNEY_FIXTURE.read_bytes()
        tampered = json.loads(raw.decode("utf-8"))
        tampered["live_demonstration_evidence"] = True
        payload = json.dumps(tampered, sort_keys=True).encode("utf-8")
        with self.assertRaises(gj.JourneyRefusal):
            gj.load_fixture(payload, pin(payload))

    def test_an_unpinned_or_relabelled_fixture_is_refused(self):
        raw = JOURNEY_FIXTURE.read_bytes()
        with self.assertRaises(gj.JourneyRefusal):
            gj.load_fixture(raw, "sha256:" + "0" * 64)
        tampered = json.loads(raw.decode("utf-8"))
        tampered["mode"] = "live"
        payload = json.dumps(tampered, sort_keys=True).encode("utf-8")
        with self.assertRaises(gj.JourneyRefusal):
            gj.load_fixture(payload, pin(payload))

    def test_the_recorded_capture_sidecar_is_the_shape_the_live_session_emits(self):
        lines = CAPTURE_FIXTURE.read_text(encoding="ascii").splitlines()
        prefix = "ZARC-GENESIS-HPC "
        self.assertEqual(lines[0], prefix + "READY zones=5")
        self.assertEqual(sum(1 for line in lines if prefix + "ROUND" in line), 4)
        self.assertEqual(sum(1 for line in lines if prefix + "UNAVAILABLE" in line), 1)
        # Zones are 1..five in the capture codec's own order; nothing here is a seventh member.
        zones = sorted({int(line.split("zone=")[1].split()[0]) for line in lines
                        if "zone=" in line and "seq=" in line})
        self.assertEqual(zones, [1, 2, 3, 4, 5])


class ReplayAndComparisonTests(unittest.TestCase):
    def test_replay_is_deterministic_and_inherits_the_mode(self):
        _, transcript = fixture_pair()
        first = gj.replay(transcript)
        second = gj.replay(transcript)
        self.assertEqual(first["replay_digest"], second["replay_digest"])
        self.assertEqual(first["mode"], "recorded")
        self.assertIs(first["live_demonstration_evidence"], False)
        self.assertIs(first["deterministic"], True)
        self.assertIs(first["time_aligned"], True)
        self.assertEqual(first["replayed_records"], 8)

    def test_replay_bounds_narrow_without_re_deriving_anything(self):
        _, transcript = fixture_pair()
        window = gj.replay(transcript, from_step="inspect_emulator_outputs", to_step="replay")
        # Replay bounds are inclusive at both ends. genesis_journey.py:332 admits from_step == to_step
        # (an exclusive upper bound would make that an empty window, and the check is named
        # "replay bounds are inverted"), :329 calls the ninth step "optional here", which is only
        # meaningful if to_step can select a stored row, and :338 filters with <= on both sides.
        # Steps 4..7 are inspect_emulator_outputs, compare_declared_vs_observed,
        # stop_or_reset_as_supported and replay: four rows, narrower than the eight of the open window.
        self.assertEqual(window["replayed_records"], 4)
        self.assertEqual(window["from_step"], "inspect_emulator_outputs")

    def test_replay_refuses_an_incomplete_journey(self):
        transcript = advance(fresh("simulated"), up_to="initiate_virtual_run")
        with self.assertRaises(gj.JourneyRefusal):
            gj.replay(transcript)
        with self.assertRaises(gj.JourneyRefusal):
            gj.replay(advance(fresh("simulated"), up_to="replay"), from_step="replay",
                      to_step="inspect_contract")

    def test_declared_versus_observed_keeps_six_rows_and_three_distinct_verdicts(self):
        transcript = advance(fresh("simulated"), up_to="compare_declared_vs_observed")
        declared = [{"id": name} for name in
                    ("central", "front-left", "front-right", "rear-left", "rear-right", "cabin")]
        observed = {name: {"present": True} for name in
                    ("central", "front-left", "front-right", "rear-left", "rear-right")}
        result = gj.compare_declared_vs_observed(transcript, declared, observed)
        self.assertEqual(len(result["rows"]), 6)
        self.assertEqual(result["counts"], {"MATCH": 5, "MISMATCH": 0, "ABSENT_PROVIDER": 1})
        self.assertEqual([row["verdict"] for row in result["rows"]][-1], "ABSENT_PROVIDER")
        self.assertIs(result["blend_permitted"], False)

    def test_a_mismatch_is_a_mismatch_and_is_never_reported_as_absent(self):
        transcript = advance(fresh("simulated"), up_to="compare_declared_vs_observed")
        declared = [{"id": "central"}] + [{"id": name} for name in
                                          ("front-left", "front-right", "rear-left", "rear-right",
                                           "cabin")]
        observed = {"central": {"present": False}}
        result = gj.compare_declared_vs_observed(transcript, declared, observed)
        self.assertEqual(result["rows"][0]["verdict"], "MISMATCH")
        self.assertEqual(result["counts"]["MISMATCH"], 1)
        self.assertEqual(result["counts"]["ABSENT_PROVIDER"], 5)

    def test_an_empty_observed_side_is_the_absent_provider_state_not_a_crash(self):
        transcript = advance(fresh("simulated"), up_to="compare_declared_vs_observed")
        declared = [{"id": name} for name in
                    ("central", "front-left", "front-right", "rear-left", "rear-right", "cabin")]
        result = gj.compare_declared_vs_observed(transcript, declared, {})
        self.assertEqual(result["counts"]["ABSENT_PROVIDER"], 6)

    def test_record_kinds_mirror_the_live_session_and_health_starts_unobserved(self):
        transcript = advance(fresh("simulated"), up_to="initiate_virtual_run")
        gj.record(transcript, "PROCESS_STATUS", {})
        row = transcript["records"][-1]
        self.assertEqual(row["health"], "NOT_OBSERVED")
        self.assertIsNone(row["renode_alive"])
        gj.record(transcript, "MODEL_TICK", {"round": 1, "zones_observed": 6})
        self.assertEqual(transcript["records"][-1]["zones_observed"], 6)
        with self.assertRaises(gj.JourneyRefusal):
            gj.record(transcript, "GPIO_READBACK_CONFIRMED", {})


class ReportTests(unittest.TestCase):
    def test_report_separates_the_four_classes_and_records_gaps(self):
        from engineering.simulation.genesis_topology_identity import identity_report
        document = json.loads((ROOT / "src" / "engineering" / "integration" / "oaif" / "contract"
                               / "edition6" / "genesis-zonal.json").read_bytes().decode("utf-8"))
        snapshot = json.loads(STUDIO_FIXTURE.read_text(encoding="utf-8"))
        identity = identity_report(document, snapshot)
        transcript = advance(fresh("simulated"), up_to="replay")
        emitted = gj.report(transcript, identity_report=identity, slot="modeled")
        self.assertEqual(emitted["mode"], "simulated")
        self.assertIs(emitted["live_demonstration_evidence"], False)
        self.assertEqual(emitted["scope"], "VIRTUAL_SOFTWARE_ONLY_NOT_HARDWARE_NOT_HIL")
        self.assertEqual(emitted["acceptance"], "NOT RUN")
        self.assertEqual(emitted["product_acceptance"], "NOT RUN")
        self.assertEqual(set(emitted["claim_classes"]), set(gj.EVIDENCE_SLOTS))
        self.assertEqual(len(emitted["declared"]), 6)
        self.assertTrue(emitted["unsupported"])
        self.assertEqual(emitted["authorization"]["independent_review"], "NOT_RUN")

    def test_report_refuses_a_slot_the_mode_cannot_satisfy(self):
        _, transcript = fixture_pair()
        with self.assertRaises(gj.JourneyRefusal):
            gj.report(transcript, slot="live_demonstration")

    def test_report_refuses_a_transcript_that_already_carried_the_report_step(self):
        transcript = advance(fresh("simulated"), up_to="replay")
        gj.append(transcript, "report", {"claim_class": "simulated", "parameter_digest": pin(b"p")})
        with self.assertRaises(gj.JourneyRefusal):
            gj.report(transcript, slot="modeled")

    def test_transcript_digest_is_stable_for_pinning(self):
        _, first = fixture_pair()
        # Compared against a recorded constant, never against a second call of the same pure
        # function on the same argument, which no implementation could contradict.
        self.assertEqual(gj.transcript_digest(first), RECORDED_JOURNEY_TRANSCRIPT_DIGEST)
        self.assertTrue(gj.transcript_digest(first).startswith("sha256:"))
        # Stability means the digest is a property of the content, not of Python's dict ordering:
        # serialising without canonical key sorting changes this answer.
        self.assertEqual(gj.transcript_digest(rekeyed(first)), RECORDED_JOURNEY_TRANSCRIPT_DIGEST)
        # A different transcript must not share the pin.
        self.assertNotEqual(gj.transcript_digest(fresh("live")), RECORDED_JOURNEY_TRANSCRIPT_DIGEST)


if __name__ == "__main__":
    unittest.main()
