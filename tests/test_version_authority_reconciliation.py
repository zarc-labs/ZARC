# SPDX-License-Identifier: Apache-2.0
"""Reconcile the three version authorities that coexist in this repository.

There is no single ZARC version. Three independent numbers are declared in
three different files, and until now nothing read them together:

* the **product** version, `pyproject.toml` `[project] version`, which names the
  `zarc-engineering` Python distribution and is the authority guarded by
  `tests/test_release_version_consistency.py` for README/SECURITY/CHANGELOG;
* the **native runtime** version, `project(ZarcNative VERSION ...)` in
  `src/runtime/core/CMakeLists.txt`, whose own comment says it "denotes the SRS
  edition only" and is not a conformance claim;
* the **requirements/architecture baseline**, `requirements_baseline.version`
  and `architecture_baseline` in `docs/architecture/baseline.json`, which
  names the normative SRS edition the documents under `docs/requirements/` and
  `docs/architecture/` are filed against.

The relationship this gate holds is the documented one, not an equality the
authors happen to enjoy today: the native version must equal the release segment
of the requirements baseline, because both name the same SRS edition and the
native directory tree is named after it; the requirements baseline may carry a
pre-release qualifier while the native version may not; and the product version
is a separate namespace that must not be swept into either.

A silent divergence - someone bumping `ZarcNative` to 5.1.0, or re-tagging the
baseline, or renaming a requirements directory - fails here. Nothing in this file
edits a version string.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT_PATH = ROOT / "pyproject.toml"
NATIVE_CMAKE_PATH = ROOT / "src" / "runtime" / "core" / "CMakeLists.txt"
BASELINE_PATH = ROOT / "docs" / "architecture" / "baseline.json"

PROJECT_TABLE = re.compile(r"^\[project\]$", re.MULTILINE)
TABLE_START = re.compile(r"^\[", re.MULTILINE)
ASSIGNED_VERSION = re.compile(
    r"""^\s*version\s*=\s*["'](?P<version>[^"']+)["']\s*$""", re.MULTILINE)
NATIVE_PROJECT = re.compile(
    r"project\(\s*(?P<name>[A-Za-z_][\w]*)\s+VERSION\s+(?P<version>[0-9][0-9.]*)"
    r"(?P<suffix>[^)\s]*)", re.IGNORECASE)
# The semantic claim the native build file makes about its own number. If it is
# ever re-purposed into a product or conformance version, this sentence moves,
# and the reconciliation below stops meaning what it says.
NATIVE_SEMANTICS = "the version denotes the SRS edition only"

RELEASE_SEGMENT = re.compile(r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)"
                             r"\.(?P<patch>0|[1-9]\d*)(?:[-.+](?P<pre>.*))?$")
PRE_RELEASE = re.compile(r"[-.+](rc|candidate|draft|alpha|beta|dev|post|preview)",
                         re.IGNORECASE)


def read_text(path: Path) -> str:
    assert path.is_file(), f"version authority file is missing: {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def product_version(text: str) -> str:
    """The `[project] version` value, scoped to that table so build or tool
    tables carrying their own `version` key cannot answer this question."""
    match = PROJECT_TABLE.search(text)
    assert match, "pyproject.toml declares no [project] table"
    following = TABLE_START.search(text, match.end() + 1)
    body = text[match.end():following.start()] if following else text[match.end():]
    assigned = ASSIGNED_VERSION.search(body)
    assert assigned, "the [project] table declares no version"
    return assigned.group("version")


def native_version(text: str) -> tuple[str, str]:
    """`(name, version)` from the single `project(... VERSION ...)` call."""
    matches = list(NATIVE_PROJECT.finditer(text))
    assert len(matches) == 1, (
        f"expected exactly one native project() version declaration, found {len(matches)}")
    return matches[0].group("name"), matches[0].group("version") + matches[0].group("suffix")


def release_of(version: str) -> str:
    """The numeric `X.Y.Z` part of a version, with any qualifier removed."""
    match = RELEASE_SEGMENT.match(version.strip())
    assert match, f"{version!r} is not a recognisable X.Y.Z[qualifier] version"
    return f"{match.group('major')}.{match.group('minor')}.{match.group('patch')}"


def qualifiers_of(version: str) -> str:
    match = RELEASE_SEGMENT.match(version.strip())
    assert match, f"{version!r} is not a recognisable X.Y.Z[qualifier] version"
    return match.group("pre") or ""


def divergences(product: str, native: str, requirements: str, architecture: str) -> list[str]:
    """Every way the three authorities break the documented relationship.

    Kept as a pure function so the negative controls can feed it a drift that
    does not exist in the tree and prove the comparison is load-bearing rather
    than a tautology about today's numbers.
    """
    found = []
    if release_of(native) != release_of(requirements):
        found.append(f"native {native} and requirements {requirements} name different "
                     "SRS editions")
    if release_of(native) != release_of(architecture):
        found.append(f"native {native} and architecture baseline {architecture} name "
                     "different SRS editions")
    if qualifiers_of(native):
        found.append(f"native version {native} carries a pre-release qualifier")
    if not PRE_RELEASE.search(requirements):
        found.append(f"requirements baseline {requirements} no longer advertises its "
                     "draft status")
    if release_of(product) == release_of(native):
        found.append(f"product version {product} collided with the native SRS edition "
                     "namespace")
    if qualifiers_of(product):
        found.append(f"declared product release {product} carries a pre-release qualifier")
    return found


class VersionAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.pyproject = read_text(PYPROJECT_PATH)
        self.native_text = read_text(NATIVE_CMAKE_PATH)
        self.baseline = json.loads(read_text(BASELINE_PATH))
        self.product = product_version(self.pyproject)
        native_name, native_value = native_version(self.native_text)
        self.native_name = native_name
        self.native = native_value
        self.requirements = str(self.baseline["requirements_baseline"]["version"])
        self.architecture = str(self.baseline["architecture_baseline"])

    def test_all_three_authorities_are_present_and_readable(self):
        # Positive control against a silently empty read: each authority is a
        # non-empty version-shaped string sourced from a real file.
        for label, value in (("product", self.product), ("native", self.native),
                             ("requirements", self.requirements),
                             ("architecture", self.architecture)):
            with self.subTest(authority=label):
                self.assertTrue(value.strip())
                self.assertEqual(release_of(value), value.split("-")[0].split("+")[0])
        self.assertEqual(self.native_name.lower(), "zarcnative")

    def test_the_three_authorities_reconcile(self):
        self.assertEqual(
            divergences(self.product, self.native, self.requirements, self.architecture), [],
            "the product / native / requirements version authorities no longer hold the "
            "documented relationship")

    def test_native_and_requirements_name_the_same_srs_edition(self):
        # The documented relationship: the native version denotes the SRS edition
        # and nothing else, so its release segment must track the baseline.
        self.assertEqual(
            release_of(self.native), release_of(self.requirements),
            "src/runtime/core/CMakeLists.txt and docs/architecture/baseline.json "
            "no longer name the same SRS edition")
        self.assertEqual(
            release_of(self.native), release_of(self.architecture),
            "the architecture baseline moved away from the native SRS edition")

    def test_native_carries_no_pre_release_qualifier(self):
        # An edition marker is a release; a draft suffix on the native side would
        # silently imply the shipped runtime is itself a draft.
        self.assertEqual(qualifiers_of(self.native), "",
                         f"native version {self.native} carries a qualifier")
        self.assertIsNone(PRE_RELEASE.search(self.native))

    def test_requirements_baseline_is_declared_as_a_draft(self):
        # Recorded because it is load-bearing for every acceptance claim: the
        # normative baseline is not a released edition yet.
        self.assertTrue(PRE_RELEASE.search(self.requirements),
                        f"requirements baseline {self.requirements} no longer advertises "
                        "its draft status; re-check the approval records")

    def test_product_namespace_is_independent(self):
        # Distinct namespaces: the product number must not be swept onto the SRS
        # edition axis, in either direction.
        self.assertNotEqual(release_of(self.product), release_of(self.native),
                            "the product version collided with the native SRS edition")
        self.assertNotEqual(self.product, self.requirements)
        self.assertNotEqual(self.product, self.architecture)
        self.assertEqual(qualifiers_of(self.product), "",
                         "the declared product release carries a pre-release qualifier")

    def test_normative_text_is_filed_at_the_un_versioned_controlled_paths(self):
        # The edition used to name a directory. Commit 167d1a43 lifted both normative
        # trees onto their version-agnostic parents, so the premise "the SRS edition is
        # a folder under docs/requirements and docs/architecture" is void, and a test
        # asserting it would be vacuous in the wrong direction: it could only ever go
        # red by re-introducing exactly the layout the repository refused. What this
        # gate holds instead is the surviving pairing - the bytes the edition is made
        # of are present under the live controlled paths, and no version-named
        # directory has crept back beside them.
        edition = release_of(self.native)
        normative = (
            "docs/requirements/README.md",
            "docs/requirements/requirements.csv",
            "docs/requirements/clauses.csv",
            "docs/architecture/baseline.json",
        )
        for relative in normative:
            with self.subTest(normative_text=relative):
                path = ROOT / relative
                self.assertTrue(path.is_file(),
                                f"the normative text of SRS edition {edition} is not at {relative}")
                self.assertGreater(path.stat().st_size, 0,
                                   f"{relative} exists but holds no normative text")
        version_in_name = re.compile(r"\d+\.\d+\.\d+")
        for directory in ("docs/requirements", "docs/architecture"):
            self.assertFalse((ROOT / directory / edition).is_dir(),
                             f"{directory}/{edition} was reintroduced; the controlled paths "
                             "carry no version component")
            for child in sorted((ROOT / directory).rglob("*")):
                if not child.is_dir() or not version_in_name.search(child.name):
                    continue
                with self.subTest(versioned_directory=child.relative_to(ROOT).as_posix()):
                    self.fail(f"{child.relative_to(ROOT).as_posix()} puts a version component "
                              "back under a controlled path")

    def test_native_semantic_comment_survives(self):
        self.assertIn(NATIVE_SEMANTICS, self.native_text,
                      "the CMakeLists comment stating that the native version denotes the "
                      "SRS edition only has moved; this gate's premise needs re-reading")

    def test_gate_fails_closed_on_each_kind_of_divergence(self):
        # Negative controls: every drift this file exists to catch is detected.
        cases = {
            "native minor bumped": (self.product, "5.1.0", self.requirements, self.architecture),
            "requirements re-baselined": (self.product, self.native, "5.2.0-draft.1",
                                          self.architecture),
            "native marked draft": (self.product, release_of(self.native) + "-rc.1",
                                    self.requirements, self.architecture),
            "baseline promoted to released": (self.product, self.native,
                                              release_of(self.requirements), self.architecture),
            "product swept onto the edition axis": (release_of(self.native), self.native,
                                                    self.requirements, self.architecture),
            "product given a release candidate": (self.product + "-rc.1", self.native,
                                                  self.requirements, self.architecture),
            "architecture baseline drifted": (self.product, self.native, self.requirements,
                                              "6.0.0-draft.1"),
        }
        for label, arguments in cases.items():
            with self.subTest(drift=label):
                self.assertTrue(divergences(*arguments),
                                f"the comparator tolerated {label}")
        self.assertEqual(divergences(self.product, self.native, self.requirements,
                                     self.architecture), [])
        with self.assertRaises(AssertionError):
            release_of("v5")


class AuthorityParsingTests(unittest.TestCase):
    """The readers are tested against synthetic text so a changed shape is caught."""

    def test_product_reader_ignores_other_version_tables(self):
        text = ('[build-system]\nrequires = ["x"]\n\n[project]\nname = "z"\n'
                'version = "9.8.7"\n\n[tool.coverage.run]\nbranch = true\n')
        self.assertEqual(product_version(text), "9.8.7")

    def test_native_reader_requires_exactly_one_declaration(self):
        text = "project(ZarcNative VERSION 3.0.0 LANGUAGES C CXX)\n"
        self.assertEqual(native_version(text), ("ZarcNative", "3.0.0"))
        with self.assertRaises(AssertionError):
            native_version(text + "project(Other VERSION 1.2.3)\n")

    def test_qualifier_parsing_keeps_the_release_segment(self):
        self.assertEqual(release_of("3.0.0-terminology-draft.1"), "3.0.0")
        self.assertEqual(qualifiers_of("3.0.0-terminology-draft.1"), "terminology-draft.1")
        self.assertEqual(qualifiers_of("1.0.0"), "")


if __name__ == "__main__":
    unittest.main()
