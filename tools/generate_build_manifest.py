"""Generate build manifest for firmware artifacts with identity tracking."""
# SPDX-License-Identifier: MIT
import argparse
import json
import subprocess
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for directory in (ROOT, ROOT / "src"):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))

from engineering.local_exchange.serialization import sha256_file  # noqa: E402  (path is prepared above)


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
    args = parser.parse_args()

    artifact_defs = json.loads(args.artifacts.read_text(encoding="utf-8"))
    commit = git_commit()
    timestamp = datetime.now(timezone.utc).isoformat()

    manifest = {
        "schema": "zarc.vhl-build-manifest/1",
        "source_commit": commit,
        "build_timestamp": timestamp,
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
            "status": "NOT BUILT"
        }

        if artifact_path.is_file() and artifact_path.stat().st_size > 0:
            record["sha256"] = sha256_file(artifact_path)
            record["size_bytes"] = artifact_path.stat().st_size
            record["status"] = "BUILT"
        else:
            record["sha256"] = None
            record["size_bytes"] = None

        manifest["artifacts"].append(record)

    ids = [a['id'] for a in manifest['artifacts']]
    unique = len(ids) == len(set(ids)) and all(isinstance(i, str) and i.strip() for i in ids)
    manifest["artifact_count"] = len(manifest["artifacts"])
    manifest["built_count"] = sum(1 for a in manifest["artifacts"] if a["status"] == "BUILT")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Build manifest: {manifest['built_count']}/{manifest['artifact_count']} artifacts built")
    return 0 if unique and re.fullmatch(r'[0-9a-f]{40}', commit) and manifest['artifact_count'] > 0 and manifest['built_count'] == manifest['artifact_count'] else 1


if __name__ == "__main__":
    raise SystemExit(main())
