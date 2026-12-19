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
"""

from __future__ import annotations

import json
from pathlib import Path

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
        "document": json.loads(path.read_bytes().decode("utf-8")),
    }


def __all__() -> list[str]:
    return ["FORMAT_TOKEN", "CANDIDATE_VERSION", "STATUS", "DISPOSITION", "authority_root",
            "pin", "surface", "digest", "schema"]


if __name__ == "__main__":  # pragma: no cover
    result = surface()
    print(
        json.dumps(
            {key: result[key] for key in ("status", "reason", "candidate_commit", "files_verified", "counts", "disposition")},
            indent=2,
            sort_keys=True,
        )
    )
