"""Hardware-free reviewer metadata and gate matching tests."""
# SPDX-License-Identifier: Apache-2.0
import unittest
from engineering.tooling.verification.acceptance_verdict import validate_verdict


POLICY = {
    "requirement_id": "ZARC-VER-022", "gate": "H1", "scope": "fixture",
    "evidence_sha256": "a" * 64, "required_independence": "EXTERNAL_ORGANIZATION",
    "required_competence": ["verification"], "author_ids": ["author-1"],
    "author_organizations": ["supplier"],
}
VERDICT = {
    "requirement_id": "ZARC-VER-022", "gate": "H1", "scope": "fixture",
    "evidence_sha256": "a" * 64, "reviewer_id": "reviewer-1",
    "reviewer_name": "Fixture Reviewer", "organization": "recipient",
    "competence": ["verification"], "conflict_declaration": "NONE_DECLARED",
    "independence_level": "EXTERNAL_ORGANIZATION", "date": "2026-12-01",
    "verdict": "PASS",
}


class AcceptanceVerdictTests(unittest.TestCase):
    def validate(self, verdict=VERDICT, policy=POLICY):
        return validate_verdict(policy, verdict, as_of="2026-12-07")

    def test_matching_verdict_does_not_authorize_gate(self):
        result = self.validate()
        self.assertEqual(result["result"], "REVIEW_INPUT_MATCHES")
        self.assertEqual(result["reviewer_name"], "Fixture Reviewer")
        self.assertEqual(result["organization"], "recipient")
        self.assertEqual(result["review_date"], "2026-12-01")
        self.assertFalse(result["authorization_verified"])
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_missing_verdict(self):
        self.assertEqual(self.validate(None)["reasons"], ["VERDICT_MISSING"])

    def test_scope_and_digest_mismatches(self):
        for key, value in (("requirement_id", "ZARC-VER-001"), ("gate", "H0"),
                           ("scope", "different"), ("evidence_sha256", "b" * 64)):
            with self.subTest(key=key):
                result = self.validate(dict(VERDICT, **{key: value}))
                self.assertEqual(result["result"], "HOLD")
                self.assertIn(key.upper() + "_MISMATCH", result["reasons"])

    def test_self_or_same_organization_cannot_claim_external(self):
        for patch in ({"reviewer_id": "author-1", "organization": "supplier"},
                      {"organization": "supplier"}):
            with self.subTest(patch=patch):
                result = self.validate(dict(VERDICT, **patch))
                self.assertIn("INDEPENDENCE_DECLARATION_MISMATCH", result["reasons"])
                self.assertIn("INSUFFICIENT_INDEPENDENCE", result["reasons"])

    def test_same_author_with_changed_organization_is_held(self):
        result = self.validate(dict(VERDICT, reviewer_id="author-1"))
        self.assertIn("AUTHOR_AFFILIATION_MISMATCH", result["reasons"])

    def test_conflict_competence_nonpass_and_date(self):
        cases = [
            ("conflict_declaration", "CONFLICT", "CONFLICT_NOT_CLEARED"),
            ("conflict_declaration", "UNKNOWN", "CONFLICT_NOT_CLEARED"),
            ("competence", [], "COMPETENCE_MISSING"),
            ("verdict", "FAIL", "NON_PASS_VERDICT"),
            ("verdict", "INCONCLUSIVE", "NON_PASS_VERDICT"),
            ("date", "2026-12-08", "FUTURE_REVIEW_DATE"),
        ]
        for key, value, reason in cases:
            with self.subTest(key=key, value=value):
                self.assertIn(reason, self.validate(dict(VERDICT, **{key: value}))["reasons"])

    def test_separate_reviewer_policy(self):
        policy = dict(POLICY, required_independence="SEPARATE_REVIEWER")
        verdict = dict(VERDICT, organization="supplier", independence_level="SEPARATE_REVIEWER")
        self.assertEqual(self.validate(verdict, policy)["result"], "REVIEW_INPUT_MATCHES")

    def test_malformed_records(self):
        for patch in ({"reviewer_name": ""}, {"date": "2026-02-30"},
                      {"competence": ["verification", "verification"]},
                      {"evidence_sha256": "bad"}, {"organization": " recipient"}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.validate(dict(VERDICT, **patch))
        with self.assertRaises(ValueError):
            self.validate(policy=dict(POLICY, author_ids=[]))

if __name__ == "__main__":
    unittest.main()
