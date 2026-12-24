"""Binary identity verification across build, virtual, and physical deployments.

Hash agreement between three staged copies is an identity observation, not an
admitted verification. The manifest revision is compared against the checkout this
tool runs from, and against that checkout's cleanliness, so the outcome is
recorded rather than assumed from a declaration.
"""
# SPDX-License-Identifier: MIT
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]

# Support the documented direct script invocation and the canonical module route.
# The guard is what keeps the import side-effect free: ROOT is derived from the
# source layout, so inside an installed wheel it names a path that does not exist
# and inserting it on every import would rewrite the consumer's import path.
if not __package__:
    for directory in (ROOT, ROOT / "src"):
        if str(directory) not in sys.path:
            sys.path.insert(0, str(directory))

from engineering.local_exchange.serialization import sha256_file  # late import: the path is prepared above
from engineering.output_policy import add_read_only_option, dry_run_notice, resolve_report_path  # late import: the path is prepared above

COMMIT = re.compile(r"[0-9a-f]{40}")


def checkout_commit(root=ROOT):
    """Revision of the checkout performing the check, or None when it is not a Git tree."""
    try:
        value = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"],
                                        text=True).strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return value if COMMIT.fullmatch(value) else None


def checkout_paths(root=ROOT):
    """Tracked paths that differ from the revision, so a match is not assumed."""
    try:
        output = subprocess.check_output(["git", "-C", str(root), "status", "--porcelain",
                                          "--untracked-files=no"], text=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return [line for line in output.splitlines() if line]


def revision_binding(declared, checkout, changed=()):
    """State whether the manifest is bound to the revision this check ran against."""
    if not COMMIT.fullmatch(str(declared or "")):
        return "NOT ESTABLISHED: manifest records no 40-hex source_commit"
    if checkout is None:
        return "NOT ESTABLISHED: checkout revision unavailable"
    if declared != checkout:
        return f"MISMATCH: manifest {declared} != checkout {checkout}"
    if changed is None:
        return "NOT ESTABLISHED: checkout cleanliness unavailable"
    if changed:
        return (f"NOT ESTABLISHED: checkout has {len(changed)} uncommitted tracked path(s), "
                "so the files verified are not the files of that revision")
    return "MATCH"


def verify_identity(build_hash, virtual_hash, physical_hash):
    if build_hash != virtual_hash:
        return False, "Build and virtual deployment hashes differ"
    if build_hash != physical_hash:
        return False, "Build and physical deployment hashes differ"
    return True, "All three deployment paths use identical artifacts"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True,
                        help="Binary manifest JSON with artifact records")
    parser.add_argument("--out", type=Path, required=True,
                        help="Verification report JSON destination: under build/ or "
                             "anywhere outside the controlled tree")
    add_read_only_option(parser)
    parser.add_argument("--force", action="store_true",
                        help="replace an existing report instead of refusing")
    args = parser.parse_args()
    root = Path.cwd().resolve()
    args.out = resolve_report_path(args.out, ROOT, usage=parser.error)
    if args.out.exists() and not args.force:
        parser.error(f"{args.out} exists; an earlier report is retained evidence, pass --force to replace it")

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    results = []
    all_pass = bool(manifest.get("artifacts"))

    seen = set()
    checkout = checkout_commit()
    binding = revision_binding(manifest.get("source_commit"), checkout, checkout_paths())
    if not binding.startswith("MATCH"):
        all_pass = False
    for artifact in manifest.get("artifacts", []):
        artifact_id = artifact["id"]
        invalid = None
        if not isinstance(artifact_id, str) or not artifact_id.strip():
            invalid = ("INVALID", "artifact identity is missing or not a string")
        elif artifact_id in seen:
            invalid = ("DUPLICATE", f"artifact identity {artifact_id} is recorded twice")
        if isinstance(artifact_id, str):
            seen.add(artifact_id)
        if invalid is not None:
            # The aggregate already fails here; the record must say the same thing.
            results.append({"id": artifact_id, "status": invalid[0], "message": invalid[1]})
            all_pass = False
            continue
        build_path = Path(artifact["build_path"]) if artifact.get("build_path") else None
        virtual_path = Path(artifact["virtual_path"]) if artifact.get("virtual_path") else None
        physical_path = Path(artifact["physical_path"]) if artifact.get("physical_path") else None

        record = {"id": artifact_id, "status": "PENDING", "message": ""}

        if not build_path or not build_path.is_file():
            record["status"] = "MISSING"
            record["message"] = "Build artifact not found"
            all_pass = False
        elif not virtual_path or not virtual_path.is_file():
            record["status"] = "MISSING"
            record["message"] = "Virtual deployment artifact not found"
            all_pass = False
        elif not physical_path or not physical_path.is_file():
            record["status"] = "MISSING"
            record["message"] = "Physical deployment artifact not found"
            all_pass = False
        else:
            build_hash = sha256_file(build_path)
            virtual_hash = sha256_file(virtual_path)
            physical_hash = sha256_file(physical_path)

            record["build_sha256"] = build_hash
            record["virtual_sha256"] = virtual_hash
            record["physical_sha256"] = physical_hash

            passed, message = verify_identity(build_hash, virtual_hash, physical_hash)
            if artifact.get('sha256') != build_hash or artifact.get('size_bytes') != build_path.stat().st_size or not build_path.stat().st_size:
                passed, message = False, 'Build bytes do not match recorded nonempty identity'
            record["status"] = "PASS" if passed else "FAIL"
            record["message"] = message
            if not passed:
                all_pass = False

        results.append(record)

    report = {
        "schema": "zarc.vhl-binary-identity-verification/1",
        "manifest": str(args.manifest),
        "manifest_source_commit": manifest.get("source_commit"),
        "checkout_revision": checkout,
        "revision_binding": binding,
        "artifacts_checked": len(results),
        "all_pass": all_pass,
        "results": results,
        "acceptance": "NOT RUN"
    }

    if not dry_run_notice(args.out, dry_run=args.dry_run):
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w" if args.force else "x", encoding="utf-8") as handle:
            handle.write(json.dumps(report, indent=2) + "\n")
    print(f"Binary identity verification: {len(results)} artifacts, all_pass={all_pass}, "
          f"revision_binding={binding}; acceptance NOT RUN")
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
