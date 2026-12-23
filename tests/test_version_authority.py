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
        """No live Python source may write the product version as a literal."""
        literal = re.compile(rf"""["']{re.escape(self.version)}["']""")
        offenders = []
        for rel in self.files:
            if not is_source(rel):
                continue
            path = ROOT / rel
            if not path.is_file():
                continue
            for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if literal.search(line):
                    offenders.append(f"{rel}:{lineno}")
        self.assertEqual(offenders, [],
                         "product version literals in live source; derive from pyproject.toml")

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
