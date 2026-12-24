"""Verify the publication links to Studio instead of embedding its editor."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from website import build, studio_page

from tests.test_site_verification import make_site

# Commit 9b0922b4d made the portal cite every repository path at the revision it
# was built from, so `studio_page.studio` now reads the builder's required
# `Site.checkout` field (website/data.py). A bare object() no longer stands in
# for a site: it raised AttributeError before any markup was produced.
CHECKOUT = "0123456789abcdef0123456789abcdef01234567"


class StudioPortalLinkTests(unittest.TestCase):
    def test_external_workspace_and_legacy_compatibility(self):
        with patch.object(studio_page, "status_tags", return_value=""), \
                patch.object(studio_page, "page", side_effect=lambda *args, **kwargs: kwargs["body"]):
            markup = studio_page.studio(make_site(checkout=CHECKOUT))
        self.assertIn('href="https://github.com/zarc-labs/ZARC-Studio"', markup)
        self.assertIn("/legacy/portal", markup)
        self.assertIn(f"ZARC/blob/{CHECKOUT}/simulation/virtual-lab", markup)
        self.assertNotIn('id="workspace-editor"', markup)
        self.assertNotIn('id="studio-project"', markup)
        self.assertNotIn("studio-workspace.js", markup)

    def test_legacy_scripts_not_published_by_zarc(self):
        destinations = {relative for _, relative in build.DOWNLOADS}
        self.assertNotIn("studio.js", destinations)
        self.assertNotIn("studio-workspace.js", destinations)
        self.assertIn("lab.js", destinations)
        self.assertIn("engineering-studio.html", dict(build.MAIN_PAGES))

    def test_active_trace_does_not_reference_retired_browser_files(self):
        root = Path(__file__).resolve().parents[1]
        links = json.loads((root / "docs/design/engineering-services/candidate-implementation-links.json")
                           .read_text(encoding="utf-8"))["links"]
        retired = {"website/studio.js", "website/studio-workspace.js",
                   "tests/test_studio_workspace.py", "tests/test_studio_portal.py",
                   "tests/studio_browser_journey.py"}
        for link in links:
            with self.subTest(requirement=link["requirement_id"]):
                self.assertFalse(retired.intersection(link.get("source_paths", [])
                                                      + link.get("test_paths", [])))
                self.assertFalse(any(selector.startswith(("tests.test_studio_workspace.",
                                                         "tests.test_studio_portal."))
                                     for selector in link.get("unit_test_ids", [])))


if __name__ == "__main__":
    unittest.main()
