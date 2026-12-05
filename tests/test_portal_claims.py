"""Regression checks for publication scope and state."""
from pathlib import Path
import unittest

from tools.verify_site import Page, publication_claim_errors


class PortalClaimTests(unittest.TestCase):
    def setUp(self):
        self.expected = {
            "zarc-source-revision": "test-revision",
            "zarc-requirements-revision": "requirements-v5.0.0-terminology-draft.1",
            "zarc-requirements-approval": "PENDING",
            "zarc-architecture-revision": "5.0.0-draft.1",
            "zarc-independent-acceptance": "NOT RUN",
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
