# SPDX-License-Identifier: MIT
import copy
import datetime as dt
import unittest

from tools.technology_change_review import assess_changes, TRIGGERS, DECISIONS

TODAY = dt.date(2026, 12, 7)


class TechnologyChangeTests(unittest.TestCase):
    def setUp(self):
        self.proposal = dict(schema="zarc.technology-change-proposal/1",
                             current_baseline="a"*64, proposed_baseline="b"*64,
                             current_core="c"*64, proposed_core="d"*64,
                             changes=[dict(id=str(i), trigger=t, source_ref="synthetic fixture",
                                           source_sha256="e"*64, source_date="2026-12-01",
                                           summary="fixture change") for i, t in enumerate(TRIGGERS)])
        digest = assess_changes(self.proposal, [], TODAY)["proposal_sha256"]
        self.reviews = [dict(change_id=str(i), proposal_sha256=digest, reviewer="fixture reviewer",
                             organization="fixture organization", review_date="2026-12-02",
                             impact="candidate scope", core_impact="candidate core impact",
                             alternatives={d: "fixture comparison" for d in DECISIONS},
                             decision=d, rationale="fixture rationale", evidence_sha256="f"*64)
                        for i, d in enumerate(DECISIONS)]

    def test_all_triggers_and_decisions(self):
        report = assess_changes(self.proposal, self.reviews, TODAY)
        self.assertEqual(report["holds"], 0)
        self.assertEqual(report["status"], "REVIEW_INPUT_PRESENT")
        self.assertFalse(report["authorized_decision_verified"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual({r["change"]["trigger"] for r in report["records"]}, set(TRIGGERS))
        self.assertEqual({r["review"]["decision"] for r in report["records"]}, set(DECISIONS))

    def test_missing_review_and_missing_trigger(self):
        self.assertEqual(assess_changes(self.proposal, self.reviews[:1], TODAY)["holds"], 2)
        self.proposal["changes"] = []
        self.assertEqual(assess_changes(self.proposal, [], TODAY)["status"], "HOLD")
        self.proposal["proposed_baseline"] = self.proposal["current_baseline"]
        self.proposal["proposed_core"] = self.proposal["current_core"]
        self.assertEqual(assess_changes(self.proposal, [], TODAY)["status"], "NO_DECLARED_CHANGE")

    def test_changed_proposal_invalidates_reviews(self):
        self.proposal["proposed_core"] = "0"*64
        self.assertEqual(assess_changes(self.proposal, self.reviews, TODAY)["holds"], 3)

    def test_review_predates_source(self):
        self.reviews[0]["review_date"] = "2026-11-30"
        report = assess_changes(self.proposal, self.reviews, TODAY)
        self.assertIn("review predates source", report["records"][0]["reasons"])

    def test_invalid_reviews_fail_closed(self):
        for field, value in (("review_date", "2026-12-08"), ("evidence_sha256", ""),
                             ("alternatives", {"REUSE": "only"}), ("decision", "APPROVE"),
                             ("reviewer", ""), ("change_id", "unknown")):
            with self.subTest(field=field):
                reviews = copy.deepcopy(self.reviews)
                reviews[0][field] = value
                with self.assertRaises(ValueError):
                    assess_changes(self.proposal, reviews, TODAY)
        with self.assertRaises(ValueError):
            assess_changes(self.proposal, self.reviews + self.reviews[:1], TODAY)

    def test_invalid_trigger_and_source(self):
        for field, value in (("trigger", "UNKNOWN"), ("source_date", "2026-12-08"),
                             ("source_sha256", "invalid")):
            with self.subTest(field=field):
                proposal = copy.deepcopy(self.proposal)
                proposal["changes"][0][field] = value
                with self.assertRaises(ValueError):
                    assess_changes(proposal, [], TODAY)
