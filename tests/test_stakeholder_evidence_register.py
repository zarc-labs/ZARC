# SPDX-License-Identifier: Apache-2.0
import copy
import datetime as dt
import hashlib
import unittest

from engineering.tooling.requirements.stakeholder_evidence_register import validate_register, compare_revisions, KINDS

NEEDS = b"ID,Need\nN01,Fixture need\nN02,Unselected fixture need\n"
TODAY = dt.date(2026, 12, 7)


class StakeholderEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.dimensions = dict(region="fixture region", sector="fixture sector",
                               role="fixture role", need_id="N01")
        self.reg = dict(schema="zarc.stakeholder-evidence-register/1", revision=1,
                        needs_sha256=hashlib.sha256(NEEDS).hexdigest(),
                        coverage=[dict(self.dimensions, owner="owner",
                                       next_evidence_step="request source")], evidence=[])
        for i, kind in enumerate(KINDS):
            unavailable = kind == "UNAVAILABLE"
            self.reg["evidence"].append(dict(self.dimensions, id=str(i), kind=kind,
                attribution="SPECIFIC_STAKEHOLDER" if kind == "PARTNER_CONFIRMATION" else "PROGRAM_OBSERVATION",
                subject="synthetic fixture", source_type="PARTNER_RECORD" if kind == "PARTNER_CONFIRMATION" else "FIXTURE",
                source_ref=None if unavailable else "fixture ref",
                source_sha256=None if unavailable else "a"*64,
                source_date=None if unavailable else "2026-12-01",
                finding="fixture finding", confidence_limit="synthetic only", external_owner="fixture owner"))

    def report(self, reg=None):
        return validate_register(self.reg if reg is None else reg, NEEDS, TODAY)

    def test_classification_and_scope(self):
        report = self.report()
        self.assertEqual(report["open_gaps"], 0)
        self.assertEqual(report["unselected_need_ids"], ["N02"])
        row = report["coverage"][0]
        self.assertEqual({e["kind"] for e in row["evidence"]}, set(KINDS))
        self.assertEqual(row["partner_confirmation"], "DECLARED_UNVERIFIED")
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_gap_is_explicit(self):
        self.reg["evidence"] = [self.reg["evidence"][-1]]
        row = self.report()["coverage"][0]
        self.assertEqual(row["state"], "OPEN")
        self.assertEqual(row["coverage"]["next_evidence_step"], "request source")
        self.reg["evidence"] = []
        self.assertEqual(self.report()["open_gaps"], 1)

    def test_inference_is_not_confirmation(self):
        self.reg["evidence"] = [self.reg["evidence"][1]]
        self.assertEqual(self.report()["coverage"][0]["partner_confirmation"], "NOT RECORDED")

    def test_refusals(self):
        for field, value in (("source_date", "2026-12-08"), ("need_id", "N99"),
                             ("source_sha256", None), ("confidence_limit", ""), ("kind", "UNKNOWN")):
            with self.subTest(field=field):
                reg = copy.deepcopy(self.reg)
                reg["evidence"][0][field] = value
                with self.assertRaises(ValueError):
                    self.report(reg)

    def test_partner_evidence_requires_record_and_attribution(self):
        for field, value in (("source_type", "FIXTURE"), ("attribution", "SURVEY_POPULATION")):
            reg = copy.deepcopy(self.reg)
            next(e for e in reg["evidence"] if e["kind"] == "PARTNER_CONFIRMATION")[field] = value
            with self.assertRaises(ValueError):
                self.report(reg)

    def test_duplicate_and_changed_need_identity(self):
        reg = copy.deepcopy(self.reg)
        reg["evidence"].append(reg["evidence"][0])
        with self.assertRaises(ValueError):
            self.report(reg)
        with self.assertRaises(ValueError):
            validate_register(self.reg, NEEDS + b"N03,Other\n", TODAY)

    def test_unavailable_cannot_claim_evidence(self):
        self.reg["evidence"][-1]["source_ref"] = "unverified source"
        with self.assertRaises(ValueError):
            self.report()

    def test_revision_diff_tracks_changes_and_removals(self):
        new = copy.deepcopy(self.reg)
        new["revision"] = 2
        new["coverage"][0]["owner"] = "new owner"
        new["evidence"][0]["finding"] = "updated finding"
        new["evidence"].pop()
        new["evidence"].append(dict(new["evidence"][0], id="new"))
        changes = compare_revisions(self.reg, new, NEEDS, TODAY)
        self.assertEqual(changes["previous_register_sha256"], self.report()["register_sha256"])
        self.assertEqual(changes["coverage_changes"]["changed"], [tuple(self.dimensions.values())])
        self.assertEqual(changes["evidence_changes"],
                         {"added": ["new"], "removed": ["4"], "changed": ["0"]})

    def test_revision_diff_rejects_skipped_revision(self):
        new = copy.deepcopy(self.reg)
        new["revision"] = 3
        with self.assertRaises(ValueError):
            compare_revisions(self.reg, new, NEEDS, TODAY)

    def test_malformed_controlled_need_row(self):
        bad = b"ID,Need\nN01,Fixture need,unexpected\n"
        self.reg["needs_sha256"] = hashlib.sha256(bad).hexdigest()
        with self.assertRaises(ValueError):
            validate_register(self.reg, bad, TODAY)

if __name__ == "__main__":
    unittest.main()
