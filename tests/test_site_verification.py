"""Regression tests for the portal verifier's structural rules."""
# SPDX-License-Identifier: Apache-2.0
import contextlib
import csv
import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from engineering.tooling.publication import verify_deployed_site as deployed_site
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
        header = (Path(__file__).resolve().parents[1] / "docs" / "architecture"
                  / "components.csv").read_text(encoding="utf-8-sig").splitlines()[0]
        self.assertEqual(tuple(next(csv.reader([header]))), self.COLUMNS,
                         "a register column needs a published field and this list")


class DeployedPortalFreshnessTests(unittest.TestCase):
    """The gate that compares the deployed Pages artifact to main (PRD-238).

    Nothing in `.github/workflows` read the deployed site, so a green main proved nothing
    about the public portal. The live measurement this class is built on, taken
    2026-12-24 by `GET https://zarc-labs.github.io/ZARC/`: HTTP 200, 40949 bytes, carrying
    the meta tag reproduced verbatim below and naming a revision 292 commits behind `main`
    (`python -m engineering.tooling.publication.verify_deployed_site` printed exactly that).
    Those are recorded bytes, not a stand-in for a comparison that was never run.
    """

    REPO = Path(__file__).resolve().parents[1]
    MEASURED_TAG = ('<meta name="zarc-source-revision" '
                    'content="f1ce97117f89cc1e6fb2eee16fb7063dde36ca5a">')
    MEASURED_REVISION = "f1ce97117f89cc1e6fb2eee16fb7063dde36ca5a"

    def test_the_measured_marker_parses_to_the_measured_revision(self):
        self.assertEqual(deployed_site.parse_source_revision(
            "<!doctype html><html><head>" + self.MEASURED_TAG + "</head>"), self.MEASURED_REVISION)

    def test_attribute_order_does_not_hide_the_revision(self):
        swapped = '<meta content="%s" name="zarc-source-revision">' % self.MEASURED_REVISION
        self.assertEqual(deployed_site.parse_source_revision(swapped), self.MEASURED_REVISION)

    def test_an_artifact_without_the_marker_is_refused_not_guessed(self):
        with self.assertRaises(deployed_site.DeploymentCheckError):
            deployed_site.parse_source_revision("<html><head><title>portal</title></head>")
        with self.assertRaises(deployed_site.DeploymentCheckError):
            deployed_site.parse_source_revision('<meta name="zarc-source-revision" content="">')
        with self.assertRaises(deployed_site.DeploymentCheckError):
            deployed_site.parse_source_revision(
                '<meta name="zarc-source-revision" content="main">')

    def test_relation_measures_history_line_and_distance(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            def run(*arguments):
                return subprocess.run(("git", "-C", str(root), *arguments), check=True,
                                       capture_output=True, text=True).stdout.strip()
            run("init", "-q")
            for name in ("a", "b", "c"):
                (root / f"{name}.txt").write_text(name, encoding="utf-8")
                run("add", "-A")
                run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", name)
            head, first = run("rev-parse", "HEAD"), run("rev-parse", "HEAD~2")
            self.assertEqual(deployed_site.relation(root, first, head),
                             {"on_main_line": True, "commits_behind": 2, "reason": ""})
            self.assertEqual(deployed_site.relation(root, head, head),
                             {"on_main_line": True, "commits_behind": 0, "reason": ""})
            run("checkout", "-q", "-b", "side", first)
            (root / "side.txt").write_text("side", encoding="utf-8")
            run("add", "-A")
            run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "side")
            self.assertFalse(deployed_site.relation(root, run("rev-parse", "HEAD"),
                                                    head)["on_main_line"])
            self.assertEqual(deployed_site.relation(root, "f" * 40, head)["on_main_line"], None)

    def test_verdicts_separate_drift_from_foreign_bytes(self):
        head = "1" * 40
        self.assertEqual(deployed_site.classify(head, head, {"on_main_line": True,
                                                            "commits_behind": 0}), "current")
        self.assertEqual(deployed_site.classify("2" * 40, head, {"on_main_line": True,
                                                                "commits_behind": 5}),
                         "within-recorded-drift")
        self.assertEqual(deployed_site.classify("2" * 40, head, {"on_main_line": True,
                                                                "commits_behind": 5},
                                                ceiling=4), "drift")
        self.assertEqual(deployed_site.classify("2" * 40, head, {"on_main_line": False,
                                                                "commits_behind": None}), "foreign")
        self.assertEqual(deployed_site.classify("2" * 40, head, {"on_main_line": None,
                                                                "commits_behind": None}), "unavailable")

    def test_the_recorded_drift_is_a_ratchet_that_new_drift_breaks(self):
        self.assertEqual(deployed_site.classify(
            self.MEASURED_REVISION, "2" * 40,
            {"on_main_line": True, "commits_behind": deployed_site.DRIFT_CEILING}),
            "within-recorded-drift")
        self.assertEqual(deployed_site.classify(
            self.MEASURED_REVISION, "2" * 40,
            {"on_main_line": True, "commits_behind": deployed_site.DRIFT_CEILING + 1}), "drift")

    def test_check_runs_end_to_end_and_stale_bytes_exit_nonzero(self):
        # The drift limb of the exit-code test above drives a mocked check(), so nothing proved that
        # a real deployed document, read through fetch and measured against a real commit graph,
        # reaches a failing exit. This is that limb, deterministic and offline: fetch is the only
        # patched part, and the revision it reports is a commit this test actually made.
        with TemporaryDirectory() as directory:
            root = Path(directory)
            def run(*arguments):
                return subprocess.run(("git", "-C", str(root), *arguments), check=True,
                                      capture_output=True, text=True).stdout.strip()
            run("init", "-q")
            (root / "base.txt").write_text("base", encoding="utf-8")
            run("add", "-A")
            run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
            (root / "next.txt").write_text("next", encoding="utf-8")
            run("add", "-A")
            run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "next")
            head, previous = run("rev-parse", "HEAD"), run("rev-parse", "HEAD~1")
            run("checkout", "-q", "-b", "side", previous)
            (root / "side.txt").write_text("side", encoding="utf-8")
            run("add", "-A")
            run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "side")
            foreign = run("rev-parse", "HEAD")

            def serve(revision):
                document = ('<!doctype html><html><head><meta name="zarc-source-revision" '
                            'content="%s"></head></html>' % revision)
                return lambda *a, **k: (200, len(document), document)

            def arguments(ceiling):
                return ["--root", str(root), "--admitted", head, "--ceiling", str(ceiling)]

            for label, revision, ceiling, verdict, code in (
                    ("current", head, 1, "current", 0),
                    ("one behind, inside the ratchet", previous, 1, "within-recorded-drift", 0),
                    ("one behind, ratchet exhausted", previous, 0, "drift", 1),
                    ("off main's line", foreign, 1, "foreign", 1)):
                with self.subTest(case=label), \
                        mock.patch.object(deployed_site, "fetch", serve(revision)), \
                        contextlib.redirect_stdout(io.StringIO()):
                    report = deployed_site.check(root, admitted=head, ceiling=ceiling)
                    self.assertEqual(report["verdict"], verdict, report)
                    self.assertEqual(report["deployed_revision"], revision)
                    self.assertEqual(report["drift_ceiling"], ceiling)
                    self.assertEqual(deployed_site.main(arguments(ceiling)), code)

    def test_the_measured_stale_artifact_fails_the_gate_against_this_tip(self):
        # The register's whole premise: the portal was serving f1ce9711 while main had moved past it.
        # Those are recorded live bytes, so pushing them through the real check() against this
        # checkout's own commit graph is a measured verdict, not a mocked one. Only fetch is patched.
        available = subprocess.run(("git", "-C", str(self.REPO), "cat-file", "-e",
                                    self.MEASURED_REVISION + "^{commit}"), capture_output=True)
        if available.returncode != 0:
            self.skipTest("the deployed revision is not an object in this checkout (shallow clone)")
        tip = subprocess.run(("git", "-C", str(self.REPO), "rev-parse", "HEAD"), check=True,
                             capture_output=True, text=True).stdout.strip()
        document = ("<!doctype html><html><head>" + self.MEASURED_TAG + "</head></html>")
        with mock.patch.object(deployed_site, "fetch",
                               lambda *a, **k: (200, len(document), document)), \
                contextlib.redirect_stdout(io.StringIO()):
            report = deployed_site.check(self.REPO, admitted=tip)
            self.assertEqual(report["deployed_revision"], self.MEASURED_REVISION)
            self.assertTrue(report["on_main_line"], report)
            self.assertGreater(report["commits_behind"], report["drift_ceiling"],
                               "the recorded stale artifact is inside the ratchet; either the "
                               "ceiling moved or this checkout is not descended from it")
            self.assertEqual(report["verdict"], "drift")
            self.assertEqual(deployed_site.main(["--root", str(self.REPO), "--admitted", tip]), 1)

    def test_exit_codes_separate_fresh_from_stale_from_unreachable(self):
        with mock.patch.object(deployed_site, "check", return_value={"verdict": "current"}):
            self.assertEqual(deployed_site.main(["--root", str(self.REPO)]), 0)
        with mock.patch.object(deployed_site, "check", return_value={"verdict": "drift"}):
            self.assertEqual(deployed_site.main(["--root", str(self.REPO)]), 1)
        with mock.patch.object(deployed_site, "check",
                               side_effect=deployed_site.DeploymentCheckError("no route to host")):
            self.assertEqual(deployed_site.main(["--root", str(self.REPO)]), 2)

    def test_the_fetch_is_read_only_and_bounded(self):
        self.assertEqual(deployed_site.PORTAL_URL, "https://zarc-labs.github.io/ZARC/")
        self.assertLessEqual(deployed_site.MAX_BYTES, 4 * 1024 * 1024)
        source = Path(deployed_site.__file__).read_text(encoding="utf-8")
        self.assertIn('method="GET"', source)
        self.assertNotIn("data=", source)

class PublishedTreeBoundaryTests(unittest.TestCase):
    """The two published trees and the root rule that joins them are one declared boundary.

    `src/website/` generates the site and reads its static assets out of the repository-root
    `website/` tree, which is deliberately not packaged. Nothing in a wheel can express that, so
    the connection is arithmetic: three files at three different depths each walk up to the
    checkout root. These cases pin the arithmetic, the single input manifest and the guide that
    records it, so moving a file changes a test instead of silently redefining `ROOT`.
    """

    ROOT = Path(__file__).resolve().parents[1]

    def test_the_three_root_derivations_reach_the_same_directory(self):
        from engineering.tooling.publication import build_requirements_site, verify_site
        from website.data import ROOT as package_root
        self.assertEqual(package_root, verify_site.ROOT)
        self.assertEqual(verify_site.ROOT, build_requirements_site.ROOT)
        self.assertEqual(package_root, self.ROOT)
        self.assertTrue((package_root / "website" / "vendor").is_dir(),
                        "the static tree the generator reads is gone from the root")

    def test_the_depth_is_load_bearing_not_decoration(self):
        from engineering.tooling.publication import verify_site
        shallower = Path(verify_site.__file__).resolve().parents[3]
        self.assertNotEqual(shallower, verify_site.ROOT,
                            "one level off and ROOT names src/, not the checkout")
        self.assertTrue((shallower / "website").is_dir() or shallower.name == "src")

    def test_the_copy_list_is_one_declared_manifest_of_inputs_that_exist(self):
        self.assertGreaterEqual(len(portal.DOWNLOADS), 20)
        for source, relative in portal.DOWNLOADS:
            with self.subTest(source=str(source)):
                self.assertTrue(source.is_file(), f"declared input is absent: {source}")
                self.assertNotIn("..", Path(relative).parts,
                                 f"{relative} publishes outside the site")
        destinations = [relative for _source, relative in portal.DOWNLOADS]
        self.assertEqual(len(destinations), len(set(destinations)),
                         "two declared inputs claim one published path")

    def test_the_publication_gate_keeps_no_second_asset_list(self):
        # The list above must stay the only statement of what is copied: a second one in the
        # gate is how the two trees start disagreeing.
        text = (self.ROOT / "src" / "engineering" / "tooling" / "publication" /
                "verify_site.py").read_text(encoding="utf-8")
        for token in ("vendor/", "style.css", "app.js", "lab.js", "assets/", "executive.js"):
            self.assertNotIn(token, text, f"the gate duplicates the manifest: {token}")
        self.assertIn('sys.path.insert(0, str(ROOT / "src"))', text,
                      "the gate no longer imports the same website package the build uses")

    def test_the_boundary_is_written_where_a_moving_a_file_would_read_it(self):
        guide = (self.ROOT / "docs" / "guides" / "python-packaging-boundary.md").read_text("utf-8")
        for claim in ("src/website/", "`website/`", "parents[2]", "parents[4]",
                      "DOWNLOADS", "sys.path.insert", "Not packaged"):
            self.assertIn(claim, guide, f"the guide no longer states: {claim}")


if __name__ == "__main__":
    unittest.main()
