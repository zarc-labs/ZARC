"""Generate build manifest for firmware artifacts with identity tracking.

A manifest records what is present at the declared paths, hashed and measured in
one pass. It does not establish that those bytes were built from the commit it
names: `attribution` says so on every record, and only a build log or retained
record can close that gap.
"""
# SPDX-License-Identifier: MIT
import argparse
import json
import subprocess
import re
import sys
from datetime import datetime, timezone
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


def git_commit():
    """Revision the artifacts are attributed to, resolved from the repository root."""
    try:
        return subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                       text=True).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "UNKNOWN"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True,
                        help="JSON file listing artifact definitions")
    parser.add_argument("--out", type=Path, required=True,
                        help="Output build manifest JSON")
    parser.add_argument("--overwrite", action="store_true",
                        help="replace an existing manifest instead of refusing")
    args = parser.parse_args()
    if args.out.exists() and not args.overwrite:
        parser.error(f"{args.out} exists; an earlier manifest is retained evidence, "
                     "pass --overwrite to replace it")

    artifact_defs = json.loads(args.artifacts.read_text(encoding="utf-8"))
    commit = git_commit()
    timestamp = datetime.now(timezone.utc).isoformat()

    manifest = {
        "schema": "zarc.vhl-build-manifest/2",
        "source_commit": commit,
        "build_timestamp": timestamp,
        "attribution": "artifacts are declared at these paths; this tool does not establish "
                       "that they were built from source_commit",
        "acceptance": "NOT RUN",
        "artifacts": []
    }

    for artifact_def in artifact_defs.get("artifacts", []):
        artifact_path = Path(artifact_def["path"])
        record = {
            "id": artifact_def["id"],
            "ecu_id": artifact_def["ecu_id"],
            "role": artifact_def.get("role", "UNKNOWN"),
            "processor": artifact_def.get("processor", "UNKNOWN"),
            "build_path": str(artifact_path),
            "virtual_path": artifact_def.get("virtual_path"),
            "physical_path": artifact_def.get("physical_path"),
            "status": "ABSENT",
            "sha256": None,
            "size_bytes": None
        }

        if artifact_path.is_file():
            before = artifact_path.stat()
            digest = sha256_file(artifact_path)
            after = artifact_path.stat()
            # Hashing and measuring are separate reads; a file that moved between
            # them would otherwise be recorded with a hash that answers to nothing.
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise SystemExit(f"artifact changed while it was measured: {artifact_path}")
            if after.st_size:
                record["status"] = "PRESENT"
                record["sha256"] = digest
                record["size_bytes"] = after.st_size

        manifest["artifacts"].append(record)

    ids = [a['id'] for a in manifest['artifacts']]
    unique = all(isinstance(i, str) and i.strip() for i in ids) and len(ids) == len(set(ids))
    manifest["artifact_count"] = len(manifest["artifacts"])
    manifest["present_count"] = sum(1 for a in manifest["artifacts"] if a["status"] == "PRESENT")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w" if args.overwrite else "x", encoding="utf-8") as handle:
        handle.write(json.dumps(manifest, indent=2) + "\n")
    print(f"Build manifest: {manifest['present_count']}/{manifest['artifact_count']} artifacts present; "
          "attribution to the revision is not established")
    return 0 if unique and re.fullmatch(r'[0-9a-f]{40}', commit) and manifest['artifact_count'] > 0 and manifest['present_count'] == manifest['artifact_count'] else 1


if __name__ == "__main__":
    raise SystemExit(main())
