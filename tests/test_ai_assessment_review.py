# SPDX-License-Identifier: Apache-2.0
import unittest
from copy import deepcopy

from engineering.tooling.verification.ai_assessment_review import review_assessment
from engineering.tooling.verification.test_category_gate import digest


class AIAssessmentReviewTests(unittest.TestCase):
    def setUp(self):
        self.identity = dict(source_commit="a"*40, requirements_manifest_sha256="b"*64)
        self.scope = dict(**self.identity, requirement_id="ZARC-ENG-024", gate="G3",
                          scope="fixture", configuration_sha256="c"*64)
        self.policy = dict(schema="zarc.ai-assessment-policy/1", **self.scope,
                           required_test_ids=["tests.fixture.Case.test_a", "tests.fixture.Case.test_b"],
                           reviewer_ids=["reviewer"], author_ids=["ai-agent", "author"],
                           author_organizations=["supplier"], required_competence=["verification"],
                           required_independence="EXTERNAL_ORGANIZATION")
        self.proposal = dict(schema="zarc.ai-assessment/1", **self.scope, producer_id="ai-agent",
                             model_sha256="d"*64, input_sha256="e"*64,
                             assessment_sha256="f"*64, recommendation="PASS")
        self.execution = dict(schema="zarc.unit-execution/1", **self.identity,
                              configuration_sha256="c"*64,
                              test_outcomes=dict.fromkeys(self.policy["required_test_ids"], "PASS"),
                              development_verdict="PASS", acceptance="NOT RUN")
        self.verdict = dict(requirement_id="ZARC-ENG-024", gate="G3", scope="fixture",
                            evidence_sha256=self.bundle(), reviewer_id="reviewer",
                            reviewer_name="Fixture Reviewer", organization="recipient",
                            competence=["verification"], conflict_declaration="NONE_DECLARED",
                            independence_level="EXTERNAL_ORGANIZATION", date="2026-12-01",
                            verdict="PASS")

    def bundle(self):
        return digest(dict(policy_sha256=digest(self.policy), proposal_sha256=digest(self.proposal),
                           execution_sha256=None if self.execution is None else digest(self.execution)))

    def review(self, *, refresh=True, **overrides):
        if refresh and self.verdict is not None:
            self.verdict["evidence_sha256"] = self.bundle()
        args = dict(expected_policy_sha256=digest(self.policy), expected_proposal_sha256=digest(self.proposal),
                    expected_execution_sha256=None if self.execution is None else digest(self.execution),
                    expected_verdict_sha256=None if self.verdict is None else digest(self.verdict),
                    as_of="2026-12-07")
        return review_assessment(self.policy, self.proposal, self.execution, self.verdict,
                                 **{**args, **overrides})

    def test_ai_pass_alone_remains_open(self):
        self.verdict = None
        self.execution = None
        report = self.review()
        self.assertEqual(report["decision"], "OPEN")
        self.assertIn("VERDICT_MISSING", report["reasons"])
        self.assertIn("EXECUTION_MISSING", report["reasons"])
        self.assertFalse(report["ai_acceptance_authority"])

    def test_matching_human_and_test_evidence_only_prepares_decision(self):
        report = self.review()
        self.assertEqual(report["decision"], "READY_FOR_AUTHORIZED_DECISION")
        self.assertEqual(report["human_review"]["reviewer_id"], "reviewer")
        self.assertEqual(report["proposal"]["model_sha256"], "d"*64)
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertFalse(report["ai_acceptance_authority"])
        report["human_review"]["reviewer_id"] = "changed"
        self.assertEqual(self.review()["human_review"]["reviewer_id"], "reviewer")

    def test_missing_skipped_failed_test_and_failed_execution_hold(self):
        key = self.policy["required_test_ids"][0]
        for outcome in ("SKIPPED", "FAIL", "PARTIAL", "ERROR"):
            self.execution["test_outcomes"][key] = outcome
            with self.subTest(outcome=outcome):
                self.assertIn("REQUIRED_TEST_NOT_PASSING", self.review()["reasons"])
        del self.execution["test_outcomes"][key]
        self.assertEqual(self.review()["tests"][0]["outcome"], "NOT RUN")
        self.execution["test_outcomes"][key] = "PASS"
        self.execution["development_verdict"] = "FAIL"
        self.assertIn("EXECUTION_NOT_PASSING", self.review()["reasons"])

    def test_reviewer_identity_conflict_and_nonpass_hold(self):
        original = deepcopy(self.verdict)
        for key, value, reason in (
                ("reviewer_id", "ai-agent", "REVIEWER_NOT_ALLOCATED"),
                ("reviewer_id", "unallocated", "REVIEWER_NOT_ALLOCATED"),
                ("organization", "supplier", "INSUFFICIENT_INDEPENDENCE"),
                ("conflict_declaration", "CONFLICT", "CONFLICT_NOT_CLEARED"),
                ("verdict", "FAIL", "NON_PASS_VERDICT"),
                ("date", "2026-12-08", "FUTURE_REVIEW_DATE")):
            self.verdict = dict(original, **{key: value})
            with self.subTest(key=key):
                self.assertIn(reason, self.review()["reasons"])

    def test_changed_proposal_or_execution_invalidates_review(self):
        self.proposal["assessment_sha256"] = "0"*64
        self.assertIn("EVIDENCE_SHA256_MISMATCH", self.review(refresh=False)["reasons"])
        self.verdict["evidence_sha256"] = self.bundle()
        self.execution["test_outcomes"]["tests.other.Case.test_c"] = "PASS"
        self.assertIn("EVIDENCE_SHA256_MISMATCH", self.review(refresh=False)["reasons"])

    def test_execution_must_reconcile_the_pinned_configuration(self):
        self.execution = {k: v for k, v in self.execution.items() if k != "configuration_sha256"}
        report = self.review()
        self.assertEqual(report["configuration_reconciliation"], "NOT_ESTABLISHED")
        self.assertIn("CONFIGURATION_NOT_RECONCILED", report["reasons"])
        self.assertEqual(report["decision"], "OPEN")
        self.execution = dict(self.execution, configuration_sha256="0"*64)
        with self.assertRaisesRegex(ValueError, "execution identity mismatch"):
            self.review()

    def test_bad_pins_scope_and_self_authorization_refused(self):
        with self.assertRaisesRegex(ValueError, "proposal identity"):
            self.review(expected_proposal_sha256="0"*64)
        self.proposal["scope"] = "other"
        with self.assertRaisesRegex(ValueError, "out-of-scope"):
            self.review()
        self.proposal["scope"] = "fixture"
        self.policy["reviewer_ids"].append("ai-agent")
        with self.assertRaisesRegex(ValueError, "separate from authors"):
            self.review()

if __name__ == "__main__":
    unittest.main()
