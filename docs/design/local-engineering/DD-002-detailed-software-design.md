# DD-002 — H0 detailed software design

Status: Draft. Implements DD-001. Code under `src/engineering/local_exchange/`.

## 1. Module structure

| Module | Responsibility | Public entry points |
| --- | --- | --- |
| `serialization.py` | Canonical JSON, SHA-256, atomic writes | `canonical_bytes`, `sha256_bytes`, `sha256_file`, `sha256_object`, `load_json`, `write_json`, `write_text` |
| `json_schema.py` | Strict JSON Schema subset | `validate(value, schema, path="$")` |
| `registry.py` | Versioned schema resolution | `SchemaRegistry.resolve(schema_id)` |
| `offline.py` | Network denial and accounting | `network_blocked()` |
| `model.py` | Workspace loading, digests, snapshots, facts | `load_workspace`, `take_snapshot`, `compare_snapshots`, `compute_observed_changes`, `change_signature` |
| `validate.py` | Semantic validation | `validate_workspace` |
| `input_inspection.py` | Read-only inspection vs oracle | `inspect_workspace`, `compare_to_oracle`, `normalize_fact` |
| `trace.py` | Requirement-to-evidence traceability | `build_trace` |
| `change_impact.py` | Controlled-change impact | `assess_impact` |
| `permissions.py` | Role-filtered views and denial audit | `build_view`, `check_permission_case` |
| `package.py` | Exchange package generation | `generate_package` |
| `verify_package.py` | Offline package verification | `verify_package` |
| `cases.py` | Case manifests and negative stimuli | `load_case`, `apply_mutation`, `run_negative_stimuli`, `make_read_only_copy` |
| `report.py` | Execution record and human report | `build_execution_record`, `write_records` |
| `cli.py` | Command-line surface | `main`, `build_parser` |

Dependency direction is one-way: `cli` → engines → `model`/`registry`/`serialization`.
Engines do not import `cli`, and no module imports `record`/`site` code.

## 2. Workspace loading

`load_workspace(root)` performs, in order:

1. Resolve `workspace.json`; reject a missing manifest.
2. Validate the manifest against the pinned `zarc.workspace/1.0.0` schema.
3. For every declared file: reject absolute paths, `..` traversal, and paths outside
   the workspace; require the file to exist.
4. Recompute SHA-256 and compare with the manifest pin → `DIGEST_MISMATCH`.
5. Read the document and compare its declared `schema` with the manifest pin →
   `SCHEMA_INCOMPATIBLE` when the declaration differs, `SCHEMA_ID_MISMATCH` when the
   document's own identity is inconsistent.
6. Resolve and validate against the document's schema. Unknown majors are refused.
7. Record the resolved schema set and digests for later package binding.

`LoadedWorkspace` exposes `one(role)`, `role(role)`, `facts()`, `facts_by_revision()`
and the pinned `schema_digests`. Loading never writes to the workspace.

## 3. Configuration validation

`validate_workspace` returns a `ValidationResult` with `verdict`, `errors`,
`warnings` and `checks`. Its `to_dict()` adds `error_count` and `warning_count`; finding entries carry `location` and check entries carry `detail`. See DD-004 ICD-H0-02. Rules:

| Area | Rule | Error code |
| --- | --- | --- |
| Identity | configuration and profile identities present and consistent | `CONFIGURATION_MISSING`, `CONFIGURATION_MISMATCH`, `PROFILE_UNSUPPORTED` |
| Authority | every source authority is complete and referenced; fact provenance resolves; `authority_kind` consistent | `SOURCE_AUTHORITY_MISSING`, `SOURCE_AUTHORITY_INCOMPLETE`, `AUTHORITY_UNKNOWN`, `PROVENANCE_INVALID`, `PROVENANCE_UNRESOLVED` |
| Inventory identity | item IDs unique per revision; same ID changed identity or owner across revisions | `FACT_ID_DUPLICATE`, `ITEM_REVISION_CONFLICT`, `ITEM_UNKNOWN` |
| Typed values | value matches `value_type`; unknown required value refused | `VALUE_TYPE_MISMATCH` |
| Optional values | `optional_status: unknown` becomes a warning, never a refusal | `UNKNOWN_OPTIONAL_VALUE` |
| Revisions | revisions declared and valid; conflicting revisions of the same fact with different values | `REVISION_INVALID`, `REVISION_UNDECLARED`, `CONFLICTING_REVISION`, `FACT_REVISION_MISMATCH` |
| Change declaration | declared pointer/value pairs equal the observed revision diff | `CHANGE_REVISION_MISMATCH`, `CHANGE_DECLARATION_MISMATCH` |
| Links | needs → requirements, requirements → design/verification/evidence references resolve | `NEED_UNRESOLVED`, `DESIGN_REQUIREMENT_UNRESOLVED`, `VERIFICATION_REQUIREMENT_UNRESOLVED`, `VERIFICATION_EVIDENCE_UNRESOLVED`, `EVIDENCE_VERIFICATION_UNRESOLVED` |
| Conformance | C0 cites no evidence and asserts no verdict; C1–C3 evidence resolves with sufficient class | `CONFORMANCE_LEVEL_INVALID`, `CONFORMANCE_EVIDENCE_MISSING`, `CONFORMANCE_EVIDENCE_FAILED`, `CONFORMANCE_VERDICT_UNSUPPORTED`, `EVIDENCE_CLASS_UNSUPPORTED` |
| Permissions | roles, classifications and audit visibility are well formed | `PERMISSION_ROLE_DUPLICATE`, `PERMISSION_RULE_INCOMPLETE`, `PERMISSION_VISIBILITY_INVALID` |

Validation is deterministic and independent of input file order.

## 4. Inspection (H0-01)

`inspect_workspace(root, expected_inventory, offline=True)`:

1. Snapshot every workspace file (path, size, SHA-256, mtime_ns).
2. Enter `network_blocked()` when `offline`.
3. Load and validate the workspace.
4. Build the observed inventory: workspace identity, files with digests, per-revision
   normalized facts in stable order.
5. Compare with the independently prepared oracle, set-wise on identifiers and
   typed values; order is irrelevant.
6. Snapshot again and compare; report `source_unchanged` and `workspace_read_only`.
7. Verdict `PASS` only when validation passes, the oracle matches, the source is
   unchanged and no network attempt occurred. Otherwise `FAIL` with differences.

## 5. Traceability (H0-03 support, VER-001)

`build_trace` produces one row per requirement with: need link, design allocation,
verification record, evidence IDs, profile/conformance presence, blockers and status.
Evidence is joined by exact ID; missing links become `UNRESOLVED`, not silently
accepted. Closure is `STRUCTURALLY_COMPLETE` only when every requirement has every
link and all referenced evidence is `PASS`. Because the fixture records source
evidence as not run, closure is `BLOCKED` and `acceptance_state` is `NOT RUN`.
The record reports `closure`, integrity findings and counts only. It states no
`verdict` field: a structural join is not a verification result, and this record is
retained inside the recipient package.

## 6. Change impact (H0-03)

`assess_impact(workspace, case)`:

1. Verify the case's declared change (`from_revision`, `to_revision`, pointer/value
   pairs) against the observed revision diff.
2. Classify each requirement: `AFFECTED` when any linked design/verification/evidence
   references a changed fact or item; `UNAFFECTED` when all links resolve and none are
   touched; `UNRESOLVED` when a required link is missing or explicitly unknown.
3. Evidence states: `INVALIDATED` if it verifies a changed subject, `RETAINED` if its
   identity and subject are untouched, `HELD` if its applicability cannot be resolved.
4. Carry `source_verdict` from the source record and record `identity_preserved` and
   artifact digests. Whether a source verdict was rewritten is a comparison against the
   source records, never a constant this tool may assert.
5. Compare the classification with the case oracle; oracle mismatch is `FAIL`.
6. `acceptance_gate` is `BLOCKED` while any requirement or evidence is unresolved.
7. Regression selection never reduces mandatory verification; `reduction_allowed` is
   false and unresolved checks are listed.
8. Recipient decisions are `NOT_RECORDED`; no decision is invented.

## 7. Disclosure (H0-04)

`build_view(workspace, role)`:

- resolves the role's allowed sensitivities; default is deny;
- copies only permitted facts into the view (`zarc.filtered-view/1.0.0`);
- records every denial as `{field_ref, reason, value_disclosed:false}` in an audit
  record (`zarc.permission-audit/1.0.0`) at `internal-audit` visibility;
- field classification can override a fact's sensitivity.

`check_permission_case` verifies six checks: permitted field present, denied field
absent, denied value absent from the view, denied value absent from the audit,
reason recorded, field reference recorded.

## 8. Exchange package (VER-003, PRF-003)

`generate_package` writes:

```
manifest.json
README.md
artifacts/inventory.json
artifacts/validation.json
artifacts/traceability.json
artifacts/impact.json
artifacts/view-<role>.json
artifacts/audit-<role>.json
artifacts/source-evidence.json
artifacts/change-request.json
artifacts/conformance.json
schemas/*.schema.json
```

Each artifact is declared with `artifact_id`, `role`, `path`, `sha256`, `bytes` and
media type. `package_id` is `PKG-H0-` plus the first 12 hex characters of the
canonical manifest hash. The manifest carries:

- scope: profile `H0`, workspace, disclosure role, source authority;
- schema registry with digests, bound to the copied schema artifacts;
- conformance declaration (C0) with no evidence IDs and no verdicts;
- evidence entries: the execution claim (`EVD-H0-EXEC-001`, synthetic, PASS when
  validation passed) and unclaimed source evidence with `INVALIDATED`/`HELD`;
- decisions: source acceptance `NOT_RECORDED`, execution review `DEFERRED`;
- open items for unresolved requirements and held evidence;
- limitations and an exit record (`source_modified: false`).

The README is generated from the manifest and is content-addressable: it contains no
absolute output path, so identical inputs yield identical package content and ID.

## 9. Offline verifier

`verify_package` checks, in order:

1. manifest present and parseable (`MISSING`/`FAIL`);
2. package schema present and manifest validates against it;
3. every declared artifact exists, stays inside the package, and matches digest and
   size;
4. no undeclared file exists (except the verifier's own report);
5. every schema registry digest is bound to a copied schema artifact, and each copied
   schema declares a registered `$id`;
6. C0 has no evidence IDs and no verdicts; C1–C3 evidence resolves and classes are
   sufficient;
7. no accepted decision is recorded on a C0 package;
8. claimed evidence is `PASS` and points at a declared artifact;
9. the package does not claim source modification.

Verdicts: `PASS`, `FAIL`, `MISSING` (declared artifact absent), `INCONCLUSIVE`
(integrity passes but a claim cannot be supported). Source evidence being unclaimed is
not a verifier failure; it is a recipient decision that has not been made.

## 10. Command-line interface

| Command | Exit 0 | Exit 1 | Exit 2 |
| --- | --- | --- | --- |
| `validate` | PASS | FAIL | input error |
| `inspect` | PASS | FAIL | input error |
| `trace` | validation PASS (unless `--strict`) | validation FAIL, or strict + blocked | input error |
| `impact` | PASS | FAIL | input error |
| `view` | written | — | input error |
| `mutate` | all stimuli matched | mismatch | input error |
| `package` | generated | validation failed | input error |
| `verify-package` | PASS | FAIL/MISSING/INCONCLUSIVE | input error |
| `demo` | all checks | any check failed | input error |

`demo` copies the fixture to `build/h0/workspace-readonly`, removes write bits where
the host permits, runs H0-01 against the copy under a network guard, runs H0-02
mutations against the writable source fixture, and writes the package, verification,
execution record and report to `build/h0/`.

## 11. Error behaviour

- No engine catches and suppresses a semantic failure; failures become findings.
- Filesystem and JSON errors surface as exit code 2 with a message on stderr.
- Missing optional capabilities (unknown optional value) produce warnings, never
  silent acceptance.
- The verifier never repairs or rewrites a package; it reports only.

## 12. Determinism

Canonical JSON sorts object keys and uses compact separators. The package README has
no absolute paths. Timestamps are supplied by the caller (`--created`) or default to
the current UTC instant; they are excluded from `package_id`. Digests and the package
ID are therefore stable for identical inputs, independent of host and output path.
