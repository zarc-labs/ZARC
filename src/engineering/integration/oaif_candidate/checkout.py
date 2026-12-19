# SPDX-License-Identifier: Apache-2.0
"""Locate and identify an OAIF 2.0.0 candidate checkout, read-only.

The candidate layout differs from the layout the retired E02 draft consumer
expected: OAIF 2.0.0 carries ``specification/`` (singular), ``schemas/``,
``examples/``, ``bindings/`` and ``governance/``, and no longer carries
``specifications/``, ``test-vectors/``, ``registry/`` or ``candidates/``. The
predicate that mixed those up is what made a real 2.0.0 checkout read as absent.

Identity here is content-first. The pinned artifact set is verified from the
bytes on disk, so a source export without ``.git`` still verifies; the revision
name is resolved from local git metadata on a best-effort basis and a failure is
reported as ``UNAVAILABLE``, never as an error and never as a pass. Nothing here
writes, branches, commits or contacts a network, and nothing here authorizes a
cutover.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

from engineering.integration.oaif_candidate.representation import (
    git_blob_sha1_file,
    sha256_file,
    sha256_input_set,
)

CANDIDATE_ROOT_ENVIRONMENT = "OAIF_CANDIDATE_ROOT"
LEGACY_ROOT_ENVIRONMENT = "OAIF_ROOT"
DEFAULT_CANDIDATE_CHECKOUTS = ("../OAIF", "../../OAIF")
CANDIDATE_MARKERS = ("schemas/interface.schema.json", "specification/core.md",
                     "governance/release-gates.json")
LEGACY_MARKERS = ("specifications/draft-observation-profile.md",
                  "test-vectors/draft-observation-v1.json")
RETIRED_PATHS = ("candidates/0.1.0-candidate.1", "specifications", "conformance",
                 "test-vectors", "registry")
ARTIFACT_SET = Path(__file__).resolve().parent / "vectors" / "oaif200-artifact-set.json"
VECTOR_INDEX = Path(__file__).resolve().parent / "vectors" / "oaif200-vector-index.json"
ARTIFACT_SET_COUNT = 44
CANDIDATE_PIN_FILENAME = "oaif-2.0.0-candidate-pin.json"
CANDIDATE_COMMIT = "932cdee7d47ff94adbf844ca27daca90bb932a30"
CANDIDATE_VERSION = "2.0.0"
LAYOUT_CANDIDATE = "oaif-2.0.0-candidate"
LAYOUT_LEGACY = "oaif-0.1.0-draft-legacy"
LAYOUT_INCOMPLETE = "incomplete"
LAYOUT_ABSENT = "absent"


def repository_root() -> Path:
    return Path(__file__).resolve().parents[4]


def _candidate_paths(root=None):
    """Yield ``(path, origin)`` pairs in precedence order."""
    if root is not None:
        yield Path(root), "explicit"
        return
    for variable in (CANDIDATE_ROOT_ENVIRONMENT, LEGACY_ROOT_ENVIRONMENT):
        value = os.environ.get(variable)
        if value:
            yield Path(value), variable
    for relative in DEFAULT_CANDIDATE_CHECKOUTS:
        yield repository_root() / relative, "default"


def classify_checkout(candidate) -> dict:
    """Report which OAIF layout a directory carries, without judging authority."""
    candidate = Path(candidate)
    report = {"path": candidate, "present": candidate.is_dir(), "layout": LAYOUT_ABSENT,
              "markers": {}, "retained": [], "retired": []}
    if not candidate.is_dir():
        return report
    for marker in CANDIDATE_MARKERS + LEGACY_MARKERS:
        report["markers"][marker] = (candidate / marker).is_file()
    report["retired"] = [name for name in RETIRED_PATHS if (candidate / name).exists()]
    report["retained"] = [name for name in ("schemas", "specification", "examples",
                                            "bindings", "governance", "oaif")
                          if (candidate / name).exists()]
    if all(report["markers"][marker] for marker in CANDIDATE_MARKERS):
        report["layout"] = LAYOUT_CANDIDATE
    elif all(report["markers"][marker] for marker in LEGACY_MARKERS):
        report["layout"] = LAYOUT_LEGACY
    else:
        report["layout"] = LAYOUT_INCOMPLETE
    return report


def resolve_candidate_root(root=None):
    """Resolve a checkout carrying the 2.0.0 candidate layout.

    Returns ``(path, None)`` on success or ``(None, reason)`` otherwise. An
    explicit argument or an environment variable must itself name a candidate
    checkout; it never silently falls through to the defaults. An existing
    directory in a legacy or partial layout is reported as itself, not as an
    absent checkout, because conflating the two is what hid the surface.
    """
    seen = []
    for candidate, origin in _candidate_paths(root):
        candidate = candidate.resolve()
        report = classify_checkout(candidate)
        if report["layout"] == LAYOUT_CANDIDATE:
            return candidate, None
        seen.append((candidate, origin, report["layout"]))
        if origin != "default":
            return None, (f"OAIF checkout at {candidate} is not in the 2.0.0 candidate layout "
                          f"(classified {report['layout']!r}, resolved from {origin})")
    listing = ", ".join(f"{path} [{layout}]" for path, _, layout in seen)
    return None, (f"no OAIF 2.0.0 candidate checkout found (checked: "
                  f"{listing or 'nothing: no candidate source configured'})")


def candidate_revision(root) -> str:
    """Best-effort local revision name for a checkout; never a network call."""
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
            capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return "UNAVAILABLE"
    revision = (result.stdout or "").strip()
    if result.returncode != 0 or len(revision) not in (40, 64):
        return "UNAVAILABLE"
    return revision


def artifact_set_entries(path=None):
    payload = json.loads(Path(path or ARTIFACT_SET).read_text(encoding="utf-8"))
    return payload


def vector_index(path=None) -> dict:
    """Load the cross-repository vector index recorded at the pinned revision.

    This is ZARC-authored metadata only: relative paths, contract identifiers,
    member kinds, profiles and digests. No OAIF document body is copied into this
    repository, so reproducing a digest still requires the pinned checkout and a
    test that cannot reach one says so rather than passing.
    """
    payload = json.loads(Path(path or VECTOR_INDEX).read_text(encoding="utf-8"))
    if payload.get("origin_commit") != CANDIDATE_COMMIT:
        raise ValueError("vector index origin differs from the pinned candidate commit")
    return payload


def verify_artifact_set(root, entries=None) -> dict:
    """Verify the pinned 44-file candidate artifact set against bytes on disk."""
    payload = entries or artifact_set_entries()
    root = Path(root)
    files = sorted(payload["files"], key=lambda entry: entry["path"])
    mismatches = []
    for entry in files:
        target = root / entry["path"]
        if not target.is_file():
            mismatches.append({"path": entry["path"], "issue": "missing"})
            continue
        actual = {}
        if target.stat().st_size != entry["bytes"]:
            actual["bytes"] = f"{target.stat().st_size} != {entry['bytes']}"
        if sha256_file(target) != entry["sha256"]:
            actual["sha256"] = "differs from the pinned value"
        if git_blob_sha1_file(target) != entry["git_blob"]:
            actual["git_blob"] = "differs from the pinned value"
        if actual:
            mismatches.append({"path": entry["path"], "issue": actual})
    paths = [entry["path"] for entry in files]
    absent = [entry["path"] for entry in files if not (root / entry["path"]).is_file()]
    return {
        "files_expected": len(files),
        "files_verified": len(files) - len(mismatches),
        # The aggregate is defined over the exact bytes of every pinned path, so an
        # absent path leaves it undefined rather than merely different. Reporting a
        # traceback here would hide which path is missing.
        "artifact_set_aggregate_sha256": None if absent else sha256_input_set(root, paths),
        "aggregate_undefined_because": (
            f"{len(absent)} of {len(paths)} pinned paths are absent, first: {absent[0]}"
            if absent else None),
        "aggregate_construction": ("sha256 over, for each path in sorted order, the forward-slash "
                                  "path bytes, NUL, then the exact file bytes"),
        "mismatches": mismatches,
        "verdict": "ARTIFACT_SET_MATCHES" if not mismatches else "ARTIFACT_SET_DIFFERS",
    }


def read_release_gates(root) -> dict:
    """Read the candidate's own gate strings; refuse to paraphrase them."""
    path = Path(root) / "governance" / "release-gates.json"
    if not path.is_file():
        return {"status": "ABSENT", "gates": {}, "reason": f"no release gates at {path}"}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"status": "UNREADABLE", "gates": {}, "reason": f"release gates unreadable: {exc}"}
    gates = payload.get("gates", {}) if isinstance(payload, dict) else {}
    return {"status": "READ", "format": payload.get("format"),
            "candidate_version": payload.get("candidate_version"),
            "release_status": payload.get("status"), "gates": gates, "reason": None}


def checkout_report(root=None) -> dict:
    """One honest record of what candidate checkout is reachable and what it proves."""
    path, reason = resolve_candidate_root(root)
    if path is None:
        return {"status": "CANDIDATE_CHECKOUT_UNAVAILABLE", "reason": reason,
                "root": None, "revision": "UNAVAILABLE",
                "artifact_set": {"verdict": "NOT_RUN", "reason": reason},
                "gates": {"status": "NOT_RUN", "gates": {}, "reason": reason},
                "normative_admission": False, "consumer_cutover": "NOT_AUTHORIZED"}
    artifact = verify_artifact_set(path)
    gates = read_release_gates(path)
    revision = candidate_revision(path)
    return {
        "status": "CANDIDATE_PRESENT_NOT_AUTHORIZED",
        "reason": None,
        "root": str(path),
        "revision": revision,
        "artifact_set": artifact,
        "gates": gates,
        "normative_admission": gates["gates"].get("normative_admission") == "APPROVED",
        "consumer_cutover": gates["gates"].get("consumer_cutover") == "AUTHORIZED",
        "authority_note": ("the candidate checkout is a review reference; ZARC requirements "
                           "revision 5.0.0 remains the contract authority"),
    }


__all__ = [
    "ARTIFACT_SET_COUNT",
    "CANDIDATE_COMMIT",
    "CANDIDATE_MARKERS",
    "CANDIDATE_PIN_FILENAME",
    "CANDIDATE_ROOT_ENVIRONMENT",
    "DEFAULT_CANDIDATE_CHECKOUTS",
    "LEGACY_MARKERS",
    "LAYOUT_ABSENT",
    "LAYOUT_CANDIDATE",
    "LAYOUT_INCOMPLETE",
    "LAYOUT_LEGACY",
    "RETIRED_PATHS",
    "artifact_set_entries",
    "candidate_revision",
    "checkout_report",
    "classify_checkout",
    "read_release_gates",
    "repository_root",
    "resolve_candidate_root",
    "vector_index",
    "verify_artifact_set",
]
