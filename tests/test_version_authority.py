#!/usr/bin/env python3
"""Guard the single-source version contract for this repository.

A version bump must touch exactly one declaration site: ``pyproject.toml``.
Every check below fails when a second site reappears, so the cost of a future
bump stays at one edit plus a regeneration run.

The guard is deliberately narrow. It refuses product-version literals in live
source and version components in live controlled paths. It does NOT refuse:
third-party dependency versions, wire-format or schema tokens, external
provenance under ``docs/upstream/``, dated governance records, audit
snapshots, or synthetic test fixtures -- those name something other than our
release and must stay verbatim.

Live source is the exception that costs something: an ``src/`` literal may repeat the
release digits only under a ``# version-axis: <field>`` marker naming a field that the
vendored contract bytes and ``authority.json`` state identically, and
``test_the_axis_markers_are_verified_by_the_documents`` re-reads both documents rather
than trusting the comment. That is how the guard refuses a second declaration of our own
release without refusing upstream's profile version.
"""
from __future__ import annotations

import json
import re
try:
    import tomllib
except ImportError:  # tomllib is 3.11+; pyproject.toml declares a lower floor
    tomllib = None
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SEMVER = re.compile(r"\b\d+\.\d+\.\d+(?:[-.][0-9A-Za-z.]+)?\b")
# Paths that may legitimately carry a version component.
VERSION_PATH_OK = (
    "docs/upstream/",          # external provenance, not ours
    "docs/governance/audit-snapshots/",
    "docs/design/engineering-services/",
    "tests/fixtures/",
    "evidence/",
)
# Live directories whose names must never carry a version component.
VERSION_PATH_FORBIDDEN = ("docs/requirements", "docs/architecture", ".github/allowed-signers")
# Preserved historical anchors. Each authorized an EARLIER baseline and is not new
# authorization (formal-approval-mechanism SIG-01), so it stays verbatim even though
# its name carries a version. Anything NEW under a controlled path is still refused.
HISTORICAL_PATHS = frozenset({
    ".github/allowed-signers/requirements-v3.0.0",
})
# Files allowed to state the product version, and how they must state it.
AUTHORITY_FILES = {"pyproject.toml"}
# A literal on an independent version axis may repeat our release's digits. The marker
# form is `# version-axis: <field>`, and the field must be stated with the same value by
# BOTH the vendored upstream contract bytes and the record this repository writes from
# them, which `VersionAuthority.test_the_axis_markers_are_verified_by_the_documents`
# measures. The marker buys nothing on its own.
AXIS_MARKER = re.compile(r"#\s*version-axis:\s*([A-Za-z_][A-Za-z0-9_]*)")
AXIS_RECORD = "src/engineering/integration/oaif/authority.json"
# Each registered axis names the two documents that have to state it with the same value before
# its marker buys anything: the vendored upstream bytes the value came from, and the record this
# repository writes from them. The keys differ where the two spell one axis differently, which is
# why the mapping is stated here instead of assumed from the field name.
AXIS_DOCUMENTS = {
    "profile_version": {
        "upstream": "src/engineering/integration/oaif/contract/conformance/manifest.json",
        "upstream_key": "profile_version",
        "record_key": "profile_version",
    },
    "edition6_release": {
        "upstream": "src/engineering/integration/oaif/contract/edition6/release.json",
        "upstream_key": "version",
        "record_key": "release",
    },
}
# Every src/ site permitted to carry the marker, and the axis fields each one mirrors. A module can
# mirror more than one axis, so this is a set per file. The product's own release axis is absent by
# design and stays absent: `release` is what a stale product literal would be excused as.
AXIS_SITES = {
    "src/engineering/integration/oaif/authority.py": {"profile_version", "edition6_release"},
    "src/engineering/tooling/verification/oaif6_corpus_census.py": {"edition6_release"},
    "src/engineering/tooling/verification/oaif6_vendor.py": {"profile_version", "edition6_release"},
    "src/engineering/tooling/publication/check_terminology.py": {"edition6_release"},
}


def product_version() -> str:
    if tomllib is None:  # the guard above; every check here derives from that one read
        raise unittest.SkipTest("Python 3.10 ships no standard TOML reader")
    with (ROOT / "pyproject.toml").open("rb") as fh:
        return tomllib.load(fh)["project"]["version"]


def srs_edition() -> str:
    """The SRS edition named by the native project version, read from its own file.

    Kept separate from product_version() on purpose: the product release and the
    SRS edition are different axes, and README.md says so. A test that compared the
    controlled revision to the product version could not pass at any number while
    test_version_authority_reconciliation refuses that collision.
    """
    text = (ROOT / "src" / "runtime" / "core" / "CMakeLists.txt").read_text(encoding="utf-8")
    match = re.search(r"project\(\s*ZarcNative\s+VERSION\s+(\d+\.\d+\.\d+)", text)
    if match is None:
        raise AssertionError("no ZarcNative project version could be read as the SRS edition")
    return match.group(1)


def tracked() -> list[str]:
    import subprocess
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
    return [p for p in out.stdout.decode("utf-8", "replace").split("\0") if p]


def is_source(rel: str) -> bool:
    return rel.startswith("src/") and rel.endswith(".py")


def unaccounted(rel: str, text: str, version: str) -> list[str]:
    """`rel:lineno` for each literal repeating the product version without a registered axis.

    The predicate lives here rather than inline in the test so the negative control exercises the
    same comparison the tree is judged by, instead of a paraphrase of it.
    """
    return [f"{rel}:{lineno}" for lineno, value, field in version_literals(text)
            if value == version and field not in AXIS_SITES.get(rel, ())]


def version_literals(text: str) -> list[tuple[int, str, str | None]]:
    """(lineno, quoted value, marker field) for every line writing a version as a string literal.

    Returns all semver-shaped literals, not only the colliding ones: the caller has to be
    able to distinguish "this line repeats the product version and marks why" from "this
    line carries an unmarked literal of something else".
    """
    rows = []
    for lineno, line in enumerate(text.splitlines(), 1):
        marker = AXIS_MARKER.search(line)
        for quoted in re.finditer(r'"([^"\\]*)"|\'([^\'\\]*)\'', line):
            value = next(g for g in quoted.groups() if g is not None)
            if SEMVER.fullmatch(value):
                rows.append((lineno, value, marker.group(1) if marker else None))
    return rows


class VersionAuthority(unittest.TestCase):
    def setUp(self):
        self.version = product_version()
        self.files = tracked()

    def test_authority_is_declared_exactly_once(self):
        """Exactly one tracked file declares the product version as its authority."""
        hits = [r for r in self.files
                if r in AUTHORITY_FILES
                and re.search(r'^\s*version\s*=', Path(r).read_text(encoding="utf-8"), re.M)]
        self.assertEqual(len(hits), 1, f"expected one authority declaration, found {hits}")
        self.assertRegex(self.version, r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")

    def test_live_source_holds_no_product_version_literal(self):
        """No live Python source may write the product version as a literal it cannot account for.

        A marked line is not exempt because it carries the marker. It is exempt only while the
        two documents that own the axis still state that value, which the next method measures;
        the marker's own claims are refused if they stop holding.
        """
        offenders = []
        for rel in self.files:
            path = ROOT / rel
            if not is_source(rel) or not path.is_file():
                continue
            offenders += unaccounted(rel,
                                     path.read_text(encoding="utf-8", errors="replace"),
                                     self.version)
        self.assertEqual(offenders, [],
                         "product version literals in live source; derive from pyproject.toml, "
                         "or mark the line `# version-axis: <field>` for a literal that mirrors "
                         "an upstream axis field and add that file to AXIS_SITES")

    def test_the_axis_markers_are_verified_by_the_documents(self):
        """Each exemption is re-read against the vendored contract bytes and our own record.

        Why an exemption exists at all: `conformance/manifest.json`, vendored verbatim under
        `contract/`, states `profile_version` 4.0.0 on the canonicalisation-profile axis, while
        the release axis three lines above it states 6.0.0. The collision with our release
        number is upstream's, not a second declaration of ours, and the module docstring says
        wire-format and schema tokens must stay verbatim. Reading both documents here is what
        keeps that from becoming a place to hide a real product version.
        """
        record = json.loads((ROOT / AXIS_RECORD).read_text(encoding="utf-8"))
        stated = {}
        for field, spec in sorted(AXIS_DOCUMENTS.items()):
            doc = json.loads((ROOT / spec["upstream"]).read_text(encoding="utf-8"))
            self.assertIn(spec["upstream_key"], doc,
                          f"{spec['upstream']} states no {spec['upstream_key']!r}, so the "
                          f"{field!r} exemption has no upstream byte to be checked against")
            self.assertIn(spec["record_key"], record,
                          f"{AXIS_RECORD} states no {spec['record_key']!r} for the {field!r} axis")
            self.assertEqual(str(doc[spec["upstream_key"]]), str(record[spec["record_key"]]),
                             f"{spec['upstream']} and {AXIS_RECORD} disagree on the {field} axis, "
                             "so no marked literal can be trusted to mirror either")
            stated[field] = str(doc[spec["upstream_key"]])
        marked = {}
        for rel in self.files:
            path = ROOT / rel
            if not is_source(rel) or not path.is_file():
                continue
            for lineno, value, field in version_literals(path.read_text(encoding="utf-8",
                                                                        errors="replace")):
                if field is not None and value == self.version:
                    marked.setdefault(rel, []).append((lineno, field))
        self.assertEqual(set(marked) - set(AXIS_SITES), set(),
                         "a src/ module marks a product-version literal without a recorded axis: "
                         + ", ".join(sorted(set(marked) - set(AXIS_SITES))))
        for rel, sites in sorted(marked.items()):
            for lineno, field in sites:
                self.assertIn(field, AXIS_SITES[rel],
                              f"{rel}:{lineno} mirrors {field!r}, but the register records "
                              f"{sorted(AXIS_SITES[rel])} for that file")
                self.assertEqual(stated[field], self.version,
                                 f"the marker on {rel}:{lineno} is stale: upstream states "
                                 f"{stated[field]!r} for the {field!r} axis, no longer our release, "
                                 "so the literal is now a second declaration and must be derived")

    def test_the_detector_still_notices_an_unaccounted_literal(self):
        """Negative control: the exemption has to be able to fail, on text rather than the tree.

        A guard that stopped matching would pass forever, and this one gained a second path
        through the marker, so both the bare form and a marker naming the wrong axis are fed
        to the detector directly.
        """
        self.assertEqual(version_literals('TAG = "%s"' % self.version),
                         [(1, self.version, None)],
                         "an unmarked product-version literal is no longer noticed")
        self.assertEqual(version_literals('TAG = "%s"  # version-axis: release' % self.version),
                         [(1, self.version, "release")],
                         "the marker is not read from the line it annotates")
        self.assertEqual(version_literals('TAG = "oaif/3.0.0"  # version-axis: profile_version'),
                         [], "a path-shaped token was read as a version literal")
        # Teeth are measured on the predicate, not on a digit that happens to differ. The product
        # release now shares its digits with the OAIF Edition 6 release it realises, so an earlier
        # control that compared the record's `release` value with the product version had stopped
        # testing the guard and had started testing the calendar. These probes refuse an exemption
        # that the register must never grant, and each of them goes red if the predicate is loosened.
        registered = {field for fields in AXIS_SITES.values() for field in fields}
        self.assertNotIn("release", registered,
                         "the register exempts the release axis, which is the one it must not")
        self.assertNotIn("release", AXIS_DOCUMENTS,
                         "an axis named for our own release was registered with no upstream owner")
        self.assertEqual(AXIS_SITES, {rel: fields for rel, fields in AXIS_SITES.items()
                                      if fields <= set(AXIS_DOCUMENTS)},
                         "a site registers an axis no document owns, so nothing can verify it")
        self.assertEqual(unaccounted("src/other.py", 'TAG = "%s"' % self.version, self.version),
                         ["src/other.py:1"],
                         "an unmarked product-version literal is no longer refused in a live module")
        self.assertEqual(unaccounted("src/other.py",
                                     'TAG = "%s"  # version-axis: release' % self.version,
                                     self.version), ["src/other.py:1"],
                         "a marker naming the release axis exempts a product-version literal")
        self.assertEqual(unaccounted("src/other.py",
                                     'TAG = "%s"  # version-axis: edition6_release' % self.version,
                                     self.version), ["src/other.py:1"],
                         "an axis marker exempts a literal in a file the register does not name")
        self.assertEqual(unaccounted("src/engineering/integration/oaif/authority.py",
                                     'TAG = "%s"  # version-axis: edition6_release' % self.version,
                                     self.version), [],
                         "a registered axis stopped exempting the site it owns")

    def test_controlled_paths_carry_no_version_component(self):
        """Controlled requirement/architecture/signer paths must be version-agnostic."""
        seg = re.compile(r"(^|/)(\d+\.\d+\.\d+|[a-z0-9-]*-v?\d+\.\d+\.[0-9]+)(/|$)")
        offenders = []
        for rel in self.files:
            if not any(rel.startswith(p) for p in VERSION_PATH_FORBIDDEN):
                continue
            if any(rel.startswith(p) for p in VERSION_PATH_OK):
                continue
            if rel in HISTORICAL_PATHS:
                continue
            if seg.search(rel):
                offenders.append(rel)
        self.assertEqual(offenders, [],
                         "version-named path under a controlled directory")

    def test_website_tag_is_derived_not_hardcoded(self):
        """The site tag must be read from the controlled record, never written out."""
        text = (ROOT / "src/website/data.py").read_text(encoding="utf-8")
        self.assertIn('tomllib.load(_pyproject)["project"]["version"]', text)
        self.assertIn('TAG = str(_BASELINE_RECORD["requirements_baseline"]["previous_tag"])', text)
        self.assertNotIn('TAG = "requirements-', text)

    def test_signer_anchor_is_version_agnostic(self):
        """The allowed-signers anchor named by approval.json must exist and carry no version."""
        approval = json.loads((ROOT / "docs/requirements/approval.json").read_text(encoding="utf-8"))
        baseline = approval["decision"]["baseline"]
        self.assertNotRegex(baseline, r"\d+\.\d+\.\d+",
                            "approval baseline names a version; the anchor must be version-agnostic")
        self.assertTrue((ROOT / ".github/allowed-signers" / baseline).is_file(),
                        f"no allowed-signers anchor at .github/allowed-signers/{baseline}")

    def test_baseline_records_bind_to_the_declared_edition(self):
        """The architecture record's revision must name the SRS edition, not a stale literal."""
        baseline = json.loads((ROOT / "docs/architecture/baseline.json").read_text(encoding="utf-8"))
        revision = str(baseline["requirements_baseline"]["version"])
        stem = re.match(r"\d+\.\d+\.\d+", revision)
        self.assertIsNotNone(stem,
                             f"requirements revision {revision!r} carries no readable release stem")
        self.assertEqual(stem.group(0), srs_edition(),
                         f"requirements revision {revision!r} does not name the SRS edition "
                         f"{srs_edition()!r} held by the native project version")
        manifest = json.loads((ROOT / "docs/requirements/manifest.json").read_text(encoding="utf-8"))
        approval = json.loads((ROOT / "docs/requirements/approval.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["baseline"], approval["decision"]["baseline"])

    def test_governance_states_are_untouched_by_the_version_work(self):
        """Reversion work must never promote approval, signature or acceptance."""
        approval = json.loads((ROOT / "docs/requirements/approval.json").read_text(encoding="utf-8"))
        decision = approval["decision"]
        self.assertEqual(decision["status"], "PENDING")
        self.assertIsNone(approval.get("signature"))
        self.assertEqual(decision["acceptance_evidence"], "NOT RUN")
        baseline = json.loads((ROOT / "docs/architecture/baseline.json").read_text(encoding="utf-8"))
        self.assertEqual(baseline["requirements_baseline"]["acceptance_evidence"], "NOT RUN")
        self.assertEqual(baseline["maintainer_approval"]["conformance"], "C0")


if __name__ == "__main__":
    unittest.main()
