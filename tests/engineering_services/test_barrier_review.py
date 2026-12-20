# SPDX-License-Identifier: Apache-2.0
"""Barrier register refusals: named kinds, documented mitigations, human limb NOT RUN."""
import json
from pathlib import Path
import unittest

from engineering.services.barrier_review import (
    KINDS,
    validate_register,
)

ROOT = Path(__file__).resolve().parents[2]
REGISTER = ROOT / "docs" / "governance" / "participation-barrier-review-candidate.json"
SOURCE = {
    "authorship": "Internally authored ZARC candidate register; not participant findings",
    "basis_commit": "a" * 40,
    "requirement": "ZARC-STD-059",
    "participant_sources": [],
}


def barrier_row(index, kind, **changes):
    entry = {
        "id": "BRB-%03d" % index,
        "kind": kind,
        "materiality": "MATERIAL",
        "mitigation": "Documented local build path with no hosted account requirement.",
        "owner_role": "Program owner to assign",
        "review_status": "NOT RUN",
    }
    entry.update(changes)
    return entry


def register(rows=None, **changes):
    entry = {
        "schema": "zarc.participation-barrier-review/1",
        "scope": "Identifies the three named barrier classes and a mitigation each.",
        "rows": rows if rows is not None else [barrier_row(index, kind)
                                              for index, kind in enumerate(KINDS, 1)],
        "external_participants": [],
        "remaining": ["Review the barriers with actual participants and record session evidence."],
        "source": dict(SOURCE),
        "limitations": ["Identification limb only; no participant session is recorded."],
        "acceptance": "NOT RUN",
    }
    entry.update(changes)
    return entry


class BarrierReviewTests(unittest.TestCase):
    def test_authored_register_identifies_every_named_kind(self):
        verdict = validate_register(json.loads(REGISTER.read_text(encoding="utf-8")))
        self.assertEqual(verdict["kinds_present"], sorted(KINDS))
        self.assertTrue(verdict["all_named_kinds_present"])
        self.assertEqual(verdict["missing_kinds"], [])
        self.assertEqual(verdict["barrier_identification"], "COMPLETE")
        self.assertGreaterEqual(verdict["material_barriers"], 1)
        self.assertEqual(verdict["mitigations_documented"], verdict["row_count"])
        self.assertEqual(verdict["external_participant_count"], 0)
        self.assertEqual(verdict["human_participant_review"], "NOT RUN")
        self.assertEqual(verdict["acceptance"], "NOT RUN")
        self.assertTrue(verdict["remaining_actions"])

    def test_happy_path_and_partial_kind_coverage_stays_incomplete(self):
        verdict = validate_register(register())
        self.assertEqual(verdict["row_count"], len(KINDS))
        self.assertEqual(verdict["declared_reviewed_rows"], 0)
        partial = validate_register(register(rows=[barrier_row(1, "GEOGRAPHIC")]))
        self.assertEqual(partial["missing_kinds"], ["ACCESSIBILITY", "CONTRIBUTOR_COST"])
        self.assertEqual(partial["barrier_identification"], "INCOMPLETE")
        # Identification is reported, never promoted: the human limb is unchanged.
        self.assertEqual(partial["human_participant_review"], "NOT RUN")

    def test_outcome_claiming_tokens_and_unknown_kinds_refused(self):
        for token in ("CLOSED", "RESOLVED", "MITIGATED", "COMPLIANT", "CERTIFIED", "PASS", "reviewed"):
            with self.subTest(review_status=token):
                with self.assertRaises(ValueError) as ctx:
                    validate_register(register(
                        rows=[barrier_row(1, "ACCESSIBILITY", review_status=token)]))
                self.assertIn("claims an outcome", str(ctx.exception))
        for kind in ("LANGUAGE", "accessibility", "NETWORK"):
            with self.subTest(kind=kind):
                with self.assertRaises(ValueError) as ctx:
                    validate_register(register(rows=[barrier_row(1, kind)]))
                self.assertIn("outside the named barrier classes", str(ctx.exception))

    def test_undocumented_mitigation_and_ownerless_rows_refused(self):
        for blank in ("", "   ", None, 42):
            with self.subTest(mitigation=blank):
                with self.assertRaises(ValueError) as ctx:
                    validate_register(register(
                        rows=[barrier_row(1, "ACCESSIBILITY", mitigation=blank)]))
                self.assertIn("mitigation undocumented", str(ctx.exception))
        for blank in ("", "   ", None, 42):
            with self.subTest(owner_role=blank):
                with self.assertRaises(ValueError) as ctx:
                    validate_register(register(
                        rows=[barrier_row(1, "ACCESSIBILITY", owner_role=blank)]))
                self.assertIn("accountable owner_role", str(ctx.exception))
        for bad in ({"materiality": ""}, {"materiality": "Obvious"}, {"materiality": None},
                    {"id": ""}, {"id": "bad id"}, {"review_status": None}):
            with self.subTest(field=tuple(bad)[0]):
                with self.assertRaises(ValueError):
                    validate_register(register(rows=[barrier_row(1, "ACCESSIBILITY", **bad)]))
        with self.assertRaises(ValueError):
            validate_register(register(rows=[barrier_row(1, "GEOGRAPHIC"),
                                             barrier_row(1, "ACCESSIBILITY")]))
        with self.assertRaises(ValueError):
            validate_register(register(rows=[]))

    def test_participant_and_claim_fields_cannot_manufacture_a_review(self):
        for bad in ({"external_participants": None}, {"external_participants": "none"},
                    {"remaining": []}, {"remaining": ["  "]}, {"limitations": []},
                    {"source": dict(SOURCE, participant_sources=["a session that did not happen"])},
                    {"schema": "zarc.participation-barrier-review/2"}):
            with self.subTest(field=sorted(set(bad) - {"rows"})[0]):
                with self.assertRaises(ValueError):
                    validate_register(register(**bad))
        claimed = register(acceptance="REVIEWED")
        with self.assertRaises(ValueError) as ctx:
            validate_register(claimed)
        self.assertIn("claims acceptance", str(ctx.exception))
        widened = register()
        widened["participants_met"] = True
        with self.assertRaises(ValueError):
            validate_register(widened)
        missing = register()
        del missing["external_participants"]
        with self.assertRaises(ValueError):
            validate_register(missing)

    def test_human_limb_stays_not_run_when_every_row_is_reviewed(self):
        verdict = validate_register(register(rows=[
            barrier_row(index, kind, review_status="REVIEWED")
            for index, kind in enumerate(KINDS, 1)]))
        self.assertEqual(verdict["declared_reviewed_rows"], len(KINDS))
        self.assertEqual(verdict["unreviewed_rows"], 0)
        self.assertEqual(verdict["human_participant_review"], "NOT RUN")
        self.assertEqual(verdict["acceptance"], "NOT RUN")
        # Declared participants do not execute the limb either: only an attached review
        # could, and a populated list is reported as DECLARED_NOT_VERIFIED.
        populated = validate_register(register(
            rows=[barrier_row(index, kind, review_status="REVIEWED")
                  for index, kind in enumerate(KINDS, 1)],
            external_participants=["participant-a", "participant-b"]))
        self.assertEqual(populated["external_participant_count"], 2)
        self.assertEqual(populated["participant_attestation"], "DECLARED_NOT_VERIFIED")
        self.assertEqual(populated["human_participant_review"], "NOT RUN")
        self.assertEqual(populated["acceptance"], "NOT RUN")


if __name__ == "__main__":
    unittest.main()
