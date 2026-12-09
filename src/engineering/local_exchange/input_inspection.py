"""H0-01: read-only, offline inventory inspection and oracle comparison."""

from __future__ import annotations

from pathlib import Path

from .serialization import canonical_bytes, load_json
from .model import compare_snapshots, load_workspace, take_snapshot
from .offline import network_blocked
from .validate import validate_workspace

_FACT_FIELDS = (
    "fact_id",
    "subject_id",
    "attribute",
    "value",
    "unit",
    "value_type",
    "authority",
    "authority_kind",
    "derived_from",
    "revision",
    "sensitivity",
    "optional_status",
    "note",
)


def normalize_fact(fact: dict) -> dict:
    return {key: fact[key] for key in _FACT_FIELDS if key in fact}


def _normalized_files(workspace) -> list[dict]:
    files = [
        {
            "path": item.path,
            "role": item.role,
            "schema": item.schema,
            "sha256": item.actual_sha256,
        }
        for item in workspace.files
    ]
    return sorted(files, key=lambda item: item["path"])


def _normalized_revisions(workspace) -> dict[str, list[dict]]:
    revisions: dict[str, list[dict]] = {}
    for revision in workspace.manifest.get("revisions", []):
        revisions[revision] = sorted(
            (normalize_fact(fact) for fact in workspace.facts_by_revision(revision)),
            key=lambda fact: fact["fact_id"],
        )
    return revisions


def inventory_view(workspace) -> dict:
    return {
        "workspace_id": workspace.workspace_id,
        "configuration_id": workspace.configuration_id,
        "active_revision": workspace.manifest.get("active_revision"),
        "files": _normalized_files(workspace),
        "revisions": _normalized_revisions(workspace),
    }


def _record_index(records, identity, label, differences):
    """Index canonical records; malformed or repeated identities are differences."""
    indexed = {}
    if not isinstance(records, list):
        differences.append(f"{label}: missing or invalid record list")
        return indexed
    for record in records:
        if (not isinstance(record, dict) or type(record.get(identity)) is not str
                or not record[identity]):
            differences.append(f"{label}: invalid record identity")
            continue
        key = record[identity]
        if key in indexed:
            differences.append(f"{label}: duplicate record identity {key}")
            continue
        try:
            indexed[key] = canonical_bytes(record)
        except (ValueError, TypeError):
            differences.append(f"{label}: noncanonical record {key}")
    return indexed


def _compare_records(actual, expected, identity, label, differences):
    left = _record_index(actual, identity, f"actual {label}", differences)
    right = _record_index(expected, identity, f"expected {label}", differences)
    for key in sorted(left.keys() | right.keys()):
        if left.get(key) != right.get(key):
            differences.append(f"{label}/{key}: record differs")


def compare_to_oracle(actual: dict, expected: dict) -> list[str]:
    """Compare required inventory fields, excluding reference-only metadata."""
    differences: list[str] = []
    if not isinstance(actual, dict) or not isinstance(expected, dict):
        return ["inventory: expected two objects"]
    for key in ("workspace_id", "configuration_id", "active_revision"):
        left, right = actual.get(key), expected.get(key)
        if type(left) is not str or not left or type(right) is not str or not right:
            differences.append(f"{key}: missing or invalid identity")
        elif left != right:
            differences.append(f"{key}: identity differs")

    _compare_records(actual.get("files"), expected.get("files"),
                     "path", "files", differences)

    left, right = actual.get("revisions"), expected.get("revisions")
    if any(not isinstance(value, dict) or any(type(key) is not str or not key for key in value)
           for value in (left, right)):
        differences.append("revisions: missing or invalid revision map")
        return differences
    for revision in sorted(left.keys() | right.keys()):
        if revision not in left or revision not in right:
            differences.append(f"{revision}: revision inventory differs")
        else:
            _compare_records(left[revision], right[revision], "fact_id",
                             revision, differences)
    return differences


def inspect_workspace(
    root: Path,
    expected_inventory: Path | None = None,
    offline: bool = True,
) -> dict:
    root = Path(root).resolve()
    before = take_snapshot(root)
    if offline:
        with network_blocked() as network:
            workspace = load_workspace(root)
            validation = validate_workspace(workspace)
            network_attempts = network["network_attempts"]
    else:
        workspace = load_workspace(root)
        validation = validate_workspace(workspace)
        # Without the guard nothing observes socket use, so the record cannot
        # claim that no attempt was made. It holds no count instead.
        network_attempts = None
    after = take_snapshot(root)
    snapshot_differences = compare_snapshots(before, after)
    source_unchanged = not snapshot_differences
    result = {
        "case_id": "H0-01",
        "workspace_id": workspace.workspace_id,
        "configuration_id": workspace.configuration_id,
        "offline": offline,
        "network_attempts": network_attempts,
        # An empty snapshot has nothing observed, so it is not reported as
        # read-only by the vacuous truth of all() over no files. A symbolic link
        # records no permission of its own, so it is not counted as protected.
        "workspace_read_only": bool(before) and all(item.get("read_only", False) for item in before.values()),
        "source_unchanged": source_unchanged,
        "snapshot_differences": snapshot_differences,
        "file_count": len(before),
        "validation": validation.to_dict(),
        "schema_registry": [
            {"schema_id": schema_id, "sha256": digest}
            for schema_id, digest in sorted(workspace.schema_digests.items())
        ],
    }
    if validation.verdict != "PASS":
        result.update({"verdict": "FAIL", "oracle_match": False, "oracle_differences": ["validation failed"]})
        return result

    actual = inventory_view(workspace)
    result["inventory"] = actual
    # Only a measured zero satisfies the offline precondition of this case, so
    # an unmonitored run cannot pass. The reasons are always recorded, empty
    # when the integrity conditions hold, rather than only on the failure path.
    integrity_reasons = [
        reason for reason, failed in (
            ("SOURCE_CHANGED", not source_unchanged),
            ("NETWORK_NOT_MONITORED", network_attempts is None),
            ("NETWORK_ATTEMPT_OBSERVED", network_attempts not in (None, 0)),
        ) if failed
    ]
    integrity_ok = not integrity_reasons
    result["integrity_reasons"] = integrity_reasons
    if expected_inventory is None:
        result.update({"verdict": "PASS" if integrity_ok else "FAIL",
                       "oracle_match": None, "oracle_differences": []})
        return result
    try:
        expected = load_json(Path(expected_inventory))
    except (OSError, ValueError):
        differences = ["reference inventory could not be read as JSON"]
    else:
        differences = compare_to_oracle(actual, expected)
    oracle_match = not differences
    verdict = "PASS" if oracle_match and integrity_ok else "FAIL"
    result.update(
        {
            "verdict": verdict,
            "oracle_match": oracle_match,
            "oracle_differences": differences,
        }
    )
    return result
