"""Regression tests for the requirements portal generator entry point."""
# SPDX-License-Identifier: Apache-2.0
import csv
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "docs" / "requirements"

from engineering.tooling.publication import build_requirements_site


def tree_identity(root):
    """The SHA-256 of every file in a built tree, keyed by relative path."""
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(root.rglob("*")) if path.is_file()}


def read_register(name):
    with (BASELINE / name).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


class BuildRequirementsSiteTests(unittest.TestCase):
    """The registered publication tool builds the same site every time.

    `build_requirements_site` is what the tool catalog exposes as
    `publication build` and what the website links into the portal, yet it had
    no test of its own. A generator whose output drifts between runs would only
    have been noticed by the slow portal build in the smoke workflow, and the
    baseline gate it is required to run would not have been exercised at all.
    """

    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        parent = Path(cls.temporary.name)
        cls.first = parent / "site-first"
        cls.second = parent / "site-second"
        # Both builds run the real controlled-baseline gate: the tool must not
        # publish a portal that skipped it, and the gate is part of the
        # behaviour under test, not a fixture to stub away.
        build_requirements_site.build(cls.first)
        build_requirements_site.build(cls.second)
        cls.first_identity = tree_identity(cls.first)
        cls.second_identity = tree_identity(cls.second)

    def test_two_builds_produce_identical_bytes(self):
        # Determinism is the publication contract: one revision must not yield
        # two different sites, or the published portal cannot be re-verified.
        self.assertTrue(self.first_identity)
        self.assertEqual(self.first_identity, self.second_identity)

    def test_the_published_manifest_matches_the_controlled_baseline(self):
        # The site republishes the baseline manifest; a rewritten or stale copy
        # would publish counts that the registers do not back.
        published = (self.first / "downloads/manifest.json").read_bytes()
        self.assertEqual(published, (BASELINE / "manifest.json").read_bytes())
        counts = json.loads(published.decode("utf-8"))["counts"]
        self.assertEqual(counts["requirements"], len(read_register("requirements.csv")))
        self.assertEqual(counts["clauses"], len(read_register("clauses.csv")))
        self.assertEqual(counts["trace_rows"], len(read_register("trace.csv")))
        self.assertEqual(counts["needs"], len(read_register("needs.csv")))

    def test_every_requirement_record_is_published_as_a_page(self):
        requirements = read_register("requirements.csv")
        detail = sorted(path.name for path in (self.first / "requirements").glob("*.html"))
        self.assertEqual(len(detail), len(requirements))
        for row in requirements:
            with self.subTest(requirement=row["ID"]):
                self.assertIn(f"{row['ID']}.html", detail)
        for landmark in ("index.html", "sitemap.xml", "robots.txt", ".nojekyll",
                         "downloads/engineering-evidence.json", "downloads/approval.json"):
            with self.subTest(landmark=landmark):
                self.assertTrue((self.first / landmark).is_file(), f"{landmark} is not published")

    def test_the_baseline_gate_runs_before_any_page_is_built(self):
        # A generator that silently skipped verify_baseline would publish an
        # unapproved baseline; the call order is the tool's safety property.
        order = []
        with mock.patch.object(build_requirements_site, "verify_baseline",
                               side_effect=lambda: order.append("gate")), \
                mock.patch.object(build_requirements_site, "build_site",
                                  side_effect=OSError("stop after the gate")):
            with self.assertRaisesRegex(OSError, "stop after the gate"):
                build_requirements_site.build(self.second)
        self.assertEqual(order, ["gate"])

    def test_a_non_empty_output_directory_is_refused(self):
        # Rebuilding over a previous tree would mix two sites; the refusal is
        # the guard, and it fires before any page is rendered.
        with mock.patch.object(build_requirements_site, "verify_baseline"):
            with self.assertRaisesRegex(SystemExit, "output directory is not empty"):
                build_requirements_site.build(self.first)

    def test_the_approved_baseline_drift_gate_hands_git_a_pathspec(self):
        """The drift gate is only a gate if git is asked about the baseline directory.

        `str(Path("docs/requirements"))` yields `docs\\requirements` on Windows. Git for Windows
        folds that today, but a git that does not matches no file, `git diff --quiet` exits 0, and
        an APPROVED baseline that moved is published as though it had not. The pathspec is
        therefore asserted as the exact token handed to git, not re-derived with the same call the
        tool uses.
        """
        from website import build
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            baseline = root / "docs" / "requirements"
            baseline.mkdir(parents=True)
            (baseline / "approval.json").write_text(
                json.dumps({"decision": {"status": "APPROVED", "baseline": "v6.0.0"}}),
                encoding="utf-8")
            calls = []

            def fake_run(argv, **kwargs):
                calls.append([str(part) for part in argv])
                return subprocess.CompletedProcess(argv, 0)

            with mock.patch.object(build, "ROOT", root), \
                    mock.patch.object(build, "BASELINE", baseline), \
                    mock.patch.object(build.subprocess, "run", side_effect=fake_run), \
                    mock.patch.object(build.subprocess, "check_output", return_value="deadbeef\n"):
                build.verify_baseline()
            diffs = [argv for argv in calls if argv[:3] == ["git", "diff", "--quiet"]]
            self.assertEqual(len(diffs), 1, f"expected one drift call, got {diffs}")
            self.assertIn("--", diffs[-1])
            pathspec = diffs[-1][diffs[-1].index("--") + 1:]
            self.assertEqual(pathspec, ["docs/requirements"])
            self.assertNotIn("\\", pathspec[0],
                             "the drift gate handed git a Windows filesystem path; a git that "
                             "does not fold backslashes matches nothing and reports no drift")


if __name__ == "__main__":
    unittest.main()