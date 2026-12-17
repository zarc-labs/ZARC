"""One-time, non-overwriting migration of the historical master-register ZIP.

This utility does not claim tasks, approve mappings, commit, push or merge.
Run from an up-to-date authorized checkout after the snapshot is integrated.
"""

import argparse
import csv
import io
import json
import os
import re
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from engineering.local_exchange.serialization import git_blob_sha1, sha256_bytes

SNAPSHOT = Path("docs/governance/audit-snapshots/2026-12-16-consolidated-jira-task-register.zip")
CANONICAL = Path("docs/governance/master-task-register.csv")
SNAPSHOT_BLOB = "6e1fbe04debcd00299f6115f1cfc4e8a6e5a5216"
MEMBER = "ZARC-Labs-Consolidated-Jira-Task-Register-2026-12-16.csv"
SOURCE_COLUMNS = (
    "Issue ID", "Parent", "Issue Type", "Summary", "Priority", "Status",
    "Register Key", "Repository", "Source ID", "Source Status", "Source Reference",
    "Source Revision", "Acceptance Criteria", "Description", "Dependencies",
    "Owner Role", "Labels",
)
ADDED_COLUMNS = (
    "Initial Priority", "Initial Workflow Status", "Owner", "Claim Token", "Claim Time",
    "Last Updated", "Starting Revision", "Requirement IDs", "Files", "Branch", "Commit", "Pull Request",
    "CI Status", "Tests Executed", "Evidence", "Blocker", "Next Action", "Merge Commit",
    "Completed Time", "Remaining Limitations",
)
STATUS_MAP = {"To Do": "TO DO", "In Progress": "BLOCKED", "In Review": "BLOCKED", "Blocked": "BLOCKED"}
PRIORITIES = {"P0", "P1", "P2", "P3"}


def migrate(archive: bytes, priority_map: dict, *, expected_blob: str, expected_rows: int, timestamp: str) -> bytes:
    blob = git_blob_sha1(archive)
    if blob != expected_blob:
        raise ValueError("snapshot Git blob identity mismatch")
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        if zipped.namelist() != [MEMBER]:
            raise ValueError("expected exactly the named historical CSV member")
        if zipped.getinfo(MEMBER).file_size > 10_000_000:
            raise ValueError("unexpectedly large historical CSV")
        # Reading the full member validates its ZIP CRC; no archive paths are extracted.
        source = zipped.read(MEMBER).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(source, newline=""), strict=True)
    if tuple(reader.fieldnames or ()) != SOURCE_COLUMNS:
        raise ValueError("unexpected historical CSV schema")
    records = list(reader)
    if len(records) != expected_rows:
        raise ValueError("unexpected historical record count")
    if any(None in row or any(value is None for value in row.values()) for row in records):
        raise ValueError("malformed historical CSV record")
    ids = {row["Issue ID"] for row in records}
    keys = {row["Register Key"] for row in records}
    if "" in ids or "" in keys or len(ids) != expected_rows or len(keys) != expected_rows:
        raise ValueError("missing or duplicate permanent identities")
    if set(priority_map) != {row["Priority"] for row in records} or any(
        not isinstance(value, str) or value not in PRIORITIES for value in priority_map.values()
    ):
        raise ValueError("provide an explicit P0-P3 mapping for every observed source priority")
    identities = ids | keys
    for row in records:
        if row["Parent"] and row["Parent"] not in identities:
            raise ValueError(f"unknown parent for {row['Register Key']}")
        own_identities = {row["Issue ID"], row["Register Key"]}
        if row["Parent"] and row["Parent"] in own_identities:
            raise ValueError(f"self parent for {row['Register Key']}")
        dependencies = set(filter(None, re.split(r"[;,|\s]+", row["Dependencies"])))
        if not dependencies <= identities:
            raise ValueError(f"unknown dependency for {row['Register Key']}")
        if dependencies & own_identities:
            raise ValueError(f"self dependency for {row['Register Key']}")
        if row["Status"] not in STATUS_MAP:
            raise ValueError(f"unmapped workflow status for {row['Register Key']}")
    result = io.StringIO(newline="")
    writer = csv.DictWriter(result, fieldnames=SOURCE_COLUMNS + ADDED_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in records:
        current = dict(row)
        current.update(dict.fromkeys(ADDED_COLUMNS, ""))
        current.update({"Initial Priority": row["Priority"], "Initial Workflow Status": row["Status"],
                        "Priority": priority_map[row["Priority"]], "Status": STATUS_MAP[row["Status"]],
                        "Last Updated": timestamp})
        if current["Status"] == "BLOCKED":
            current["Blocker"] = "Historical workflow state requires reconciliation; live ownership is unverified."
            current["Next Action"] = "Inspect current branches, PRs, dependencies and ownership before authorized disposition."
        else:
            current["Next Action"] = "Check current ownership, dependencies and priority before claiming."
        writer.writerow(current)
    return result.getvalue().encode("utf-8")


def publish_local(target: Path, payload: bytes) -> None:
    """Publish a complete file exclusively, without replacing an existing register."""
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temporary:
        path = Path(temporary.name)
        try:
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
        except BaseException:
            temporary.close()
            path.unlink(missing_ok=True)
            raise
    try:
        os.link(path, target)  # Atomic, fails if target already exists; no fallback overwrite.
    finally:
        path.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--priority-map", required=True, type=Path, help="Reviewed JSON mapping of source labels to P0-P3")
    parser.add_argument("--check-only", action="store_true", help="Validate without creating a register")
    args = parser.parse_args()
    mapping = json.loads(args.priority_map.read_text(encoding="utf-8"))
    if not isinstance(mapping, dict):
        raise ValueError("priority map must be a JSON object")
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    payload = migrate(SNAPSHOT.read_bytes(), mapping, expected_blob=SNAPSHOT_BLOB,
                      expected_rows=9898, timestamp=timestamp)
    if not args.check_only:
        publish_local(CANONICAL, payload)
    print(f"Validated 9898 records; candidate SHA-256 {sha256_bytes(payload)}")
    print("Validation only" if args.check_only else "Local candidate created; publish by authorized PR")


if __name__ == "__main__":
    main()
