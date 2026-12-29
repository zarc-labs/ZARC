# SPDX-License-Identifier: Apache-2.0
"""Executes ``edition6_data_projection.reverse_lookup``, the row the register tiers METADATA_PROJECTION.

Register rows ``E6I-S-VSS-INV`` and ``E6I-S-KUKSA-INV`` cite
``src/engineering/integration/oaif/edition6_data_projection.py:235 reverse_lookup`` as the
implementation that earns their tier. Before this module the symbol had zero call sites anywhere in
the repository outside the ledger text itself: ``tests/test_edition6_projection_identity.py`` exercises
the neighbouring ``project``, which shares the pin gate but not the inverse path, and no test ever
passed ``inverse=True`` to a bundle. So the tier rested on the register pointing at a function nobody
ran.

Every case here calls ``reverse_lookup``. The bundle is a real :class:`CandidateBundle` whose canonical
bytes are the vendored ``genesis-zonal.json`` the register names -- built directly rather than through
``CandidateEnvironment.admit``, so the pinned upstream verifier is NOT run here and no claim of
independent admission is made. What that buys: ``bundle.mapping(..., inverse=True)`` is the actual
admitted-bundle resolution path, including its ``INVERSE_REFUSED`` and ``MAPPING_UNRESOLVED`` limbs,
rather than a fixture's imitation of them.

One measured gap, found by this file and closed in the same change: the rows' ``semantics_claimed`` said
the reverse lookup "returns member, unit, meaning and the declared loss" and their
``required_preservation`` names ``declared_loss``, but ``reverse_lookup`` validated ``row["loss"]`` and
then dropped it. The lane that wrote the check deliberately did not settle it -- a test must not choose
between a document gaining a field and a register losing a word -- so the implementation now publishes
the loss it already proves, which is the arm that makes the register true without editing it. See
:meth:`HonestNonClaimTests.test_the_declared_loss_the_register_preserves_is_published`.

Nothing here weakens an existing check.
"""
import json
import pathlib
import unittest

from engineering.integration.oaif.edition6_candidate import CandidateBundle, CandidateRefusal
from engineering.integration.oaif.edition6_data_projection import (
    SPEED_TARGETS, OAIF_DIGEST, reverse_lookup,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]
GENESIS_PATH = ROOT / "src" / "engineering" / "integration" / "oaif" / "contract" / "edition6" / "genesis-zonal.json"
#: The words no metadata record may use, taken from the authority module's own refusal vocabulary.
AUTHORITY_WORDS = ("APPROVED", "AUTHORIZED", "GRANTED", "COMPLETE", "ELIGIBLE", "PASSED")


def genesis_document():
    return json.loads(GENESIS_PATH.read_text(encoding="utf-8"))


def genesis_bundle(**overrides):
    """The vendored record as canonical bytes: admitted shape, upstream verifier NOT RUN."""
    document = overrides.get("document") or genesis_document()
    return CandidateBundle(json.dumps(document, sort_keys=True).encode("utf-8"),
                           json.dumps(document["contract"], sort_keys=True).encode("utf-8"),
                           "sha256:" + "0" * 64)


def row_for(target, document=None):
    """The record row that supplies an edition: Vehicle.Speed, else the target's only row.

    The fallback exists so the non-speed refusal control takes its edition from the vendored record
    instead of a literal typed here.
    """
    document = document or genesis_document()
    rows = [r for r in document["mapping"] if r["target"] == target]
    speed = [r for r in rows if r["selector"] == "Vehicle.Speed"]
    if len(speed) == 1:
        return speed[0]
    if len(rows) == 1:
        return rows[0]
    raise AssertionError(f"the vendored record declares no usable {target!r} row to take an edition from")


def record(target="VSS", bundle=None, **kwargs):
    bundle = bundle or genesis_bundle()
    row = row_for(target, kwargs.pop("document", None))
    return bundle, reverse_lookup(bundle, kwargs.pop("pin", bundle.bundle_digest), target,
                                  kwargs.pop("edition", row["edition"]),
                                  kwargs.pop("selector", "Vehicle.Speed"))


class InverseLookupExecutionTests(unittest.TestCase):
    """The two inverse rows the register claims actually resolve on this host."""

    def test_vss_inverse_resolves_the_admitted_row(self):
        bundle, result = record("VSS")
        self.assertEqual(result["schema"], "zarc.oaif6-reverse-metadata/1",
                         "the document is not the metadata schema the row cites")
        self.assertEqual((result["target"], result["edition"], result["selector"]),
                         ("VSS", SPEED_TARGETS["VSS"], "Vehicle.Speed"),
                         "the lookup answered for a different identity than the register pins")
        self.assertEqual((result["member"], result["unit"], result["meaning"]),
                         ("speed", "km/h", "vehicle-ground-speed"),
                         "the inverse metadata does not match the admitted VSS row")
        self.assertEqual(result["bundle_sha256"], bundle.bundle_digest,
                         "the record names a bundle digest that is not the one consulted")

    def test_kuksa_inverse_resolves_the_admitted_row(self):
        bundle, result = record("KUKSA")
        self.assertEqual(result["edition"], SPEED_TARGETS["KUKSA"],
                         "the KUKSA edition is not the one the module pins")
        self.assertEqual((result["member"], result["unit"], result["meaning"]),
                         ("speed", "km/h", "vehicle-ground-speed"),
                         "the KUKSA mirror row resolves to different metadata than VSS")

    def test_the_pinned_editions_and_the_record_agree(self):
        for target in SPEED_TARGETS:
            with self.subTest(target=target):
                self.assertEqual(row_for(target)["edition"], SPEED_TARGETS[target],
                                 f"SPEED_TARGETS[{target!r}] drifted from the vendored record row")

    def test_the_inverse_resolution_is_the_bundles_inverse_path_not_a_forward_row(self):
        for target in ("VSS", "KUKSA"):
            bundle = genesis_bundle()
            row = bundle.mapping(target, SPEED_TARGETS[target], "Vehicle.Speed", inverse=True)
            _, result = record(target)
            self.assertEqual(row["direction"], "inverse",
                             "mapping(inverse=True) did not mark the row: the tier would be a forward lookup")
            self.assertEqual((result["member"], result["unit"], result["meaning"]),
                             (row["member"], row["unit"], row["meaning"]),
                             "the published metadata is not the inverse row the bundle resolved")

    def test_the_request_never_produces_a_write_or_a_value(self):
        _, result = record("VSS")
        self.assertEqual(set(result), {"schema", "bundle_sha256", "target", "edition", "selector",
                                       "member", "unit", "meaning", "declared_loss",
                                       "write_authority", "acceptance"},
                         f"the inverse document grew fields: {sorted(result)}")
        self.assertNotIn("value", result, "a metadata lookup published a value it never observed")
        self.assertEqual(result["write_authority"], "NONE",
                         "the lookup claims authority over the target, which its own docstring forbids")
        self.assertEqual(result["acceptance"], "NOT RUN",
                         "an executed metadata lookup would be reading as an accepted conformance result")

    def test_no_field_of_the_record_borrows_an_authority_word(self):
        _, result = record("KUKSA")
        blob = json.dumps(result).upper()
        for word in AUTHORITY_WORDS:
            self.assertNotIn(word, blob, f"the inverse record contains the authority word {word!r}")


class HonestNonClaimTests(unittest.TestCase):
    """The two hedges that exist are pinned; the one the register claims does not exist."""

    def test_the_declared_loss_the_register_preserves_is_published(self):
        """The preserved field has to be in the document, not merely proven and discarded.

        This case was written as `assertNotIn("declared_loss", ...)` to pin a measured gap. The gap is
        closed in the implementation now, so the assertion is inverted rather than dropped: it compares
        the published value against the vendored row, so a code path that stops carrying the loss -- or
        starts carrying one the row does not declare -- goes red here.
        """
        _, result = record("VSS")
        bundle = genesis_bundle()
        row = bundle.mapping("VSS", SPEED_TARGETS["VSS"], "Vehicle.Speed", inverse=True)
        self.assertEqual(row["loss"], ["authorization"],
                         "the vendored row no longer declares the authorization loss the gate expects")
        self.assertEqual(result["declared_loss"], row["loss"],
                         "E6I-S-VSS-INV lists declared_loss under required_preservation, so the "
                         "document it backs must carry the row's own value")
        self.assertEqual(result["declared_loss"], ["authorization"])
        # The implementation copies the list, but no assertion here can prove it: `CandidateBundle
        # .document()` re-parses its canonical bytes on every call (edition6_candidate.py:541), so the
        # row this test resolves and the row reverse_lookup resolves are already distinct objects. An
        # `is not` check would pass with or without the copy, which is decoration, so it is not written.

    def test_the_record_carries_no_contract_digest_and_no_identity_block(self):
        _, result = record("KUKSA")
        self.assertNotIn("contract_sha256", result,
                         "the inverse document would be asserting a contract identity the function never reads")
        self.assertNotIn("identity", result,
                         "a metadata lookup cannot carry a Z-WP08 observation identity; project()'s "
                         "identity block must not be echoed here as if it were provenance")


class InverseLookupRefusalTests(unittest.TestCase):
    """Each control names the gate that refused, and which argument the refusal put in the message."""

    def refuse(self, expected, **kwargs):
        with self.assertRaises(ValueError) as caught:
            record(**kwargs)
        self.assertIn(expected, str(caught.exception),
                      f"refused with {str(caught.exception)!r}, not the {expected!r} gate this case claims")
        return str(caught.exception)

    def test_wrong_pin_is_refused_before_the_bundle_is_consulted(self):
        bundle = genesis_bundle()
        message = self.refuse("bundle identity mismatch", pin="sha256:" + "9" * 64, bundle=bundle)
        self.assertIn("bundle.digest", message, "the refusal hides the digest it actually saw")

    def test_an_unprefixed_digest_is_not_a_bundle_identity(self):
        self.refuse("bundle identity mismatch", pin="1" * 64)

    def test_a_target_outside_the_admitted_inverse_set_is_refused(self):
        message = self.refuse("inverse lookup unsupported", target="uProtocol")
        self.assertIn("'uProtocol'", message, "the refusal does not name the target it rejected")

    def test_a_stale_edition_is_refused(self):
        message = self.refuse("inverse lookup unsupported", target="VSS", edition="3.9")
        self.assertIn("'3.9'", message, "the refusal does not name the stale edition it rejected")

    def test_a_selector_that_is_not_the_admitted_one_is_refused(self):
        message = self.refuse("inverse lookup unsupported", selector="Vehicle.RoadSpeed")
        self.assertIn("'Vehicle.RoadSpeed'", message, "the refusal does not name the selector it rejected")

    def test_a_target_with_no_inverse_row_is_refused_by_the_bundle(self):
        document = genesis_document()
        document["mapping"] = [r for r in document["mapping"] if r["target"] != "KUKSA"]
        message = self.refuse("MAPPING_UNRESOLVED", target="KUKSA", bundle=genesis_bundle(document=document))
        self.assertIn("0 rows match", message, f"the candidate resolver did not report an empty row set: {message!r}")

    def test_inverse_resolution_of_a_forward_only_target_refuses_at_the_bundles_gate(self):
        # The bundle refuses an inverse lookup for a target it does not list, independently of the
        # projection function's own scope gate; both limbs must hold for the tier to mean anything.
        bundle = genesis_bundle()
        with self.assertRaises(CandidateRefusal) as caught:
            bundle.mapping("uProtocol", "1.0", "//example/1/1/8001", inverse=True)
        self.assertEqual(caught.exception.code, "INVERSE_REFUSED")

    def mutate_row(self, key, value):
        def build():
            document = genesis_document()
            for row in document["mapping"]:
                if row["target"] == "VSS" and row["selector"] == "Vehicle.Speed":
                    row[key] = value
            return genesis_bundle(document=document)
        return build

    def test_an_inverse_row_naming_another_member_is_refused(self):
        self.refuse("unrecognized inverse metadata", bundle=self.mutate_row("member", "wheelSpeed")())

    def test_an_inverse_row_with_another_unit_is_refused(self):
        self.refuse("unrecognized inverse metadata", bundle=self.mutate_row("unit", "m/s")())

    def test_an_inverse_row_with_another_meaning_is_refused(self):
        self.refuse("unrecognized inverse metadata", bundle=self.mutate_row("meaning", "wheel-angular-speed")())

    def test_an_inverse_row_that_drops_the_authorization_loss_is_refused(self):
        self.refuse("unrecognized inverse metadata", bundle=self.mutate_row("loss", [])())

    def test_a_mutated_row_that_still_says_speed_is_not_mistaken_for_a_pass(self):
        # Positive control on the four above: the identical bundle whose row is untouched must resolve,
        # so those refusals cannot be an always-refusing gate read as a discriminator.
        untouched, mutated = self.mutate_row("member", "speed")(), self.mutate_row("member", "wheelSpeed")()
        self.assertEqual(reverse_lookup(untouched, untouched.bundle_digest, "VSS",
                                        SPEED_TARGETS["VSS"], "Vehicle.Speed")["member"], "speed")
        with self.assertRaises(ValueError):
            reverse_lookup(mutated, mutated.bundle_digest, "VSS", SPEED_TARGETS["VSS"], "Vehicle.Speed")

    def test_the_pin_pattern_is_a_digest_pattern(self):
        self.assertTrue(OAIF_DIGEST.fullmatch("sha256:" + "a" * 64))
        self.assertIsNone(OAIF_DIGEST.fullmatch("sha256:" + "a" * 63))


if __name__ == "__main__":
    unittest.main()
