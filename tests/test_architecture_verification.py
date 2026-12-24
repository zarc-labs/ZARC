"""Regression tests for the architecture verifier's explicit entry point."""
# SPDX-License-Identifier: Apache-2.0
import contextlib
import importlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.tooling.architecture import verify_architecture as check


class ArchitectureVerificationTests(unittest.TestCase):
    def test_import_does_not_run_verification(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
            importlib.reload(check)
        self.assertEqual(stream.getvalue(), "")

    def test_register_exact_draft_population(self):
        rows = check.REGISTER_ROW.findall((check.ARCH / "README.md").read_text(encoding="utf-8"))
        self.assertEqual([row[0] for row in rows], [f"ARC-{i:03d}" for i in range(1, 31)])
        self.assertEqual({row[3].strip() for row in rows}, {"Draft"})

    def test_csv_refuses_missing_and_duplicate_columns(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.csv"
            for value in ("id,id\na,b\n", "id,value\na\n", "id,value\na,b,c\n"):
                path.write_text(value, encoding="utf-8")
                with self.assertRaises(ValueError):
                    check.read_csv(path)

    def test_current_package(self):
        self.assertEqual(check.verify(), [])


class GithubRelativeLinkTests(unittest.TestCase):
    """The .github/ sweep must stay load-bearing, not merely present.

    These three links shipped dangling precisely because no gate resolved a relative
    link against its containing directory under .github/, so a repository-root-relative
    destination looked fine to every existing checker.
    """

    def test_shipped_templates_have_no_unresolved_relative_links(self):
        problems = check.unresolved_relative_links(check.ROOT / ".github")
        self.assertEqual(
            [(p.relative_to(check.ROOT).as_posix(), t) for p, t in problems], [])

    def test_repository_root_relative_destination_is_detected(self):
        # The exact defect class that escaped: correct path, wrong base directory.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            template = root / ".github" / "ISSUE_TEMPLATE"
            template.mkdir(parents=True)
            (root / "docs").mkdir()
            (root / "docs" / "README.md").write_text("body\n", encoding="utf-8")
            (template / "f.md").write_text("[req](docs/README.md)\n", encoding="utf-8")
            found = check.unresolved_relative_links(template, root)
            self.assertEqual([t for _, t in found], ["docs/README.md"])

    def test_parent_traversal_out_of_the_scanned_directory_is_allowed(self):
        # ../../CONTRIBUTING.md from .github/ISSUE_TEMPLATE is a valid link: containment
        # is measured against the repository root, so a correct sibling link must not be
        # reported merely because it leaves the directory under scan.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            template = root / ".github" / "ISSUE_TEMPLATE"
            template.mkdir(parents=True)
            (root / "CONTRIBUTING.md").write_text("body\n", encoding="utf-8")
            (template / "f.md").write_text("[c](../../CONTRIBUTING.md)\n", encoding="utf-8")
            self.assertEqual(check.unresolved_relative_links(template, root), [])

    def test_non_repository_destinations_are_skipped(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".github").mkdir()
            (root / ".github" / "f.md").write_text(
                "[a](https://example.com/x.md) [b](mailto:go@x.y) [c](#anchor)\n",
                encoding="utf-8")
            self.assertEqual(
                check.unresolved_relative_links(root / ".github", root), [])

    def test_pattern_actually_matches_before_the_passing_assertions(self):
        # Guards the suite above against passing because nothing was ever scanned.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".github").mkdir()
            (root / ".github" / "f.md").write_text("[gone](missing.md)\n", encoding="utf-8")
            self.assertEqual(
                [t for _, t in check.unresolved_relative_links(root / ".github", root)],
                ["missing.md"])


class ExecutiveSummaryCountTests(unittest.TestCase):
    """The executive summary publishes inventory numbers, so they are held to the tree.

    The summary once stated "30 chapters" for a package holding 28 numbered chapter files,
    because the figure had been copied from the 30-row deliverable register, where ARC-018 and
    ARC-019 name the `adr/` and `traceability/` directories rather than chapters.
    """

    def setUp(self):
        self.summary = (check.ROOT / "docs" / "overview" / "executive-summary.md").read_text(
            encoding="utf-8")
        self.chapters = sorted(path.name for path in check.ARCH.glob("[0-9][0-9]-*.md"))
        self.adrs = sorted(path.name for path in (check.ARCH / "adr").glob("ADR-*.md"))

    def test_stated_counts_match_the_chapter_and_adr_inventory(self):
        self.assertIn(f"{len(self.chapters)} numbered chapters, {len(self.adrs)} ADRs", self.summary)
        self.assertIn(f"Architecture ({len(self.chapters)} chapters, {len(self.adrs)} ADRs)",
                      self.summary)

    def test_the_stated_numbers_are_not_the_register_row_count(self):
        # A register row is not a chapter. If the two ever coincide, this assertion is the
        # first to notice that the test has stopped discriminating.
        rows = check.REGISTER_ROW.findall((check.ARCH / "README.md").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 30)
        self.assertNotEqual(len(self.chapters), len(rows))
        self.assertNotIn(f"{len(rows)} chapters", self.summary)

    def test_the_inventory_is_the_shape_the_summary_describes(self):
        # Guards both assertions above against passing on an empty or renamed tree.
        self.assertEqual([name[:2] for name in self.chapters],
                         [f"{index:02d}" for index in [*range(1, 18), *range(20, 31)]])
        self.assertGreater(len(self.adrs), 0)


if __name__ == "__main__":
    unittest.main()
