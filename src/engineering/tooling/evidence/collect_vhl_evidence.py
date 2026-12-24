"""Collect and organize virtual hardware lab execution evidence.

The manifest records identities of files found on disk plus the checkout revision the
evidence belongs to. It states no verdict: file presence is not admitted evidence.
"""
# SPDX-License-Identifier: MIT
import argparse
import json
import subprocess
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


def source_commit(root=ROOT):
    """Revision the collected evidence is attributed to, as every sibling tool records."""
    value = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"],
                                    text=True).strip()
    if len(value) != 40 or any(c not in "0123456789abcdef" for c in value):
        raise ValueError("invalid HEAD revision for evidence attribution")
    return value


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

    if not args.evidence_dir.is_dir():
        # An absent evidence tree is not an empty but valid manifest: write nothing and
        # report that no evidence was established.
        print(f"Evidence manifest NOT ESTABLISHED: no evidence directory {args.evidence_dir}")
        return 1

    timestamp = datetime.now(timezone.utc).isoformat()
    evidence_files = collect_evidence(args.evidence_dir)

    manifest = {
        "schema": "zarc.vhl-evidence-manifest/1",
        "timestamp": timestamp,
        "source_commit": source_commit(),
        "scenario": args.scenario,
        "ecu_id": args.ecu_id,
        "evidence_dir": str(args.evidence_dir),
        "file_count": len(evidence_files),
        "files": evidence_files,
        "acceptance": "NOT RUN"
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Evidence manifest: {len(evidence_files)} files collected "
          f"at {manifest['source_commit']}; acceptance NOT RUN")
    return 0 if evidence_files else 1


if __name__ == "__main__":
    raise SystemExit(main())
