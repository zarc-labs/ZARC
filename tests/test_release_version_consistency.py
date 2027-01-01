"""The product version must exist in one authored place and agree everywhere.

``pyproject.toml`` ``[project] version`` is the single authoritative declaration
of the ``zarc-engineering`` product version. Every other appearance either
derives from it (``engineering.local_exchange.__version__``) or restates it for
a human reader (README badge, SECURITY.md supported-versions row, CHANGELOG.md
release heading, and the authored prose sentences swept by
``AuthoredProseVersionTests``). This gate fails closed when a site drifts, when
the authority carries a pre-release suffix, or when a version sweep has disturbed
the requirements baseline that shares the same number space.

It deliberately reads text rather than importing build tooling: the point is to
catch an authored file that no longer matches the authority, not to prove that
setuptools can build. Three legs step outside pure text reading, each for a stated
reason: the prose sweep enumerates its own surfaces with ``git ls-files`` so a newly
authored sentence cannot dodge the gate by not being named, ``PublishedTagProseTests``
runs the H0 CLI once to compare its derived value with the sentence that publishes it,
and the portal leg at the end of this file renders the generated pages, because an
edition-axis label can only be measured where it is published.
"""
# SPDX-License-Identifier: Apache-2.0
import contextlib
import io
import json
import re
from importlib import metadata
from pathlib import Path
import subprocess
import tempfile
from unittest import mock
import unittest

# Added below the existing block rather than inside it: a governance register cites this
# file's import lines by number, and a line inserted above it would move that citation.
import copy
import datetime as dt

import engineering.local_exchange as local_exchange

ROOT = Path(__file__).resolve().parents[1]
AUTHORITY_PATH = ROOT / "pyproject.toml"
README_PATH = ROOT / "README.md"
SECURITY_PATH = ROOT / "SECURITY.md"
CHANGELOG_PATH = ROOT / "CHANGELOG.md"

# The same plain three-part shape that interfaces/schemas/engineering-exchange/
# delivery.json and the recipient verifier require of ``engine_version``.
PLAIN_VERSION = re.compile(r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}")

# A released product version carries no pre-release qualifier. The OAIF upstream
# review candidate (``0.1.0-candidate.1``) is a different namespace entirely and
# is never read here.
RELEASE_SUFFIX = re.compile(r"-(rc|candidate|draft|alpha|beta|dev|post|preview)", re.IGNORECASE)

PROJECT_VERSION = re.compile(r"\s*version\s*=\s*[\"'](?P<version>[^\"']*)[\"']\s*$")
README_BADGE = re.compile(
    r"\[!\[Software (?P<label>[^\]]*)\]\("
    r"https://img\.shields\.io/badge/version-(?P<shield>[^-]+)-blue\.svg\)\]\(pyproject\.toml\)")
README_REQUIREMENTS_BADGE = re.compile(
    r"\[!\[Requirements (?P<label>[^\]]*)\]\("
    r"https://img\.shields\.io/badge/requirements-(?P<shield>[^-]+)-blue\.svg\)")
SECURITY_ROW = re.compile(
    r"^\|\s*Software package \(`pyproject\.toml`\)\s*\|\s*(?P<version>[^|]+?)\s*\|", re.MULTILINE)
CHANGELOG_HEADING = re.compile(
    r"^## \[(?P<version>[0-9][^\]]*)\] - (?P<date>\d{4}-\d{2}-\d{2})\s*$", re.MULTILINE)

# The requirements architecture baseline is a separate namespace that must
# survive any product-version edit untouched.
NORMATIVE_REQUIREMENTS_REVISION = "3.0.0"


def read(path: Path) -> str:
    if not path.is_file():
        raise AssertionError(f"expected release-declaring file is missing: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")


def authority(text: str | None = None) -> str:
    """The declared product version, taken only from the ``[project]`` table."""
    body = AUTHORITY_PATH.read_text(encoding="utf-8") if text is None else text
    table = None
    for line in body.splitlines():
        header = re.fullmatch(r"\[([^\]]+)\]", line.strip())
        if header:
            table = header.group(1)
            continue
        if table != "project":
            continue
        match = PROJECT_VERSION.match(line)
        if match:
            return match.group("version")
    raise AssertionError("pyproject.toml declares no [project] version")


class ReleaseVersionConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.declared = authority()

    def test_authority_is_a_plain_unsuffixed_release_version(self):
        self.assertIsNotNone(
            PLAIN_VERSION.fullmatch(self.declared),
            f"authority {self.declared!r} is not a plain X.Y.Z product version")
        self.assertIsNone(
            RELEASE_SUFFIX.search(self.declared),
            f"authority {self.declared!r} still carries a pre-release suffix")

    def test_derived_module_version_equals_authority(self):
        derived = local_exchange.__version__
        self.assertEqual(
            derived, self.declared,
            "engineering.local_exchange.__version__ does not derive from the "
            f"authority: derived {derived!r} but pyproject.toml declares "
            f"{self.declared!r}. The checkout authority is read first, so a "
            "derivation bug rather than an ambient install is the likely cause.")
        self.assertIsNotNone(PLAIN_VERSION.fullmatch(derived))

    def test_cli_version_reports_the_authority(self):
        """`zarc --version` answers with the declared version, not a restated one."""
        from engineering import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["--version"])
        self.assertEqual(code, 0)
        self.assertIn(f"zarc-engineering {self.declared}", out.getvalue())
        self.assertEqual(cli._product_version(), self.declared)
        self.assertEqual(cli._product_version(), local_exchange.__version__,
                         "the console script and the package derivation disagree")
        source = (ROOT / "src" / "engineering" / "cli.py").read_text(encoding="utf-8")
        self.assertNotIn(f'"{self.declared}"', source,
                         "engineering/cli.py now carries a version literal of its own; it must "
                         "read the [project] declaration like every other display")

    def test_cli_version_json_names_the_three_axes(self):
        """One command reads the product version, the source commit and the baseline."""
        from engineering import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["version", "--json"])
        self.assertEqual(code, 0)
        report = json.loads(out.getvalue())
        self.assertEqual(sorted(report), ["product", "requirements_revision",
                                          "source_commit", "surface"])
        self.assertEqual(report["product"], self.declared)
        baseline = json.loads((ROOT / "docs" / "architecture" / "baseline.json")
                              .read_text(encoding="utf-8"))
        self.assertEqual(report["requirements_revision"],
                         baseline["requirements_baseline"]["version"],
                         "the CLI does not read the baseline record the architecture gate checks")
        self.assertNotEqual(report["requirements_revision"], self.declared,
                            "the product version and the requirements revision are separate axes")
        self.assertIn(report["surface"], ("checkout", "installed"))
        if report["surface"] == "checkout":
            self.assertIsNotNone(re.fullmatch(r"[0-9a-f]{40}", report["source_commit"]),
                                 f"source commit {report['source_commit']!r} is not a revision")

    def test_version_fallbacks_are_recorded_not_guessed(self):
        """Outside a checkout the CLI says NOT RECORDED instead of inventing a value."""
        from engineering import cli
        with tempfile.TemporaryDirectory() as scratch:
            absent = Path(scratch)
            self.assertEqual(cli._requirements_revision(absent), cli.NOT_RECORDED)
            self.assertEqual(cli._source_commit(absent), cli.NOT_RECORDED)
        broken = Path(tempfile.mkdtemp(prefix="zarc-baseline-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(broken, ignore_errors=True))
        (broken / "docs" / "architecture").mkdir(parents=True)
        (broken / "docs" / "architecture" / "baseline.json").write_text(
            "{not json", encoding="utf-8")
        self.assertEqual(cli._requirements_revision(broken), cli.NOT_RECORDED)

    def test_checkout_authority_outranks_stale_installed_metadata(self):
        # The single-source-of-truth contract: one authority may not be shadowed by
        # distribution metadata built from an earlier revision, which is what an
        # ambient `pip install` of a pre-1.0.0 tree leaves behind on a workstation.
        with mock.patch.object(
                local_exchange, "_from_installed_metadata",
                return_value="0.1.0") as installed:
            self.assertEqual(local_exchange._resolve_version(), self.declared)
            self.assertFalse(installed.called,
                             "installed metadata was consulted even though the "
                             "checkout authority is readable")

    def test_installed_metadata_is_the_fallback_for_a_wheel(self):
        # Installed without a checkout there is no readable [project] table, so the
        # build-time metadata copy of the authority is the only available value.
        with mock.patch.object(local_exchange, "_AUTHORITY",
                               Path(__file__).resolve().parent / "no-such-pyproject.toml"), \
             mock.patch.object(local_exchange, "_from_installed_metadata",
                               return_value=self.declared):
            self.assertEqual(local_exchange._resolve_version(), self.declared)

    def test_authority_table_identity_is_checked(self):
        # A version key in some other pyproject table, or in an unrelated project's
        # file, must never be read as this product's authority.
        with tempfile.TemporaryDirectory() as tmp:
            decoy = Path(tmp) / "pyproject.toml"
            decoy.write_text('[build-system]\nversion = "9.9.9"\n', encoding="utf-8")
            with mock.patch.object(local_exchange, "_AUTHORITY", decoy):
                self.assertRaises(RuntimeError, local_exchange._from_authority)
            decoy.write_text('[project]\nname = "other-tool"\nversion = "9.9.9"\n',
                             encoding="utf-8")
            with mock.patch.object(local_exchange, "_AUTHORITY", decoy):
                self.assertRaises(RuntimeError, local_exchange._from_authority)

    def test_absent_and_corrupt_authority_are_classified_apart(self):
        # One broad handler made "no checkout here" and "the authority is present but
        # unreadable" a single indistinguishable path. test_authority_table_identity_is_checked
        # above shows a corrupt authority raises RuntimeError out of _from_authority; this
        # shows the resolver keeps that fact instead of dropping it.
        missing = Path(tempfile.gettempdir()) / "zarc-no-such-pyproject.toml"
        self.assertFalse(missing.exists())
        for authority, expected, reason in (
                ("absent", "absent", "FileNotFoundError"),
                ("corrupt", "unreadable", "RuntimeError")):
            with self.subTest(authority=authority):
                readers = {"_from_installed_metadata":
                           mock.Mock(return_value=self.declared)}
                if authority == "absent":
                    readers["_AUTHORITY"] = missing
                    readers["_from_authority"] = mock.Mock(
                        side_effect=FileNotFoundError(2, "No such file or directory"))
                else:
                    readers["_from_authority"] = mock.Mock(
                        side_effect=RuntimeError("no [project] version in pyproject.toml"))
                with mock.patch.multiple(local_exchange, **readers):
                    self.assertEqual(local_exchange._resolve_version(), self.declared)
                provenance = local_exchange.version_provenance()
                self.assertEqual(provenance["version"], self.declared)
                self.assertEqual(provenance["source"], "installed-metadata")
                first = provenance["attempts"][0]
                self.assertEqual(first["source"], "pyproject-authority")
                self.assertEqual(first["outcome"], expected)
                self.assertEqual(first["reason"], reason)
                self.assertTrue(first["detail"])
                self.assertNotEqual(
                    [attempt["outcome"] for attempt in provenance["attempts"]],
                    ["absent", "accepted"] if expected == "unreadable" else ["unreadable"],
                    "a corrupt authority must not read as an absent one")

    def test_refusal_names_every_source_that_failed(self):
        with mock.patch.multiple(
                local_exchange,
                _AUTHORITY=Path(tempfile.gettempdir()) / "zarc-no-such-pyproject.toml",
                _from_authority=mock.Mock(side_effect=FileNotFoundError(2, "missing")),
                _from_installed_metadata=mock.Mock(
                    side_effect=metadata.PackageNotFoundError("zarc-engineering"))):
            with self.assertRaises(RuntimeError) as caught:
                local_exchange._resolve_version()
        message = str(caught.exception)
        self.assertIn("pyproject-authority=absent(FileNotFoundError)", message)
        self.assertIn("installed-metadata=absent(PackageNotFoundError)", message)
        provenance = local_exchange.version_provenance()
        self.assertIsNone(provenance["version"])
        self.assertIsNone(provenance["source"])
        self.assertEqual([attempt["outcome"] for attempt in provenance["attempts"]],
                         ["absent", "absent"])
        # The accessor hands out a copy, never the live record.
        provenance["attempts"].clear()
        self.assertEqual(
            [attempt["outcome"] for attempt in local_exchange.version_provenance()["attempts"]],
            ["absent", "absent"])

    def test_module_version_remains_overridable(self):
        # The recipient-review and H1 rehearsal suites tamper with the recorded
        # version, so the attribute must stay a plain writable module global
        # rather than a read-only property.
        original = local_exchange.__version__
        try:
            local_exchange.__version__ = "9.9.9"
            self.assertEqual(local_exchange.__version__, "9.9.9")
        finally:
            local_exchange.__version__ = original
        self.assertEqual(local_exchange.__version__, original)

    def test_readme_badge_matches_authority(self):
        match = README_BADGE.search(read(README_PATH))
        self.assertIsNotNone(match, "README.md carries no software version badge")
        self.assertEqual(match.group("label"), self.declared)
        self.assertEqual(match.group("shield"), self.declared)

    def test_security_supported_versions_row_matches_authority(self):
        match = SECURITY_ROW.search(read(SECURITY_PATH))
        self.assertIsNotNone(
            match, "SECURITY.md has no Software package (`pyproject.toml`) row")
        self.assertEqual(match.group("version").strip(), self.declared)

    def test_changelog_declares_the_authority_release(self):
        headings = CHANGELOG_HEADING.findall(read(CHANGELOG_PATH))
        versions = [version for version, _ in headings]
        self.assertIn(
            self.declared, versions,
            f"CHANGELOG.md declares no '## [{self.declared}] - YYYY-MM-DD' heading")
        dated = dict(headings)
        self.assertRegex(dated[self.declared], r"^\d{4}-\d{2}-\d{2}$")

    def test_requirements_baseline_is_not_swept_into_the_product_version(self):
        # ``1.0.0`` already means a superseded requirements baseline in this
        # repository, so the 3.0.0 normative revision must be immune to a
        # product-version edit. The normative trees live at version-agnostic
        # paths, so the immunity is asserted against the recorded revision and
        # the absence of a version-named directory, not against a directory that
        # the de-versioning lift retired on purpose.
        recorded = json.loads(
            (ROOT / "docs" / "architecture" / "baseline.json").read_text(encoding="utf-8"))
        revision = str(recorded["requirements_baseline"]["version"])
        stem = PLAIN_VERSION.search(revision)
        self.assertIsNotNone(
            stem, f"the recorded requirements revision {revision!r} carries no readable release stem")
        self.assertEqual(
            NORMATIVE_REQUIREMENTS_REVISION, stem.group(0),
            f"the recorded requirements revision {revision!r} no longer names "
            f"{NORMATIVE_REQUIREMENTS_REVISION}")
        self.assertNotEqual(
            revision, self.declared,
            "the requirements revision was swept onto the product-version axis")
        for rel in ("docs/requirements/requirements.csv", "docs/architecture/baseline.json"):
            self.assertTrue((ROOT / rel).is_file(),
                            f"the normative file {rel} moved out of the controlled path")
        for rel in (f"docs/requirements/{NORMATIVE_REQUIREMENTS_REVISION}",
                    f"docs/architecture/{NORMATIVE_REQUIREMENTS_REVISION}"):
            self.assertFalse((ROOT / rel).is_dir(),
                             f"a version-named controlled directory reappeared at {rel}")
        match = README_REQUIREMENTS_BADGE.search(read(README_PATH))
        self.assertIsNotNone(match, "README.md no longer badges the requirements revision")
        self.assertEqual(match.group("label"), NORMATIVE_REQUIREMENTS_REVISION)
        self.assertEqual(match.group("shield"), NORMATIVE_REQUIREMENTS_REVISION)

    def test_gate_fails_closed_on_a_stale_duplicate(self):
        # Negative control: a display that no longer follows the authority is
        # detected rather than tolerated.
        drifted = authority(
            '[build-system]\n[project]\nname = "zarc-engineering"\nversion = "0.0.9"\n')
        self.assertNotEqual(drifted, self.declared)
        self.assertIsNotNone(RELEASE_SUFFIX.search("1.0.0-candidate"))
        self.assertIsNone(PLAIN_VERSION.fullmatch("1.0.0-rc1"))
        self.assertIsNone(SECURITY_ROW.search("| Something else | 1.0.0 | x |\n"))


class PortalEditionLabelTests(unittest.TestCase):
    """Portal labels that name the requirements edition must follow the edition axis.

    Four site labels composed the SRS edition from ``website.data.VERSION``, the
    ``zarc-engineering`` product release. While both axes happened to carry
    ``3.0.0`` each rendered a true number for the wrong reason, so the defect was
    invisible until the product axis was bumped to ``4.0.0``. Every label below is
    therefore asserted twice: equal to the edition authority read from
    ``src/runtime/core/CMakeLists.txt``, and absent in its product-shaped form.
    """

    def setUp(self):
        self.declared = authority()

    def test_portal_edition_labels_follow_the_edition_not_the_product_release(self):
        # Local import: website.data derives the authority itself, and since it
        # reads it as text on Python 3.10 the labels are assertable on the floor
        # interpreter rather than skipped there.
        from website import data, overview_pages, project_pages, prototype_plan

        edition = data.srs_edition()
        self.assertTrue(
            edition, "no SRS edition is readable from src/runtime/core/CMakeLists.txt")
        # The non-vacuity guard: these labels are only distinguishable while the
        # axes hold different numbers, and test_version_authority_reconciliation
        # refuses their equality. Should the two ever collide, this fails loudly
        # instead of letting the assertions below pass for the wrong reason.
        self.assertNotEqual(
            edition, self.declared,
            "the portal label test is vacuous while both axes carry the same number")

        site = data.load()
        rendered = {
            "prototype.html": prototype_plan.prototype(site),
            "evolution.html": overview_pages.evolution(site),
            "documentation.html": project_pages.documentation(site),
        }
        self.assertTrue(all(rendered.values()), "a portal page rendered empty")
        # (page, label naming the edition, the same label wrongly composed from
        # the product release). The fourth pair is the row this change moved from a
        # hardcoded edition literal onto the same helper.
        labels = [
            ("prototype.html", f"{edition} terminology revision",
             f"{self.declared} terminology revision"),
            ("evolution.html", f'active requirements</span><span class="stat-note">{edition}<',
             f'active requirements</span><span class="stat-note">{self.declared}<'),
            ("evolution.html", f">{edition} mapping<", f">{self.declared} mapping<"),
            ("evolution.html", f">Architecture {edition}</td>", f">Architecture {self.declared}</td>"),
            ("documentation.html", f"{edition} register README",
             f"{self.declared} register README"),
        ]
        for page, edition_label, product_label in labels:
            with self.subTest(page=page, label=edition_label):
                self.assertIn(edition_label, rendered[page],
                              f"{page} no longer publishes the edition {edition!r}")
                self.assertNotIn(product_label, rendered[page],
                                 f"{page} labels an edition-axis thing with the product "
                                 f"release {self.declared!r}")


class PortalLinkPinningTests(unittest.TestCase):
    """Every GitHub link the portal emits must name the revision it was built from.

    Three live portal links returned 404 because they pointed at an unpinned branch
    path inside a namespace the tree later removed: the portal is not rebuilt on every
    documentation move, so a floating `/main/` href silently decays into a dead
    citation. The builder already carries the build revision as `site.checkout` and
    uses it on other links, so a floating href is an oversight rather than a design.
    """

    FLOATING = re.compile(r"github\.com/zarc-labs/ZARC/(?:blob|tree)/main/")
    PINNED = re.compile(r"github\.com/zarc-labs/ZARC/(?:blob|tree)/(?P<rev>[0-9a-f]{7,40})/")

    def test_no_website_source_emits_a_floating_branch_link(self):
        offenders = []
        for path in sorted((ROOT / "src/website").glob("*.py")):
            text = path.read_text(encoding="utf-8")
            if self.FLOATING.search(text):
                offenders.append(path.name)
        self.assertEqual(offenders, [],
                         "portal sources must interpolate site.checkout, not `main`")

    def test_rendered_pages_pin_every_repository_link(self):
        from website import data, overview, project_pages

        site = data.load()
        rendered = {"index.html": overview.automotive_home(site),
                    "participate.html": project_pages.participate(site)}
        self.assertFalse(any(not page for page in rendered.values()),
                         "a portal page rendered empty")
        for name, page in rendered.items():
            self.assertIsNone(self.FLOATING.search(page),
                              name + " links against a floating branch")
            revisions = self.PINNED.findall(page)
            self.assertTrue(revisions, name + " emits no repository link at all")
            for rev in revisions:
                self.assertTrue(site.checkout.startswith(rev),
                                f"{name} pins {rev}, which is not the build revision "
                                f"{site.checkout}")

    def test_pinned_target_resolves_at_a_published_revision(self):
        # The claim a reader acts on is that the citation resolves. Checked over HTTP against
        # the published tip rather than this local commit, which the remote cannot know yet.
        ls = subprocess.run(["git", "ls-remote", "origin", "refs/heads/main"],
                            capture_output=True, text=True, timeout=60)
        remote = ls.stdout.split()[0]
        paths = ["LICENSE", "LICENSING.md", "docs/architecture",
                 "docs/architecture/26-commercial.md",
                 "docs/architecture/29-external-alignment.md",
                 "simulation/virtual-lab/native-project-execution.md",
                 "docs/governance/engineering-work-packages.md",
                 "docs/governance/engineering-closure-status.md"]
        for path in paths:
            kind = "tree" if "." not in path.rsplit("/", 1)[-1] else "blob"
            url = f"https://github.com/zarc-labs/ZARC/{kind}/{remote}/{path}"
            done = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}",
                                   "-L", url], capture_output=True, text=True, timeout=60)
            self.assertEqual(done.stdout.strip(), "200", url)
        # And the failure mode this pinning removes: a floating path into a retired namespace.
        dead = subprocess.run(
            ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-L",
             "https://github.com/zarc-labs/ZARC/tree/main/docs/architecture/5.0.0"],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(dead.stdout.strip(), "404",
                         "the retired namespace is back, so a floating link is live again")


class PublishedReleaseIdentityTests(unittest.TestCase):
    """The declared version must also face the published tag namespace (PRD-059).

    Every other test in this file compares the authority against repo-internal displays,
    which is why a 4.0.0 authority, a v1.0.0 tag and an artifact three versions behind
    could all be green at once. This class reads the committed release identity record
    (`docs/governance/release-identity-2026-12-25.json`) and reconciles it against the
    live tag namespace over `git ls-remote --tags origin`, the same command the record
    names as its source. It compares NAME SETS, not counts: the rescue `archive/...` refs
    on this remote outnumber the release tags, and a count has already been misread here.

    A disagreement is survivable only while an explicitly recorded exception carries it,
    and an expired or now-false exception is itself a finding. The Releases-API leg of the
    reconciliation is deliberately not a test leg — it runs through
    `python -m engineering.tooling.verification.verify_release_identity --live`, which is
    read-only and whose output the record's freshness ceiling bounds.
    """

    RECORD = ROOT / "docs" / "governance" / "release-identity-2026-12-25.json"

    def setUp(self):
        from engineering.tooling.verification import verify_release_identity as identity
        self.identity = identity
        self.declared = authority()
        self.record = json.loads(self.RECORD.read_text(encoding="utf-8"))
        self.today = dt.date.today()

    def live_tags(self):
        return self.identity.live_release_tags()

    def test_record_reconciles_against_the_live_tag_namespace(self):
        tags = self.live_tags()
        self.assertTrue(tags, "the remote carries no release-shaped tag at all, so the "
                              "published identity cannot be reconciled with anything")
        findings = self.identity.check(copy.deepcopy(self.record), tags, self.today)
        self.assertEqual(findings, [],
                         "release identity is unreconciled: " + "; ".join(findings))
        self.assertEqual(sorted(self.record["tag_namespace"]["release_tags"]), sorted(tags))
        # The record must state the ref listing it could have been fooled by.
        self.assertGreater(self.record["tag_namespace"]["unfiltered_ref_count"],
                           len(self.record["tag_namespace"]["release_tags"]))

    def test_authority_must_equal_the_recorded_declared_version(self):
        self.assertEqual(self.record["authority"]["declared_version"], self.declared)
        drifted = copy.deepcopy(self.record)
        drifted["authority"]["declared_version"] = "0.0.1"
        findings = self.identity.check(drifted, self.live_tags(), self.today)
        self.assertTrue(any("pyproject.toml" in f for f in findings), findings)

    def test_record_carries_a_ref_listing_reading_that_matches_the_live_remote(self):
        # F-02 (deep-review 2026-12-29, lane Z4). The guard above compares
        # `tag_namespace.unfiltered_ref_count` (45, taken 2026-12-25) with the recorded release-tag
        # list, but the record itself disowns that number: `re_measured_2026-12-29.note` states the
        # 2026-12-29 prune retired the `archive/*` and `rescue/*` refs, and a current reading lives in
        # `post_tag_remeasured_2026-12-29`. A guard that consumes a constant the record has superseded
        # cannot fail, which is how a stale count stayed green. This leg re-runs the listing the record
        # names and requires the record to contain at least one reading of that command that still
        # matches the remote, so an unrefreshed record is a finding. It adds a check; it does not
        # loosen the one above.
        command = "git ls-remote --tags origin 'refs/tags/v*'"
        listing = subprocess.run(
            ["git", "ls-remote", "--tags", "origin", "refs/tags/v*"], cwd=str(ROOT),
            capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(listing.returncode, 0, listing.stderr[-300:])
        lines = [line for line in listing.stdout.splitlines() if line.strip()]
        names = self.identity.release_tag_names("\n".join(lines))
        tag_namespace = self.record["tag_namespace"]
        readings = [tag_namespace] + [
            block for key, block in tag_namespace.items()
            if isinstance(block, dict) and "unfiltered_ref_count" in block]
        current = [r for r in readings if r.get("command") == command
                   and r.get("unfiltered_ref_count") == len(lines)]
        self.assertTrue(
            current,
            f"no ref-listing reading in release-identity-2026-12-25.json matches the live remote "
            f"({command} printed {len(lines)} lines, release tags {names}); recorded counts: "
            + ", ".join(f"{r.get('command')}={r.get('unfiltered_ref_count')}" for r in readings))
        # Every reading that claims to match must also state the tag names the remote actually
        # carries, so a count cannot be refreshed while the list beside it rots.
        for reading in current:
            self.assertEqual(sorted(reading["release_tags"]), sorted(names))
        # And a top-level count that no longer matches the remote must be labelled as superseded in
        # the record, not left as the first number a reader finds.
        if tag_namespace["unfiltered_ref_count"] != len(lines):
            self.assertIn(
                "superseded", json.dumps(tag_namespace, ensure_ascii=False),
                "the top-level ref count no longer matches the remote and no block says it is "
                "superseded")

    def test_filtering_ignores_rescue_refs_and_peeled_objects(self):
        listing = "\n".join([
            "aaaa" * 10 + "\trefs/tags/v1.0.0",
            "bbbb" * 10 + "\trefs/tags/v1.0.0^{}",
            "cccc" * 10 + "\trefs/tags/archive/2026-12-18/zarc-residual-final/07-5c5c6932",
            "dddd" * 10 + "\trefs/tags/rescue/wfdecl-56b07541",
            "eeee" * 10 + "\trefs/tags/v4.0.0",
        ])
        self.assertEqual(self.identity.release_tag_names(listing), ["v1.0.0", "v4.0.0"])

    GAP = "declared_version_ahead_of_tag_namespace"

    def open_gap_row(self):
        """The exception as it reads while the disagreement is live, built here rather than read
        from the record so the scenarios below state the same refusal whichever way `origin` moves."""
        return {"id": "SYNTH-version-tag-gap", "kind": self.GAP, "status": "OPEN_OWNER_DECISION",
                "detail": "synthetic fixture: the declared version has no tag on the remote",
                "recorded_at": self.today.isoformat(),
                "recheck_by": (self.today + dt.timedelta(days=30)).isoformat()}

    def without_gap(self):
        record = copy.deepcopy(self.record)
        record["deviations"] = [d for d in record["deviations"] if d.get("kind") != self.GAP]
        return record

    def test_tagging_the_declared_version_makes_the_exception_stale(self):
        # Ref-independent on purpose. The owner directive of 2026-12-27 authorises a tag naming the
        # declared version, so a premise of the form "no such tag exists on origin" is a fact with an
        # expiry date, and a refusal that depends on it silently stops being tested the day the owner
        # acts. Both legs below pass their own tag namespace to `check`, so the rule survives the
        # tagging: keeping the OPEN exception beside a live tag is a defect the gate reports.
        carrying = self.without_gap()
        carrying["deviations"] = carrying["deviations"] + [self.open_gap_row()]
        tagged = ["v1.0.0", f"v{self.declared}"]
        findings = self.identity.check(carrying, tagged, self.today)
        self.assertTrue(any("stale" in f for f in findings), findings)
        # The refusal is about the surviving exception, not about the tag existing: the same
        # namespace reconciles once the record lists both tags and carries no live exception.
        reconciled = self.without_gap()
        reconciled["tag_namespace"]["release_tags"] = list(tagged)
        findings = self.identity.check(reconciled, tagged, self.today)
        self.assertEqual([f for f in findings if "stale" in f or self.GAP in f
                          or "tag namespace on origin" in f], [], findings)

    def test_dropping_the_exception_without_a_tag_is_a_finding(self):
        # The other half of the same rule, also on a supplied namespace: while no tag names the
        # declared version, exactly one OPEN/OWNER-pending exception must carry the disagreement.
        untagged = ["v1.0.0"]
        self.assertNotIn(f"v{self.declared}", untagged)
        findings = self.identity.check(self.without_gap(), untagged, self.today)
        self.assertTrue(any(self.GAP in f for f in findings), findings)
        closed = self.without_gap()
        closed["deviations"] = closed["deviations"] + [
            dict(self.open_gap_row(), status="CLOSED_BY_OWNER")]
        findings = self.identity.check(closed, untagged, self.today)
        self.assertTrue(any("only an OPEN/OWNER-pending exception" in f for f in findings),
                        findings)
        # And a closed exception is not enough even when the tag does exist; the stale finding is
        # raised from the namespace match alone, so no status wording can smuggle it through.
        closed_tagged = self.without_gap()
        closed_tagged["deviations"] = closed_tagged["deviations"] + [
            dict(self.open_gap_row(), status="CLOSED_BY_OWNER")]
        findings = self.identity.check(closed_tagged, ["v1.0.0", f"v{self.declared}"], self.today)
        self.assertTrue(any("stale" in f for f in findings), findings)

    def test_expired_exception_is_a_finding_not_a_waiver(self):
        stale = copy.deepcopy(self.record)
        stale["deviations"][0]["recheck_by"] = "2026-01-01"
        findings = self.identity.check(stale, self.live_tags(), self.today)
        self.assertTrue(any("expired" in f for f in findings), findings)
        old = copy.deepcopy(self.record)
        old["measured_at"] = (self.today - dt.timedelta(days=400)).isoformat()
        findings = self.identity.check(old, self.live_tags(), self.today)
        self.assertTrue(any("days ago" in f for f in findings), findings)

    def test_new_or_retired_release_tag_reds_the_record(self):
        moved = self.live_tags() + ["v4.0.0"]
        findings = self.identity.check(copy.deepcopy(self.record), moved, self.today)
        self.assertTrue(any("tag namespace on origin" in f for f in findings), findings)

    def test_moving_a_live_exception_into_a_retired_block_does_not_silence_it(self):
        """H5: `deviations_retired_<date>` rows are read, and must survive the live measurement."""
        untagged = ["v1.0.0"]
        self.assertNotIn(f"v{self.declared}", untagged)
        smuggled = self.without_gap()
        smuggled["deviations_retired_2026-12-31"] = [dict(
            self.open_gap_row(), retired_at="2026-12-31", retired_by="fixture",
            resolution="asserted resolved")]
        findings = self.identity.check(smuggled, untagged, self.today)
        self.assertTrue(any("retired as a resolved version/tag gap" in f for f in findings), findings)
        self.assertTrue(any(self.GAP in f for f in findings), findings)
        # A retirement with no date and no resolution is a finding even when the gap is closed.
        bare = copy.deepcopy(self.record)
        bare["deviations_retired_2026-12-31"] = [dict(self.open_gap_row())]
        findings = self.identity.check(bare, self.live_tags(), self.today)
        self.assertTrue(any("retired without a dated retirement" in f for f in findings), findings)
        # The committed record's own retirement states both, so the gate stays reconciled.
        self.assertTrue(all(row.get("retired_at") and row.get("resolution")
                            for row in self.record["deviations_retired_2026-12-29"]))
        self.assertEqual(self.identity.check(copy.deepcopy(self.record), self.live_tags(),
                                             self.today), [])

    def test_manifest_must_cover_every_asset_or_record_the_omission(self):
        names = [a["name"] for a in self.record["published_release"]["assets"]]
        self.assertEqual(len(names), len(set(names)))
        covered = self.record["release_sha256sums"]["covers"]
        omitted = [o["name"] for o in self.record["release_sha256sums"]["omissions"]]
        self.assertEqual(sorted(covered + omitted), sorted(names))
        # Premise re-measured 2027-01-01. The only published Release (v6.0.1) ships a manifest
        # that digests BUILD_SHA, so the record claims full coverage; the omission-shaped case
        # that the v1.0.0 record held is run below as a synthetic reading instead, so both
        # directions of the rule stay under test rather than only the one the record happens
        # to be in.
        self.assertIn("BUILD_SHA", covered,
                      "the published manifest no longer digests BUILD_SHA; retarget this leg so "
                      "the omission-shaped case is the live record again")
        self.assertEqual(self.identity.check(copy.deepcopy(self.record),
                                             self.live_tags(), self.today), [])
        # Every published asset is accounted for either way; a silent gap is a finding, and so
        # is an entry count that disagrees with the names beside it.
        dropped = copy.deepcopy(self.record)
        dropped["release_sha256sums"]["covers"] = covered[:-1]
        findings = self.identity.check(dropped, self.live_tags(), self.today)
        self.assertTrue(any("neither covered by the manifest nor recorded" in f
                            for f in findings), findings)
        self.assertTrue(any("manifest entries but names" in f for f in findings), findings)
        # The v1.0.0 shape: an asset the manifest omits is survivable while the omission is
        # stated with a reason, and refused the moment it goes silent.
        legacy = copy.deepcopy(self.record)
        legacy["release_sha256sums"]["covers"] = [n for n in covered if n != "BUILD_SHA"]
        legacy["release_sha256sums"]["entries"] = len(legacy["release_sha256sums"]["covers"])
        legacy["release_sha256sums"]["omissions"] = [dict(o) for o in
                                                     self.record["release_sha256sums"]["omissions"]] + [
            {"name": "BUILD_SHA", "reason": "measured absent from the published manifest, "
                                           "although it names the revision the bytes came from"}]
        self.assertEqual(self.identity.check(legacy, self.live_tags(), self.today), [])
        legacy["release_sha256sums"]["omissions"] = [
            o for o in legacy["release_sha256sums"]["omissions"] if o["name"] != "BUILD_SHA"]
        findings = self.identity.check(legacy, self.live_tags(), self.today)
        self.assertTrue(any("neither covered by the manifest nor recorded" in f
                            for f in findings), findings)
        # A digest manifest always has to state its own exclusion.
        self_exempt = copy.deepcopy(self.record)
        self_exempt["release_sha256sums"]["omissions"] = [
            o for o in self.record["release_sha256sums"]["omissions"]
            if o["name"] != "RELEASE-SHA256SUMS.txt"]
        findings = self.identity.check(self_exempt, self.live_tags(), self.today)
        self.assertTrue(any("must state its own exclusion" in f for f in findings), findings)

    def test_asset_digest_move_is_detected_without_rewriting_history(self):
        live = {a["name"]: a["sha256"] for a in self.record["published_release"]["assets"]}
        self.assertEqual(self.identity.check_platform(self.record, live), [])
        live["certified-distribution.zip"] = "0" * 64
        findings = self.identity.check_platform(self.record, live)
        self.assertTrue(any("digest moved" in f for f in findings), findings)
        del live["BUILD_SHA"]
        findings = self.identity.check_platform(self.record, live)
        self.assertTrue(any("no longer carries an asset named BUILD_SHA" in f
                            for f in findings), findings)

    def test_shipped_manifest_may_only_be_declared_fixed_with_evidence(self):
        # Premise re-measured 2027-01-01: the certified-distribution.zip attached to the only
        # published Release ships a prefix-free provenance/SHA256SUMS whose six entries resolve
        # from the extraction root (`sha256sum -c` exits 0 on this host), so the record now states
        # a verified manifest with PRD-055 closed by that run. The leg keeps its direction -- a
        # fix claimed apart from its evidence must refuse -- by taking the closure away rather
        # than by depending on the defect still being live, and it adds the arithmetic case the
        # v1.0.0 record represented.
        block = self.record["certified_distribution_manifest"]
        self.assertEqual(block["entries_verifiable_from_extraction_root"],
                         block["manifest_entries"],
                         "the record no longer claims a manifest that verifies from the extraction "
                         "root; retarget this leg so the unreadable-shaped case is the live record")
        self.assertEqual(self.identity.check(copy.deepcopy(self.record),
                                            self.live_tags(), self.today), [])
        unclosed = copy.deepcopy(self.record)
        for row in unclosed["deviations"]:
            if row["id"].startswith("PRD-055"):
                row["status"] = "OPEN_OWNER_DECISION"
        findings = self.identity.check(unclosed, self.live_tags(), self.today)
        self.assertTrue(any("PRD-055 deviation must be CLOSED" in f for f in findings),
                        findings)
        for row in unclosed["deviations"]:
            if row["id"].startswith("PRD-055"):
                row["status"] = "CLOSED_MEASURED_2027-01-01"
        findings = self.identity.check(unclosed, self.live_tags(), self.today)
        self.assertEqual([f for f in findings if "extraction" in f], [], findings)
        # A manifest that does not resolve has to account for every entry it cannot read.
        unproved = copy.deepcopy(self.record)
        unproved["certified_distribution_manifest"].update({
            "entries_verifiable_from_extraction_root": 2, "unreadable_entries_measured": 3})
        findings = self.identity.check(unproved, self.live_tags(), self.today)
        self.assertTrue(any("manifest arithmetic does not add up" in f for f in findings), findings)

    def test_sdist_non_reproducibility_stays_stated(self):
        sdist = self.record["reproducibility"]["sdist"]
        self.assertFalse(sdist["identical"])
        self.assertNotEqual(sdist["certified_sha256"], sdist["repeat_sha256"])
        self.assertEqual(sdist["delta_bytes"],
                         sdist["repeat_bytes"] - sdist["certified_bytes"])
        self.assertTrue(sdist["cause"])
        self.assertTrue(sdist["state_surfaces"])
        silent = copy.deepcopy(self.record)
        silent["reproducibility"]["sdist"].pop("cause")
        silent["reproducibility"]["sdist"].pop("state_surfaces")
        findings = self.identity.check(silent, self.live_tags(), self.today)
        self.assertTrue(any("no cause is recorded" in f for f in findings), findings)
        self.assertTrue(any("no surface states it" in f for f in findings), findings)

    def test_recorded_digests_are_digests(self):
        for asset in self.record["published_release"]["assets"]:
            self.assertRegex(asset["sha256"], r"^[0-9a-f]{64}$")
            self.assertGreater(asset["size_bytes"], 0)


# `sys` is imported here rather than with the module's other imports so that the
# governance records citing `tests/test_release_version_consistency.py:498` keep resolving.
import sys

# A version that sits immediately inside a distribution filename names a build artifact rather than
# restating the authority. Placed here rather than with the other patterns so the governance records
# that cite `tests/test_release_version_consistency.py:498` keep pointing at the same line.
DISTRIBUTION_SUFFIX = re.compile(r"(-py\d|_py\d|\.whl|\.tar\.gz|\.tgz|\.dist-info|\.zip|_)")


class AuthoredProseVersionTests(unittest.TestCase):
    """Prose restatements of the authority must follow it, not just the badge and the row.

    Why this class exists (deep-review 2026-12-29, lane Z4, findings F-01 and F-06): the tests
    above read three fixed shapes -- a README badge, a SECURITY.md table row, a CHANGELOG heading.
    Five authored sentences that restate the same number in prose (`README.md` x2, `SECURITY.md`,
    `docs/design/local-engineering/DD-008-development-environment.md` x2) carried the superseded
    value ``4.0.0`` after the owner directive of 2026-12-27 moved the authority to ``6.0.0``, and
    every one of them stayed green because no regex named them. Editing those sentences without
    widening the gate would leave the same drift available to the next bump, so this class sweeps
    the sentence *forms* over the tracked corpus instead of enumerating locations.

    Scope rule, stated so that it can be argued with: the sweep covers live surfaces only. A path
    is treated as dated history -- and therefore exempt, because this estate corrects history by
    adding a dated sibling section rather than by rewriting it -- when it is ``CHANGELOG.md``,
    lives under ``docs/governance/``, lives under ``docs/upstream/`` (an imported third-party
    corpus with its own version namespace), or has a ``YYYY-MM-DD`` date in its file name. That
    exemption is re-proven by ``test_dated_records_are_exempt_by_rule_not_by_accident``: a dated
    record that *would* fail the live rule must be visible to the classifier, so the exemption
    cannot double as a blind spot.
    """

    VER = r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}"
    # The two nouns this repository uses for the product axis. Bare "version" is deliberately not
    # a trigger: measured over the tracked corpus it also belongs to the Zephyr pin, the Renode and
    # SDK pins, the OAIF canonicalisation profile and four extension specifications, none of which
    # share the authority's number space.
    TRIGGER = re.compile(
        r"(?:(?P<name>zarc[-_]engineering)|(?P<noun>(?:product|software)\s+version))"
        r"(?P<gap>[^\n.]{0,28}?)(?P<version>" + VER + r")",
        re.IGNORECASE)

    def tracked_markdown(self):
        listing = subprocess.run(
            ["git", "ls-files", "-z", "*.md"], cwd=str(ROOT),
            capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(listing.returncode, 0, f"git ls-files failed: {listing.stderr[:200]}")
        return [p for p in listing.stdout.split("\x00") if p]

    def is_dated_record(self, rel: str) -> bool:
        name = Path(rel).name
        return (rel == "CHANGELOG.md" or rel.startswith("docs/governance/")
                or rel.startswith("docs/upstream/") or "/audit-snapshots/" in f"/{rel}"
                or re.search(r"\d{4}-\d{2}-\d{2}", name) is not None)

    def claims(self, text: str):
        """Prose (version, context) claims, minus distribution filenames and multi-token gaps."""
        out = []
        for match in self.TRIGGER.finditer(text):
            if re.search(self.VER, match.group("gap")):
                continue
            tail = text[match.end():match.end() + 14]
            if DISTRIBUTION_SUFFIX.match(tail):
                # A version inside a distribution filename names a build artifact, it is not a
                # restatement of the current authority. Only the wheel tail was enumerated here at
                # first, so `zarc_engineering-6.0.0.tar.gz` and `zarc_engineering-6.0.0.dist-info/`
                # were classified as authority claims. Suffix-shaped on purpose: a bare
                # `zarc_engineering-6.0.0` in prose is still a claim, which the control leg below
                # asserts so the exemption cannot widen into a blind spot.
                continue
            out.append((match.group("version"), text[max(0, match.start() - 40):match.end()]))
        return out

    def live_surfaces(self):
        surfaces = {}
        for rel in self.tracked_markdown():
            if self.is_dated_record(rel):
                continue
            found = self.claims((ROOT / rel).read_text(encoding="utf-8", errors="replace"))
            if found:
                surfaces[rel] = found
        return surfaces

    def setUp(self):
        self.declared = authority()

    def test_every_live_prose_claim_equals_the_authority(self):
        surfaces = self.live_surfaces()
        self.assertGreaterEqual(
            len(surfaces), 3,
            "the prose sweep found almost nothing to check, so it is not guarding the surfaces "
            f"it was written for: {sorted(surfaces)}")
        strays = [f"{rel}: {version}" for rel, found in sorted(surfaces.items())
                  for version, _ in found if version != self.declared]
        self.assertEqual(
            strays, [],
            f"prose restates the product version as something other than the authority "
            f"{self.declared}: {strays}")

    def test_stale_prose_is_detected_not_tolerated(self):
        # Negative control on a synthetic copy; nothing is written to the working tree. The three
        # sentence forms the review found stale must each be seen by the classifier.
        drifted = ("The packaging metadata declares the product version of the frozen engineering "
                   "baseline: `zarc-engineering 4.0.0` in `pyproject.toml`. The software version "
                   "(`zarc-engineering 4.0.0`) is independent. Another line prints the derived "
                   "product version, currently `4.0.0`.")
        self.assertEqual([v for v, _ in self.claims(drifted)], ["4.0.0", "4.0.0", "4.0.0"],
                         drifted)
        # Foreign-namespace sentences must not be swept in, or the gate decays into an exemption
        # list maintained by whoever last edited a document.
        self.assertEqual(self.claims("Requirements version 3.0.0 identifies the controlled set."), [])
        self.assertEqual(self.claims("the environment pins version 4.26.0 for the schema package."), [])
        self.assertEqual(
            self.claims("among them `zarc_engineering-1.0.0-py3-none-any.whl`, an sdist"), [])
        # The distribution-suffix rule is suffix-shaped, not a filename-shaped licence to restate the
        # old authority: each shipped name below is exempt, the same number standing in prose is not.
        for shipped in ("built `zarc_engineering-6.0.0.tar.gz` from this tree",
                        "installed metadata lives in `zarc_engineering-6.0.0.dist-info/`",
                        "`zarc_engineering-6.0.0.zip` is the distribution archive"):
            self.assertEqual(self.claims(shipped), [], shipped)
        self.assertEqual(
            [v for v, _ in self.claims("shipped as `zarc_engineering-6.0.0`, current")], ["6.0.0"],
            "the suffix exemption widened past distribution filenames into prose")

    def test_dated_records_are_exempt_by_rule_not_by_accident(self):
        dated_hits = {}
        for rel in self.tracked_markdown():
            if not self.is_dated_record(rel):
                continue
            for version, _ in self.claims(
                    (ROOT / rel).read_text(encoding="utf-8", errors="replace")):
                if version != self.declared:
                    dated_hits.setdefault(rel, []).append(version)
        self.assertTrue(
            dated_hits,
            "no dated record disagrees with the authority, so this leg no longer proves the "
            "exemption is load-bearing; if the corpus has been swept, retire this assertion in "
            "favour of a recorded fixture rather than widening the live sweep to history")

    def test_surfaces_that_restate_the_authority_are_measurable(self):
        # A vacuity guard for the sweep itself: the sentences the review named must still exist.
        surfaces = self.live_surfaces()
        for rel in ("README.md", "SECURITY.md",
                    "docs/design/local-engineering/DD-008-development-environment.md"):
            self.assertIn(rel, surfaces, f"{rel} no longer restates the product version in prose")
        self.assertGreaterEqual(
            len(surfaces["README.md"]), 2,
            "README.md's two authority sentences collapsed into one")


class PublishedTagProseTests(unittest.TestCase):
    """The release-identity sentences must survive the owner actually tagging the version.

    Deep-review 2026-12-29 (lane Z4, F-06) found `README.md:44` and the `SECURITY.md` support row
    publishing "no tag ... is asserted by it" as current state. The owner directive of 2026-12-27
    authorised a tag naming the declared version and one landed on 2026-12-29 -- measured with
    `git ls-remote --tags origin 'refs/tags/v*'` (returns `v1.0.0` and `v6.0.0`) and
    `git for-each-ref refs/tags` (the annotated tag object `d165d12e` peels to commit `53480e6b`,
    an ancestor of `main`; `git tag -v v6.0.0` prints no signature) -- which made both sentences
    false while every version test above stayed green. This class binds the negation-shaped claim
    to the tag namespace recorded in `docs/governance/release-identity-2026-12-25.json`, which the
    reconciliation class above already checks against `origin`.
    """

    RECORD = ROOT / "docs" / "governance" / "release-identity-2026-12-25.json"
    SURFACES = ("README.md", "SECURITY.md")
    NO_TAG = re.compile(r"no tag[^.\n]{0,60}?(?:is |are )?asserted", re.IGNORECASE)

    def setUp(self):
        self.declared = authority()
        self.record = json.loads(self.RECORD.read_text(encoding="utf-8"))
        self.tag_name = f"v{self.declared}"
        self.tagged = self.tag_name in self.record["tag_namespace"]["release_tags"]

    def bare_tag_lines(self, text: str):
        """Lines naming the recorded tag without stating that it carries no signature/release."""
        return [line.strip()[:120] for line in text.splitlines()
                if self.tag_name in line
                and "unsigned" not in line.lower()
                and "no signature" not in line.lower()
                and "records signing" not in line.lower()]

    def test_no_tag_claim_matches_the_recorded_tag_namespace(self):
        for rel in self.SURFACES:
            stale = [line.strip()[:120] for line in read(ROOT / rel).splitlines()
                     if self.NO_TAG.search(line)]
            self.assertEqual(
                stale if self.tagged else [], [],
                f"{rel} still says the declared version has no tag, but "
                f"release-identity-2026-12-25.json records {self.tag_name!r} in the tag namespace")
            if not self.tagged:
                self.assertTrue(
                    stale, f"{rel} stopped stating the untagged position while the recorded tag "
                           f"namespace still has no {self.tag_name!r}")

    def test_a_recorded_tag_is_described_with_its_signature_state(self):
        if not self.tagged:
            # Nothing to require yet; the classifier is exercised either way by the control below,
            # so this leg cannot be silently inert while the namespace moves.
            return
        for rel in self.SURFACES:
            self.assertEqual(self.bare_tag_lines(read(ROOT / rel)), [],
                             f"{rel} mentions {self.tag_name!r} without stating that the tag "
                             "carries no signature, release or acceptance claim")

    def test_signature_state_rule_fires_on_a_bare_mention(self):
        # Negative control for the leg above, on a synthetic sentence so it runs whether or not
        # the recorded namespace currently names the declared version.
        self.assertEqual(
            self.bare_tag_lines(f"The tag `{self.tag_name}` marks the accepted release."),
            [f"The tag `{self.tag_name}` marks the accepted release."],
            "the signature-state classifier stopped seeing a bare tag mention")
        self.assertEqual(
            self.bare_tag_lines(f"The unsigned annotated tag `{self.tag_name}` carries no release."),
            [])

    def test_cli_derived_version_still_matches_the_prose(self):
        # DD-008 publishes the *derived* value ("currently `6.0.0`"), a second hand on the same
        # clock; measure the CLI rather than trust the sentence.
        run = subprocess.run(
            [sys.executable, "-B", "-m", "engineering.local_exchange", "--version"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=180)
        self.assertEqual(run.returncode, 0, run.stderr[-400:])
        self.assertEqual(run.stdout.strip().splitlines()[-1].strip(), self.declared)


if __name__ == "__main__":
    unittest.main()
