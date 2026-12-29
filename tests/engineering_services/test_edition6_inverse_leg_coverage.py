# SPDX-License-Identifier: Apache-2.0
"""Executes the Edition 6 inverse leg against the forward leg it is supposed to invert.

The interop ledger tiers ``E6I-S-VSS-INV``, ``E6I-S-KUKSA-INV`` and ``E6I-S-INVERSE-REFUSAL`` at
``METADATA_PROJECTION``. Before this file, each existing suite exercised one leg only:
``test_edition6_reverse_lookup.py`` calls ``reverse_lookup`` and ``test_edition6_projection_identity.py``
calls ``project``. The pairing claim here was measured, not assumed: every tracked ``tests/**/*.py`` at
``origin/main`` was walked with AST -- so a name inside a string or comment does not count as a call -- and
**no file called both**. The single file with a ``reverse_lookup`` call is not among those with a ``project``
call, and the only textual ``project(`` inside it is prose in an assertion message at
``tests/test_edition6_reverse_lookup.py:170``. So nothing pinned the property that actually matters to a
consumer: that the leg used to write back resolves the same row the value was read out of, and that running
the inverse leg after a successful projection does not hand it authority.

Scope, stated so no reader over-credits it: every case runs ZARC's own projection functions over the
Edition 6 record this repository vendors. No VSS, KUKSA, uProtocol or SOME/IP implementation is contacted,
no bytes cross a socket, ``acceptance`` stays ``NOT RUN`` in the returned records, and no tier is claimed,
asserted or moved.
"""
import json
import pathlib
import unittest

from engineering.integration.oaif.edition6_candidate import CandidateBundle, CandidateRefusal
from engineering.integration.oaif.edition6_data_projection import (
    SPEED_TARGETS, project, reverse_lookup,
)

ROOT = pathlib.Path(__file__).resolve().parents[2]
GENESIS_PATH = (ROOT / "src" / "engineering" / "integration" / "oaif" / "contract"
                / "edition6" / "genesis-zonal.json")

#: The four fields a projection and its inverse must never disagree about, in the order asserted below.
SHARED_IDENTITY = (("source_member", "member", "member"), ("unit", "unit", "unit"),
                   ("meaning", "meaning", "meaning"), ("declared_loss", "declared_loss", "loss"))


def document(**overrides):
    doc = json.loads(GENESIS_PATH.read_text(encoding="utf-8-sig"))
    for row in doc["mapping"]:
        for key, value in overrides.items():
            if key == "unit_for" and row["target"] == value[0]:
                row["unit"] = value[1]
            elif key == "loss_for" and row["target"] == value[0]:
                row["loss"] = value[1]
    return doc


def bundle(**overrides):
    doc = document(**overrides)
    return CandidateBundle(json.dumps(doc, sort_keys=True).encode("utf-8"),
                           json.dumps(doc["contract"], sort_keys=True).encode("utf-8"),
                           "sha256:" + "0" * 64)


def mapping_row(doc, target, selector):
    matches = [r for r in doc["mapping"] if r["target"] == target and r["selector"] == selector]
    assert len(matches) == 1, f"the vendored record must declare exactly one {target}/{selector} row"
    return matches[0]


def stamp():
    return {"source": "central-guest", "epoch": "7", "sequence": "12",
            "timestamp_ns": "9223372036854775807", "clock": "virtual-monotonic"}


class ForwardInverseCoherenceTests(unittest.TestCase):
    """ZARC row E6I-S-VSS-INV / E6I-S-KUKSA-INV: the inverse resolves the row the forward leg wrote."""

    def test_the_inverse_leg_names_the_same_row_the_forward_leg_projected(self):
        for target, edition in sorted(SPEED_TARGETS.items()):
            with self.subTest(target=target):
                b = bundle()
                row = mapping_row(b.document(), target, "Vehicle.Speed")
                forward = project(b, b.bundle_digest, target, edition, "Vehicle.Speed",
                                  {"value": 42.0, "quality": "valid", "source_stamp": stamp(),
                                   "acknowledged_losses": list(row["loss"])})
                inverse = reverse_lookup(b, b.bundle_digest, target, edition, "Vehicle.Speed")
                for f_key, i_key, r_key in SHARED_IDENTITY:
                    self.assertEqual(
                        forward[f_key], inverse[i_key],
                        "E6I-S-VSS-INV / E6I-S-KUKSA-INV: the inverse leg names "
                        f"{inverse[i_key]!r} where the forward leg just reported {forward[f_key]!r} for "
                        f"{target}; a consumer writing back would land on a different obligation")
                    self.assertEqual(forward[f_key], row[r_key],
                                     f"E6I-S-VSS-INV: {target} forward leg reports {forward[f_key]!r} for "
                                     f"{f_key} where the admitted record row says {row[r_key]!r}")

    def test_a_value_crosses_the_forward_leg_and_no_value_crosses_the_inverse_leg(self):
        b = bundle()
        row = mapping_row(b.document(), "VSS", "Vehicle.Speed")
        forward = project(b, b.bundle_digest, "VSS", SPEED_TARGETS["VSS"], "Vehicle.Speed",
                          {"value": 42.0, "quality": "valid", "source_stamp": stamp(),
                           "acknowledged_losses": list(row["loss"])})
        inverse = reverse_lookup(b, b.bundle_digest, "VSS", SPEED_TARGETS["VSS"], "Vehicle.Speed")
        self.assertEqual(forward["data"]["value"], 42.0,
                         "E6I-S-VSS-INV: the forward leg is supposed to carry the reading")
        self.assertNotIn("data", inverse,
                         "E6I-S-VSS-INV: the inverse leg carries an observed value, so it is no longer a "
                         "metadata lookup")
        self.assertNotIn("value", inverse,
                         "E6I-S-KUKSA-INV: a value in the inverse record would be an unobserved reading")

    def test_the_inverse_leg_still_carries_no_write_authority_after_a_projection(self):
        b = bundle()
        row = mapping_row(b.document(), "KUKSA", "Vehicle.Speed")
        project(b, b.bundle_digest, "KUKSA", SPEED_TARGETS["KUKSA"], "Vehicle.Speed",
                {"value": 11.5, "quality": "valid", "source_stamp": stamp(),
                 "acknowledged_losses": list(row["loss"])})
        inverse = reverse_lookup(b, b.bundle_digest, "KUKSA", SPEED_TARGETS["KUKSA"], "Vehicle.Speed")
        self.assertEqual(inverse["write_authority"], "NONE",
                         "E6I-S-KUKSA-INV: reading a value forward then looking it up inverse granted the "
                         "inverse leg write authority")
        self.assertEqual(inverse["acceptance"], "NOT RUN",
                         "E6I-S-KUKSA-INV: the inverse leg reports acceptance, which no metadata lookup earns")


class InverseLegCoverageCeilingTests(unittest.TestCase):
    """ZARC row E6I-S-INVERSE-REFUSAL: exactly two of the eight declared rows have an inverse leg.

    Two guards exist for this and they are not the same one. ``reverse_lookup`` refuses first, at
    ``edition6_data_projection.py:241``, with a ``ValueError`` reading ``inverse lookup unsupported``.
    ``reverse_lookup`` does call the ledger's own guard -- ``CandidateBundle.mapping(..., inverse=True)``
    at ``edition6_candidate.py:619``, token ``INVERSE_REFUSED``, reached from
    ``edition6_data_projection.py:243`` -- but that refusal is unobservable through it, because the scope
    check at :241 rejects exactly the row set the record guard rejects. So ``INVERSE_REFUSED`` can only be
    seen by calling ``mapping`` directly. That direct refusal is already pinned for one target by
    ``tests/test_edition6_reverse_lookup.py:210``, so this class adds what nothing pinned: the ceiling
    enumerated over all eight declared rows, and the ledger-symbol refusal beside a positive control in the
    same test, where a broken call cannot pass it.
    """

    def test_only_the_two_speed_rows_resolve_an_inverse_and_the_rest_refuse(self):
        b = bundle()
        doc = b.document()
        supported, refused = [], []
        for row in doc["mapping"]:
            try:
                reverse_lookup(b, b.bundle_digest, row["target"], row["edition"], row["selector"])
                supported.append((row["target"], row["selector"]))
            except (CandidateRefusal, ValueError) as error:
                self.assertIn("inverse lookup unsupported", str(error),
                              f"E6I-S-INVERSE-REFUSAL: {row['target']} failed the inverse leg for a reason "
                              f"other than refusal, which is a different defect: {str(error)[:120]}")
                refused.append((row["target"], row["selector"]))
        self.assertEqual(sorted(supported), [("KUKSA", "Vehicle.Speed"), ("VSS", "Vehicle.Speed")],
                         "E6I-S-INVERSE-REFUSAL: the inverse leg resolved a row outside the two speed rows")
        self.assertEqual(len(refused), len(doc["mapping"]) - 2,
                         "E6I-S-INVERSE-REFUSAL: the refusal half stopped covering the rows it refused")

    def test_the_record_level_guard_the_ledger_cites_does_fire(self):
        b = bundle()
        row = mapping_row(b.document(), "uProtocol", "//example/1/1/8001")
        with self.assertRaises(CandidateRefusal) as caught:
            b.mapping(row["target"], row["edition"], row["selector"], inverse=True)
        self.assertIn("INVERSE_REFUSED", str(caught.exception),
                      "E6I-S-INVERSE-REFUSAL: edition6_candidate.mapping(inverse=True) is the implementation "
                      "this row names, and it no longer refuses an unsupported target")
        positive = b.mapping("VSS", SPEED_TARGETS["VSS"], "Vehicle.Speed", inverse=True)
        self.assertEqual(positive["direction"], "inverse",
                         "positive control: the record guard admits the VSS speed row, so the refusal above "
                         "is about the target and not a broken call")

    def test_uprotocol_projects_forward_but_has_no_inverse_leg(self):
        b = bundle()
        row = mapping_row(b.document(), "uProtocol", "//example/1/1/8001")
        forward = project(b, b.bundle_digest, "uProtocol", row["edition"], row["selector"],
                          {"value": True, "quality": "valid", "source_stamp": stamp(),
                           "acknowledged_losses": list(row["loss"])})
        self.assertEqual(forward["source_member"], "warning",
                         "E6I-S-INVERSE-REFUSAL: the uProtocol forward leg stopped projecting the warning event")
        with self.assertRaises(ValueError) as caught:
            reverse_lookup(b, b.bundle_digest, "uProtocol", row["edition"], row["selector"])
        self.assertIn("inverse lookup unsupported", str(caught.exception),
                      "E6I-S-INVERSE-REFUSAL: an unsupported target must be refused outright, never served "
                      "by the nearest supported inverse")


class RecordTamperingTests(unittest.TestCase):
    """Both legs re-derive identity from the admitted row, so a tampered record fails on both sides."""

    def test_a_foreign_unit_on_the_record_row_is_refused_by_both_legs(self):
        row = mapping_row(document(), "VSS", "Vehicle.Speed")
        b = bundle(unit_for=("VSS", "mph"))
        with self.assertRaises((CandidateRefusal, ValueError)) as forward:
            project(b, b.bundle_digest, "VSS", SPEED_TARGETS["VSS"], "Vehicle.Speed",
                    {"value": 42.0, "quality": "valid", "source_stamp": stamp(),
                     "acknowledged_losses": list(row["loss"])})
        with self.assertRaises((CandidateRefusal, ValueError)) as inverse:
            reverse_lookup(b, b.bundle_digest, "VSS", SPEED_TARGETS["VSS"], "Vehicle.Speed")
        self.assertIn("mph", str(forward.exception) + str(inverse.exception),
                      "E6I-S-VSS-INV: neither leg surfaced the tampered unit, so the check was not the "
                      "one I believe is load-bearing")
        self.assertEqual(mapping_row(document(), "VSS", "Vehicle.Speed")["unit"], "km/h",
                         "positive control: the untouched record still says km/h, so the refusal above "
                         "came from the edit and not from a broken fixture")

    def test_an_undeclared_loss_on_the_inverse_row_is_refused(self):
        row = mapping_row(document(), "VSS", "Vehicle.Speed")
        self.assertEqual(row["loss"], ["authorization"],
                         "fixture precondition: the record declares the authorization loss")
        b = bundle(loss_for=("VSS", ["identity"]))
        with self.assertRaises((CandidateRefusal, ValueError)):
            reverse_lookup(b, b.bundle_digest, "VSS", SPEED_TARGETS["VSS"], "Vehicle.Speed")


class GuardsAreLoadBearingTests(unittest.TestCase):
    """Anti-vacuity: neutralise the inverse loss conjunct in memory and show the refusal disappears."""

    SOURCE = (ROOT / "src" / "engineering" / "integration" / "oaif"
              / "edition6_data_projection.py")
    NEEDLE = 'row["loss"] == ["authorization"]'

    def test_removing_the_inverse_loss_conjunct_stops_the_tampered_record_being_refused(self):
        src = self.SOURCE.read_text(encoding="utf-8-sig")
        self.assertIn(self.NEEDLE, src,
                      "E6I-S-VSS-INV: the predicate this proof neutralises is not where the record says it "
                      "is, so the proof would have silently tested nothing")
        namespace = {"__name__": "patched_projection"}
        exec(compile(src.replace(self.NEEDLE, "True", 1), str(self.SOURCE), "exec"), namespace)
        patched = namespace["reverse_lookup"]
        b = bundle(loss_for=("VSS", ["identity"]))
        try:
            record = patched(b, b.bundle_digest, "VSS", SPEED_TARGETS["VSS"], "Vehicle.Speed")
        except Exception as error:  # noqa: BLE001 - the control is that this does NOT happen
            self.fail(f"anti-vacuity: with the loss conjunct removed the inverse leg still refused "
                      f"({type(error).__name__}), so the refusal in RecordTamperingTests came from "
                      "somewhere else and my pin is on the wrong limb")
        self.assertEqual(record["declared_loss"], ["identity"],
                         "E6I-S-VSS-INV: the patched inverse leg did not propagate the tampered loss, so "
                         "the conjunct never governed that field")
        clean = bundle()
        self.assertEqual(patched(clean, clean.bundle_digest, "VSS", SPEED_TARGETS["VSS"],
                                 "Vehicle.Speed")["declared_loss"], ["authorization"],
                         "the patched function still refuses a mismatched bundle pin, so the guard removed "
                         "above is the loss conjunct and not the identity check")
        self.assertIn(self.NEEDLE, self.SOURCE.read_text(encoding="utf-8-sig"),
                      "the module source on disk was modified by this test; it must not be")


if __name__ == "__main__":
    unittest.main()
