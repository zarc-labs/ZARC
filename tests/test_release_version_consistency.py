"""The product version must exist in one authored place and agree everywhere.

``pyproject.toml`` ``[project] version`` is the single authoritative declaration
of the ``zarc-engineering`` product version. Every other appearance either
derives from it (``engineering.local_exchange.__version__``) or restates it for
a human reader (README badge, SECURITY.md supported-versions row, CHANGELOG.md
release heading). This gate fails closed when a site drifts, when the authority
carries a pre-release suffix, or when a version sweep has disturbed the
requirements baseline that shares the same number space.

It deliberately reads text rather than importing build tooling: the point is to
catch an authored file that no longer matches the authority, not to prove that
setuptools can build.
"""
# SPDX-License-Identifier: Apache-2.0
import re
from pathlib import Path
import unittest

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
NORMATIVE_REQUIREMENTS_REVISION = "5.0.0"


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
            f"{self.declared!r}. An installed distribution built from an "
            "earlier revision shadows the checkout; reinstall it or run from "
            "the source path as CI does.")
        self.assertIsNotNone(PLAIN_VERSION.fullmatch(derived))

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
        # repository, so the 5.0.0 normative revision must be immune to a
        # product-version edit.
        self.assertTrue(
            (ROOT / "docs" / "requirements" / NORMATIVE_REQUIREMENTS_REVISION).is_dir(),
            "the normative requirements baseline directory moved")
        self.assertTrue(
            (ROOT / "docs" / "architecture" / NORMATIVE_REQUIREMENTS_REVISION).is_dir(),
            "the normative architecture baseline directory moved")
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


if __name__ == "__main__":
    unittest.main()
