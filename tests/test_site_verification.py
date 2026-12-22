"""Regression tests for the portal verifier's structural rules."""
# SPDX-License-Identifier: Apache-2.0
import csv
from pathlib import Path
import unittest
from unittest import mock

from engineering.tooling.publication import verify_site as site_check
from website import architecture_sections as atlas
from website import build as portal
from website import layout
from website.data import Site


def make_site(**overrides):
    """A populated Site without the file system and Git reads of `load()`."""
    fields = {
        "requirements": [{"ID": "ZARC-A-001", "Scope": "H0", "Profile": "P1",
                          "Verification_method": "Inspection",
                          "Stakeholder_needs": "N01", "Evidence": "NOT RUN"}],
        "needs": [{"ID": "N01"}],
        "trace": [{"Requirement_ID": "ZARC-A-001", "Evidence": "NOT RUN"}],
        "allocations": [{"Requirement_ID": "ZARC-A-001", "Disposition": "COMPONENT"}],
        "clauses": [], "capabilities": [], "components": [], "interfaces": [],
        "vocabulary": [], "views": [], "adrs": [], "risks": [], "mappings": [],
    }
    fields.update(overrides)
    site = object.__new__(Site)
    for name, value in fields.items():
        setattr(site, name, value)
    Site.__post_init__(site)
    return site


class DataModelTests(unittest.TestCase):
    def test_a_repeated_identity_is_rejected_not_overwritten(self):
        # A dictionary silently keeps the last row, so the site would publish
        # one record as if it were two.
        with self.assertRaisesRegex(ValueError, "duplicate identity ZARC-A-001"):
            make_site(requirements=[
                {"ID": "ZARC-A-001", "Scope": "H0", "Profile": "P1",
                 "Verification_method": "Inspection", "Stakeholder_needs": "N01",
                 "Evidence": "NOT RUN"},
                {"ID": "ZARC-A-001", "Scope": "H0", "Profile": "P1",
                 "Verification_method": "Inspection", "Stakeholder_needs": "N01",
                 "Evidence": "NOT RUN"}])

    def test_an_undefined_need_reference_is_rejected(self):
        requirement = {"ID": "ZARC-A-001", "Scope": "H0", "Profile": "P1",
                       "Verification_method": "Inspection", "Stakeholder_needs": "N99",
                       "Evidence": "NOT RUN"}
        with self.assertRaisesRegex(ValueError, "undefined stakeholder needs"):
            make_site(requirements=[requirement])

    def test_evidence_run_is_counted_from_the_verification_register(self):
        site = make_site(trace=[{"Requirement_ID": "ZARC-A-001", "Evidence": "RUN"}])
        self.assertEqual(site.counts["evidence_run"], 1)


class LayoutTests(unittest.TestCase):
    def site(self, identifiers=("ZARC-A-001",)):
        return type("Site", (), {"requirement_by_id": {key: {} for key in identifiers}})()

    def test_unresolved_references_stay_visible_beside_known_ones(self):
        # Dropping the unknown token would publish a partial list as complete.
        rendered = layout.req_list(self.site(), "ZARC-A-001; ZARC-Z-999")
        self.assertIn("requirements/ZARC-A-001.html", rendered)
        self.assertIn("ZARC-Z-999", rendered)
        self.assertIn("no controlled requirement record", rendered)

    def test_a_table_row_must_span_the_header(self):
        with self.assertRaisesRegex(ValueError, "row 1 has 1 cells, header has 2"):
            layout.table(["A", "B"], [["1", "2"], ["3"]])
        self.assertIn("<td>1</td>", layout.table(["A"], [["1"]]))

    def test_licence_links_point_at_the_build_commit(self):
        checkout = "a" * 40
        site = type("Site", (), {"checkout": checkout})()
        self.assertEqual(Site.licence_url.fget(site), f"https://github.com/zarc-labs/ZARC/blob/{checkout}/LICENSE")

    def test_german_navigation_marks_english_targets(self):
        nav = layout._nav_html("", "home", "de")
        self.assertIn("Anforderungen (EN)", nav)
        self.assertIn('hreflang="en"', nav)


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


class AtlasRegisterCompletenessTests(unittest.TestCase):
    """The explorers publish registers, not a curated subset of them.

    `verify_site` compares every component cell against the rendered page, but a full
    portal build is the only thing that exercises that path, and the check itself had no
    test. A renderer that quietly drops a column would therefore have been caught only by
    the slow build, and a deleted check by nothing at all.
    """
    COLUMNS = ("Component_ID", "Name", "Subsystem", "Type", "Responsibility",
               "Capability_IDs", "Interface_IDs", "Applicable_Profiles", "Decision",
               "Implementation_Status", "Delegation_Qualifier")

    def site(self, row):
        # No allocation rows: this checks field publication, and the requirement-link
        # projection is covered by the traceability tests.
        return make_site(checkout="0123456789abcdef0123456789abcdef01234567",
                         components=[row], allocations=[])

    def test_the_component_explorer_publishes_every_register_column(self):
        row = {name: f"SENTINEL-{name}" for name in self.COLUMNS}
        rendered = atlas.components(self.site(row))
        for column, value in row.items():
            with self.subTest(column=column):
                self.assertTrue(site_check._renders(value, rendered),
                                f"{column} is not published by the component explorer")

    def test_a_column_the_renderer_omits_is_reported_not_passed(self):
        # Anti-vacuity: the assertion above only means something if an unpublished cell
        # actually fails the predicate the site verifier uses. Same row, one published and
        # one unpublished field, so a predicate that always returned True would be caught.
        row = {name: f"SENTINEL-{name}" for name in (*self.COLUMNS, "Not_Rendered")}
        rendered = atlas.components(self.site(row))
        self.assertTrue(site_check._renders("SENTINEL-Delegation_Qualifier", rendered))
        self.assertFalse(site_check._renders("SENTINEL-Not_Rendered", rendered))

    def test_a_cell_in_another_card_does_not_satisfy_record_verification(self):
        rows = [{"Component_ID": "CMP-A", "Implementation_Status": "NOT_ASSESSED"},
                {"Component_ID": "CMP-B", "Implementation_Status": "NOT_ASSESSED"}]
        parsed = site_check.Page(Path("fixture.html"), "fixture.html")
        parsed.feed('<article id="CMP-A" data-arc-record>CMP-A NOT_ASSESSED</article>'
                    '<article id="CMP-B" data-arc-record>CMP-B</article>')
        self.assertEqual(site_check._omitted_atlas_cells(rows, "Component_ID", parsed),
                         ["CMP-B.Implementation_Status"])

    def test_missing_card_is_reported_even_when_identity_is_elsewhere(self):
        parsed = site_check.Page(Path("fixture.html"), "fixture.html")
        parsed.feed('<p>CMP-A NOT_ASSESSED</p>')
        rows = [{"Component_ID": "CMP-A", "Implementation_Status": "NOT_ASSESSED"}]
        self.assertEqual(site_check._omitted_atlas_cells(rows, "Component_ID", parsed),
                         ["CMP-A.Component_ID"])

    def test_the_expected_columns_are_the_active_component_register(self):
        header = (Path(__file__).resolve().parents[1] / "docs" / "architecture" / "3.0.0"
                  / "components.csv").read_text(encoding="utf-8-sig").splitlines()[0]
        self.assertEqual(tuple(next(csv.reader([header]))), self.COLUMNS,
                         "a register column needs a published field and this list")


if __name__ == "__main__":
    unittest.main()
