"""Workspace access, read-only snapshots and inventory change computation."""

from __future__ import annotations

import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .serialization import canonical_bytes, load_json, sha256_file
from .json_schema import SchemaDefinitionError, validate
from .registry import SchemaError, SchemaRegistry


class WorkspaceError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


REQUIRED_ROLES = {
    "inventory",
    "needs",
    "requirements",
    "design",
    "verification",
    "evidence",
    "permissions",
    "change_request",
    "conformance",
}


@dataclass
class FileRecord:
    path: str
    role: str
    schema: str
    declared_sha256: str
    actual_sha256: str | None
    size: int | None


@dataclass
class LoadedWorkspace:
    root: Path
    manifest: dict
    files: list[FileRecord] = field(default_factory=list)
    data_by_role: dict[str, list[tuple[str, dict]]] = field(default_factory=dict)
    schemas: dict[str, dict] = field(default_factory=dict)
    schema_digests: dict[str, str] = field(default_factory=dict)
    load_errors: list[dict] = field(default_factory=list)

    @property
    def workspace_id(self) -> str:
        return self.manifest.get("workspace_id", "")

    @property
    def configuration_id(self) -> str:
        return self.manifest.get("configuration_id", "")

    @property
    def profiles(self) -> list[str]:
        return list(self.manifest.get("profiles", []))

    def role(self, role: str) -> list[tuple[str, dict]]:
        return self.data_by_role.get(role, [])

    def one(self, role: str) -> dict:
        entries = self.role(role)
        if len(entries) != 1:
            raise WorkspaceError(
                "ROLE_CARDINALITY",
                f"expected exactly one {role!r} document, found {len(entries)}",
            )
        return entries[0][1]

    def facts(self) -> list[dict]:
        result: list[dict] = []
        for path, inventory in self.role("inventory"):
            revision = inventory.get("revision", "")
            for index, fact in enumerate(inventory.get("facts", [])):
                item = dict(fact)
                item["_source_file"] = path
                item["_source_pointer"] = f"/facts/{index}"
                item["_inventory_revision"] = revision
                result.append(item)
        return result

    def facts_by_revision(self, revision: str) -> list[dict]:
        return [fact for fact in self.facts() if fact.get("revision") == revision]


def _safe_relative(root: Path, relative: str) -> Path:
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise WorkspaceError("PATH_ESCAPE", f"file escapes workspace: {relative}") from exc
    if candidate == root.resolve():
        raise WorkspaceError("PATH_ESCAPE", f"file path is the workspace root: {relative}")
    return candidate


def load_workspace(root: Path, registry: SchemaRegistry | None = None) -> LoadedWorkspace:
    root = Path(root).resolve()
    manifest_path = root / "workspace.json"
    if not manifest_path.exists():
        raise WorkspaceError("WORKSPACE_MISSING", f"workspace manifest not found: {manifest_path}")
    try:
        manifest = load_json(manifest_path)
    except (OSError, ValueError) as exc:
        raise WorkspaceError("WORKSPACE_INVALID", f"cannot read workspace manifest: {exc}") from exc

    registry = registry if registry is not None else SchemaRegistry()
    workspace = LoadedWorkspace(root=root, manifest=manifest)
    if not isinstance(manifest, dict):
        raise WorkspaceError("WORKSPACE_INVALID", "workspace manifest must be a JSON object")

    # Validate the manifest against its pinned schema first.
    try:
        resolved = registry.resolve(manifest.get("schema", ""))
        workspace.schemas[resolved.schema_id] = resolved.schema
        workspace.schema_digests[resolved.schema_id] = resolved.sha256
        for message in validate(manifest, resolved.schema):
            workspace.load_errors.append(
                {"code": "WORKSPACE_SCHEMA_INVALID", "message": message, "location": "workspace.json"}
            )
    except SchemaError as exc:
        workspace.load_errors.append(
            {"code": exc.code, "message": str(exc), "location": "workspace.json"}
        )

    roles_seen: set[str] = set()
    for entry in manifest.get("files", []):
        if not isinstance(entry, dict):
            continue
        relative = str(entry.get("path", ""))
        role = str(entry.get("role", ""))
        schema_id = str(entry.get("schema", ""))
        declared = str(entry.get("sha256", ""))
        roles_seen.add(role)
        record = FileRecord(relative, role, schema_id, declared, None, None)
        workspace.files.append(record)
        try:
            path = _safe_relative(root, relative)
        except WorkspaceError as exc:
            workspace.load_errors.append(
                {"code": exc.code, "message": str(exc), "location": f"workspace.json:{relative}"}
            )
            continue
        if not path.is_file():
            workspace.load_errors.append(
                {"code": "SOURCE_MISSING", "message": f"declared source file missing: {relative}", "location": relative}
            )
            continue
        record.size = path.stat().st_size
        record.actual_sha256 = sha256_file(path)
        if record.actual_sha256 != declared:
            workspace.load_errors.append(
                {
                    "code": "DIGEST_MISMATCH",
                    "message": f"declared digest {declared} does not match actual {record.actual_sha256}",
                    "location": relative,
                }
            )
        try:
            data = load_json(path)
        except (OSError, ValueError) as exc:
            workspace.load_errors.append(
                {"code": "SOURCE_INVALID_JSON", "message": str(exc), "location": relative}
            )
            continue
        document_schema = data.get("schema") if isinstance(data, dict) else None
        if not isinstance(document_schema, str):
            workspace.load_errors.append(
                {"code": "SCHEMA_INCOMPATIBLE", "message": "document declares no schema identifier", "location": relative}
            )
            continue
        if document_schema != schema_id:
            try:
                registry.resolve(document_schema)
            except SchemaError as exc:
                workspace.load_errors.append({"code": exc.code, "message": str(exc), "location": relative})
                continue
            workspace.load_errors.append(
                {
                    "code": "SCHEMA_DECLARATION_MISMATCH",
                    "message": f"document schema {document_schema} does not match manifest pin {schema_id}",
                    "location": relative,
                }
            )
            continue
        try:
            resolved = registry.resolve(document_schema)
            workspace.schemas[resolved.schema_id] = resolved.schema
            workspace.schema_digests[resolved.schema_id] = resolved.sha256
        except SchemaError as exc:
            workspace.load_errors.append(
                {"code": exc.code, "message": str(exc), "location": relative}
            )
            continue
        try:
            messages = validate(data, resolved.schema)
        except SchemaDefinitionError as exc:
            workspace.load_errors.append(
                {"code": "SCHEMA_DEFINITION_INVALID", "message": str(exc), "location": resolved.path.name}
            )
            continue
        for message in messages:
            code = "MISSING_REQUIRED" if "missing required property" in message else "SCHEMA_INVALID"
            workspace.load_errors.append({"code": code, "message": message, "location": relative})
        workspace.data_by_role.setdefault(role, []).append((relative, data))

    missing_roles = sorted(REQUIRED_ROLES - roles_seen)
    if missing_roles:
        workspace.load_errors.append(
            {
                "code": "ROLE_MISSING",
                "message": f"workspace does not declare required document roles: {missing_roles}",
                "location": "workspace.json",
            }
        )
    return workspace


def take_snapshot(root: Path) -> dict[str, dict]:
    """Inventory every entry under a root without reading outside it.

    A symbolic link is recorded by its own target string, never by the content
    it names: following the link would hash a file outside the workspace and
    would let the link be retargeted while the recorded digest of the earlier
    target stayed the same. Non-regular entries other than links are skipped
    because they carry no workspace content to compare.
    """
    root = Path(root)
    snapshot: dict[str, dict] = {}
    for path in sorted(root.rglob("*")):
        relative = str(path.relative_to(root)).replace("\\", "/")
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode):
            snapshot[relative] = {
                "sha256": None,
                "size": None,
                # Separators are normalised so a snapshot compares equal across hosts.
                "link_to": str(path.readlink()).replace("\\", "/"),
            }
            continue
        if not stat.S_ISREG(info.st_mode):
            continue
        snapshot[relative] = {
            "sha256": sha256_file(path),
            "size": info.st_size,
            "read_only": not bool(info.st_mode & stat.S_IWRITE),
        }
    return snapshot


def compare_snapshots(before: dict[str, dict], after: dict[str, dict]) -> list[dict]:
    """Report per-path differences between two snapshots.

    Entries are compared as recorded, so a retargeted link and a rewritten file
    both count as modified. A field added or dropped by one side is a difference
    rather than an equality.
    """
    differences = []
    for path in sorted(set(before) | set(after)):
        old = before.get(path)
        new = after.get(path)
        if old is None:
            differences.append({"path": path, "change": "created"})
        elif new is None:
            differences.append({"path": path, "change": "deleted"})
        elif old != new:
            differences.append({"path": path, "change": "modified"})
    return differences


def fact_key(fact: dict) -> str:
    return f"{fact.get('subject_id', '')}.{fact.get('attribute', '')}"


def fact_value(fact: dict) -> tuple[Any, Any]:
    return fact.get("value"), fact.get("unit")


def index_facts(facts: list[dict]) -> dict[str, dict]:
    indexed: dict[str, dict] = {}
    for fact in facts:
        indexed.setdefault(fact_key(fact), fact)
    return indexed


def compute_observed_changes(
    workspace: LoadedWorkspace, baseline_revision: str | None = None, active_revision: str | None = None
) -> list[dict]:
    baseline_revision = baseline_revision or workspace.manifest.get("baseline_revision")
    active_revision = active_revision or workspace.manifest.get("active_revision")
    before = index_facts(workspace.facts_by_revision(baseline_revision))
    after = index_facts(workspace.facts_by_revision(active_revision))
    changes = []
    for key in sorted(set(before) | set(after)):
        old = before.get(key)
        new = after.get(key)
        if old is None:
            changes.append(
                {
                    "subject_id": new["subject_id"],
                    "attribute": new["attribute"],
                    "kind": "added",
                    "from_value": None,
                    "from_unit": None,
                    "to_value": new.get("value"),
                    "to_unit": new.get("unit"),
                }
            )
            continue
        if new is None:
            changes.append(
                {
                    "subject_id": old["subject_id"],
                    "attribute": old["attribute"],
                    "kind": "removed",
                    "from_value": old.get("value"),
                    "from_unit": old.get("unit"),
                    "to_value": None,
                    "to_unit": None,
                }
            )
            continue
        if fact_value(old) != fact_value(new):
            changes.append(
                {
                    "subject_id": new["subject_id"],
                    "attribute": new["attribute"],
                    "kind": "modified",
                    "from_value": old.get("value"),
                    "from_unit": old.get("unit"),
                    "to_value": new.get("value"),
                    "to_unit": new.get("unit"),
                }
            )
    return changes


def change_signature(change: dict) -> tuple:
    return (
        change.get("subject_id"),
        change.get("attribute"),
        canonical_bytes(change.get("from_value")),
        canonical_bytes(change.get("from_unit")),
        canonical_bytes(change.get("to_value")),
        canonical_bytes(change.get("to_unit")),
    )
