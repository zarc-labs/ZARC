"""Regression tests for the portal verifier's structural rules."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import unittest
from unittest import mock

from engineering.tooling.publication import verify_site as site_check
from website import build as portal


class MarkupTests(unittest.TestCase):
    def parse(self, markup):
        page = site_check.Page(Path("sample.html"), "sample.html")
        page.feed(markup)
        page.close()
        return page

    def test_every_main_landmark_is_counted(self):
        # A Boolean cannot distinguish one landmark from two, which is the
        # difference the publication rule is about.
        self.assertEqual(self.parse("<main></main>").mains, 1)
        self.assertEqual(self.parse("<main></main><main></main>").mains, 2)
        self.assertEqual(self.parse("<div></div>").mains, 0)

    def test_controls_record_every_naming_mechanism(self):
        page = self.parse('<label for="a">A</label><input id="a">'
                          '<label>B <input id="b"></label>'
                          '<input id="c" aria-label="C">'
                          '<input id="d" aria-labelledby="e"><span id="e">E</span>')
        self.assertEqual([(row[1], row[2], row[3], row[4]) for row in page.controls],
                         [("a", "", "", False), ("b", "", "", True),
                          ("c", "C", "", False), ("d", "", "e", False)])
        self.assertIn("e", page.ids)

    def test_svg_references_are_retained_for_existence_checks(self):
        page = self.parse('<svg role="img" aria-labelledby="title"><title id="title">T</title></svg>')
        self.assertEqual(page.svgs, [("img", "", "title")])

    def test_scripts_and_stylesheets_are_inventoried(self):
        page = self.parse('<link rel="stylesheet" href="/ZARC/style.css">'
                          '<script src="/ZARC/app.js"></script>')
        self.assertEqual(page.assets, ["/ZARC/style.css", "/ZARC/app.js"])

    def test_list_cells_are_checked_member_by_member(self):
        # `Consumer` and `Interface_IDs` are semicolon lists of identities, so the
        # joined string never appears in the rendered page.
        rendered = "CMP-002 CMP-024 INT-001 INT-023"
        self.assertTrue(site_check._renders("CMP-002;CMP-024", rendered))
        self.assertTrue(site_check._renders("INT-001;INT-023", rendered))
        self.assertFalse(site_check._renders("CMP-002;CMP-099", rendered))
        self.assertFalse(site_check._renders("missing prose", rendered))


class SitemapTests(unittest.TestCase):
    def document(self, *paths):
        return ('<?xml version="1.0" encoding="UTF-8"?>'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                + "".join(f"<url><loc>{site_check.SITE}/{path}</loc></url>" for path in paths)
                + "</urlset>")

    def test_duplicate_entries_remain_countable(self):
        listed, errors = site_check.sitemap_locations(self.document("a.html", "a.html"))
        self.assertEqual(listed["a.html"], 2)
        self.assertEqual(errors, [])

    def test_directory_and_root_locations_name_pages(self):
        listed, errors = site_check.sitemap_locations(self.document("", "de/"))
        self.assertEqual(sorted(listed), ["de/index.html", "index.html"])
        self.assertEqual(errors, [])

    def test_malformed_and_foreign_locations_are_reported(self):
        listed, errors = site_check.sitemap_locations("<urlset><loc>")
        self.assertIn("not well-formed", errors[0])
        self.assertEqual(listed, {})
        _, errors = site_check.sitemap_locations(self.document("").replace(
            site_check.SITE, "https://example.invalid/ZARC"))
        self.assertIn("outside the site origin", errors[0])


class RouteTests(unittest.TestCase):
    def site(self):
        return type("Site", (), {"requirements": []})()

    def test_a_repeated_route_is_a_conflict_not_a_page(self):
        with mock.patch.object(portal, "MAIN_PAGES",
                               [("index.html", None), ("index.html", None)]):
            with self.assertRaisesRegex(SystemExit, "duplicate page routes"):
                portal.routes(self.site())

    def test_requirement_records_are_routes(self):
        site = type("Site", (), {"requirements": [{"ID": "ZARC-X-001"}]})()
        self.assertIn("requirements/ZARC-X-001.html", portal.routes(site))


if __name__ == "__main__":
    unittest.main()
