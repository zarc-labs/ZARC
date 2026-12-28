# SPDX-License-Identifier: Apache-2.0
"""Z-WP08 §7/§9: a projection either says what it observed or says that nobody declared it.

The load-bearing case here is not the shape of a complete record, it is the one in
:class:`SyntheticCannotOccupyObservedSlotTests`: **a value authored as input must not be able to take a
slot reserved for an observation of a target.** Prose about that rule is worth nothing at 3 a.m. when a
panel is rendering a number; a refusal is. So the guard is asserted directly, in both directions -- a
synthetic record naming a target is refused, and a non-synthetic record hiding behind the synthetic
"nothing observed" token is refused too. A one-way guard is evadable by simply passing the token with
``live``.

Where an expected string appears, it is read out of the pinned candidate contract record the repository
vendors (``contract/edition6/genesis-zonal.json``) at test time, by a plain ``json.load`` that shares no
code with the module under test. That is WP13: the projection cannot satisfy an expectation it wrote.

Nothing executes here. These cases are authored and unrun; hosted CI runs them.
"""
import json
import pathlib
import unittest

from engineering.integration.oaif import edition6_data_projection as dp

ROOT = pathlib.Path(__file__).resolve().parents[1]
GENESIS_RECORD = (ROOT / "src" / "engineering" / "integration" / "oaif" / "contract"
                  / "edition6" / "genesis-zonal.json")

#: The uProtocol selector and edition the pinned Genesis record declares for the warning event. Read,
#: not typed: an implementation that drifted from the record should fail here rather than agree with a
#: literal in this file.
def pinned_row(target="uProtocol"):
    for row in json.loads(GENESIS_RECORD.read_text(encoding="utf-8"))["mapping"]:
        if row.get("target") == target:
            return row
    raise AssertionError(f"the vendored Genesis record declares no {target!r} mapping row")


def pinned_member(name):
    for member in json.loads(GENESIS_RECORD.read_text(encoding="utf-8"))["contract"]["members"]:
        if member["name"] == name:
            return member
    raise AssertionError(f"the vendored Genesis record declares no member {name!r}")


class StubBundle:
    """Duck-types the four things ``project`` reads, all of it from the pinned record.

    Deliberately not ``CandidateEnvironment``: the point is to exercise the projection's identity rules,
    and a real admission would test the admission layer that another lane owns.
    """

    def __init__(self):
        self.bundle_digest = "sha256:" + "b" * 64
        self.contract_digest = "sha256:" + "c" * 64

    def mapping(self, target, edition, selector):
        row = pinned_row(target)
        if (row["edition"] != edition or row["selector"] != selector):
            raise ValueError("stub mapping scope")
        return dict(row)

    def member(self, name):
        return dict(pinned_member(name))

    def encode_scalar(self, name, value, *, purpose, quality):
        assert name == "warning" and purpose == "payload" and quality == "valid"
        return bytes([int(value)])


def stamp(**changes):
    base = {"source": "central-guest", "epoch": "7", "sequence": "12",
            "timestamp_ns": "9223372036854775807", "clock": "virtual-monotonic"}
    return {**base, **changes}


def reading(value=True, **changes):
    # `**changes` must reach the returned dict: every mutation-driven negative control below hands
    # this helper the field it is tampering with, and a helper that drops it turns each of those
    # controls into a call on a pristine reading.
    return {"value": value, "quality": "valid", "source_stamp": stamp(),
            "acknowledged_losses": list(pinned_row()["loss"]), **changes}


def run_project(**changes):
    identity = changes.pop("identity", None)
    bundle = StubBundle()
    row = pinned_row()
    arguments = {"reading": changes.pop("reading", reading())}
    arguments.update(changes)
    return dp.project(bundle, bundle.bundle_digest, "uProtocol", row["edition"], row["selector"],
                      arguments["reading"], **({"identity": identity} if identity is not None else {}))


GOOD_IDENTITY = {"run_id": "run-77", "provenance": "recorded",
                 "source_layer": "engineering.integration.oaif.edition6_data_projection",
                 "observed_on": "central-guest"}


class UndeclaredIdentityTests(unittest.TestCase):
    """An absent declaration must read as an unmet obligation, not as not applicable."""

    def test_a_projection_without_an_identity_still_prints_the_key(self):
        record = run_project()
        self.assertIn("identity", record, "an omitted key is read as 'no provenance was needed'")
        self.assertEqual(record["identity"]["state"], dp.NOT_DECLARED)

    def test_the_undeclared_block_names_every_attribute_it_is_missing(self):
        block = run_project()["identity"]
        self.assertEqual(block["attributes_missing"], list(dp.NINE))
        self.assertEqual(len(block["attributes_missing"]), 9)

    def test_an_undeclared_record_can_never_be_read_as_hardware(self):
        self.assertEqual(run_project()["identity"]["hardware_inference"], "NOT_PERMITTED")

    def test_the_undeclared_and_declared_shapes_are_distinguishable(self):
        declared = run_project(identity=GOOD_IDENTITY)["identity"]
        self.assertNotEqual(declared["state"], dp.NOT_DECLARED)
        self.assertNotIn("attributes_missing", declared)


class ObservationIdentityTests(unittest.TestCase):
    """Z-WP08 §7: nine named attributes on the record that crosses to Studio."""

    def test_all_nine_attributes_are_present_and_non_null(self):
        block = run_project(identity=GOOD_IDENTITY)["identity"]
        for field in dp.NINE:
            self.assertIn(field, block, f"identity has no {field}")
            self.assertIsNotNone(block[field], f"identity nulls {field}")

    def test_unit_and_meaning_are_the_pinned_declaration_and_not_an_invention(self):
        member, row = pinned_member("warning"), pinned_row()
        block = run_project(identity=GOOD_IDENTITY)["identity"]
        self.assertEqual((block["unit"], block["meaning"]), (member["unit"], member["meaning"]))
        self.assertEqual((block["unit"], block["meaning"]), (row["unit"], row["meaning"]))

    def test_the_identity_agrees_with_the_projection_row_it_describes(self):
        record = run_project(identity=GOOD_IDENTITY)
        self.assertEqual(record["identity"]["unit"], record["unit"])
        self.assertEqual(record["identity"]["meaning"], record["meaning"])
        self.assertEqual(record["identity"]["source_id"], record["source_stamp"]["source"])

    def test_sequence_and_timestamp_survive_as_exact_integers(self):
        # The stamp grammar is a decimal *string* up to int64; the identity must publish an integer, and
        # a value at the top of that range must not be rounded on the way through.
        #
        # The sequence is one past 2**53, not equal to it: `assertGreater(..., 2**53)` below is the
        # load-bearing half of this case -- a value that passes through a float64 comes back as
        # 9007199254740992, exactly the boundary, so a literal AT 2**53 cannot tell an exact integer
        # read from a rounded one. The prior vector was `9007199254740992`, which is 2**53 itself, so
        # the two assertions could not both hold and the case could not pass as written.
        big = stamp(sequence="9007199254740993", timestamp_ns="9223372036854775807")
        record = run_project(identity=GOOD_IDENTITY, reading=reading(True, source_stamp=big))
        block = record["identity"]
        self.assertIs(type(block["sequence"]), int)
        self.assertEqual(block["sequence"], 9007199254740993)
        self.assertGreater(block["sequence"], 2**53, "must stay exact past the JSON safe-integer limit")
        self.assertTrue(block["sequence_held_as_exact_integer"])
        # The other half of the case's name: the int64 timestamp must not be quietly rounded away on
        # the way into the published record either.
        self.assertEqual(record["source_stamp"]["timestamp_ns"], "9223372036854775807")
        self.assertEqual(int(record["source_stamp"]["timestamp_ns"]), 2**63 - 1)

    def test_run_and_source_are_two_different_things(self):
        same = dict(GOOD_IDENTITY, run_id="central-guest")
        with self.assertRaisesRegex(ValueError, "a run is not a source"):
            run_project(identity=same)


class SyntheticCannotOccupyObservedSlotTests(unittest.TestCase):
    """The guard the mandate asks for structurally rather than in prose."""

    def test_a_synthetic_value_may_not_name_a_target_it_was_observed_on(self):
        bad = dict(GOOD_IDENTITY, provenance="synthetic", observed_on="central-guest")
        with self.assertRaisesRegex(ValueError, "authored in a test names no target"):
            run_project(identity=bad)

    def test_a_synthetic_record_reports_the_no_target_token_and_forbids_hardware_inference(self):
        block = run_project(identity=dict(GOOD_IDENTITY, provenance="synthetic",
                                          observed_on=dp.NO_OBSERVED_TARGET))["identity"]
        self.assertEqual(block["observed_on"], dp.NO_OBSERVED_TARGET)
        self.assertEqual(block["hardware_inference"], "NOT_PERMITTED")
        self.assertEqual(block["observation_axis"], "SYNTHETIC_INPUT_NOT_AN_OBSERVED_TARGET_VALUE")

    def test_the_no_target_token_cannot_be_borrowed_by_a_non_synthetic_record(self):
        # One-way guards are evadable: pass the synthetic excuse alongside `live` and a value with no
        # stated target walks out looking recorded. This branch closes that.
        for state in ("live", "recorded"):
            bad = dict(GOOD_IDENTITY, provenance=state, observed_on=dp.NO_OBSERVED_TARGET)
            with self.subTest(state=state), self.assertRaisesRegex(ValueError, "only a"):
                run_project(identity=bad)

    def test_unavailability_is_a_quality_and_not_a_record_provenance(self):
        with self.assertRaisesRegex(ValueError, "cannot be projected"):
            run_project(identity=dict(GOOD_IDENTITY, provenance="unavailable"))

    def test_the_other_provenance_vocabularies_in_the_repository_are_not_accepted(self):
        # simulation/typed_observation.py ORIGINS is a different profile's closed set. Accepting one of
        # its tokens here would silently equate two vocabularies the mandate keeps apart.
        for token in ("runtime", "simulated", "fixture", "demo", "REAL", "live-ish", ""):
            with self.subTest(token=token), self.assertRaisesRegex(ValueError, "unknown provenance"):
                run_project(identity=dict(GOOD_IDENTITY, provenance=token))


class IdentityShapeTests(unittest.TestCase):
    """An identity is a declaration with a grammar, not a free-text excuse."""

    def test_extra_or_missing_identity_keys_are_refused(self):
        complete = set(GOOD_IDENTITY)
        cases = {
            "empty": {},
            "missing one": {k: v for k, v in GOOD_IDENTITY.items() if k != "observed_on"},
            "extra key": dict(GOOD_IDENTITY, quality="valid"),
            "wrong names": {"run": "run-77", "provenance": "recorded",
                            "source_layer": "a.b", "observed_on": "t"},
        }
        for name, identity in cases.items():
            self.assertNotEqual(set(identity), complete, f"{name} is not actually malformed")
            with self.subTest(case=name), self.assertRaisesRegex(ValueError, "identity keys"):
                run_project(identity=identity)

    def test_a_well_formed_identity_is_not_collaterally_refused(self):
        # Positive control on the case above: if the key gate fired on everything, the negative
        # assertions would pass for the wrong reason.
        block = run_project(identity=GOOD_IDENTITY)["identity"]
        self.assertEqual(block["state"], "recorded")

    def test_a_source_layer_must_be_a_module_name_not_a_sentence(self):
        for layer in ("the central guest", "Engineering.Simulation", "x", ""):
            with self.subTest(layer=layer), self.assertRaisesRegex(ValueError, "source_layer"):
                run_project(identity=dict(GOOD_IDENTITY, source_layer=layer))

    def test_a_valid_run_identifier_is_required_and_free_text_is_not(self):
        for run_id in ("-lead", "run 7", "x" * 90, 7, None, True):
            with self.subTest(run_id=run_id), self.assertRaisesRegex(ValueError, "run_id"):
                run_project(identity=dict(GOOD_IDENTITY, run_id=run_id))

    def test_the_identity_block_is_json_serialisable_and_lossless(self):
        record = run_project(identity=GOOD_IDENTITY)
        round_tripped = json.loads(json.dumps(record["identity"], sort_keys=True, allow_nan=False))
        self.assertEqual(round_tripped, record["identity"])
        self.assertEqual(record["acceptance"], "NOT RUN")


class ExistingGatesUntouchedTests(unittest.TestCase):
    """Nothing was widened to let the new field through."""

    def test_source_stamp_still_demands_exactly_its_five_keys(self):
        for extra in ({"run_id": "run-77"}, {"provenance": "recorded"}):
            with self.subTest(extra=sorted(extra)), self.assertRaisesRegex(ValueError, "explicit"):
                dp.source_stamp({**stamp(), **extra})

    def test_a_non_valid_quality_reading_is_still_refused_before_any_identity_is_built(self):
        with self.assertRaisesRegex(ValueError, "stale, invalid or unavailable"):
            run_project(identity=GOOD_IDENTITY, reading=reading(True, quality="stale"))

    def test_the_projection_still_refuses_an_unpinned_bundle(self):
        bundle = StubBundle()
        with self.assertRaisesRegex(ValueError, "bundle identity mismatch"):
            dp.project(bundle, "sha256:" + "9" * 64, "uProtocol", pinned_row()["edition"],
                       pinned_row()["selector"], reading())


if __name__ == "__main__":
    unittest.main()
