# SPDX-License-Identifier: Apache-2.0
"""Production model revision approval: an unevaluated revision fails; an approved one traces."""
from copy import deepcopy
import unittest

from engineering.platform.model_revision_approval import approve_revision
from engineering.platform.virtual_mobility import digest

ARTIFACT = digest({"version": "1", "weights": [2, 3], "bias": 1})


class ModelRevisionApprovalTests(unittest.TestCase):
    def setUp(self):
        self.policy = {"schema": "zarc.model-revision-policy/1", "policy_ref": "policy-a",
                       "model_id": "linear", "allowed_change_types": ["retraining", "weights-update"],
                       "approval_record_sha256": "a" * 64, "independent_evaluator_ref": "eval-team-a"}
        self.revision = {"schema": "zarc.model-revision/1", "model_id": "linear", "revision": "r-3",
                         "artifact_sha256": ARTIFACT, "change_type": "retraining",
                         "change_impact_sha256": "b" * 64, "retraining_record_sha256": "c" * 64}
        self.evaluation = {"schema": "zarc.inference-evaluation.v1", "model_sha256": ARTIFACT,
                           "samples_sha256": "d" * 64, "runtime": "reference/1", "repeat_count": 3,
                           "prediction_sha256": ["e" * 64], "fixture_result": "PASS",
                           "deployment_authority": False, "acceptance": "NOT RUN"}

    def test_unevaluated_revision_fails_approval(self):
        report = approve_revision(self.revision, None, policy=self.policy, now_ms=100)
        self.assertEqual(report["state"], "HELD_UNEVALUATED")
        self.assertIsNone(report["trace"])
        self.assertFalse(report["evaluation_present"])
        self.assertEqual(report["accountable_review"], "DECLARED_REFERENCE_ONLY")
        self.assertEqual(report["independent_review"], "NOT RUN")
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_approved_revision_traces_evaluation_and_declared_review(self):
        report = approve_revision(self.revision, self.evaluation, policy=self.policy, now_ms=100)
        self.assertEqual(report["state"], "APPROVED_DECLARED_TRACE")
        trace = report["trace"]
        self.assertEqual(trace["artifact_sha256"], ARTIFACT)
        self.assertEqual(trace["revision"], "r-3")
        self.assertEqual(trace["change_impact_sha256"], "b" * 64)
        self.assertEqual(trace["retraining_record_sha256"], "c" * 64)
        self.assertEqual(len(trace["evaluation_sha256"]), 64)
        self.assertEqual(trace["policy_ref"], "policy-a")
        self.assertEqual(report["deployment_admission"], "ZARC-ADOPT-061")
        self.assertEqual(report["recovery_governance"], "ZARC-ADOPT-062")
        self.assertFalse(report["deployment_authority"])

    def test_held_and_refused_revisions(self):
        mismatched = approve_revision(self.revision, dict(self.evaluation, model_sha256="f" * 64),
                                      policy=self.policy, now_ms=100)
        self.assertEqual(mismatched["state"], "REFUSED_IDENTITY_MISMATCH")
        held = approve_revision(self.revision, dict(self.evaluation, fixture_result="HOLD"),
                                policy=self.policy, now_ms=100)
        self.assertEqual(held["state"], "HELD_QUALITY_FAILURE")
        claiming = approve_revision(self.revision, dict(self.evaluation, deployment_authority=True),
                                    policy=self.policy, now_ms=100)
        self.assertEqual(claiming["state"], "REFUSED_AUTHORITY_CLAIM")
        accepted = approve_revision(self.revision, dict(self.evaluation, acceptance="ACCEPTED"),
                                    policy=self.policy, now_ms=100)
        self.assertEqual(accepted["state"], "REFUSED_AUTHORITY_CLAIM")

    def test_invalid_revision_and_policy_refused(self):
        for change in ({"model_id": "other"}, {"change_type": "unlisted"}, {"revision": ""},
                       {"artifact_sha256": "short"}, {"change_impact_sha256": "b" * 63},
                       {"retraining_record_sha256": None}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                approve_revision(dict(self.revision, **change), self.evaluation,
                                 policy=self.policy, now_ms=100)
        with self.assertRaises(ValueError):
            approve_revision(dict(self.revision, change_type="weights-update",
                                  retraining_record_sha256="c" * 64),
                             self.evaluation, policy=self.policy, now_ms=100)
        with self.assertRaises(ValueError):
            approve_revision(self.revision, dict(self.evaluation, repeat_count=True),
                             policy=self.policy, now_ms=100)
        with self.assertRaises(ValueError):
            approve_revision(self.revision, self.evaluation, policy=dict(self.policy, model_id="other"),
                             now_ms=100)
        with self.assertRaises(ValueError):
            approve_revision(self.revision, self.evaluation, policy=self.policy, now_ms=True)
        untouched = deepcopy((self.revision, self.evaluation, self.policy))
        approve_revision(self.revision, self.evaluation, policy=self.policy, now_ms=100)
        self.assertEqual((self.revision, self.evaluation, self.policy), untouched)


if __name__ == "__main__":
    unittest.main()
