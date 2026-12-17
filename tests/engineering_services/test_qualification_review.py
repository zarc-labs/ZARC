# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from engineering.services.qualification_review import RECORDED_BASIS, review_inputs, validate_worklist
from engineering.services.trust import openssl, sign_development
from engineering.tooling.requirements.generate_validation_plan import ROOT, build


class QualificationReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.worklist = build(ROOT)

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.keys, self.private, actors = {}, {}, {}
        for role in ("producer", "reviewer"):
            key = root / (role + ".pem")
            openssl("genpkey", "-algorithm", "ED25519", "-out", key)
            public = openssl("pkey", "-in", key, "-pubout")
            digest = sha256_bytes(public)
            self.private[role] = key
            self.keys[digest] = public
            actors[role] = {"identity": role, "organization": role + "-fixture", "key_sha256": digest}
        self.parent = next(row for row in self.worklist if not row["parent_id"]
                           and any(c["parent_id"] == row["id"] for c in self.worklist))
        self.clause = next(row for row in self.worklist if row["parent_id"] == self.parent["id"])
        expected, observed = b"fixture expected result", b"fixture captured result"
        self.expected, self.observed = sha256_bytes(expected), sha256_bytes(observed)
        self.artifacts = {self.expected: expected, self.observed: observed}
        self.campaign = {"schema": "zarc.qualification-review-campaign/1",
                         "source_commit": "a"*40, "requirements_manifest_sha256": "b"*64,
                         "configuration_sha256": "c"*64, "worklist_sha256": sha256_object(self.worklist),
                         "cases": {row["id"]: {"criterion_sha256": sha256_object(row),
                                              "environment": "SYNTHETIC_HOST", "test_id": "fixture",
                                              "expected_result_sha256": self.expected,
                                              "scope_review_sha256": "d"*64, **deepcopy(actors)}
                                   for row in (self.parent, self.clause)}}

    def signed(self, *, verdict="PASS", deviation="", environment="SYNTHETIC_HOST", decision="CONCUR"):
        case = self.campaign["cases"][self.parent["id"]]
        record = {"schema": "zarc.qualification-observation/1",
                  "campaign_sha256": sha256_object(self.campaign), "case_id": self.parent["id"],
                  **{k: self.campaign[k] for k in ("source_commit", "configuration_sha256")},
                  **{k: case[k] for k in ("criterion_sha256", "test_id", "producer", "expected_result_sha256")},
                  "environment": environment, "source_result": verdict, "deviation": deviation,
                  "raw_sha256": [self.observed]}
        review = {"schema": "zarc.qualification-review-observation/1",
                  "campaign_sha256": sha256_object(self.campaign), "case_id": self.parent["id"],
                  "producer_record_sha256": sha256_object(record), "reviewer": case["reviewer"],
                  "decision": decision, "finding": "fixture review"}
        return {"producer_record": record, "producer_signature": sign_development(canonical_bytes(record), self.private["producer"]),
                "review_record": review, "review_signature": sign_development(canonical_bytes(review), self.private["reviewer"])}

    def review(self, entries, **changes):
        args = {"expected_worklist_sha256": sha256_object(self.worklist),
                "expected_campaign_sha256": sha256_object(self.campaign)}
        return review_inputs(self.worklist, self.campaign, entries, self.artifacts, self.keys, **{**args, **changes})

    def test_signed_review_does_not_cover_clause(self):
        report = self.review([self.signed()])
        self.assertEqual(len(report["rows"]), 428)
        self.assertEqual(report["counts"], {"REVIEW_INPUT_CONSISTENT": 1, "HOLD": 0, "MISSING": 1, "OTHER_SCOPE_OPEN": 426})
        self.assertEqual(report["selected_input_result"], "HOLD")
        self.assertFalse(report["qualification_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["actual_independence"], "NOT VERIFIED")

    def test_failure_and_deviation_cannot_be_promoted(self):
        for verdict, deviation in (("FAIL", "negative fixture"), ("PASS", "unresolved deviation")):
            report = self.review([self.signed(verdict=verdict, deviation=deviation)])
            self.assertEqual(report["counts"]["HOLD"], 1)
            self.assertEqual(report["counts"]["REVIEW_INPUT_CONSISTENT"], 0)

    def test_tampering_and_wrong_scope_refused(self):
        entry = self.signed()
        entry["review_record"]["finding"] = "changed"
        with self.assertRaises(ValueError):
            self.review([entry])
        with self.assertRaisesRegex(ValueError, "scope mismatch"):
            self.review([self.signed(environment="PHYSICAL")])
        self.artifacts[self.observed] = b"altered"
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.review([self.signed()])

    def test_prose_scope_and_profile_are_not_planned_items(self):
        for update in ({"profile": "P-SAFETY and P-SECURITY, each independently selectable"},
                       {"scope": "H1 scope review"}):
            with self.subTest(update=update):
                worklist = deepcopy(self.worklist)
                worklist[0].update(update)
                with self.assertRaisesRegex(ValueError, "invalid or duplicate planned item"):
                    validate_worklist(worklist)

    def test_inherited_context_must_match_parent(self):
        for update in ({"planning_basis": RECORDED_BASIS}, {"gate": ""}, {"profile": "Core"}):
            with self.subTest(update=update):
                worklist = deepcopy(self.worklist)
                next(row for row in worklist if row["id"] == self.clause["id"]).update(update)
                with self.assertRaisesRegex(ValueError, "inherited clause planning context"):
                    validate_worklist(worklist)

    def test_legacy_signed_campaign_keeps_original_row_identity(self):
        self.worklist = deepcopy(self.worklist)
        for row in self.worklist:
            del row["planning_basis"]
            if row["parent_id"]:
                row["gate"] = ""
            if row["id"] in self.campaign["cases"]:
                self.campaign["cases"][row["id"]]["criterion_sha256"] = sha256_object(row)
        self.campaign["worklist_sha256"] = sha256_object(self.worklist)
        report = self.review([self.signed()])
        self.assertEqual(report["counts"]["REVIEW_INPUT_CONSISTENT"], 1)
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.worklist[0]["planning_basis"] = RECORDED_BASIS
        with self.assertRaisesRegex(ValueError, "invalid qualification worklist row"):
            validate_worklist(self.worklist)

    def test_missing_and_conflicting_review_authority(self):
        self.artifacts = {}
        report = self.review([])
        self.assertEqual(report["counts"]["MISSING"], 2)
        case = self.campaign["cases"][self.parent["id"]]
        case["reviewer"] = deepcopy(case["producer"])
        with self.assertRaisesRegex(ValueError, "separately allocated"):
            self.review([])

if __name__ == "__main__":
    unittest.main()
