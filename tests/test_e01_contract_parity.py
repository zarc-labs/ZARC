"""E01 shared contract parity: ZARC interfaces/schemas <-> ZARC-Studio contracts/zarc-interfaces.

Programme E track E01 (shared contract authority). Byte-compares the 16
published shared contract files between the ZARC worktree and the sibling
ZARC-Studio checkout. The sibling repository is treated strictly read-only;
no branch, commit, or write ever touches it.

Sibling root resolution:
  - environment variable ``ZARC_STUDIO_ROOT`` when set, else
  - the first existing candidate among ``../ZARC-Studio`` and
    ``../../ZARC-Studio`` relative to this repository root: ``../ZARC-Studio``
    is the standard sibling checkout layout (repo at C:/workspace/ZARC next
    to C:/workspace/ZARC-Studio); ``../../ZARC-Studio`` covers nested
    worktree layouts such as C:/workspace/<group>/<worktree>.

If the sibling checkout is absent the parity tests SKIP with an explicit
reason -- they never silently pass. If the checkout is present but the
vendored subtree is missing or any shared file's bytes differ, the tests
FAIL with the exact drifting paths.

Run with the ZARC editable-install hazard neutralised::

    PYTHONPATH=src python -m unittest -v tests.test_e01_contract_parity
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
ZARC_PACKAGE_DIR = REPO_ROOT / "interfaces" / "schemas"
STUDIO_VENDORED_SUBDIR = Path("contracts") / "zarc-interfaces"
# Candidate default locations for the sibling checkout, tried in order when
# ZARC_STUDIO_ROOT is unset: the standard sibling layout (repository root's
# parent directory) first, then the nested-worktree layout (grandparent).
STUDIO_ROOT_CANDIDATES = (
    REPO_ROOT.parent / "ZARC-Studio",
    REPO_ROOT.parent.parent / "ZARC-Studio",
)
DOCUMENTED_PARITY_COUNT = 16

# The documented 16-file shared contract set, as paths relative to
# interfaces/schemas (ZARC) and contracts/zarc-interfaces (Studio). These
# are the files B-track PR #1356 (B02) surrounds with contract gates; this
# track treats every one of them strictly read-only.
DOCUMENTED_SHARED_FILES = (
    "coverage-manifest.json",
    "engineering-exchange/delivery.json",
    "local-engineering/case.schema.json",
    "local-engineering/change-request.schema.json",
    "local-engineering/conformance.schema.json",
    "local-engineering/design.schema.json",
    "local-engineering/evidence.schema.json",
    "local-engineering/exchange-package.schema.json",
    "local-engineering/inventory.schema.json",
    "local-engineering/needs.schema.json",
    "local-engineering/permissions.schema.json",
    "local-engineering/registry.json",
    "local-engineering/requirements.schema.json",
    "local-engineering/verification.schema.json",
    "local-engineering/workspace.schema.json",
    "studio-bridge/provider-protocol.json",
)


def _resolve_studio_root() -> Path:
    env = os.environ.get("ZARC_STUDIO_ROOT")
    if env:
        return Path(env).resolve()
    # Prefer the first candidate that actually carries the vendored contract
    # subtree; an existing but subtree-less directory (stray placeholder)
    # must not mask a later valid candidate. If no candidate carries the
    # subtree, fall back to the first existing directory so the drift check
    # still reports honestly; otherwise keep the first candidate so the SKIP
    # reason is deterministic.
    existing = [c for c in STUDIO_ROOT_CANDIDATES if c.is_dir()]
    for candidate in existing:
        if (candidate / STUDIO_VENDORED_SUBDIR).is_dir():
            return candidate
    if existing:
        return existing[0]
    return STUDIO_ROOT_CANDIDATES[0]


STUDIO_ROOT = _resolve_studio_root()
STUDIO_VENDORED_DIR = STUDIO_ROOT / STUDIO_VENDORED_SUBDIR


def _require_studio_checkout() -> None:
    if not STUDIO_ROOT.is_dir():
        env = os.environ.get("ZARC_STUDIO_ROOT")
        if env:
            hint = ("(ZARC_STUDIO_ROOT points at a location that does not "
                    "exist; unset it to fall back to the sibling candidates)")
        else:
            candidates = ", ".join(str(c) for c in STUDIO_ROOT_CANDIDATES)
            hint = (f"no candidate directory exists among ({candidates}); "
                    "set ZARC_STUDIO_ROOT or place the checkout beside the "
                    "repository root")
        raise unittest.SkipTest(
            "sibling ZARC-Studio checkout absent: resolved root "
            f"{STUDIO_ROOT} {hint}; cross-repo "
            "parity cannot be verified here -- this is an explicit SKIP, "
            "never a silent pass"
        )
    if not STUDIO_VENDORED_DIR.is_dir():
        raise AssertionError(
            f"sibling ZARC-Studio checkout exists at {STUDIO_ROOT} but the "
            f"vendored contract subtree {STUDIO_VENDORED_DIR} is missing -- "
            "the vendored shared contract package has been removed or "
            "relocated (contract drift, not a missing environment)"
        )


def _zarc_files() -> dict[str, Path]:
    return {
        p.relative_to(ZARC_PACKAGE_DIR).as_posix(): p
        for p in sorted(ZARC_PACKAGE_DIR.rglob("*"))
        if p.is_file()
    }


def _studio_files() -> dict[str, Path]:
    return {
        p.relative_to(STUDIO_VENDORED_DIR).as_posix(): p
        for p in sorted(STUDIO_VENDORED_DIR.rglob("*"))
        if p.is_file()
    }


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()



class ContractParityTests(unittest.TestCase):
    def test_zarc_package_directory_present(self) -> None:
        """The ZARC-side published package must exist in this worktree."""
        assert ZARC_PACKAGE_DIR.is_dir(), (
            f"ZARC contract package directory {ZARC_PACKAGE_DIR} is missing "
            "from this worktree"
        )


    def test_shared_parity_set_is_the_documented_sixteen(self) -> None:
        """Discover the parity set programmatically and assert the 16/16 identity.

        Parity set = relative paths present in BOTH trees. Any path present on
        only one side inside the shared subtrees is drift and is reported with
        the exact path.
        """
        _require_studio_checkout()
        zarc = _zarc_files()
        studio = _studio_files()
        parity = sorted(set(zarc) & set(studio))

        zarc_only = sorted(set(zarc) - set(studio))
        studio_only = sorted(set(studio) - set(zarc))
        assert not zarc_only and not studio_only, (
            "shared contract subtree drift: "
            f"ZARC-only={zarc_only}, Studio-only={studio_only}"
        )

        assert len(parity) == DOCUMENTED_PARITY_COUNT, (
            f"parity set has {len(parity)} files, expected documented "
            f"{DOCUMENTED_PARITY_COUNT}; paths={parity}"
        )
        assert parity == sorted(DOCUMENTED_SHARED_FILES), (
            "parity set does not match the documented 16-file contract list; "
            f"unexpected={sorted(set(parity) - set(DOCUMENTED_SHARED_FILES))}, "
            f"missing={sorted(set(DOCUMENTED_SHARED_FILES) - set(parity))}"
        )


    def test_all_shared_contract_files_are_byte_identical(self) -> None:
        """Every shared contract file must match byte-for-byte across repos."""
        _require_studio_checkout()
        zarc = _zarc_files()
        studio = _studio_files()
        parity = sorted(set(zarc) & set(studio))

        drift = []
        for rel in parity:
            zb = zarc[rel].read_bytes()
            sb = studio[rel].read_bytes()
            if zb != sb:
                drift.append(
                    f"{rel}: ZARC sha256={_sha256(zarc[rel])} ({len(zb)} bytes) "
                    f"vs Studio sha256={_sha256(studio[rel])} ({len(sb)} bytes)"
                )
        assert not drift, (
            "byte drift between ZARC interfaces/schemas and Studio "
            "contracts/zarc-interfaces:\n" + "\n".join(drift)
        )


    def test_coverage_manifest_declares_the_sixteen_published_files(self) -> None:
        """The ZARC coverage manifest must declare exactly the 16 published files."""
        import json

        manifest_path = ZARC_PACKAGE_DIR / "coverage-manifest.json"
        assert manifest_path.is_file(), f"missing {manifest_path}"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        declared = sorted(
            rec["path"].removeprefix("interfaces/schemas/")
            for rec in manifest["published_files"]
        )
        assert len(declared) == DOCUMENTED_PARITY_COUNT, (
            f"coverage-manifest declares {len(declared)} published files, "
            f"expected {DOCUMENTED_PARITY_COUNT}"
        )
        assert declared == sorted(DOCUMENTED_SHARED_FILES), (
            "coverage-manifest published_files do not match the documented "
            f"16-file set; manifest={declared}"
        )
