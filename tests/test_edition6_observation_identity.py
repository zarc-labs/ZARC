# SPDX-License-Identifier: Apache-2.0
"""Z-WP04/Z-WP08: an observation that crosses a layer must still say what it is.

What these cases are for
-----------------------
The mandate's acceptance test is not "the projection returns a record". It is that a **false claim is
impossible**. Three claims are the ones that would be easy to make accidentally from this estate:

  A. that a value ZARC decoded from retained bytes was observed on real hardware;
  B. that a declared budget and a measured result are the same quantity (so an unrun budget reads
     as a met one);
  C. that two clock domains were aligned.

Each case below attacks one of them with a *negative* assertion first. Where a positive shape is
asserted, the expected words come from the pinned candidate contract record that the repository
vendors (`src/engineering/integration/oaif/contract/edition6/genesis-zonal.json`), read at test time
by a parser that shares no code with the modules under test -- WP13, and the reason the fixtures are
looked up rather than typed.

What is NOT proven here
-----------------------
Nothing executes: these are authored cases, run by hosted CI. Nothing here has a guest, a target, a
network or an emulator. `live` provenance is refused on a retained-capture route, which proves the
route cannot claim liveness -- it does not make any live claim true elsewhere. Cross-clock alignment
is asserted to be *unavailable*, which is a statement about the pinned edition's evidence, not about
whether alignment is possible.
"""
import json
import pathlib
import unittest

from engineering.integration.oaif import edition6_capture_projection as capture_projection
from engineering.integration.oaif import edition6_health_stream as health_stream
from engineering.integration.oaif import edition6_peer_session as peer_session
from engineering.integration.oaif import edition6_timing_boundary as boundary
from engineering.simulation import genesis_capture
from engineering.simulation import time_units

ROOT = pathlib.Path(__file__).resolve().parents[1]
GENESIS_RECORD = (ROOT / "src" / "engineering" / "integration" / "oaif" / "contract"
                  / "edition6" / "genesis-zonal.json")

#: The nine attributes Z-WP08 §7 names, as a constant written here rather than imported, so a module
#: that quietly drops one cannot also drop the check for it.
NINE = ("unit", "meaning", "quality", "source_id", "run_id", "sequence", "clock", "epoch",
        "provenance")


# ----------------------------------------------------------------------------------------------
# Independent reading of the pinned contract record. Deliberately naive: no CandidateEnvironment,
# no authority module, no shared validator. It exists so `speed`/`warning`'s unit and meaning are
# upstream's bytes rather than a copy made in this file or in the implementation.
# ----------------------------------------------------------------------------------------------
def contract_record():
    return json.loads(GENESIS_RECORD.read_text(encoding="utf-8"))


def declared_member(name):
    for member in contract_record()["contract"]["members"]:
        if member["name"] == name:
            return member
    raise AssertionError(f"the vendored candidate contract declares no member {name!r}")


def declared_timing_rows():
    return contract_record()["timing"]


# ----------------------------------------------------------------------------------------------
# A Genesis capture, built by hand to the grammar in simulation/genesis_capture.py.
# ----------------------------------------------------------------------------------------------
def capture_bytes(rounds):
    """`rounds` is a list of (buttons, unavailable) with buttons mapping zone 1..5 -> 0/1."""
    lines = [genesis_capture.READY]
    for sequence, (buttons, unavailable) in enumerate(rounds, 1):
        for zone in range(1, 6):
            if zone in unavailable:
                lines.append(f"{genesis_capture.PREFIX}UNAVAILABLE seq={sequence} zone={zone}")
            else:
                lines.append(f"{genesis_capture.PREFIX}SAMPLE seq={sequence} zone={zone}"
                             f" value={buttons[zone]}")
        complete = not unavailable
        warning = 1 if complete and (buttons.get(1) or buttons.get(2)) else 0
        for zone in range(1, 6):
            if zone in unavailable:
                continue
            led = warning if zone == 5 else (buttons[zone] if complete else 0)
            lines.append(f"{genesis_capture.PREFIX}ACK seq={sequence} zone={zone} led={led}")
        # `complete` is the wire digit the producer prints (main.c formats a bool with "%u"),
        # not a Python repr; the grammar in simulation/genesis_capture.py and the vendored
        # recorded capture fixture both carry 0/1.
        lines.append(f"{genesis_capture.PREFIX}ROUND seq={sequence} complete={int(complete)}"
                     f" warning={warning}")
    return ("\n".join(lines) + "\n").encode("ascii")


def inspect(raw, digest):
    return genesis_capture.inspect(raw, digest)


class WarningBundle:
    """The duck-type the projection reads: `member`, `validate_member_value`, two digests.

    Built from the vendored contract record so its declarations are the pinned ones. A stub that
    invented its own unit string would test the stub.
    """

    def __init__(self, name="warning"):
        self.member_name = name
        self.contract_digest = "sha256:" + "c" * 64
        self.bundle_digest = "sha256:" + "b" * 64
        self.validated = []

    def member(self, name):
        if name != self.member_name:
            raise KeyError(name)
        return dict(declared_member(name))

    def validate_member_value(self, name, value, *, purpose, quality):
        self.validated.append((name, value, purpose, quality))


def project(**changes):
    raw = changes.pop("raw", capture_bytes([
        ({1: 1, 2: 0, 3: 0, 4: 0, 5: 1}, ()),
        ({1: 0, 2: 0, 3: 0, 4: 1, 5: 0}, (3,)),
        ({1: 0, 2: 0, 3: 0, 4: 0, 5: 0}, ()),
    ]))
    arguments = {"raw": raw, "capture_sha256": _sha(raw),
                 "bundle": WarningBundle(), "contract_sha256": "sha256:" + "c" * 64,
                 "inspect_capture": inspect, "run_id": "run-7", "source_id": "central-guest",
                 "epoch": 3, "provenance": "recorded"}
    arguments.update(changes)
    bundle = arguments["bundle"]
    if "contract_sha256" not in changes:
        arguments["contract_sha256"] = bundle.contract_digest
    return capture_projection.studio_observation(**arguments)


def _sha(raw):
    import hashlib
    return hashlib.sha256(raw).hexdigest()


class StudioEnvelopeCompletenessTests(unittest.TestCase):
    """Z-WP08 §7: nine named attributes on every Studio-facing row, or no row at all."""

    def test_every_projected_row_names_all_nine_attributes(self):
        record = project()
        rows = record["observation"]["events"] + record["observation"]["refused"]
        self.assertTrue(rows, "the capture held no rounds; the case would pass vacuously")
        for row in rows:
            for field in NINE:
                self.assertIn(field, row, f"row at sequence {row['sequence']} has no {field}")
                self.assertIsNotNone(row[field],
                                     f"row at sequence {row['sequence']} nulls {field}")

    def test_unit_and_meaning_come_from_the_contract_and_not_from_the_capture(self):
        declaration = declared_member("warning")
        record = project()
        self.assertEqual(record["configuration"]["declaration"]["unit"], declaration["unit"])
        self.assertEqual(record["configuration"]["declaration"]["meaning"], declaration["meaning"])
        for row in record["observation"]["events"]:
            self.assertEqual((row["unit"], row["meaning"]),
                             (declaration["unit"], declaration["meaning"]))

    def test_a_declaration_without_a_unit_is_refused_rather_than_printed_blank(self):
        bundle = WarningBundle()
        original = bundle.member

        def memberless(name):
            row = original(name)
            row.pop("unit")
            return row

        bundle.member = memberless
        with self.assertRaisesRegex(ValueError, "declares no unit"):
            project(bundle=bundle)

    def test_the_record_carries_the_provenance_state_it_was_asked_for(self):
        for state in ("recorded", "synthetic"):
            record = project(provenance=state)
            self.assertEqual(record["provenance"]["state"], state)
            for row in record["observation"]["events"]:
                self.assertEqual(row["provenance"], state)


class FourProvenanceStatesTests(unittest.TestCase):
    """Claim A: live / recorded / synthetic / unavailable are four states, never three."""

    def test_live_is_unavailable_on_a_retained_capture_route(self):
        with self.assertRaisesRegex(ValueError, "retained capture is not a live source"):
            project(provenance="live")

    def test_unavailable_is_a_row_quality_and_not_a_frame_provenance(self):
        with self.assertRaisesRegex(ValueError, "per-row quality"):
            project(provenance="unavailable")

    def test_unknown_provenance_is_refused_not_defaulted(self):
        for state in ("LIVE", "hardware", "", None, "runtime"):
            with self.assertRaises(ValueError):
                project(provenance=state)

    def test_a_synthetic_capture_says_synthetic_and_never_becomes_observed(self):
        record = project(provenance="synthetic")
        text = json.dumps(record, sort_keys=True)
        self.assertIn("synthetic", text)
        self.assertNotIn('"live"', text)
        self.assertEqual(record["provenance"]["producer_authenticity"], "NOT_ESTABLISHED")
        self.assertTrue(any("authored in a test" in line for line in record["limitations"]))

    def test_absent_value_is_null_and_never_zero_or_false(self):
        record = project()
        missing = [zone for zone in record["observation"]["zones"] if zone["button"] is None]
        self.assertTrue(missing, "the capture had no unavailable zone; the case is vacuous")
        for zone in missing:
            self.assertIsNone(zone["button"])
            self.assertEqual(zone["quality"], "unavailable")
            for substitute in (0, False, "", -1):
                self.assertNotEqual(zone["button"], substitute)


class IntegerPrecisionTests(unittest.TestCase):
    """No silent narrowing, and a bool is not an integer."""

    def test_a_bool_cannot_stand_in_for_an_integer_declared_field(self):
        with self.assertRaisesRegex(ValueError, "cannot stand in"):
            capture_projection._native(True, "uint16", "distance")

    def test_a_float_cannot_be_narrowed_into_an_integer_declared_field(self):
        with self.assertRaisesRegex(ValueError, "against the declared uint8"):
            capture_projection._native(1.0, "uint8", "fan")

    def test_an_unstated_declared_type_is_refused_rather_than_assumed(self):
        with self.assertRaisesRegex(ValueError, "outside the scalar types"):
            capture_projection._native(1, "@ZoneHealth", "health")

    def test_the_capture_button_is_checked_as_the_integer_the_codec_produces(self):
        raw = capture_bytes([({1: 1, 2: 0, 3: 0, 4: 0, 5: 1}, ()),])
        record = inspect(raw, _sha(raw))
        buttons = [zone["button"] for zone in record["rounds"][0]["zones"]]
        self.assertTrue(all(type(button) is int for button in buttons), buttons)

    def test_the_projected_warning_is_a_bool_as_the_contract_declares(self):
        record = project()
        self.assertTrue(record["observation"]["events"])
        for row in record["observation"]["events"]:
            self.assertIs(type(row["value"]), bool)
        self.assertEqual(declared_member("warning")["type"], "bool")


class ConfigurationAxisTests(unittest.TestCase):
    """Z-WP04 §4: configuration and observed execution stay distinguishable in every record."""

    def test_the_two_axes_are_sibling_objects_with_different_names(self):
        record = project()
        self.assertNotEqual(record["configuration"]["axis"], record["observation"]["axis"])
        self.assertEqual(record["configuration"]["axis"],
                         "DECLARED_CONFIGURATION_NOT_OBSERVED_EXECUTION")
        self.assertEqual(record["observation"]["axis"],
                         "OBSERVED_EXECUTION_NOT_DECLARED_CONFIGURATION")

    def test_a_value_never_lives_on_the_configuration_side(self):
        record = project()
        self.assertNotIn("events", record["configuration"])
        self.assertNotIn("value", record["configuration"])
        self.assertNotIn("declaration", record["observation"])

    def test_identical_configuration_yields_rows_only_from_the_bytes_observed(self):
        # The same declaration against a capture with a single non-warning round must project a
        # different value set; if it did not, the value would be coming from the declaration.
        declaration = declared_member("warning")
        quiet = capture_bytes([({1: 0, 2: 0, 3: 0, 4: 0, 5: 0}, ())])
        loud = capture_bytes([({1: 1, 2: 0, 3: 0, 4: 0, 5: 1}, ())])
        quiet_rows = project(raw=quiet)["observation"]["events"]
        loud_rows = project(raw=loud)["observation"]["events"]
        self.assertEqual([row["value"] for row in quiet_rows], [False])
        self.assertEqual([row["value"] for row in loud_rows], [True])
        self.assertEqual(quiet_rows[0]["unit"], declaration["unit"])


class IdentityPreservationTests(unittest.TestCase):
    """Z-WP04 §5: source and target identities survive the layer crossing."""

    def test_run_and_source_are_carried_onto_every_row(self):
        record = project(run_id="run-42", source_id="zone-front-left")
        for row in record["observation"]["events"] + record["observation"]["refused"]:
            self.assertEqual(row["run_id"], "run-42")
            self.assertEqual(row["source_id"], "zone-front-left")
        self.assertEqual(record["run_id"], "run-42")
        self.assertEqual(record["source_id"], "zone-front-left")

    def test_a_run_and_source_that_are_not_distinct_are_refused(self):
        with self.assertRaisesRegex(ValueError, "distinct run and source"):
            project(run_id="same", source_id="same")

    def test_the_layer_chain_is_named_not_inferred(self):
        provenance = project()["provenance"]
        self.assertEqual(provenance["source_layer"], "engineering.simulation.genesis_capture")
        self.assertEqual(provenance["projection_layer"],
                         "engineering.integration.oaif.edition6_capture_projection")
        self.assertIn("contract/edition6", provenance["declaring_layer"])

    def test_the_clock_is_reported_as_the_codecs_order_and_never_as_a_time_source(self):
        record = project()
        self.assertEqual(record["observation"]["clock"], "SEQUENCE_ONLY")
        self.assertEqual(record["clock"], "SEQUENCE_ONLY")
        self.assertTrue(any("not a synchronised" in line for line in record["limitations"]))

    def test_an_epoch_outside_the_safe_integer_domain_is_refused(self):
        for epoch in (0, -1, 2**53, 1.5, True, "3"):
            with self.assertRaises(ValueError):
                project(epoch=epoch)


class ExistingRouteUnchangedTests(unittest.TestCase):
    """The extension must not move the guarantee the older route already made."""

    def test_project_warning_still_emits_only_its_event_list(self):
        raw = capture_bytes([({1: 1, 2: 0, 3: 0, 4: 0, 5: 1}, ()),
                             ({1: 0, 2: 0, 3: 0, 4: 0, 5: 0}, (3,)),
                             ({1: 0, 2: 0, 3: 0, 4: 0, 5: 0}, ())])
        bundle = WarningBundle()
        result = capture_projection.project_warning(raw, _sha(raw), bundle,
                                                    bundle.contract_digest, inspect)
        self.assertEqual(result["schema"], "zarc.genesis-warning-projection/1")
        self.assertEqual([event["sequence"] for event in result["events"]], [1, 3])
        self.assertEqual([row["sequence"] for row in result["refused"]], [2])
        self.assertNotIn("unit", result["events"][0],
                         "the older schema gained fields it never declared; consumers pin it")

    def test_the_new_route_validates_through_the_bundle_the_same_way(self):
        bundle = WarningBundle()
        project(bundle=bundle)
        self.assertTrue(bundle.validated, "the Studio route bypassed member validation")
        for name, value, purpose, quality in bundle.validated:
            self.assertEqual((name, purpose, quality), ("warning", "payload", "valid"))
            self.assertIs(type(value), bool)


# ----------------------------------------------------------------------------------------------
# Z-WP08 §8/§10 -- timing law, clock domains, and the OA-31 bounded synchronization error.
# ----------------------------------------------------------------------------------------------
class EditionSixTimingLawTests(unittest.TestCase):
    """The pinned edition's rule 4, over the rows it actually declares.

    Expected values are read from the vendored `genesis-zonal.json` at test time. The verdicts are
    the edition's own: `edition6/README.md` admission rule 4 and the pinned verifier
    `OAIF-verification e3abfa19:edition6/check.py:85-86`.
    """

    def test_every_declared_genesis_row_satisfies_the_law(self):
        rows = declared_timing_rows()
        self.assertTrue(rows, "the vendored Genesis record declares no timing rows")
        self.assertTrue(len(rows) > 1, "a single row would make the loop below vacuous")
        bounds = {name: (0, boundary.contract_ceiling()) for name in boundary.BOUND_BEARING_FIELDS}
        for index, row in enumerate(rows):
            result = boundary.assert_clock(row, bounds=bounds, label=f"genesis/{index}")
            self.assertEqual(result["verdict"], "WITHIN")
            self.assertEqual(result["stage_total_ns"], sum(row["stages_ns"]))
            self.assertEqual(result["deadline_total_ns"],
                             sum(row["stages_ns"]) + row["uncertainty_ns"])
            self.assertEqual(result["freshness_total_ns"],
                             row["age_ns"] + row["uncertainty_ns"])

    def test_the_totals_are_reported_alongside_the_operands_and_not_replacing_them(self):
        row = dict(declared_timing_rows()[0])
        bounds = {name: (0, boundary.contract_ceiling()) for name in boundary.BOUND_BEARING_FIELDS}
        result = boundary.assert_clock(row, bounds=bounds)
        self.assertEqual(result["stage_terms_ns"], row["stages_ns"])
        self.assertNotEqual(result["stage_total_ns"], result["deadline_ns"])
        self.assertFalse(result["totals_merged_into_operands"])

    def test_an_over_budget_stage_set_refuses_rather_than_relabeling_the_deadline(self):
        row = dict(declared_timing_rows()[0])
        row["stages_ns"] = [row["deadline_ns"], 1]
        with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
            boundary.assert_clock(row, bounds=self._bounds())
        self.assertEqual(caught.exception.code, "TIMING_DEADLINE")

    def test_uncertainty_alone_can_take_a_row_over_the_bound(self):
        row = dict(declared_timing_rows()[0])
        row["stages_ns"] = [row["deadline_ns"]]
        row["uncertainty_ns"] = 1
        with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
            boundary.assert_clock(row, bounds=self._bounds())
        self.assertEqual(caught.exception.code, "TIMING_DEADLINE")

    def test_age_beyond_freshness_is_stale_and_says_so_by_name(self):
        row = dict(declared_timing_rows()[0])
        row["age_ns"] = row["freshness_ns"] + 1
        with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
            boundary.assert_clock(row, bounds=self._bounds())
        self.assertEqual(caught.exception.code, "TIMING_STALE")

    def test_equality_passes_on_both_comparisons(self):
        bounds = self._bounds()
        row = dict(declared_timing_rows()[0])
        row["stages_ns"] = [row["deadline_ns"] - row["uncertainty_ns"]]
        row["age_ns"] = row["freshness_ns"] - row["uncertainty_ns"]
        self.assertEqual(boundary.assert_clock(row, bounds=bounds)["verdict"], "WITHIN")

    def test_an_empty_stage_array_is_a_refusal_and_not_a_trivial_pass(self):
        row = dict(declared_timing_rows()[0])
        row["stages_ns"] = []
        with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
            boundary.assert_clock(row, bounds=self._bounds())
        self.assertEqual(caught.exception.code, "TIMING_STAGE_EMPTY")

    def test_a_row_missing_an_operand_is_refused_instead_of_being_completed(self):
        bounds = self._bounds()
        for field in (*boundary.TIMING_NS_FIELDS, boundary.STAGES_NS_FIELD):
            row = dict(declared_timing_rows()[0])
            row.pop(field)
            with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
                boundary.assert_clock(row, bounds=bounds)
            self.assertEqual(caught.exception.code, "TIMING_LAW_INCOMPLETE", field)

    @staticmethod
    def _bounds():
        return {name: (0, boundary.contract_ceiling()) for name in boundary.BOUND_BEARING_FIELDS}


class ClockDomainTests(unittest.TestCase):
    """Z-WP08 §8: align only where the pinned edition documents the domain, else report it."""

    class Bundle:
        def __init__(self, document, digest="sha256:" + "d" * 64):
            self._document, self.bundle_digest = document, digest

        def document(self):
            return self._document

    def test_the_vendored_genesis_record_declares_exactly_one_clock_domain(self):
        clocks = {row["clock"] for row in declared_timing_rows()}
        self.assertEqual(clocks, {"virtual-monotonic"},
                         "the pinned record gained a clock; re-read the alignment premise")
        result = boundary.clock_domains(self.Bundle({"timing": declared_timing_rows()}))
        self.assertEqual(result["declared_clocks"], ["virtual-monotonic"])
        self.assertEqual(result["alignment"], "PERMITTED_WITHIN_DECLARED_DOMAIN")
        self.assertEqual(result["cross_clock_alignment"], "NOT_APPLICABLE_SINGLE_DOMAIN")

    def test_a_second_clock_with_no_declared_offset_is_reported_not_aligned(self):
        rows = [dict(row) for row in declared_timing_rows()]
        rows[1]["clock"] = "guest-tsc"
        result = boundary.clock_domains(self.Bundle({"timing": rows}))
        self.assertEqual(result["alignment"], "REFUSED")
        self.assertEqual(result["cross_clock_alignment"],
                         "CROSS_CLOCK_ALIGNMENT_NOT_DOCUMENTED")
        self.assertEqual(result["offset_evidence"], "NONE_IN_ADMITTED_BUNDLE")

    def test_an_unlabelled_row_cannot_be_placed_in_a_domain(self):
        rows = [dict(row) for row in declared_timing_rows()]
        rows[0].pop("clock")
        with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
            boundary.clock_domains(self.Bundle({"timing": rows}))
        self.assertEqual(caught.exception.code, "CLOCK_UNDECLARED")


class BoundedSynchronizationErrorTests(unittest.TestCase):
    """OA-31: the arithmetic is the pinned fixture's, and it lands exactly on the bound."""

    def test_the_pinned_profile_fixture_passes_at_the_bound(self):
        fixture = dict(boundary.OA31_FIXTURE)
        result = boundary.synchronize(**fixture)
        # Computed here from the same pinned numbers, not read back from the module:
        # |100 + 10 - 112| + 3 = 5 == limit_ns.
        self.assertEqual(abs(fixture["source_ns"] + fixture["offset_ns"]
                             - fixture["target_ns"]) + fixture["uncertainty_ns"],
                         fixture["limit_ns"])
        self.assertEqual(result["residual_ns"], 2)
        self.assertEqual(result["error_ns"], 5)
        self.assertEqual(result["verdict"], "WITHIN_AT_BOUND")

    def test_the_residual_and_the_uncertainty_are_reported_separately(self):
        result = boundary.synchronize(**boundary.OA31_FIXTURE)
        self.assertEqual(result["residual_ns"], 2)
        self.assertEqual(result["uncertainty_ns"], 3)
        self.assertEqual(result["error_ns"], result["residual_ns"] + result["uncertainty_ns"])
        self.assertNotIn("synchronization_ns", result)

    def test_one_nanosecond_over_the_bound_refuses(self):
        fixture = dict(boundary.OA31_FIXTURE)
        fixture["limit_ns"] -= 1
        with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
            boundary.synchronize(**fixture)
        self.assertEqual(caught.exception.code, "TIMING_SYNC_OVER")

    def test_the_fixture_is_not_evidence_about_zarcs_own_clocks(self):
        result = boundary.synchronize(**boundary.OA31_FIXTURE)
        self.assertFalse(result["calibrated_for_measured_domains"])
        self.assertEqual(result["external_evidence"], "unassessed")
        self.assertEqual(result["remaining"], "Cross-clock calibration")

    def test_negative_or_non_integer_operands_are_refused(self):
        for field, value in (("source_ns", -1), ("offset_ns", 1.5), ("target_ns", True),
                             ("uncertainty_ns", "3"), ("limit_ns", None)):
            fixture = dict(boundary.OA31_FIXTURE)
            fixture[field] = value
            with self.assertRaises(boundary.TimingBoundaryRefusal, msg=field):
                boundary.synchronize(**fixture)

    def test_an_epoch_shaped_operand_refuses_at_the_derived_ceiling(self):
        fixture = dict(boundary.OA31_FIXTURE)
        fixture["source_ns"] = 1_798_000_000_000_000_000
        with self.assertRaises(boundary.TimingBoundaryRefusal) as caught:
            boundary.synchronize(**fixture)
        self.assertEqual(caught.exception.code, "SYNC_ABOVE_MAXIMUM")


# ----------------------------------------------------------------------------------------------
# Z-WP08 §9 -- declared budget and measured result are separate fields, forever.
# ----------------------------------------------------------------------------------------------
class DeclaredMeasuredSeparationTests(unittest.TestCase):

    def base(self, **changes):
        arguments = {"declared_ns": 100_000_000, "measured_ns": 71_000_000, "basis": "virtual",
                     "member": "frontLeftDistance", "source_id": "central", "run_id": "run-7",
                     "clock": "virtual-monotonic", "epoch": 3, "sequence": 1, "quality": "valid"}
        arguments.update(changes)
        return time_units.measurement_pair(**arguments)

    def test_the_two_quantities_survive_a_json_round_trip_apart(self):
        record = json.loads(json.dumps(self.base(), sort_keys=True), parse_constant=_reject)
        self.assertEqual(record["declared"]["value_ns"], 100_000_000)
        self.assertEqual(record["measured"]["value_ns"], 71_000_000)
        self.assertNotEqual(record["declared"]["value_ns"], record["measured"]["value_ns"])
        self.assertFalse(record["merge_permitted"])

    def test_a_met_budget_is_derived_from_two_retained_numbers(self):
        record = self.base()
        self.assertEqual(record["verdict"], "WITHIN")
        self.assertEqual(time_units.assert_separate(record), (100_000_000, 71_000_000))

    def test_a_missed_budget_does_not_rewrite_the_declared_value(self):
        record = self.base(measured_ns=100_000_001)
        self.assertEqual(record["verdict"], "OVER")
        self.assertEqual(record["declared"]["value_ns"], 100_000_000)

    def test_equality_with_the_declared_budget_passes_and_stays_visible(self):
        record = self.base(measured_ns=100_000_000)
        self.assertEqual(record["verdict"], "WITHIN")
        self.assertEqual(record["measured"]["value_ns"], record["declared"]["value_ns"])

    def test_an_unmeasured_run_reports_not_comparable_and_never_zero(self):
        record = self.base(measured_ns=None)
        self.assertEqual(record["verdict"], "NOT_COMPARABLE")
        self.assertIsNone(record["measured"]["value_ns"])
        self.assertTrue(record["measured"]["absent"])
        self.assertEqual(time_units.assert_separate(record), (100_000_000, None))

    def test_no_basis_in_this_family_claims_real_hardware(self):
        self.assertNotIn("hardware", time_units.BASES)
        self.assertNotIn("vehicle", time_units.BASES)
        for basis in ("hardware", "physical", "production", "", "virtual "):
            with self.assertRaises(time_units.TimeUnitError, msg=basis):
                self.base(basis=basis)

    def test_a_hardware_inference_field_is_present_and_negative(self):
        self.assertEqual(self.base()["hardware_inference"], "NOT_PERMITTED")

    def test_a_float_measurement_is_refused_rather_than_widened(self):
        for measured in (71.0, 71.5, True, "71"):
            with self.assertRaises(time_units.TimeUnitError, msg=str(measured)):
                self.base(measured_ns=measured)

    def test_a_report_that_allows_merging_is_not_accepted(self):
        record = self.base()
        record["merge_permitted"] = True
        with self.assertRaisesRegex(time_units.TimeUnitError, "merging"):
            time_units.assert_separate(record)

    def test_quality_is_an_observation_axis_not_a_synonym_for_present(self):
        for quality in ("valid", "stale", "invalid", "unavailable"):
            self.assertEqual(self.base(quality=quality)["measured"]["quality"], quality)
        for quality in ("ok", "good", None, True):
            with self.assertRaises(time_units.TimeUnitError, msg=str(quality)):
                self.base(quality=quality)

    def test_a_budget_beyond_the_domain_refuses_instead_of_clamping(self):
        with self.assertRaises(time_units.TimeUnitError):
            self.base(declared_ns=2**63, limit_ns=2**63 - 1)


def _reject(token):
    raise AssertionError(f"a timing report reached a non-JSON literal {token!r}")


# ----------------------------------------------------------------------------------------------
# Z-WP04 §4 -- the supported virtual target's service surface, and unsupported provider types.
# ----------------------------------------------------------------------------------------------
class StreamDeclarationTests(unittest.TestCase):
    """Z-WP08 §11: the Studio side reads the record, not the implementation."""

    class Bundle:
        contract_digest = "sha256:" + "c" * 64
        bundle_digest = "sha256:" + "b" * 64

        def document(self):
            return {"service": [{"member": "zoneHealth", "provider": "central",
                                 "discovered": True, "authorized": True, "revoked": False,
                                 "required": ["read", "resume"],
                                 "supported": ["read", "resume"]}],
                    "session": [{"member": "zoneHealth", "provider": "central",
                                 "consumer": "studio", "required": ["read", "resume"],
                                 "offered": ["read", "resume"], "resume": "replay"}]}

        def member(self, name):
            return dict(declared_member(name))

        def validate_member_value(self, name, value, *, purpose, quality=None):
            if name != "zoneHealth":
                raise ValueError(name)

    def stream(self, clock=lambda: 0):
        state = {"now": 0}

        def ticking():
            state["now"] += 1
            return state["now"]
        return health_stream.HealthStream(self.Bundle(), self.Bundle.bundle_digest,
                                          "central", "studio", clock=clock or ticking)

    def test_the_stream_publishes_the_contracts_words_not_a_copy_of_them(self):
        declaration = self.stream().declaration()
        record = declared_member("zoneHealth")
        self.assertEqual((declaration["unit"], declaration["meaning"], declaration["type"]),
                         (record["unit"], record["meaning"], record["type"]))
        self.assertEqual(declaration["flow"], record["flow"])
        self.assertEqual(declaration["basis"],
                         "ADMITTED_CANDIDATE_DECLARATION_NOT_AN_OBSERVATION")

    def test_status_names_all_four_provenance_states(self):
        status = self.stream().status()
        self.assertEqual(set(status["provenance_states"]),
                         {"live", "recorded", "synthetic", "unavailable"})
        self.assertEqual(status["provenance_states"]["synthetic"], 0)

    def test_a_sample_buffered_before_open_is_recorded_and_cannot_become_live(self):
        stream = self.stream()
        stream.publish("central", {"sequence": 1})
        self.assertEqual(stream.status()["provenance_states"]["recorded"], 1)
        self.assertEqual(stream.status()["provenance_states"]["live"], 0)
        opened = stream.open("studio", ("read", "resume"))
        delivered = stream.read_next("studio", opened["session"])
        self.assertEqual(delivered["provenance_state"], "recorded")

    def test_a_sample_published_into_an_open_session_is_live(self):
        stream = self.stream()
        opened = stream.open("studio", ("read", "resume"))
        stream.publish("central", {"sequence": 1})
        delivered = stream.read_next("studio", opened["session"])
        self.assertEqual(delivered["provenance_state"], "live")
        self.assertFalse(delivered["recovered_after_resume"])

    def test_a_replayed_sample_is_marked_recovered_across_the_resume(self):
        stream = self.stream()
        opened = stream.open("studio", ("read", "resume"))
        stream.publish("central", {"sequence": 1})
        stream.disconnect("studio", opened["session"])
        stream.publish("central", {"sequence": 2})
        stream.resume("studio", opened["session"], stream.checkpoint)
        delivered = stream.read_next("studio", opened["session"])
        self.assertEqual(delivered["sequence"], 1)
        self.assertTrue(delivered["recovered_after_resume"])

    def test_an_undelivered_head_is_unavailable_with_an_explicit_null_value(self):
        stream = self.stream()
        opened = stream.open("studio", ("read", "resume"))
        empty = stream.read_next("studio", opened["session"])
        self.assertEqual(empty["kind"], "EMPTY")
        self.assertEqual(empty["provenance_state"], "unavailable")
        self.assertIsNone(empty["value"])

    def test_retention_bounds_are_stated_as_numbers_not_as_a_promise(self):
        record = declared_member("zoneHealth")["flow"]
        status = self.stream().status()
        self.assertEqual(status["retention"]["capacity"], record["capacity"])
        self.assertEqual(status["retention"]["lifetime_ns"], record["lifetimeNs"])
        self.assertFalse(status["retention"]["durable"])


class PeerProvenanceTests(unittest.TestCase):
    """Z-WP04 §5: an observation leaving the provider carries its origin in the message."""

    class Bundle:
        contract_digest = "sha256:" + "2" * 64
        bundle_digest = "sha256:" + "1" * 64

        def document(self):
            return {"service": [{"member": "speed", "provider": "central", "discovered": True,
                                 "authorized": True, "revoked": False, "supported": ["read"],
                                 "required": ["read"]}]}

        def member(self, name):
            if name != "speed":
                raise KeyError(name)
            return dict(declared_member(name))

        def validate_member_value(self, name, value, *, purpose, quality):
            if value is None:
                raise ValueError(name)

    def session(self, **changes):
        arguments = {"provenance": {"speed": {"source_id": "front-left-adc",
                                              "clock": "virtual-monotonic",
                                              "epoch_origin": "run-start",
                                              "layer": "engineering.simulation.genesis_live"}},
                     "run_id": "run-9"}
        arguments.update(changes)
        return peer_session.PeerSession(self.Bundle(), self.Bundle.bundle_digest,
                                        self.Bundle.contract_digest, "central", "studio",
                                        ("speed",),
                                        lambda name, purpose, inputs: {"value": 72,
                                                                       "quality": "valid"},
                                        lease_ns=10, clock=lambda: 0, **arguments)

    def hello(self):
        return {"schema": peer_session.SCHEMA, "kind": "hello", "client": "studio",
                "provider": "central", "bundle_sha256": self.Bundle.bundle_digest,
                "contract_sha256": self.Bundle.contract_digest, "features": ["read"]}

    def read(self):
        return {"schema": peer_session.SCHEMA, "kind": "request", "member": "speed",
                "inputs": None}

    def exchange(self, session):
        return peer_session.exchange_local(session, [self.hello(), self.read()])

    def test_a_response_names_the_source_the_value_came_from(self):
        answer = self.exchange(self.session())["exchanges"][1]["response"]
        self.assertEqual(answer["provenance"]["source_id"], "front-left-adc")
        self.assertEqual(answer["provenance"]["clock"], "virtual-monotonic")
        self.assertEqual(answer["run_id"], "run-9")

    def test_an_undeclared_provenance_is_stated_and_not_omitted(self):
        answer = self.exchange(self.session(provenance=None, run_id=None))["exchanges"][1]["response"]
        self.assertEqual(answer["provenance"], {"state": "NOT_DECLARED"})
        self.assertEqual(answer["run_id"], "NOT_DECLARED")

    def test_the_contract_declaration_crosses_the_layer_with_the_value(self):
        record = declared_member("speed")
        answer = self.exchange(self.session())["exchanges"][1]["response"]
        self.assertEqual(answer["declaration"]["unit"], record["unit"])
        self.assertEqual(answer["declaration"]["meaning"], record["meaning"])
        self.assertEqual(answer["declaration"]["type"], record["type"])
        self.assertEqual(answer["declaration"]["basis"],
                         "ADMITTED_CANDIDATE_DECLARATION_NOT_AN_OBSERVATION")

    def test_a_provenance_row_missing_a_field_is_refused_at_construction(self):
        for field in ("source_id", "clock", "epoch_origin", "layer"):
            row = {"source_id": "s", "clock": "virtual-monotonic",
                   "epoch_origin": "run-start", "layer": "engineering.simulation.genesis_live"}
            row.pop(field)
            with self.assertRaises(ValueError, msg=field):
                self.session(provenance={"speed": row})

    def test_an_epoch_origin_that_is_not_declared_is_refused(self):
        row = {"source_id": "s", "clock": "c", "epoch_origin": "big-bang",
               "layer": "engineering.simulation.genesis_live"}
        with self.assertRaises(ValueError):
            self.session(provenance={"speed": row})

    def test_a_layer_that_is_not_a_module_name_is_refused(self):
        for layer in ("genesis live", "engineering", "Engineering.Simulation", ""):
            row = {"source_id": "s", "clock": "c", "epoch_origin": "run-start", "layer": layer}
            with self.assertRaises(ValueError, msg=layer):
                self.session(provenance={"speed": row})


# ----------------------------------------------------------------------------------------------
# Z-WP08 §11 -- the independent-comparison case. A Studio-side reader sees only the record.
# ----------------------------------------------------------------------------------------------
def studio_side_reader(serialized):
    """Stand in for the ZARC-Studio side. Consumes bytes and nothing else.

    Deliberately narrow: it opens the JSON, walks to the named fields and returns what it can render.
    It imports no ZARC module, so a field that only exists because a ZARC function happened to add it
    is invisible here -- which is the property the mandate's acceptance asks for.
    """
    record = json.loads(serialized)
    events = record["observation"]["events"]
    return {
        "renders": [{"label": f"{row['meaning']} ({row['unit']})",
                     "text": ("--" if row["value"] is None else str(row["value"])),
                     "quality": row["quality"], "sequence": row["sequence"],
                     "as_of": f"epoch {row['epoch']} on {row['clock']}",
                     "run": row["run_id"], "source": row["source_id"]} for row in events],
        "provenance": record["provenance"]["state"],
        "configuration_digest": record["configuration"]["contract_sha256"],
        "unprovable": [record["provenance"]["producer_authenticity"], record["acceptance"]],
    }


class CrossRepoComparisonTests(unittest.TestCase):
    """An observation identity the Studio side can compare without reading ZARC's code."""

    def test_exact_fixture_round_trip_through_json(self):
        record = project()
        text = json.dumps(record, sort_keys=True, allow_nan=False)
        rendered = studio_side_reader(text)
        self.assertEqual(json.loads(text), json.loads(json.dumps(json.loads(text), sort_keys=True)),
                         "the record is not stable under a JSON round trip")
        self.assertTrue(rendered["renders"])
        for row in rendered["renders"]:
            self.assertTrue(row["label"].endswith(" (1)"), row["label"])
            self.assertIn(row["text"], ("True", "False"))
            self.assertEqual(row["run"], "run-7")
            self.assertEqual(row["source"], "central-guest")

    def test_measured_values_and_quality_are_comparable_from_the_other_side(self):
        # Two independent projections of the same bytes must agree on every comparable field, and the
        # comparison is driven from the rendered view -- no ZARC object is inspected.
        first = studio_side_reader(json.dumps(project(), sort_keys=True))
        second = studio_side_reader(json.dumps(project(), sort_keys=True))
        self.assertEqual(first, second)
        quiet = studio_side_reader(json.dumps(
            project(raw=capture_bytes([({1: 0, 2: 0, 3: 0, 4: 0, 5: 0}, ())])), sort_keys=True))
        self.assertNotEqual([row["text"] for row in quiet["renders"]],
                            [row["text"] for row in first["renders"]])

    def test_a_different_provenance_state_is_visible_across_the_boundary(self):
        recorded = studio_side_reader(json.dumps(project(provenance="recorded"), sort_keys=True))
        synthetic = studio_side_reader(json.dumps(project(provenance="synthetic"), sort_keys=True))
        self.assertEqual((recorded["provenance"], synthetic["provenance"]),
                         ("recorded", "synthetic"))
        # Everything but the provenance axis is identical: the states are orthogonal to the values.
        self.assertEqual(recorded["renders"], synthetic["renders"])

    def test_the_other_side_cannot_read_a_conformance_or_authenticity_claim(self):
        rendered = studio_side_reader(json.dumps(project(), sort_keys=True))
        self.assertEqual(rendered["unprovable"], ["NOT_ESTABLISHED", "NOT RUN"])
        self.assertEqual(project()["acceptance"], "NOT RUN")

    def test_no_synthetic_value_is_reported_as_observed_hardware(self):
        text = json.dumps(project(provenance="synthetic"), sort_keys=True).lower()
        for phrase in ("observed on hardware", "measured on device", "real vehicle", "physical read"):
            self.assertNotIn(phrase, text)
        self.assertIn("not_independent_gpio_readback", text)


# ----------------------------------------------------------------------------------------------
# Successor pass: the per-zone rows are Studio-facing too, and an unattributed bundle pin is not an
# identity. Both were gaps in the envelope as first written; these cases are what keeps them shut.
# ----------------------------------------------------------------------------------------------
class ZoneRowIdentityTests(unittest.TestCase):
    """A zone row that reaches a panel with no run or source on it is the gap this route opened."""

    def test_every_zone_row_also_names_all_nine_attributes(self):
        record = project()
        zones = record["observation"]["zones"]
        self.assertTrue(zones, "the capture held no zones; the case would pass vacuously")
        self.assertGreater(len(zones), 5, "expected several zones across several rounds")
        for row in zones:
            for field in NINE:
                self.assertIn(field, row, f"zone {row['id']} row has no {field}")
                self.assertIsNotNone(row[field], f"zone {row['id']} row nulls {field}")

    def test_zone_rows_carry_the_envelopes_identity_rather_than_an_invented_one(self):
        record = project(run_id="run-77", source_id="central-guest-2")
        for row in record["observation"]["zones"]:
            self.assertEqual((row["run_id"], row["source_id"]), ("run-77", "central-guest-2"))
            self.assertNotEqual(row["run_id"], row["source_id"])
            # The zone's own id is a role within the capture, not a source identity, and must not be
            # allowed to stand in for one.
            self.assertNotEqual(row["id"], row["source_id"])

    def test_a_zone_row_says_out_loud_that_its_unit_is_not_a_contract_member(self):
        # The capture grammar yields a 0/1 button; the admitted contract declares no zone-button
        # member. Naming the unit without that marker would read as a contract-derived declaration.
        record = project()
        for row in record["observation"]["zones"]:
            self.assertEqual(row["declarative_basis"], "CAPTURE_CODEC_ONLY_NOT_A_CONTRACT_MEMBER")
            self.assertEqual(row["unit"], "1")

    def test_the_completeness_sweep_covers_zone_rows_and_not_only_events(self):
        # Regression pin for the exact defect. `member` is carried by every event and every refused row
        # and by no zone row, so widening the sweep to the zone list is what makes this refuse. Sweeping
        # only events + refused -- the code as first written -- passes this case unnoticed.
        original = capture_projection._NINE
        try:
            capture_projection._NINE = ("member",)
            with self.assertRaisesRegex(ValueError, "carries no member"):
                project()
        finally:
            capture_projection._NINE = original

    def test_the_real_sweep_is_not_vacuous_on_any_of_the_three_row_lists(self):
        # The other half of that pin: with the published nine, every list is checked and every row
        # holds, so the discriminator above refuses for a reason rather than for any reason.
        record = project()
        rows = (record["observation"]["events"] + record["observation"]["refused"]
                + record["observation"]["zones"])
        self.assertTrue(rows)
        self.assertEqual(list(capture_projection._NINE), list(NINE))
        for row in rows:
            self.assertFalse([f for f in NINE if row.get(f) is None])

    def test_a_zone_row_still_names_its_round_sequence_and_epoch(self):
        record = project(epoch=9)
        sequences = {row["sequence"] for row in record["observation"]["zones"]}
        self.assertEqual(sequences, {row["sequence"] for row in record["observation"]["events"]
                                     + record["observation"]["refused"]})
        for row in record["observation"]["zones"]:
            self.assertEqual(row["epoch"], 9)
            self.assertEqual(row["clock"], record["observation"]["clock"])


class BundleAttributionTests(unittest.TestCase):
    """A record that cannot name which bundle declared its unit is not an attributable record."""

    class UnpinnedBundle(WarningBundle):
        # WarningBundle sets the digest on the instance, so it has to be unset after construction or
        # the case would exercise a class attribute the projection never reads.
        def __init__(self, name="warning"):
            super().__init__(name)
            self.bundle_digest = None

    def test_a_bundle_without_a_digest_pin_is_refused(self):
        with self.assertRaisesRegex(ValueError, "no sha256 digest pin"):
            project(bundle=self.UnpinnedBundle())

    def test_a_malformed_bundle_digest_is_refused_in_the_same_shape_as_the_contract_pin(self):
        class Malformed(WarningBundle):
            def __init__(self, name="warning"):
                super().__init__(name)
                self.bundle_digest = "b" * 64

        with self.assertRaisesRegex(ValueError, "no sha256 digest pin"):
            project(bundle=Malformed())

    def test_the_published_bundle_pin_is_the_bundles_own_and_not_a_restatement(self):
        record = project()
        self.assertEqual(record["configuration"]["bundle_sha256"], WarningBundle().bundle_digest)
        self.assertEqual(record["configuration"]["contract_sha256"], "sha256:" + "c" * 64)

    def test_the_capture_digest_echoes_the_bytes_that_were_inspected(self):
        raw = capture_bytes([({1: 0, 2: 0, 3: 0, 4: 0, 5: 0}, ())])
        record = project(raw=raw, capture_sha256=_sha(raw))
        self.assertEqual(record["configuration"]["capture_sha256"], _sha(raw))
        self.assertEqual(record["provenance"]["capture_integrity"], "PINNED_SHA256_VERIFIED")


# ----------------------------------------------------------------------------------------------
# Successor pass: Z-WP08 section 9 -- a budget and a result in one report, still two quantities.
# ----------------------------------------------------------------------------------------------
class ResourceTimingReportTests(unittest.TestCase):
    """The report may state a verdict, but it may not make the two operands into one number."""

    class Bundle:
        bundle_digest = "sha256:" + "b" * 64

        def document(self):
            return contract_record()

    def report(self, measured_ns, **changes):
        arguments = {"member": "zoneHealth", "measured_ns": measured_ns,
                     "pair": time_units.measurement_pair, "run_id": "run-77",
                     "source_id": "central-guest", "clock": "virtual-monotonic", "epoch": 4,
                     "sequence": 11, "quality": "valid", "basis": "virtual"}
        arguments.update(changes)
        return boundary.resource_timing_report(self.Bundle(), arguments.pop("member"),
                                               arguments.pop("measured_ns"), **arguments)

    def test_the_declared_budget_and_the_measured_result_stay_two_objects(self):
        report = self.report(70_000_000)
        self.assertFalse(report["merged_into_one_quantity"])
        self.assertEqual(report["declared"]["deadline_ns"], report["measurement"]["declared"]["value_ns"])
        self.assertEqual(report["measurement"]["measured"]["value_ns"], 70_000_000)
        self.assertEqual(report["measurement"]["merge_permitted"], False)
        # A round trip must not be the moment the two collapse into one field.
        round_tripped = json.loads(json.dumps(report, sort_keys=True, allow_nan=False))
        self.assertEqual(round_tripped["declared"]["stage_terms_ns"],
                         report["declared"]["stage_terms_ns"])
        self.assertNotIn("value_ns", round_tripped)

    def test_the_deadline_is_the_pinned_records_own_number(self):
        # WP13: read from the vendored record by a parser that shares no code with the module.
        declared = [row for row in declared_timing_rows() if row["member"] == "zoneHealth"]
        self.assertEqual(len(declared), 1)
        report = self.report(1)
        self.assertEqual(report["declared"]["deadline_ns"], declared[0]["deadline_ns"])
        self.assertEqual(report["declared"]["stage_total_ns"], sum(declared[0]["stages_ns"]))

    def test_equality_between_result_and_budget_is_within(self):
        declared = next(row for row in declared_timing_rows() if row["member"] == "zoneHealth")
        self.assertEqual(self.report(declared["deadline_ns"])["verdict"], "WITHIN")

    def test_a_result_one_nanosecond_over_the_budget_is_over_and_relabels_nothing(self):
        declared = next(row for row in declared_timing_rows() if row["member"] == "zoneHealth")
        report = self.report(declared["deadline_ns"] + 1)
        self.assertEqual(report["verdict"], "OVER")
        self.assertEqual(report["declared"]["deadline_ns"], declared["deadline_ns"],
                         "an over-budget result must not move the deadline to accommodate it")

    def test_an_absent_measurement_is_not_comparable_and_never_a_pass(self):
        # The fail-closed half: no measurement must not read as a met budget.
        report = self.report(None)
        self.assertEqual(report["verdict"], "NOT_COMPARABLE")
        self.assertIsNone(report["measured_ns"])
        self.assertTrue(report["measured_absent_is_not_success"])
        self.assertIs(report["measurement"]["measured"]["absent"], True)
        self.assertNotEqual(report["verdict"], "WITHIN")

    def test_a_budget_nobody_declared_refuses_instead_of_reporting_an_empty_pass(self):
        with self.assertRaises(ValueError) as caught:
            self.report(1, member="noSuchMember")
        self.assertIn("NO_DECLARED_BUDGET", str(caught.exception.code))

    def test_a_result_measured_on_another_clock_domain_is_refused_not_reinterpreted(self):
        with self.assertRaises(ValueError) as caught:
            self.report(1, clock="guest-monotonic")
        self.assertIn("CROSS_CLOCK_COMPARISON_NOT_DOCUMENTED", str(caught.exception.code))

    def test_the_pairing_primitive_is_injected_because_this_layer_imports_no_simulation_module(self):
        for not_callable in (None, 7, "measurement_pair"):
            with self.subTest(pair=not_callable), self.assertRaises(ValueError) as caught:
                self.report(1, pair=not_callable)
            self.assertIn("PAIR_PRIMITIVE_REQUIRED", str(caught.exception.code))

    def test_a_pairing_primitive_that_permits_merging_is_rejected(self):
        def mergeable(**kwargs):
            row = time_units.measurement_pair(**kwargs)
            row["merge_permitted"] = True
            return row

        with self.assertRaises(ValueError) as caught:
            self.report(1, pair=mergeable)
        self.assertIn("PAIR_PERMITS_MERGE", str(caught.exception.code))

    def test_a_foreign_or_unparsable_pairing_result_is_not_reported_as_success(self):
        cases = {
            "foreign schema": lambda **kwargs: {"schema": "other/1", "merge_permitted": False,
                                                "verdict": "WITHIN"},
            "unknown verdict": lambda **kwargs: dict(time_units.measurement_pair(**kwargs),
                                                     verdict="PROBABLY_FINE"),
            "not a mapping": lambda **kwargs: "WITHIN",
        }
        for name, pair in cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError) as caught:
                self.report(1, pair=pair)
            self.assertIn("PAIR_", str(caught.exception.code))

    def test_the_report_states_its_own_cross_clock_limitation(self):
        blob = " ".join(self.report(1)["limitations"])
        self.assertIn("single declared clock", blob)
        self.assertIn(boundary.OA31_REMAINING, blob)
        self.assertFalse(self.report(1)["cross_clock_comparison"])
        self.assertEqual(self.report(1)["acceptance"], "NOT RUN")

    def test_no_synthetic_basis_becomes_a_hardware_claim_through_this_report(self):
        # `fixture` and `virtual` are synthetic substrates. The report must refuse to let either be read
        # as an observation on real hardware, and must have no token that means hardware at all.
        self.assertNotIn("hardware", time_units.BASES)
        for basis in ("virtual", "fixture"):
            report = self.report(1, basis=basis)
            self.assertEqual(report["measurement"]["hardware_inference"], "NOT_PERMITTED")
            self.assertEqual(report["measurement"]["measured"]["basis"], basis)

    def test_apply_timing_law_walks_every_row_the_admitted_bundle_declares(self):
        # The whole-section consumer: `assert_clock` on one row is not the same claim as a report over
        # the bundle, and it is the report a Studio resource panel would read.
        report = boundary.apply_timing_law(self.Bundle())
        rows = declared_timing_rows()
        self.assertEqual(report["rows"], len(rows))
        self.assertEqual(report["checked"], len(rows), "a row dropped silently would still report success")
        self.assertEqual(report["status"], boundary.ROWS_PRESENT)
        self.assertEqual(report["bounds_source"], boundary.BOUNDS_DERIVED)
        self.assertEqual(len(report["results"]), len(rows))
        self.assertEqual(report["clock_domains"]["declared_clocks"], ["virtual-monotonic"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        for result in report["results"]:
            self.assertEqual(result["verdict"], "WITHIN")
            self.assertFalse(result["totals_merged_into_operands"])
            self.assertEqual(result["comparison_basis"], "SINGLE_DECLARED_CLOCK")

    def test_a_bundle_declaring_nothing_reports_no_rows_rather_than_compliance(self):
        class Empty:
            bundle_digest = "sha256:" + "e" * 64

            def document(self):
                return {"timing": []}

        report = boundary.apply_timing_law(Empty())
        self.assertEqual(report["status"], boundary.NO_ROWS)
        self.assertEqual(report["checked"], 0)
        self.assertEqual(report["results"], [])


if __name__ == "__main__":
    unittest.main()
