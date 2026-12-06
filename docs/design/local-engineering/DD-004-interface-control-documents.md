# DD-004 — Applicable Interface Control Documents

Status: Draft. Instantiates the subset of the architecture interfaces that H0 actually
uses. The architecture's ICD catalogue remains the authority for the full interface.

## 1. Interface inventory

| H0 ICD | Architecture reference | Direction | Format | Status |
| --- | --- | --- | --- | --- |
| ICD-H0-01 Workspace import | ARC ICD-020 (adapter) | supplier workspace → ZARC | JSON files + manifest | Draft; dependent PR #316 |
| ICD-H0-02 Validation report | ARC ICD-006 (validation report) | ZARC → reviewer | JSON + CLI exit code | Draft; dependent PR #316 |
| ICD-H0-03 Exchange package | ARC ICD-021 (package) | ZARC → recipient | directory, JSON manifest + artifacts | Draft; dependent PR #316 |
| ICD-H0-04 Offline verification result | ARC ICD-009 (verifier) | verifier → recipient | JSON + exit code | Draft; dependent PR #316 |
| ICD-H0-05 Command surface | — | operator → ZARC | argparse CLI | Draft; dependent PR #316 |
| ICD-H0-06 Embedded contract | ARC ICD-001..005 | runtime → runtime | not exercised | Deferred to LAB |
| ICD-H0-07 Timing observation | ARC ICD-007 (timing record); ICD-028 (time API where applicable) | runtime → evidence | not exercised | Deferred to LAB |

H0 does not modify or extend the architecture ICD semantics. Where H0 needs only a
subset (for example, no transport binding), it says so in the section below.

## 2. ICD-H0-01 — Workspace import

**Provider**: synthetic supplier workspace (`tests/fixtures/local-engineering/supplier-workspace`).
**Consumer**: `engineering.local_exchange.model.load_workspace`.

Entry document: `workspace.json`, schema `zarc.workspace/1.0.0`.

| Field | Type | Requirement |
| --- | --- | --- |
| `workspace_id` | string | unique workspace identity |
| `configuration_id` | string | configuration under inspection |
| `requirement_set` | string | active requirement baseline identifier |
| `profiles` | string[] | declared profiles; H0 uses `H0` and `P-INTEROP` |
| `source_authority` | string | identifier of the authoritative source set |
| `revisions` | string[] | ordered revision identifiers |
| `baseline_revision`, `active_revision` | string | must be in `revisions` |
| `sources[]` | object[] | `source_id`, organization, owner, revision, role |
| `files[]` | object[] | `path`, `role`, `schema`, `sha256` |

Rules:

- Paths are relative, POSIX-separated, non-empty, with no `..` or drive prefix.
- Every file is pinned by raw-byte SHA-256 at import.
- The declared schema of each document must equal the manifest pin.
- The importer never writes to the workspace.
- No network access occurs during import.

## 3. ICD-H0-02 — Validation report

`validate_workspace` returns a `ValidationResult`; its `to_dict()` and CLI JSON have the following shape:

```json
{
  "verdict": "PASS | FAIL",
  "error_count": 0,
  "warning_count": 1,
  "errors": [],
  "warnings": [{"code": "...", "message": "...", "location": "..."}],
  "checks": [{"check": "...", "status": "PASS", "detail": "..."}]
}
```

CLI: exit 0 for PASS, 1 for FAIL, 2 for an input or environment error. A warning never
changes the verdict; an unknown optional value is a warning by design.

## 4. ICD-H0-03 — Exchange package

A directory with a `manifest.json` (`zarc.exchange-package/1.0.0`), `README.md`, an
`artifacts/` tree and a `schemas/` tree.

Manifest keys: `package_id`, `created_utc`, `generator`, `configuration_id`,
`requirement_set`, `scope`, `source_manifest_sha256`, `schema_registry`, `artifacts`,
`conformance`, `evidence`, `decisions`, `open_items`, `limitations`, `exit`,
`integrity`.

Artifact entry: `artifact_id`, `role`, `path`, `sha256`, `bytes`, `media_type`.

Conformance object: `declaration_id`, `level` (C0), `declaration_artifact`,
`evidence_ids` (empty for C0), `verdicts` (empty for C0).

Exit record: `native_workflow_preserved: true`, `source_modified: false`, `rollback`,
`dependencies`.

Consumer obligations:

- verify every digest and size before use;
- refuse undeclared files;
- treat unclaimed evidence as not accepted;
- do not infer a product verdict from package presence.

## 5. ICD-H0-04 — Offline verification result

```json
{
  "verdict": "PASS | FAIL | MISSING | INCONCLUSIVE",
  "integrity": "PASS | FAIL | MISSING",
  "claims": "PASS | FAIL | INCONCLUSIVE",
  "package_id": "PKG-H0-...",
  "configuration_id": "CFG-H0-001",
  "conformance_level": "C0",
  "artifact_count": 23,
  "missing_artifacts": [],
  "findings": [{"code": "...", "message": "...", "severity": "FAIL | MISSING | INCONCLUSIVE"}],
  "artifacts": [{"path": "...", "status": "PASS | FAIL | MISSING"}]
}
```

Verdict rules: any missing declared artifact → `MISSING`; any hard finding → `FAIL`;
otherwise a claimed non-PASS evidence item → `INCONCLUSIVE`; otherwise `PASS`.

## 6. ICD-H0-05 — Command surface

The CLI is documented in `python -m engineering.local_exchange --help`. It is a development and
demonstration surface, not a stable product API. Exit codes are normative for CI only.

## 7. Compatibility

- Current implementation admits only the exact registry version; an unsupported major or unregistered minor/patch version is refused. The package verifier pins the supported local schema and checks the supplied schema digest.
- The H0 package schema is fixed at `1.0.0` for this increment. Older readers are not assumed to ignore new fields.
- Future additive minor-version compatibility requires explicit supported version pairs, schema changes and golden tests. Changed semantics or removed fields require a new major and verifier. No future version compatibility is claimed.

## 8. Deferred interfaces

The following architecture interfaces are not exercised by H0 and are not specified
here: transport binding, runtime contract codec, timing observation, hardware
attestation, and the demonstrator visualisation feed. Their detailed ICDs belong to
the LAB increment and require prior architecture approval.
