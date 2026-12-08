"""Generate build manifest for firmware artifacts with identity tracking."""
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def git_commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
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

        if artifact_path.exists():
            record["sha256"] = sha256_file(artifact_path)
            record["size_bytes"] = artifact_path.stat().st_size
            record["status"] = "BUILT"
        else:
            record["sha256"] = None
            record["size_bytes"] = None

        manifest["artifacts"].append(record)

    manifest["artifact_count"] = len(manifest["artifacts"])
    manifest["built_count"] = sum(1 for a in manifest["artifacts"] if a["status"] == "BUILT")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Build manifest: {manifest['built_count']}/{manifest['artifact_count']} artifacts built")


if __name__ == "__main__":
    main()
