# DD-007 — H0 verification specification

Status: Draft. Synthetic development verification has run on integrated source; historical PR #316 results and exact-revision results remain separately identified; requirement acceptance **NOT RUN**.

## 1. Scope and evidence class

This specification verifies that the H0 prototype implements the behaviour allocated in
DD-006. It produces `SYNTHETIC_HOST` evidence only. It does not satisfy:

- system verification of the 3.0.0 requirements;
- independent validation;
- supplier-recipient handoff (H1);
- any physical, SIL or HIL obligation.

A `PASS` below means the prototype behaved as designed. It is not a product verdict and
must not be cited as one.

## 2. Method

| Layer | Method | Where |
| --- | --- | --- |
| Unit | `unittest` for canonicalisation, schema subset, registry, loader, validator | `tests/local_exchange/` |
| Integration | end-to-end demo running H0-01..H0-04, packaging and verification | `python -m engineering.local_exchange demo` |
| Negative | stimulus cases that must be refused | `tests/fixtures/local-engineering/cases/H0-02.json` |
| Oracle | hand-authored expected inventory and impact classification | `tests/fixtures/local-engineering/expected/`, `cases/H0-03.json` |

The intended demo uses an application-level socket guard. This is not proof of OS-enforced network isolation. Qualification requires an externally isolated execution environment and a read-only mount; record the actual configuration and observed controls.

## 3. Acceptance scenarios

### H0-01 — read-only offline inspection

Procedure:

1. Mount the fixture workspace read-only using a host-enforced mechanism; keep generated output separate.
2. Enforce network isolation outside the application. Record the isolation mechanism and verify it independently.
3. Inspect and compare against `tests/fixtures/local-engineering/expected/inventory.json`.
4. Snapshot before and after; compare bytes.

Pass criteria: schema-valid workspace, oracle match, source bytes unchanged, zero
network attempts, verdict `PASS`. Any difference is reported verbatim.

### H0-02 — refusal and reporting

For each stimulus, run on a fresh copy and compare the observed result with the expected
result in the case manifest.

| Stimulus | Expected verdict | Expected code |
| --- | --- | --- |
| digest-mismatch | FAIL | `DIGEST_MISMATCH` |
| missing-required-data | FAIL | schema error for the removed field |
| incompatible-schema | FAIL | `SCHEMA_INCOMPATIBLE` |
| conflicting-revision | FAIL | `CONFLICTING_REVISION` |
| unknown-optional-value | PASS | warning `UNKNOWN_OPTIONAL_VALUE` |

A stimulus passes only when verdict and the required code match. Unexpected findings
also fail the stimulus.

### H0-03 — controlled change impact

Procedure: load the workspace, verify the declared change against the observed diff,
classify requirements and evidence, compare with the case oracle.

Pass criteria: declaration matches; affected `REQ-CHARGE-001`; unaffected
`REQ-THERM-001`; unresolved `REQ-COMMS-001`, `REQ-DIAG-001`; `EVD-CHARGE-001`
`INVALIDATED`; `EVD-THERM-001` `RETAINED`; `EVD-COMMS-001` `HELD`; source verdicts
unchanged; identity preserved; acceptance gate `BLOCKED`; regression reduction not
allowed; no recipient decision recorded.

### H0-04 — disclosure control

Procedure: build `internal-review` and `supplier-export` views and the denial audit.

Pass criteria: protected field present for `internal-review`; absent from the supplier
view; forbidden value absent from both supplier view and audit; denial reason and field
reference recorded in the audit; `value_disclosed` false.

## 4. Package and verifier checks

| Check | Expected |
| --- | --- |
| Untouched package | `PASS` |
| Modified artifact bytes | `FAIL`, `ARTIFACT_DIGEST_MISMATCH` |
| Removed declared artifact | `MISSING` |
| Modified manifest digest | `FAIL` |
| Undeclared file added | `FAIL`, `UNDECLARED_ARTIFACT` |
| Package built twice from identical inputs | identical `package_id` and manifest except `created_utc` |
| Source evidence in package | unclaimed, `INVALIDATED` or `HELD`, never `PASS` |
| Conformance | `C0`, no evidence IDs, no verdicts |

## 5. Requirement-level verification

Each row of DD-006 names at least one automated test or scenario. The original prototype PR reported 58 tests. The implemented test modules are:

| Test module | Focus |
| --- | --- |
| `test_serialization.py` | canonical bytes, digest stability, atomic write |
| `test_json_schema.py` | required/additionalProperties, types, patterns, bounds, `$ref`, `oneOf`, unknown keywords |
| `test_registry.py` | resolution, major compatibility, unknown schema, digest |
| `test_workspace_validation.py` | digest, schema mismatch, conflict, optional value, change declaration, non-modification |
| `test_inspect.py` | oracle match, read-only, network guard, oracle difference, order independence |
| `test_impact_trace_permissions.py` | impact sets, evidence states, gate, decisions, disclosure, trace closure, C0 |
| `test_package.py` | identity, digests, unclaimed evidence, open items, tamper, missing, undeclared, determinism |
| `test_cli.py` | command exit codes, view output, mutation, package round trip, demo |

## 6. Expected artefacts

`python -m engineering.local_exchange demo` writes to `build/h0/`:

| Artefact | Content |
| --- | --- |
| `report.md` | human-readable result, environment, limitations |
| `execution-record.json` | machine-readable result, cases, package verification, `acceptance_state: NOT RUN` |
| `package/` | C0 exchange package |
| `package/manifest.json` | artifact identities and digests |
| `mutations/` | per-stimulus working copies; copies are removed after each run and the expected/actual result is recorded in `execution-record.json` and `report.md` |
| `workspace-readonly/` | inspected copy with write bits removed where permitted |

`build/` is git-ignored; evidence is regenerated, not committed.

## 7. Pass/fail and reporting rules

- The demo exits non-zero if any check fails.
- A warning never turns a verdict into `FAIL` unless the case expects a refusal.
- The report states limitations and the acceptance state without softening.
- A verifier `INCONCLUSIVE` is not reported as `PASS`.
- Missing evidence is reported as missing; it is never inferred.

## 8. Independence and coverage limitations

1. The oracle and fixture were authored together; this is not independent verification.
2. Coverage is requirement-directed but not exhaustive at clause level.
3. No mutation testing, fuzzing or performance measurement is included.
4. Only one format family (JSON) and one host family (CPython) are exercised.
5. Recipient acceptance and H1 handoff remain unverified.

## 9. Entry criteria for re-verification

Re-run the full suite and demo after any change to schemas, fixture, engines, package
format or CLI. Update DD-006 and the case expectations in the same change. Record the
new package ID and report in the PR description.
