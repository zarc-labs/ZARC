# ZARC H0 engineering prototype - execution report

Commit pin: 3405d0461864b96f803c1029a6dc201d7c90207f
Stated at the revision the run executed against, per `../run-manifest.json` (`zarc_revision`); the tree moved while this lane ran, so the pin is the measured revision and not the commit that recorded the file.

Overall prototype result: **PASS**

> This is a synthetic local input check. It is not system acceptance, an independent
> handoff, or physical evidence. The active requirements acceptance state remains NOT RUN.

## Environment

- Executed (UTC): `2027-01-01T13:06:16Z`
- Host: `Linux-7.0.0-56-generic-x86_64-with-glibc2.43`
- Python: `3.14.4`
- Network: blocked; observed attempts: 0
- Evidence class: `SYNTHETIC_HOST`

## H0-01 - read-only offline inspection

| Check | Result |
| --- | --- |
| Verdict | PASS |
| Independent oracle match | True |
| Source bytes unchanged | True |
| Files inspected | 11 |
| Network attempts | 0 |
| Workspace filesystem read-only | True |

> Dated 2027-01-01, `Provenance: DELEGATED_AGENT_REMEDIATION_2027-01-01`. The row above describes the
> workspace this case inspected, which was the read-only copy `exchange demo` made for it:
> `src/engineering/local_exchange/cli.py:221` calls `make_read_only_copy` into
> `docs/verification/demo-run-7.0.0-2027-01-01/artifacts/h0/workspace-readonly/` (retained beside this
> report, mode read-only) before inspecting it. It is not a statement about the repository checkout. The
> separate document `docs/verification/demo-run-7.0.0-2027-01-01/artifacts/workspace-inspection.json`,
> line 374, produced by step `s10d-inspect` with no `--workspace` argument, read the writable fixture
> tree `tests/fixtures/local-engineering/supplier-workspace` and therefore reports `false`. Both
> measurements stand; they have different roots. Full reading in
> `docs/traceability/demo-scope-matrix-7.0.0-2027-01-01.md` section F.2.

## H0-02 - refusal and reporting behaviour

| Stimulus | Expected | Actual | Matched |
| --- | --- | --- | --- |
| digest-mismatch | FAIL | DIGEST_MISMATCH | True |
| missing-required-data | FAIL | CHANGE_DECLARATION_MISMATCH, MISSING_REQUIRED, VALUE_TYPE_MISMATCH | True |
| incompatible-schema | FAIL | CHANGE_DECLARATION_MISMATCH, SCHEMA_INCOMPATIBLE | True |
| conflicting-revision | FAIL | CONFLICTING_REVISION | True |
| unknown-optional-value | PASS | UNKNOWN_OPTIONAL_VALUE | True |

## H0-03 - controlled change impact

- Change: `CR-H0-003` (rev-1 -> rev-2)
- Declaration matches observed change: True
- Oracle match: True
- Affected requirements: REQ-CHARGE-001
- Unaffected requirements: REQ-THERM-001
- Unresolved requirements: REQ-COMMS-001, REQ-DIAG-001
- Invalidated evidence: EVD-CHARGE-001
- Preserved evidence identity: EVD-THERM-001
- Held evidence: EVD-COMMS-001
- Acceptance gate: BLOCKED

Source verdicts are unchanged. The prototype records no recipient acceptance decision.

## H0-04 - disclosure control

| Check | Result |
| --- | --- |
| permitted_view_contains_protected_field | PASS |
| denied_view_omits_protected_field | PASS |
| denied_view_omits_protected_value | PASS |
| permitted_denial_record_omits_value | PASS |
| denial_reason_recorded | PASS |
| denial_field_reference_recorded | PASS |

## Traceability and closure

- Closure state: **BLOCKED**
- Acceptance state: **NOT RUN**
- Requirements: 4
- Traceable: 2
- Unresolved: 2

## Exchange package

- Package: `PKG-H0-53414C1F484F`
- Manifest SHA-256: `7d0785227fd1645ece77df211ebe1c50a139b0a9701ea6f3e377c45ab33b2f7c`
- Verification verdict: **PASS**
- Integrity: PASS
- Claims: PASS
- Conformance level: C0 (no product verdict)
- Artifacts verified: 23

## Limitations

- Synthetic fixture only; it is not a real supplier export or recipient handoff.
- The toolchain run is host-based (SYNTHETIC_HOST); no physical, SIL or HIL evidence exists.
- No independent reviewer or recipient decision is recorded.
- The active requirements acceptance state remains NOT RUN.
- Architecture approval is outstanding; this prototype is feasibility preparation.
