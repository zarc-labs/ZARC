"""Local compare-and-swap preparation of master-register claim/update candidates.

Use a freshly fetched checkout and serialize remote integration through the
approved PR mechanism. A local success is not a published claim. This tool
never pushes, approves, reassigns, closes a task, or bypasses a merge gate.
"""

import argparse
import csv
import io
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from engineering.local_exchange.serialization import sha256_bytes

from engineering.tooling.governance.bootstrap_master_task_register import ADDED_COLUMNS, CANONICAL, SOURCE_COLUMNS

REQUIRED = set(SOURCE_COLUMNS + ADDED_COLUMNS)
AVAILABLE = {"TO DO", "NOT STARTED"}
ACTIVE = {"CLAIMED", "ANALYZING", "IMPLEMENTING", "TESTING", "TEST FAILED", "IN REVIEW",
          "CHANGES REQUIRED", "READY TO MERGE", "MERGING", "MERGED", "POST-MERGE VERIFICATION", "REOPENED"}
TRANSITIONS = {
    "CLAIMED": {"ANALYZING", "BLOCKED"},
    "ANALYZING": {"IMPLEMENTING", "IN REVIEW", "BLOCKED"},
    "IMPLEMENTING": {"TESTING", "IN REVIEW", "BLOCKED"},
    "TESTING": {"TEST FAILED", "IN REVIEW", "BLOCKED"},
    "TEST FAILED": {"IMPLEMENTING", "BLOCKED"},
    "IN REVIEW": {"CHANGES REQUIRED", "READY TO MERGE", "BLOCKED"},
    "CHANGES REQUIRED": {"IMPLEMENTING", "BLOCKED"},
    "READY TO MERGE": {"MERGING", "CHANGES REQUIRED", "BLOCKED"},
    "MERGING": {"MERGED", "BLOCKED"},
    "MERGED": {"POST-MERGE VERIFICATION", "REOPENED", "BLOCKED"},
    "POST-MERGE VERIFICATION": {"REOPENED", "BLOCKED"},
    "REOPENED": {"ANALYZING", "IMPLEMENTING", "BLOCKED"},
}
EDITABLE = {"Description", "Files", "Commit", "Pull Request", "CI Status", "Tests Executed", "Evidence",
            "Blocker", "Next Action", "Merge Commit", "Remaining Limitations"}


def digest(payload: bytes) -> str:
    """Payload identity through the single canonical byte-digest helper (MD-D2A-18)."""
    return sha256_bytes(payload)


def read_register(payload: bytes):
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
    columns = tuple(reader.fieldnames or ())
    if len(set(columns)) != len(columns) or not REQUIRED <= set(columns):
        raise ValueError("invalid canonical schema")
    rows = list(reader)
    if any(None in r or any(v is None for v in r.values()) for r in rows):
        raise ValueError("malformed register row")
    keys = [r["Register Key"] for r in rows]
    ids = [r["Issue ID"] for r in rows]
    if not rows or "" in keys or "" in ids or len(set(keys)) != len(rows) or len(set(ids)) != len(rows):
        raise ValueError("missing or duplicate identities")
    tokens = [r["Claim Token"] for r in rows if r["Claim Token"]]
    if len(set(tokens)) != len(tokens):
        raise ValueError("duplicate claim token")
    return columns, rows


def serialize(columns, rows) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def candidate(payload: bytes, *, expected_digest: str, key: str, owner: str, token: str,
              timestamp: str, action: str, next_action: str, revision: str = "", branch: str = "",
              status: str = "", updates=None) -> bytes:
    """Change exactly one record, with explicit snapshot and ownership checks."""
    if digest(payload) != expected_digest:
        raise ValueError("stale register digest; reload and reconcile")
    if not all(isinstance(v, str) and v.strip() for v in (key, owner, token, timestamp, next_action)):
        raise ValueError("key, owner, token, timestamp and next action are required")
    columns, rows = read_register(payload)
    by_key = {r["Register Key"]: r for r in rows}
    by_id = {r["Issue ID"]: r for r in rows}
    if key not in by_key:
        raise ValueError("unknown register key")
    row = by_key[key]
    if action == "claim":
        if row["Issue Type"] == "Epic" or any(r["Parent"] in (key, row["Issue ID"]) and r["Status"] != "DONE" for r in rows):
            raise ValueError("parent or epic with unresolved work cannot be claimed")
        if row["Status"] not in AVAILABLE or row["Owner"] or row["Claim Token"] or row["Claim Time"]:
            raise ValueError("task not available or already owned")
        if any(r["Claim Token"] == token for r in rows):
            raise ValueError("claim token already used")
        if not revision.strip() or not branch.strip():
            raise ValueError("starting revision and intended branch required")
        for dependency in filter(None, re.split(r"[;,|\s]+", row["Dependencies"])):
            # Refuse ambiguous identities and unresolved dependencies. An approved
            # alternate disposition needs a separate authorized review procedure.
            a, b = by_key.get(dependency), by_id.get(dependency)
            if a is not None and b is not None and a is not b:
                raise ValueError(f"ambiguous dependency {dependency}")
            target = a if a is not None else b
            if target is None or target["Status"] != "DONE":
                raise ValueError(f"unresolved dependency {dependency}")
        if updates or status:
            raise ValueError("claim cannot include arbitrary field or status updates")
        row.update({"Status": "CLAIMED", "Owner": owner, "Claim Token": token, "Claim Time": timestamp,
                    "Starting Revision": revision, "Branch": branch})
    elif action == "update":
        if row["Owner"] != owner or row["Claim Token"] != token:
            raise ValueError("ownership mismatch")
        if row["Status"] not in ACTIVE or status not in TRANSITIONS.get(row["Status"], set()) | {row["Status"]}:
            raise ValueError("unsupported transition; closure and reassignment require separate authorization")
        changes = {} if updates is None else updates
        if not isinstance(changes, dict) or not set(changes) <= EDITABLE or not all(isinstance(v, str) for v in changes.values()):
            raise ValueError("unsupported update fields")
        if revision or branch:
            raise ValueError("cannot replace starting revision or branch in an ordinary update")
        row.update(changes)
        row["Status"] = status
        if status == "BLOCKED" and not row["Blocker"].strip():
            raise ValueError("blocked transition requires an explicit blocker")
        if status in {"TEST FAILED", "READY TO MERGE", "MERGED", "POST-MERGE VERIFICATION"} and not row["Evidence"].strip():
            raise ValueError("transition requires evidence reference")
        if status in {"MERGED", "POST-MERGE VERIFICATION"} and not row["Merge Commit"].strip():
            raise ValueError("transition requires actual merge commit")
    else:
        raise ValueError("unknown operation")
    row["Last Updated"] = timestamp
    row["Next Action"] = next_action
    result = serialize(columns, rows)
    read_register(result)
    return result


def update_local(path: Path, *, expected_digest: str, **kwargs) -> str:
    """Serialize cooperative writers in one checkout; refuse stale file revisions."""
    lock = path.with_name(path.name + ".update-lock")
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    temporary = None
    try:
        original = path.read_bytes()
        result = candidate(original, expected_digest=expected_digest, **kwargs)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(result)
            handle.flush()
            os.fsync(handle.fileno())
        if digest(path.read_bytes()) != expected_digest:
            raise ValueError("register changed during update; reload and reconcile")
        os.replace(temporary, path)
        return digest(result)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("claim", "update"))
    parser.add_argument("--expected-digest", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--owner", required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--next-action", required=True)
    parser.add_argument("--revision", default="")
    parser.add_argument("--branch", default="")
    parser.add_argument("--status", default="")
    parser.add_argument("--updates", type=Path, help="JSON object of permitted evidence/progress fields")
    args = parser.parse_args()
    values = vars(args)
    updates = values.pop("updates")
    values["updates"] = json.loads(updates.read_text(encoding="utf-8")) if updates else None
    values["timestamp"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    result = update_local(CANONICAL, **values)
    print(f"Local candidate SHA-256: {result}; not a published claim or status update")


if __name__ == "__main__":
    main()
