# SPDX-License-Identifier: Apache-2.0
"""Vendor and verify the OAIF declarative authority subset at a pinned revision.

The upstream integrity record (governance/baseline-2.0.0.json) is the authority for
every vendored byte, so this gate never compares a consumer copy against itself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from engineering.tooling import diagnostics, run_bounded

REPO_ROOT = Path(__file__).resolve().parents[4]
PIN_RELATIVE = "docs/oaif-2.0.0-candidate-pin.json"
VENDOR_ROOT = "docs/upstream/oaif-2.0.0"
VENDOR_MANIFEST = f"{VENDOR_ROOT}/VENDOR-MANIFEST.json"

# Declarative authority only. The upstream reference implementation (oaif/) and its
# private unit tests (tests/) are excluded so no duplicated validator can appear.
EXCLUDED_PREFIXES = ("oaif/", "tests/")


def load_pin() -> dict:
    return json.loads((REPO_ROOT / PIN_RELATIVE).read_text(encoding="utf-8"))


def blob_id(data: bytes) -> str:
    header = b"blob %d\0" % len(data)
    return hashlib.sha1(header + data).hexdigest()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_blob(checkout: str, commit: str, rel: str) -> bytes:
    out = run_bounded(["git", "-C", checkout, "cat-file", "blob", f"{commit}:{rel}"], capture_output=True)
    if out.returncode != 0:
        raise SystemExit(f"cannot read {rel} at {commit}: {out.stderr.decode(errors='replace').strip()}")
    return out.stdout


def parse_manifest(data: bytes, pin: dict, origin: str) -> tuple[list[str], dict[str, tuple[str, int]]]:
    manifest = json.loads(data.decode("utf-8"))
    if manifest["format"] != pin["manifest_format"]:
        raise SystemExit(f"{origin} manifest format {manifest['format']!r} != pinned {pin['manifest_format']!r}")
    paths = [entry["path"] for entry in manifest["files"]]
    if paths != sorted(set(paths)):
        raise SystemExit(f"{origin} manifest paths are not sorted and unique")
    digests = {entry["path"]: (entry["sha256"], entry["size"]) for entry in manifest["files"]}
    return paths, digests


def selected(pin: dict, paths: list[str]) -> list[str]:
    prefixes, manifest_path = pin["vendor_prefixes"], pin["manifest_path"]
    # The integrity record excludes itself, so it is added explicitly: it is the anchor
    # every other vendored byte is checked against and must travel with the subset.
    chosen = [p for p in paths if p.startswith(tuple(prefixes)) and not p.startswith(EXCLUDED_PREFIXES)]
    if manifest_path.startswith(tuple(prefixes)):
        chosen.append(manifest_path)
    return sorted(set(chosen))


def write(pin: dict, checkout: str) -> int:
    commit = pin["candidate_commit"]
    resolved = run_bounded(["git", "-C", checkout, "rev-parse", commit], capture_output=True, text=True)
    if resolved.returncode != 0 or resolved.stdout.strip() != commit:
        raise SystemExit(f"source checkout does not contain the pinned commit {commit}")
    tree = run_bounded(
        ["git", "-C", checkout, "rev-parse", f"{commit}^{{tree}}"], capture_output=True, text=True
    )
    if tree.stdout.strip() != pin["candidate_tree"]:
        raise SystemExit(f"tree {tree.stdout.strip()} != pinned {pin['candidate_tree']}")
    manifest_bytes = read_blob(checkout, commit, pin["manifest_path"])
    paths, digests = parse_manifest(manifest_bytes, pin, "upstream")
    entries = []
    for rel in selected(pin, paths):
        if rel == pin["manifest_path"]:
            data = manifest_bytes
            expected_sha, expected_size = pin["manifest_sha256"], len(data)
        else:
            data = read_blob(checkout, commit, rel)
            expected_sha, expected_size = digests[rel]
        if sha256(data) != expected_sha or len(data) != expected_size:
            raise SystemExit(f"upstream bytes disagree with the upstream manifest for {rel}")
        dest = REPO_ROOT / VENDOR_ROOT / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        entries.append({"path": rel, "sha256": expected_sha, "size": expected_size, "git_blob": blob_id(data)})
    doc = {
        "schema": "zarc.oaif-vendor-subset/2.0.0",
        "candidate_commit": commit,
        "candidate_tree": pin["candidate_tree"],
        "manifest_path": pin["manifest_path"],
        "manifest_git_blob": blob_id(manifest_bytes),
        "manifest_sha256": sha256(manifest_bytes),
        "manifest_size": len(manifest_bytes),
        "file_count": len(entries),
        "total_bytes": sum(e["size"] for e in entries),
        "files": entries,
    }
    (REPO_ROOT / VENDOR_MANIFEST).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"vendored {len(entries)} files, {doc['total_bytes']} bytes from {commit}")
    return 0


def check(pin: dict) -> int:
    failures: list[str] = []
    vendor_dir = REPO_ROOT / VENDOR_ROOT
    recorded = json.loads((vendor_dir / "VENDOR-MANIFEST.json").read_bytes())
    manifest_file = vendor_dir / pin["manifest_path"]
    if not manifest_file.is_file():
        return report(pin, [], ["vendored upstream integrity record is absent"], 0)
    manifest_bytes = manifest_file.read_bytes()

    # Anchor 1: the vendored integrity record must be the upstream object, by two
    # independent content hashes recorded in a reviewed file, not by our own re-summing.
    if sha256(manifest_bytes) != pin["manifest_sha256"]:
        failures.append("vendored upstream integrity record does not match the pinned sha256")
    if blob_id(manifest_bytes) != pin["manifest_git_blob"]:
        failures.append("vendored upstream integrity record does not match the pinned git blob identity")
    if recorded["manifest_git_blob"] != pin["manifest_git_blob"]:
        failures.append("vendor manifest names a different upstream integrity record than the pin does")

    paths, digests = parse_manifest(manifest_bytes, pin, "vendored")
    want = selected(pin, paths)
    on_disk = sorted(
        str(p.relative_to(vendor_dir)).replace("\\", "/")
        for p in vendor_dir.rglob("*")
        if p.is_file() and p.name != "VENDOR-MANIFEST.json"
    )
    if on_disk != sorted(want):
        failures.append(
            "vendored set disagrees with the pin: missing=%s unexpected=%s"
            % (sorted(set(want) - set(on_disk)), sorted(set(on_disk) - set(want)))
        )
    recorded_paths = [e["path"] for e in recorded["files"]]
    if recorded_paths != sorted(want):
        failures.append("vendor manifest file list disagrees with the pinned prefix selection")

    for entry in recorded["files"]:
        rel = entry["path"]
        if rel.startswith(EXCLUDED_PREFIXES):
            failures.append(f"{rel} is executable upstream code and must not be vendored")
            continue
        target = vendor_dir / rel
        if not target.is_file():
            failures.append(f"{rel} is recorded but absent")
            continue
        data = target.read_bytes()
        authority = pin["manifest_sha256"] if rel == pin["manifest_path"] else digests.get(rel, (None, None))[0]
        if sha256(data) != authority:
            failures.append(f"{rel} disagrees with the upstream integrity record")
        if sha256(data) != entry["sha256"] or len(data) != entry["size"]:
            failures.append(f"{rel} disagrees with the vendor manifest")
        if blob_id(data) != entry["git_blob"]:
            failures.append(f"{rel} git blob identity disagrees with the vendor manifest")

    if recorded["file_count"] != len(recorded["files"]):
        failures.append("vendor manifest file_count disagrees with its own entries")
    if recorded["candidate_commit"] != pin["candidate_commit"]:
        failures.append("vendor manifest names a different revision than the pin")
    if recorded["candidate_tree"] != pin["candidate_tree"]:
        failures.append("vendor manifest names a different tree than the pin")

    return report(pin, recorded["files"], failures, len(on_disk))


def report(pin: dict, files: list[dict], failures: list[str], on_disk: int) -> int:
    print(
        json.dumps(
            {
                "status": "PASS" if not failures else "FAIL",
                "acceptance": "NOT RUN",
                "candidate_commit": pin["candidate_commit"],
                "files_verified": len(files),
                "files_on_disk": on_disk,
                "total_bytes": sum(e["size"] for e in files),
                "authority": pin["manifest_path"],
                "upstream_declared_source_revision": pin["upstream_declared_source_revision"],
                "note": "Integrity only. No admission, qualification or cutover is asserted.",
                "failures": failures,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if not failures else 1


def verify_upstream(pin: dict, checkout: str) -> int:
    """Re-derive every recorded identity from upstream objects, not from our own copies.

    A consumer pin whose blob resolves only inside the consumer's own repository proves
    nothing about upstream, so this mode is the anti-tautology half of the gate.
    """
    failures: list[str] = []
    commit = pin["candidate_commit"]
    listed = run_bounded(
        ["git", "-C", checkout, "ls-tree", "-r", "--format=%(objectname) %(objectsize) %(path)", commit],
        capture_output=True,
        text=True,
    )
    if listed.returncode != 0:
        raise SystemExit(f"cannot list {commit} in {checkout}: {listed.stderr.strip()}")
    upstream = {}
    for line in listed.stdout.splitlines():
        oid, size, path = line.split(" ", 2)
        upstream[path.replace("\\", "/")] = (oid, int(size))

    for recorded, label in ((pin["manifest_git_blob"], pin["manifest_path"]),):
        got = upstream.get(label)
        if got is None:
            failures.append(f"pinned manifest path {label} does not exist in the upstream revision")
        elif got[0] != recorded:
            failures.append(f"upstream blob id for {label} is {got[0]}, the pin claims {recorded}")
    gate = upstream.get(pin["gate_snapshot_path"])
    if gate is None or gate[0] != pin["gate_snapshot_git_blob"]:
        failures.append(
            f"upstream blob id for {pin['gate_snapshot_path']} is {None if gate is None else gate[0]}, "
            f"the pin claims {pin['gate_snapshot_git_blob']}"
        )

    vendor_dir = REPO_ROOT / VENDOR_ROOT
    recorded = json.loads((vendor_dir / "VENDOR-MANIFEST.json").read_bytes())
    for entry in recorded["files"]:
        got = upstream.get(entry["path"])
        if got is None:
            failures.append(f"{entry['path']} is absent from the upstream revision")
        elif got[0] != entry["git_blob"]:
            failures.append(f"upstream blob id for {entry['path']} is {got[0]}, vendor manifest claims {entry['git_blob']}")
        elif not (vendor_dir / entry["path"]).is_file():
            failures.append(f"{entry['path']} is upstream but not vendored")

    print(
        json.dumps(
            {
                "status": "PASS" if not failures else "FAIL",
                "acceptance": "NOT RUN",
                "checked_against": commit,
                "upstream_paths": len(upstream),
                "vendored_paths": len(recorded["files"]),
                "failures": failures,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if not failures else 1


def refusal_code(message: str) -> str:
    """Map a refusal string onto a declared reason code. Identity disagreement is a pin
    mismatch; anything that stops the gate reading upstream bytes is a checkout failure."""
    text = str(message).lower()
    if "requires" in text:
        return "PRECONDITION_REFUSED"
    if "cannot read" in text or "does not contain" in text or "cannot list" in text:
        return "CHECKOUT_UNREADABLE"
    if "absent" in text:
        return "RECORDS_NOT_RECORDED"
    return "PIN_MISMATCH"


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="regenerate the vendored subset from a pinned checkout")
    mode.add_argument("--check", action="store_true", help="verify the committed subset offline against upstream digests")
    mode.add_argument(
        "--verify-upstream",
        action="store_true",
        help="re-derive every recorded identity from upstream git objects",
    )
    parser.add_argument("--oaif-root", help="clone of OAIF containing the pinned revision")
    parser.add_argument("--json-report", help="write the zarc.gate-result/1 sidecar for this run")
    args = parser.parse_args(argv)
    run = diagnostics.begin("oaif-vendor", argv, root=REPO_ROOT)

    def seal(verdict: str, codes, detail, code: int) -> int:
        if args.json_report:
            diagnostics.write(diagnostics.finish(run, verdict, codes, detail), Path(args.json_report))
        return code

    try:
        pin = load_pin()
        if args.write or args.verify_upstream:
            if not args.oaif_root:
                raise SystemExit(f"--{('write' if args.write else 'verify-upstream')} requires --oaif-root")
            code = write(pin, args.oaif_root) if args.write else verify_upstream(pin, args.oaif_root)
        else:
            code = check(pin)
        return seal("PASS", (), None, code) if code == 0 else seal(
            "FAIL", ("PIN_MISMATCH",),
            f"exit code {code} from mode "
            + ("write" if args.write else "verify-upstream" if args.verify_upstream else "check"), code)
    except SystemExit as refusal:
        if not isinstance(refusal.code, str):
            raise  # argparse usage errors and deliberate exits pass through untouched
        seal("REFUSED", (refusal_code(refusal.code),), refusal.code, 2)
        raise
    except (OSError, KeyError, subprocess.TimeoutExpired) as error:
        return seal("ERROR", (diagnostics.classify(error),), error, 2)


if __name__ == "__main__":
    sys.exit(main())
