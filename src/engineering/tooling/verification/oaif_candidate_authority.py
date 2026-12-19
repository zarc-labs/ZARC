# SPDX-License-Identifier: Apache-2.0
"""Resolve the OAIF 2.0.0 candidate authority from ZARC's own pinned copy.

The preserved ``engineering.integration.oaif_consumer`` surface resolves an
out-of-tree OAIF checkout by walking ``../OAIF`` and ``../../OAIF``, and reports
``SKIPPED`` when none happens to exist. In CI nothing ever set that root, so the
consumer suite has been skipping permanently while the job stayed green, and on a
developer machine it silently trusted whichever checkout happened to be a sibling
of the clone. Neither behaviour is acceptable for an authority source.

This module reads the vendored, byte-verified subset instead: it works in a clean
clone, needs no environment variable, and refuses loudly rather than skipping when
the recorded digests do not hold.

SCOPE, stated because "authority" is an overloaded word here. This module owns three
things and deliberately does not own a fourth:

1. the pinned vendored candidate subset - :func:`authority_root`, :func:`pin`,
   :func:`surface`, :func:`digest`, :func:`schema`;
2. the ``core.md:26`` canonical representation and digest - :func:`canonical_bytes`,
   :func:`document_digest`, both delegated to ZARC's single canonicaliser;
3. :class:`RuleRefusal`, the clause-carrying error type the cross-repo vector set of
   ``tests/fixtures/oaif-200/vectors.json`` publishes its ``error_contains`` needles
   against.

It is NOT the implementation of the ``core.md:24`` read dialect. That designation
belongs to ``engineering.integration.oaif_candidate.source``, and :func:`loads` reads
through it, so RI-15's second dialect implementation is gone rather than merely
documented. See ``tests/test_oaif200_read_dialect_differential.py``.
"""

from __future__ import annotations

import json
from pathlib import Path

# The read dialect is not implemented here; see the SCOPE note above and
# ``loads`` below. core.md:24 has exactly one ZARC authority.
from engineering.integration.oaif_candidate import source as read_dialect
from engineering.local_exchange import serialization
from engineering.tooling.verification import oaif_vendor

FORMAT_TOKEN = "oaif/2.0.0"
CANDIDATE_VERSION = "2.0.0"
STATUS = "FROZEN_REVIEW_CANDIDATE"

# No 2.0.0 semantic extension is admitted by the frozen candidate, so nothing here
# may be described as an admitted binding, a qualification or a cutover.
DISPOSITION = "CANDIDATE_NOT_AUTHORIZED"


def authority_root() -> Path:
    return Path(oaif_vendor.REPO_ROOT) / oaif_vendor.load_pin()["vendor_root"]


def pin() -> dict:
    return oaif_vendor.load_pin()


def _files_by_role(root: Path) -> dict[str, list[str]]:
    roles = {"schema": "schemas", "specification": "specification", "example": "examples"}
    out: dict[str, list[str]] = {}
    for role, prefix in roles.items():
        out[role] = sorted(
            str(p.relative_to(root)).replace("\\", "/")
            for p in (root / prefix).rglob("*")
            if p.is_file()
        )
    return out


def surface() -> dict:
    """Describe the candidate authority, or fail with the concrete reason."""
    pinned = pin()
    recorded = json.loads((authority_root() / "VENDOR-MANIFEST.json").read_bytes())
    digests = {entry["path"]: entry["sha256"] for entry in recorded["files"]}
    sizes = {entry["path"]: entry["size"] for entry in recorded["files"]}
    root = authority_root()

    problems: list[str] = []
    for rel, want in digests.items():
        target = root / rel
        if not target.is_file():
            problems.append(f"{rel} recorded but absent")
        elif oaif_vendor.sha256(target.read_bytes()) != want:
            problems.append(f"{rel} disagrees with the upstream integrity record")

    if pinned["candidate_commit"] != recorded["candidate_commit"]:
        problems.append("pin and vendor manifest name different revisions")
    if pinned["manifest_git_blob"] != recorded["manifest_git_blob"]:
        problems.append("pin and vendor manifest name different upstream integrity records")

    roles = _files_by_role(root)
    if not roles["schema"]:
        problems.append("no candidate schemas are present")

    return {
        "status": "AVAILABLE" if not problems else "FAILED",
        "reason": problems or None,
        "format": FORMAT_TOKEN,
        "candidate_version": CANDIDATE_VERSION,
        "candidate_status": pinned["status"],
        "candidate_commit": pinned["candidate_commit"],
        "candidate_tree": pinned["candidate_tree"],
        "authority": pinned["manifest_path"],
        "files_verified": len(digests) - len(problems),
        "digests": digests,
        "sizes": sizes,
        "counts": {role: len(paths) for role, paths in roles.items()},
        "paths": roles,
        "disposition": DISPOSITION,
        "consumer_cutover": pinned["authorization"]["consumer_cutover"],
        "normative_admission": pinned["authorization"]["normative_admission"],
        "release_authorization": pinned["authorization"]["release_authorization"],
        "milestone": pinned["milestone"],
    }


def digest(relative_path: str) -> str:
    """Return the upstream-fixed digest for one vendored path."""
    recorded = json.loads((authority_root() / "VENDOR-MANIFEST.json").read_bytes())
    for entry in recorded["files"]:
        if entry["path"] == relative_path:
            return entry["sha256"]
    raise KeyError(f"{relative_path} is not part of the pinned candidate subset")


def schema(name: str) -> dict:
    """Load one vendored JSON Schema together with its upstream digest."""
    rel = f"schemas/{name}"
    path = authority_root() / rel
    if not path.is_file():
        raise FileNotFoundError(rel)
    return {
        "path": rel,
        "sha256": digest(rel),
        "document": loads(path.read_bytes().decode("utf-8")),
    }


READ_DIALECT_AUTHORITY = read_dialect.READ_DIALECT_AUTHORITY
READ_DIALECT_CLAUSE = read_dialect.READ_DIALECT_CLAUSE
CANONICALISATION_CLAUSE = read_dialect.CANONICALISATION_CLAUSE


class RuleRefusal(ValueError):
    """An input the candidate forbids, carrying the clause that forbids it.

    ``clause`` and ``refusal`` come from the designated read-dialect authority, so a
    refusal recorded through this type names the same obligation the authority cites;
    the two cannot drift apart because there is no second rule implementation left to
    drift.
    """

    def __init__(self, clause: str, detail: str, refusal: str = "malformed-source"):
        super().__init__(f"{clause} {detail}")
        self.clause = clause
        self.detail = detail
        self.refusal = refusal


def loads(text: str):
    """Read a JSON source through the designated read-dialect authority.

    ``json.loads`` alone is not the candidate dialect: it accepts duplicate member
    names as last-write-wins, accepts ``NaN``/``Infinity``, coerces ``-0``, keeps any
    integer width and bounds nothing, so a consumer built on it reports success for
    documents the authority forbids. This function delegates every one of those
    decisions to :mod:`engineering.integration.oaif_candidate.source`, which also
    enforces the 1 MiB, 48-level and 50,000-node ceilings of ``core.md:24``; failures
    are re-typed so a caller can attribute them to the clause.

    This is the JSON source form only. The dialect of ``core.md:24`` also admits the
    restricted YAML subset, which this module does not offer because the campaign's
    vector set exercises the JSON leg; consumers that need YAML read it from the
    authority directly. ``tests/test_oaif200_read_dialect_differential.py`` feeds both
    forms to whichever readers claim them.
    """
    try:
        return read_dialect.read_json_source(text)
    except read_dialect.SourceError as exc:
        raise RuleRefusal(exc.clause, exc.detail, exc.refusal) from exc


def canonical_bytes(value) -> bytes:
    """Normalized JSON: sorted by code point, compact separators, no trailing LF."""
    return serialization.canonical_bytes(value)


def document_digest(value) -> str:
    """The canonical digest: SHA-256 over the compact bytes without the file LF."""
    return serialization.sha256_object(value)


def __all__() -> list[str]:
    return ["FORMAT_TOKEN", "CANDIDATE_VERSION", "STATUS", "DISPOSITION", "READ_DIALECT_AUTHORITY",
            "READ_DIALECT_CLAUSE", "CANONICALISATION_CLAUSE", "RuleRefusal", "authority_root",
            "pin", "surface", "digest", "schema", "loads", "canonical_bytes", "document_digest"]


if __name__ == "__main__":  # pragma: no cover
    result = surface()
    print(
        json.dumps(
            {key: result[key] for key in ("status", "reason", "candidate_commit", "files_verified", "counts", "disposition")},
            indent=2,
            sort_keys=True,
        )
    )
