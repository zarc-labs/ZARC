"""Regression checks for publication scope and state."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import unittest

from engineering.tooling.publication.verify_site import Page, publication_claim_errors


class PortalClaimTests(unittest.TestCase):
    def setUp(self):
        self.expected = {
            "zarc-source-revision": "test-revision",
            "zarc-requirements-revision": "requirements-v3.0.0-terminology-draft.1",
            "zarc-requirements-approval": "PENDING",
            "zarc-architecture-revision": "3.0.0-draft.1",
            "zarc-independent-acceptance": "NOT RUN",
            "zarc-maintainer-decision": "OWNER_DIRECTION_CONFIRMED",
            "zarc-maintainer-decision-class": "OWNER_DIRECTION",
            "zarc-maintainer-reviewed-revision": "73ff514c03e1590d2449a8dddcc411dbf565546c",
        }
        self.metadata = "".join(
            f'<meta name="{key}" content="{value}">' for key, value in self.expected.items()
        )

    def parse(self, body, metadata=None):
        page = Page(Path("sample.html"), "sample.html")
        page.feed((self.metadata if metadata is None else metadata) + body)
        page.close()
        return publication_claim_errors(page, self.expected)

    def test_historical_signature_is_consistent_with_pending_active_revision(self):
        self.assertEqual(self.parse("<p>The historical release is signed.</p>"), [])

    def test_current_approval_claim_in_page_or_description_is_rejected(self):
        for text in (
            "<p>The active requirements revision is signed.</p>",
            '<meta name="description" content="Current requirements are approved.">',
            "<p>Anforderungen: intern genehmigt.</p>",
        ):
            with self.subTest(text=text):
                self.assertIn("approval claim conflicts", self.parse(text)[0])

    def test_duplicate_and_stale_metadata_are_rejected(self):
        duplicate = self.metadata + '<meta name="zarc-requirements-approval" content="PENDING">'
        stale = self.metadata.replace("test-revision", "older-revision")
        self.assertIn("zarc-requirements-approval", self.parse("", duplicate)[0])
        self.assertIn("zarc-source-revision", self.parse("", stale)[0])

    def test_owner_decision_is_distinct_from_formal_approval(self):
        self.assertEqual(
            self.parse("<p>Maintainer decision: OWNER_DIRECTION_CONFIRMED. Formal signing remains pending.</p>"), [])
        stale = self.metadata.replace('name="zarc-maintainer-decision" content="OWNER_DIRECTION_CONFIRMED"', 'name="zarc-maintainer-decision" content="NOT RECORDED"')
        self.assertIn("zarc-maintainer-decision", self.parse("", stale)[0])

    def test_the_owner_direction_token_is_not_a_formal_approval_token(self):
        # The portal publishes the two acts from disjoint vocabularies, so a
        # reader cannot take the recorded direction for a signed baseline.
        decision = self.expected["zarc-maintainer-decision"]
        formal = self.expected["zarc-requirements-approval"]
        self.assertNotEqual(decision, formal)
        self.assertNotIn(decision, ("APPROVED", "PENDING", "REJECTED"))
        self.assertEqual(self.expected["zarc-maintainer-decision-class"], "OWNER_DIRECTION")
        conflated = self.metadata.replace(
            'name="zarc-maintainer-decision" content="OWNER_DIRECTION_CONFIRMED"',
            'name="zarc-maintainer-decision" content="APPROVED"')
        self.assertIn("zarc-maintainer-decision", self.parse("", conflated)[0])

if __name__ == "__main__":
    unittest.main()
