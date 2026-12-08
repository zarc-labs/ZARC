"""Collect and organize virtual hardware lab execution evidence."""
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_evidence(evidence_dir):
    evidence = []
    if not evidence_dir.exists():
        return evidence

    for path in sorted(evidence_dir.rglob("*")):
        if path.is_file():
            record = {
                "path": str(path.relative_to(evidence_dir)),
                "sha256": sha256_file(path),
                "size_bytes": path.stat().st_size,
                "modified": datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()
            }
            evidence.append(record)

    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, required=True,
                        help="Directory containing execution evidence")
    parser.add_argument("--scenario", type=str,
                        help="Scenario identifier")
    parser.add_argument("--ecu-id", type=str,
                        help="ECU identifier")
    parser.add_argument("--out", type=Path, required=True,
                        help="Output evidence manifest JSON")
    args = parser.parse_args()

    timestamp = datetime.now(timezone.utc).isoformat()
    evidence_files = collect_evidence(args.evidence_dir)

    manifest = {
        "schema": "zarc.vhl-evidence-manifest/1",
        "timestamp": timestamp,
        "scenario": args.scenario,
        "ecu_id": args.ecu_id,
        "evidence_dir": str(args.evidence_dir),
        "file_count": len(evidence_files),
        "files": evidence_files,
        "acceptance": "NOT RUN"
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Evidence manifest: {len(evidence_files)} files collected")


if __name__ == "__main__":
    main()
