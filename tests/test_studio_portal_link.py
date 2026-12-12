"""Verify the publication links to Studio instead of embedding its editor."""
# SPDX-License-Identifier: MIT
import unittest
from unittest.mock import patch

from website import build, studio_page


class StudioPortalLinkTests(unittest.TestCase):
    def test_external_workspace_and_legacy_compatibility(self):
        with patch.object(studio_page, "status_tags", return_value=""), \
                patch.object(studio_page, "page", side_effect=lambda *args, **kwargs: kwargs["body"]):
            markup = studio_page.studio(object())
        self.assertIn('href="https://github.com/zarc-labs/ZARC-Studio"', markup)
        self.assertIn("/legacy/portal", markup)
        self.assertNotIn('id="workspace-editor"', markup)
        self.assertNotIn('id="studio-project"', markup)
        self.assertNotIn("studio-workspace.js", markup)

    def test_legacy_scripts_not_published_by_zarc(self):
        destinations = {relative for _, relative in build.DOWNLOADS}
        self.assertNotIn("studio.js", destinations)
        self.assertNotIn("studio-workspace.js", destinations)
        self.assertIn("lab.js", destinations)
        self.assertIn("engineering-studio.html", dict(build.MAIN_PAGES))


if __name__ == "__main__":
    unittest.main()
