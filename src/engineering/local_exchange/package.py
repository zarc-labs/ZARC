"""H0 exchange-package generation with bound identities and digests."""

from __future__ import annotations

import shutil
from pathlib import Path

from . import __version__
from .serialization import sha256_file, sha256_object, write_json, write_text
from .model import LoadedWorkspace
from .registry import SchemaRegistry

_LIMITATIONS = [
    "Synthetic H0 fixture only; not a supplier export.",
    "No independent recipient decision is recorded.",
    "No physical, SIL or HIL evidence is present.",
    "System acceptance remains NOT RUN.",
]


def _artifact(
    package: Path,
    artifact_id: str,
    relative: str,
    role: str,
    media_type: str = "application/json",
) -> dict:
    path = package / relative
    return {
        "artifact_id": artifact_id,
        "path": relative,
        "role": role,
        "media_type": media_type,
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }


def _write_readme(package: Path, manifest: dict, impact: dict) -> None:
    lines = [
        "# ZARC H0 exchange package",
        "",
        f"Package: `{manifest['package_id']}`",
        f"Configuration: `{manifest['configuration_id']}`",
        f"Conformance: `{manifest['conformance']['level']}` (no product verdict is asserted).",
        "",
        "## Contents",
        "",
        "| Artifact | Role | SHA-256 |",
        "| --- | --- | --- |",
    ]
    for artifact in manifest["artifacts"]:
        lines.append(
            f"| `{artifact['path']}` | {artifact['role']} | `{artifact['sha256']}` |"
        )
    lines.extend(
        [
            "",
            "## Open items",
            "",
        ]
    )
    if manifest["open_items"]:
        for item in manifest["open_items"]:
            lines.append(f"- `{item['item_id']}` ({item['kind']}): {item['reason']}")
    else:
        lines.append("- None recorded.")
    lines.extend(
        [
            "",
            "## Held or invalidated evidence",
            "",
        ]
    )
    changed = [
        item
        for item in impact.get("evidence", [])
        if item.get("state") in {"INVALIDATED", "HELD"}
    ]
    if changed:
        for item in changed:
            lines.append(
                f"- `{item['evidence_id']}`: {item['state']} ({item.get('reason', 'unspecified')}); "
                "source verdict unchanged."
            )
    else:
        lines.append("- None.")
    lines.extend(
        [
            "",
            "## Limitations",
            "",
        ]
    )
    for limitation in manifest["limitations"]:
        lines.append(f"- {limitation}")
    lines.extend(
        [
            "",
            "Verify offline with:",
            "",
            "```sh",
            f"python -m engineering.local_exchange verify-package --package <this directory>",
            "```",
            "",
        ]
    )
    write_text(package / "README.md", "\n".join(lines))


def generate_package(
    workspace: LoadedWorkspace,
    inspect_result: dict,
    validation_result: dict,
    trace_result: dict,
    impact_result: dict,
    views: dict[str, dict],
    audits: dict[str, dict],
    out_dir: Path,
    created_utc: str,
) -> dict:
    package = Path(out_dir).resolve()
    try:
        package.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise ValueError(f"output directory already exists: {package}") from exc
    (package / "artifacts").mkdir()
    (package / "schemas").mkdir()

    write_json(package / "artifacts" / "inventory.json", inspect_result["inventory"])
    write_json(package / "artifacts" / "validation.json", validation_result)
    write_json(package / "artifacts" / "traceability.json", trace_result)
    write_json(package / "artifacts" / "impact.json", impact_result)
    for role, view in sorted(views.items()):
        write_json(package / "artifacts" / f"view-{role}.json", view)
    for role, audit in sorted(audits.items()):
        write_json(package / "artifacts" / f"audit-{role}.json", audit)
    write_json(package / "artifacts" / "source-evidence.json", workspace.one("evidence"))
    write_json(package / "artifacts" / "change-request.json", workspace.one("change_request"))
    write_json(package / "artifacts" / "conformance.json", workspace.one("conformance"))

    registry = SchemaRegistry()
    schema_registry = []
    schema_artifacts = []
    schema_ids = dict(workspace.schema_digests)
    package_schema = registry.resolve("zarc.exchange-package/1.0.0")
    schema_ids.setdefault(package_schema.schema_id, package_schema.sha256)
    for schema_id, digest in sorted(schema_ids.items()):
        resolved = registry.resolve(schema_id)
        target = package / "schemas" / resolved.path.name
        shutil.copyfile(resolved.path, target)
        schema_registry.append({"schema_id": schema_id, "sha256": digest})
        schema_artifacts.append(
            _artifact(
                package,
                "ART-SCHEMA-" + resolved.name.upper().replace("-", "_"),
                f"schemas/{resolved.path.name}",
                "schema",
            )
        )

    artifacts = [
        _artifact(package, "ART-INVENTORY", "artifacts/inventory.json", "inventory"),
        _artifact(package, "ART-VALIDATION", "artifacts/validation.json", "validation"),
        _artifact(package, "ART-TRACEABILITY", "artifacts/traceability.json", "traceability"),
        _artifact(package, "ART-IMPACT", "artifacts/impact.json", "impact"),
        _artifact(
            package, "ART-SOURCE-EVIDENCE",
            "artifacts/source-evidence.json", "source_evidence",
        ),
        _artifact(package, "ART-CHANGE-REQUEST", "artifacts/change-request.json", "change_request"),
        _artifact(package, "ART-CONFORMANCE", "artifacts/conformance.json", "conformance"),
    ]
    for role in sorted(views):
        artifacts.append(
            _artifact(
                package,
                "ART-VIEW-" + role.upper().replace("-", "_"),
                f"artifacts/view-{role}.json",
                "view",
            )
        )
    for role in sorted(audits):
        artifacts.append(
            _artifact(
                package,
                "ART-AUDIT-" + role.upper().replace("-", "_"),
                f"artifacts/audit-{role}.json",
                "audit",
            )
        )
    artifacts.extend(schema_artifacts)

    declaration = workspace.one("conformance")
    evidence_entries = [
        {
            "evidence_id": "EVD-H0-EXEC-001",
            "artifact_id": "ART-VALIDATION",
            "result_state": validation_result.get("verdict", "FAIL"),
            "evidence_class": "SYNTHETIC_HOST",
            "claimed": True,
        }
    ]
    for item in impact_result.get("evidence", []):
        if item["state"] in {"INVALIDATED", "HELD"}:
            reason = item.get("reason") or item["state"].lower()
            evidence_entries.append(
                {
                    "evidence_id": item["evidence_id"],
                    "artifact_id": "ART-SOURCE-EVIDENCE",
                    "result_state": item["state"],
                    "evidence_class": "SUPPLIER_RECORD",
                    "claimed": False,
                    "reason": reason,
                }
            )

    open_items = [
        {
            "item_id": row["requirement_id"],
            "kind": "REQUIREMENT",
            "reason": "; ".join(row["blockers"]) or "UNRESOLVED",
        }
        for row in trace_result.get("requirements", [])
        if row["status"] == "UNRESOLVED"
    ]
    open_items.extend(
        {
            "item_id": item["evidence_id"],
            "kind": "EVIDENCE",
            "reason": item.get("reason") or item["state"],
        }
        for item in impact_result.get("evidence", [])
        if item["state"] == "HELD"
    )

    manifest = {
        "schema": "zarc.exchange-package/1.0.0",
        "package_id": "",
        "created_utc": created_utc,
        "generator": {"name": "zarc-h0", "version": __version__},
        "configuration_id": workspace.configuration_id,
        "requirement_set": workspace.manifest.get("requirement_set", ""),
        "scope": {
            "profile": "H0",
            "workspace_id": workspace.workspace_id,
            "disclosure": "internal-review",
            "source_authority": workspace.manifest.get("source_authority", ""),
        },
        "source_manifest_sha256": sha256_file(workspace.root / "workspace.json"),
        "schema_registry": schema_registry,
        "artifacts": artifacts,
        "conformance": {
            "declaration_id": declaration.get("declaration_id"),
            "level": declaration.get("level"),
            "declaration_artifact": "artifacts/conformance.json",
            "evidence_ids": declaration.get("evidence_ids", []),
            "verdicts": declaration.get("verdicts", []),
        },
        "evidence": evidence_entries,
        "decisions": [
            {
                "decision_id": "DEC-H0-SOURCE-ACCEPTANCE",
                "scope": "source evidence in this package",
                "state": "NOT_RECORDED",
                "authority": "Authorized recipient (not present in H0)",
            },
            {
                "decision_id": "DEC-H0-EXECUTION-REVIEW",
                "scope": "H0 synthetic execution evidence",
                "state": "DEFERRED",
                "authority": "Verification Owner",
            },
        ],
        "open_items": open_items,
        "limitations": list(_LIMITATIONS),
        "exit": {
            "native_workflow_preserved": True,
            "source_modified": False,
            "rollback": "Discard the package directory; the supplier workspace is unchanged.",
            "dependencies": "Python standard library only; no hosted account or network service.",
        },
        "integrity": {
            "digest_algorithm": "sha256",
            "canonicalisation": "RFC8785-like sorted-key UTF-8 compact JSON",
        },
    }
    package_id = "PKG-H0-" + sha256_object(manifest)[:12].upper()
    manifest["package_id"] = package_id

    _write_readme(package, manifest, impact_result)
    artifacts.append(_artifact(package, "ART-README", "README.md", "readme", "text/markdown"))
    manifest["artifacts"] = sorted(artifacts, key=lambda item: item["path"])

    write_json(package / "manifest.json", manifest)
    return manifest
