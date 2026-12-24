# SPDX-License-Identifier: Apache-2.0
"""Reproduce, check and cross-verify the vendored OAIF 2.0.0 candidate bytes.

Why this tool exists
--------------------
The candidate consumer path is pinned to OAIF ``932cdee7d47ff94adbf844ca27daca90bb932a30``
and its identity is recorded per file in
``src/engineering/integration/oaif_candidate/vectors/oaif200-artifact-set.json``.
Verifying that pin against a *sibling checkout* is not reproducibility: a checkout is
mutable, it is usually at a different revision, and ZARC's CI has no OAIF checkout at
all. Measured in this workspace, the sibling ``C:/workspace/OAIF`` sits at
``0a8e1cdb108b6a89eef13372de7278141ea7b12d`` and the 44-file pin drifts against it
(37 match, 4 changed, 3 missing), so a sibling-dependent test can only ever report
someone else's upstream movement as its own failure.

This module is the documented way to turn that pin into committed data. It extracts
each pinned path from the OAIF object database at exactly the pinned revision with
``git show <revision>:<path>`` -- never from a working tree, which may be dirty, and
never from a network download -- writes the bytes verbatim next to the pin, and records
a manifest. The campaign rule it implements is: consumers hold reproducibly generated
pinned copies and verify by recomputation.

Safety rails, measured rather than asserted in prose
----------------------------------------------------
* ``--revision`` must equal the pinned commit. Anything else is refused by name, because
  vendoring from a moving revision would silently re-point every digest.
* the source repository is opened read-only; the only git commands run are ``rev-parse``
  and ``show``, the output directory must be inside this repository and must not be the
  OAIF checkout itself.
* the file list comes from the pin, so the tool cannot vendor a set that disagrees with
  what ``checkout.py`` verifies. A run that yields fewer than the 44 pinned files is a
  failed measurement, not an empty success.
* every file is re-read and re-digested from disk before the manifest is written, so a
  line-ending conversion by the host git configuration is caught here rather than in a
  CI job.

Commands
--------
``python -m engineering.tooling.verification.oaif200_pin_vectors --check``
    verify the committed vendor tree against the pin (no OAIF checkout needed);
``... --write --source-repo <path-to-OAIF>``
    extract from the pinned revision, write the tree and the manifest, then check;
``... --cross-check-upstream --source-repo <path-to-OAIF>``
    optional: prove the committed bytes equal the ``git show`` bytes at the pinned revision;
``... --report <path>``
    also write the machine-readable report.

Nothing here downloads, installs, publishes, signs or authorizes anything, and no output
may be read as normative admission, review, qualification or consumer cutover: the pinned
candidate's own ``governance/release-gates.json`` reads ``normative_admission:
NOT_APPROVED`` and ``consumer_cutover: NOT_AUTHORIZED``.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

# Support the documented direct script invocation and the canonical module route.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from engineering.local_exchange.serialization import (  # late import: the path is prepared above
    git_blob_sha1, sha256_bytes, sha256_input_set)

# parents: verification -> tooling -> engineering -> src -> repository root
REPO_ROOT = Path(__file__).resolve().parents[4]
VECTORS_DIR = REPO_ROOT / "src/engineering/integration/oaif_candidate/vectors"
ARTIFACT_SET_PATH = VECTORS_DIR / "oaif200-artifact-set.json"
VENDOR_ROOT = VECTORS_DIR / "oaif200-candidate"
MANIFEST_NAME = "vendor-manifest.json"

MANIFEST_SCHEMA = "zarc.oaif200-candidate-vendor/1"
PIN_SCHEMA = "zarc.oaif200-candidate-artifact-set/1"
ORIGIN_REPOSITORY = "zarc-labs/OAIF"
EXPECTED_PINNED_COUNT = 44
# Upstream inputs that carry an authority statement a candidate test must read, but that
# are deliberately NOT part of the 44-file aggregate: adding a path to that set would
# change the pinned aggregate, so these are vendored from the same revision and recorded
# in the manifest under their own key.
AUTHORITY_INPUTS = ("governance/release-gates.json",)
GIT_TIMEOUT = 60


class VendorError(RuntimeError):
    """A refusal that names what was asked for and what was measured instead."""


def _git(repo: Path, *args: str) -> bytes:
    """Run one read-only git command in ``repo`` and return raw stdout bytes."""
    try:
        result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                                timeout=GIT_TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise VendorError(f"git {' '.join(args)} could not run in {repo}: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or b"").decode("utf-8", "replace").strip()
        raise VendorError(f"git {' '.join(args)} failed in {repo} "
                          f"(exit {result.returncode}): {detail or 'no stderr'}")
    return result.stdout


def load_pin(path: Path | None = None) -> dict:
    """Read the pinned artifact set, refusing a pin that cannot be trusted."""
    path = Path(path or ARTIFACT_SET_PATH)
    if not path.is_file():
        raise VendorError(f"pinned artifact set is absent at {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema") != PIN_SCHEMA:
        raise VendorError(f"artifact set at {path} is {payload.get('schema')!r}, "
                          f"expected {PIN_SCHEMA!r}")
    revision = payload.get("origin_commit")
    # Git object names are 40 hex characters under SHA-1 and 64 under SHA-256; the pinned
    # candidate is named by a SHA-1 id, so accept either shape and nothing else.
    shape = r"(?:[a-f0-9]{40}|[a-f0-9]{64})"
    if not isinstance(revision, str) or not re.fullmatch(shape, revision):
        raise VendorError(f"artifact set origin_commit is not a full commit id: {revision!r}")
    entries = payload.get("files")
    if not isinstance(entries, list) or not entries:
        raise VendorError("artifact set carries no file entries; an empty pin is a failed "
                          "measurement, not a negative finding")
    if len(entries) != EXPECTED_PINNED_COUNT:
        raise VendorError(f"artifact set holds {len(entries)} entries, expected "
                          f"{EXPECTED_PINNED_COUNT}")
    paths = [entry["path"] for entry in entries]
    if len(set(paths)) != len(paths):
        raise VendorError("artifact set lists a path twice")
    return {"revision": revision, "entries": entries, "paths": sorted(paths)}


def source_repo_path(value: str | None) -> Path | None:
    return Path(value).resolve() if value else None


def resolve_source_repo(value: str | None) -> Path:
    """Locate the OAIF object database to read from, refusing anything else."""
    if not value:
        raise VendorError("no OAIF source repository given: pass --source-repo <path> "
                          f"pointing at a checkout or bare clone of {ORIGIN_REPOSITORY}. "
                          "Nothing is downloaded and no sibling default is guessed, because "
                          "a guessed path is how a wrong-revision pin is born.")
    repo = Path(value).resolve()
    if not repo.is_dir():
        raise VendorError(f"OAIF source repository {repo} is not a directory")
    probe = _git(repo, "rev-parse", "--git-dir")
    if not probe.strip():
        raise VendorError(f"{repo} reports no git directory ({probe!r})")
    return repo


def resolve_revision(repo: Path, pin_revision: str, requested: str | None = None) -> str:
    """Resolve ``requested`` in ``repo`` and refuse anything but the pinned revision."""
    wanted = requested or pin_revision
    if wanted != pin_revision:
        raise VendorError(f"refusing to vendor from {wanted!r}: this pin is bound to "
                          f"{pin_revision} and only that revision. A different revision "
                          "produces different bytes, so any digests written would describe "
                          "a tree this repository does not claim.")
    try:
        full = _git(repo, "rev-parse", "--verify", f"{wanted}^{{commit}}").decode(
            "ascii", "replace").strip()
    except VendorError as exc:
        raise VendorError(f"revision {wanted} is not present in {repo}: {exc}") from exc
    if full != pin_revision:
        raise VendorError(f"revision {wanted} resolves to {full} in {repo}, not the pinned "
                          f"{pin_revision}")
    return full


def extract_blob(repo: Path, revision: str, relpath: str) -> bytes:
    """Return the exact upstream blob bytes for ``relpath`` at ``revision``."""
    return _git(repo, "show", f"{revision}:{relpath}")


def file_record(relpath: str, data: bytes, expected: dict | None = None) -> dict:
    """Digest one file's bytes and, when pinned, refuse a disagreement."""
    record = {"path": relpath, "bytes": len(data), "sha256": sha256_bytes(data),
              "git_blob": git_blob_sha1(data)}
    if expected is None:
        return record
    for key in ("bytes", "sha256", "git_blob"):
        if record[key] != expected[key]:
            raise VendorError(f"vendored {relpath} {key} is {record[key]}, the pin records "
                              f"{expected[key]}")
    return record


def manifest_document(revision: str, records: list[dict], authority: list[dict],
                      aggregate: str) -> dict:
    """The provenance record committed beside the vendored bytes."""
    return {
        "schema": MANIFEST_SCHEMA,
        "origin_repository": ORIGIN_REPOSITORY,
        "origin_commit": revision,
        "extraction_method": ("git show <origin_commit>:<path> (read-only; never a working "
                              "tree copy, never a network download)"),
        "generated_by": "engineering.tooling.verification.oaif200_pin_vectors --write",
        "path_layout": "upstream-relative paths are preserved verbatim under this directory",
        "file_count": len(records),
        "files": records,
        "aggregate_sha256": aggregate,
        "aggregate_construction": ("sha256 over, for each pinned path in sorted order, the "
                                   "forward-slash path bytes, one NUL, then the exact file "
                                   "bytes (engineering.local_exchange.serialization."
                                   "sha256_input_set)"),
        "aggregate_must_equal_pin": ARTIFACT_SET_PATH.relative_to(REPO_ROOT).as_posix(),
        "authority_inputs": {
            "note": ("Upstream documents a candidate test must read that sit outside the "
                     "44-file aggregate: adding a path to that set would change the pinned "
                     "aggregate, so they are vendored verbatim from the same revision and "
                     "digested here instead of being read from a checkout."),
            "files": authority,
        },
        "rights": {
            "upstream_license": ("Apache-2.0 (LICENSE at origin_commit). The files carry no "
                                 "SPDX header of their own, so REUSE coverage must come from "
                                 "an annotation over this directory naming the upstream "
                                 "copyright and Apache-2.0, not from the first-party MIT "
                                 "aggregate that covers src/**"),
            "rights_clearance": "NOT_RECORDED at origin_commit (governance/release-gates.json)",
            "reuse_annotation_required": True,
        },
        "claims": {
            "normative_admission": False,
            "consumer_cutover_authorized": False,
            "independent_review": "NOT_RUN",
            "product_acceptance": "NOT RUN",
            "verbatim_upstream_bytes": True,
        },
    }


def render_manifest(manifest: dict) -> str:
    return json.dumps(manifest, indent=2, sort_keys=True) + "\n"


def measure_vendored(root: Path, pin: dict) -> dict:
    """Re-digest the tree on disk against the pin; the single shared measurement."""
    pinned = {entry["path"]: entry for entry in pin["entries"]}
    missing: list[str] = []
    diverging: list[dict] = []
    records: list[dict] = []
    for relpath in pin["paths"]:
        target = root / relpath
        if not target.is_file():
            missing.append(relpath)
            continue
        record = file_record(relpath, target.read_bytes())
        records.append(record)
        for key in ("bytes", "sha256", "git_blob"):
            if record[key] != pinned[relpath][key]:
                diverging.append({"path": relpath, "field": key, "actual": record[key],
                                  "pinned": pinned[relpath][key]})
    aggregate = (sha256_input_set(root, pin["paths"])
                 if not missing else None)
    issues: list[str] = []
    if missing:
        issues.append(f"{len(missing)} of {len(pin['paths'])} pinned paths are absent, "
                      f"first: {missing[0]}")
    if diverging:
        issues.append(f"{len(diverging)} pinned field(s) differ from the committed bytes, "
                      f"first: {diverging[0]['path']} {diverging[0]['field']}")
    return {"records": records, "missing": missing, "field_divergences": diverging,
            "aggregate_sha256": aggregate, "issues": issues}


def check_vendor(vendor_root: Path | None = None) -> dict:
    """Recompute every pinned value from the committed bytes; no checkout is touched."""
    pin = load_pin()
    root = Path(vendor_root or VENDOR_ROOT)
    measured = measure_vendored(root, pin)
    issues = list(measured["issues"])
    manifest_path = root / MANIFEST_NAME
    manifest_issues: list[str] = []
    if not manifest_path.is_file():
        manifest_issues.append(f"manifest {MANIFEST_NAME} is absent from {root}")
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("schema") != MANIFEST_SCHEMA:
            manifest_issues.append(f"manifest schema is {manifest.get('schema')!r}, expected "
                                   f"{MANIFEST_SCHEMA!r}")
        if manifest.get("origin_commit") != pin["revision"]:
            manifest_issues.append(f"manifest origin_commit {manifest.get('origin_commit')!r} "
                                   f"differs from the pin {pin['revision']}")
        if manifest.get("file_count") != len(pin["paths"]):
            manifest_issues.append(f"manifest file_count {manifest.get('file_count')} differs "
                                   f"from the pinned {len(pin['paths'])}")
        if manifest.get("aggregate_sha256") != measured["aggregate_sha256"]:
            manifest_issues.append("manifest aggregate_sha256 does not equal the value "
                                   "recomputed from the committed bytes")
        recorded = {entry["path"]: entry for entry in manifest.get("files", [])}
        for record in measured["records"]:
            stored = recorded.get(record["path"])
            if stored is None:
                manifest_issues.append(f"manifest omits {record['path']}")
                continue
            for key in ("bytes", "sha256", "git_blob"):
                if stored.get(key) != record[key]:
                    manifest_issues.append(f"manifest {record['path']} {key} disagrees with "
                                           "the bytes on disk")
        if len(recorded) != len(pin["paths"]):
            manifest_issues.append(f"manifest records {len(recorded)} files, the pin lists "
                                   f"{len(pin['paths'])}")
        authority = {entry["path"] for entry in
                     manifest.get("authority_inputs", {}).get("files", [])}
        if authority != set(AUTHORITY_INPUTS):
            manifest_issues.append(f"manifest authority inputs are {sorted(authority)}, "
                                   f"expected {sorted(AUTHORITY_INPUTS)}")
    issues.extend(manifest_issues)
    return {
        "verdict": "VENDORED_BYTES_MATCH_PIN" if not issues else "VENDORED_BYTES_DIFFER",
        "origin_commit": pin["revision"],
        "vendor_root": root.as_posix(),
        "files_expected": len(pin["paths"]),
        "files_measured": len(measured["records"]),
        "files_missing": measured["missing"],
        "field_divergences": measured["field_divergences"],
        "aggregate_sha256": measured["aggregate_sha256"],
        "aggregate_undefined_because": (
            f"{len(measured['missing'])} pinned paths are absent, first: "
            f"{measured['missing'][0]}" if measured["missing"] else None),
        "manifest_issues": manifest_issues,
        "reasons": issues,
    }


def write_vendor(source_repo: str | None, requested_revision: str | None,
                 vendor_root: Path | None = None) -> dict:
    """Extract, write and re-verify the vendored tree from the pinned revision."""
    pin = load_pin()
    root = Path(vendor_root or VENDOR_ROOT).resolve()
    if source_repo_path(source_repo) == root:
        raise VendorError(f"refusing to write into the OAIF source repository {root}")
    if REPO_ROOT not in root.parents:
        raise VendorError(f"vendor root {root} is outside this repository {REPO_ROOT}")
    repo = resolve_source_repo(source_repo)
    revision = resolve_revision(repo, pin["revision"], requested_revision)
    pinned = {entry["path"]: entry for entry in pin["entries"]}
    blobs: dict[str, bytes] = {}
    for relpath in pin["paths"]:
        blobs[relpath] = extract_blob(repo, revision, relpath)
    if len(blobs) != EXPECTED_PINNED_COUNT:
        raise VendorError(f"extracted {len(blobs)} files, expected {EXPECTED_PINNED_COUNT}")
    authority: list[dict] = []
    for relpath in AUTHORITY_INPUTS:
        blobs[relpath] = extract_blob(repo, revision, relpath)
    for relpath, data in sorted(blobs.items()):
        file_record(relpath, data, pinned.get(relpath))
        target = root / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    # Digest what is now on disk, not what was handed to the writer: a host that converts
    # line endings on write must fail here rather than in a later CI job.
    measured = measure_vendored(root, pin)
    if measured["issues"]:
        raise VendorError("post-write verification failed: " + "; ".join(measured["issues"]))
    authority_records = [file_record(relpath, (root / relpath).read_bytes())
                         for relpath in AUTHORITY_INPUTS]
    manifest = manifest_document(revision, measured["records"], authority_records,
                                 measured["aggregate_sha256"])
    (root / MANIFEST_NAME).write_text(render_manifest(manifest), encoding="utf-8",
                                      newline="\n")
    report = check_vendor(root)
    report["written"] = {"pinned_files": len(measured["records"]),
                         "authority_inputs": len(authority_records),
                         "manifest": (root / MANIFEST_NAME).as_posix()}
    return report


def cross_check_upstream(source_repo: str | None, requested_revision: str | None,
                         vendor_root: Path | None = None) -> dict:
    """Optional proof that the committed bytes equal ``git show`` at the pinned revision."""
    pin = load_pin()
    root = Path(vendor_root or VENDOR_ROOT)
    repo = resolve_source_repo(source_repo)
    revision = resolve_revision(repo, pin["revision"], requested_revision)
    differing: list[dict] = []
    checked = 0
    for relpath in pin["paths"] + list(AUTHORITY_INPUTS):
        target = root / relpath
        if not target.is_file():
            differing.append({"path": relpath, "upstream_sha256": "unreadable",
                              "vendored_sha256": "ABSENT"})
            checked += 1
            continue
        upstream = extract_blob(repo, revision, relpath)
        checked += 1
        local = target.read_bytes()
        if local != upstream:
            differing.append({"path": relpath, "upstream_sha256": sha256_bytes(upstream),
                              "vendored_sha256": sha256_bytes(local)})
    expected = len(pin["paths"]) + len(AUTHORITY_INPUTS)
    if checked != expected:
        raise VendorError(f"cross-check measured {checked} paths, expected {expected}")
    return {"verdict": ("VENDOR_EQUALS_UPSTREAM" if not differing
                        else "VENDOR_DIFFERS_FROM_UPSTREAM"),
            "origin_commit": revision, "source_repo": repo.as_posix(),
            "paths_checked": checked, "differing": differing,
            "note": "an optional cross-check only; the committed bytes are what the test "
                    "suite verifies"}


def verify_live_checkout(checkout: str, pin: dict | None = None) -> dict:
    """Diagnose how a live OAIF checkout drifts from the pin (developer use only).

    This is the assertion that used to live behind a skip guard. It belongs here: a
    skipped test proves nothing in CI, whereas a developer running a checkout against the
    pin learns which paths moved. It is a diagnosis of mutable-upstream drift and never
    the basis of a committed verdict; the committed verdict is ``--check`` against the
    vendored bytes. Deliberately self-contained (stdlib plus the shared serialization
    helpers) so the tool runs without importing the integration package.
    """
    pin = pin or load_pin()
    root = Path(checkout).resolve()
    if not root.is_dir():
        raise VendorError(f"candidate checkout {root} is not a directory")
    pinned = {entry["path"]: entry for entry in pin["entries"]}
    drifted: list[dict] = []
    verified = 0
    for relpath, entry in sorted(pinned.items()):
        target = root / relpath
        if not target.is_file():
            drifted.append({"path": relpath, "issue": "missing"})
            continue
        data = target.read_bytes()
        actual = {"bytes": len(data), "sha256": sha256_bytes(data),
                  "git_blob": git_blob_sha1(data)}
        differing = [key for key in ("bytes", "sha256", "git_blob")
                     if actual[key] != entry[key]]
        if differing:
            drifted.append({"path": relpath, "issue": differing})
        else:
            verified += 1
    # A loop that never ran reports zero drift, which is a false agreement rather than a
    # negative finding, so the accounting is closed before any verdict is returned.
    if len(pinned) != EXPECTED_PINNED_COUNT:
        raise VendorError(f"pin lists {len(pinned)} paths, expected {EXPECTED_PINNED_COUNT}")
    if verified + len(drifted) != len(pinned):
        raise VendorError(f"accounted for {verified} matching and {len(drifted)} drifting "
                          f"paths, which is not the pinned {len(pinned)}")
    # The aggregate is defined over the exact bytes of every pinned path, so an absent
    # path leaves it undefined rather than merely different; a changed path makes it
    # computable but different, which is the more informative report.
    missing = {entry["path"] for entry in drifted if entry["issue"] == "missing"}
    aggregate = None if missing else sha256_input_set(root, pin["paths"])
    return {
        "verdict": ("CHECKOUT_MATCHES_PIN" if not drifted else "CHECKOUT_DRIFTS_FROM_PIN"),
        "checkout": str(root),
        "files_expected": len(pinned),
        "files_verified": verified,
        "drifted_paths": drifted,
        "aggregate_sha256": aggregate,
        "aggregate_note": ("None means the aggregate is undefined because at least one pinned "
                           "path is absent from this tree; a changed path yields a value that "
                           "differs, which is the more informative report"),
        "note": ("drift here is movement in a mutable checkout, not a defect in the pin; the "
                 "pinned mechanism working is precisely that it detects real upstream drift"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate and verify the vendored OAIF 2.0.0 candidate artifact set.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="verify the committed vendor tree against the pin (default)")
    mode.add_argument("--write", action="store_true",
                      help="extract from the pinned revision and rewrite the vendor tree")
    mode.add_argument("--cross-check-upstream", action="store_true",
                      help="compare the committed bytes with git show at the pinned revision")
    mode.add_argument("--verify-checkout", metavar="PATH", default=None,
                      help="diagnose how a live OAIF checkout drifts from the pin "
                           "(developer cross-check; never a CI verdict)")
    parser.add_argument("--source-repo", default=None,
                        help="path to an OAIF object database; required for --write and "
                             "--cross-check-upstream, and read-only")
    parser.add_argument("--revision", default=None,
                        help="revision to extract; must equal the pinned origin_commit")
    parser.add_argument("--vendor-root", default=None,
                        help=f"where the vendored tree lives (default: {VENDOR_ROOT})")
    parser.add_argument("--report", default=None, help="also write the report JSON here")
    args = parser.parse_args(argv)

    vendor_root = Path(args.vendor_root).resolve() if args.vendor_root else None
    try:
        if args.write:
            report = write_vendor(args.source_repo, args.revision, vendor_root)
        elif args.cross_check_upstream:
            report = cross_check_upstream(args.source_repo, args.revision, vendor_root)
        elif args.verify_checkout:
            report = verify_live_checkout(args.verify_checkout)
        else:
            report = check_vendor(vendor_root)
    except VendorError as error:
        print(f"OAIF 2.0.0 vendor tool: REFUSED: {error}", file=sys.stderr)
        return 2

    if args.report:
        target = Path(args.report)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                          encoding="utf-8", newline="\n")
    print(json.dumps({key: value for key, value in sorted(report.items())
                      if key != "files"}, indent=2, sort_keys=True))
    for reason in report.get("reasons") or []:
        print(reason, file=sys.stderr)
    if report.get("drifted_paths"):
        print(f"{len(report['drifted_paths'])} pinned path(s) drift in "
              f"{report.get('checkout')}", file=sys.stderr)
    return 0 if report.get("verdict") in ("VENDORED_BYTES_MATCH_PIN", "VENDOR_EQUALS_UPSTREAM",
                                          "CHECKOUT_MATCHES_PIN") else 1


if __name__ == "__main__":
    raise SystemExit(main())
