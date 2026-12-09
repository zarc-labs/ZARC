# DD-001 — Prototype scope and architecture

Status: Draft. Baseline: requirements 5.0.0 (pending approval); architecture 5.0.0-draft.1.
Document owner: prototype engineering. Approval: none.

## 1. Purpose

Define what the first executable prototype is, which feasibility questions it must
answer, and what it deliberately leaves out. This document bounds DD-002 to DD-009.

## 2. Sequence context

ZARC's frozen implementation sequence separates a local engineering input check (H0)
from a supplier-recipient handoff (H1) and later deployment profiles. The programme
brief adds a two-increment physical path:

| Increment | Name | Content | Entry condition |
| --- | --- | --- | --- |
| H0 | Engineering workstation prototype | Offline read-only inspection, validation, traceability, change impact, disclosure, packaging, verification | None beyond a supported host |
| LAB | Embedded automotive demonstrator | Zephyr runtime, typed contracts, timing and evidence experiments | Architecture approval, hardware admission, H0 findings |

This document covers H0 only. LAB is planned in DD-009 and is not approved.

## 3. Feasibility questions H0 must answer

| FQ | Question | Instrument |
| --- | --- | --- |
| FQ-1 | Can ZARC inspect an authorized native workspace without modifying it and without network access? | H0-01 |
| FQ-2 | Can it refuse contradictory engineering input with specific, reviewable reasons? | H0-02 |
| FQ-3 | Can a controlled change be traced to affected, unaffected and unresolved evidence without rewriting source verdicts? | H0-03 |
| FQ-4 | Can disclosure be limited by role while retaining a permitted denial record? | H0-04 |
| FQ-5 | Can a portable package be produced and verified offline with no hosted account? | Package generation and `verify-package` |
| FQ-6 | Is the result distinguishable from independent, physical or accepted evidence? | Report, conformance C0, execution record |

An honest negative answer is a valid outcome. H0 does not assert product benefit.

## 4. Prototype architecture

```
                 synthetic supplier workspace (read-only copy)
      inventory rev-1/rev-2 · needs · requirements · design · verification
      evidence · permissions · change request · conformance · workspace manifest
                                   |
                          input adapter (model)
                                   |
                 +-----------------+------------------+
                 |                                    |
        schema registry (registry, json_schema)   offline guard (offline)
                 |                                    |
        configuration validator (validate)      snapshot/compare (model)
                 |                                    |
        traceability engine (trace)          inspection oracle (inspect)
                 |                                    |
        change-impact engine (impact) <---- declared change + observed diff
                 |                                    |
        permission processor (permissions) ----------+
                 |
        package generator (package)  ->  exchange package (C0)
                 |
        offline verifier (verify_package)
                 |
        report generator (report)  ->  execution-record.json + report.md
```

All modules are Python standard library only. There is no server, database, account,
telemetry or background process.

### 4.1 Trust boundaries

| Boundary | Inside | Outside | Control |
| --- | --- | --- | --- |
| B1 native workspace | authored fixture files | ZARC process | read-only copy, digest pinning, path safety |
| B2 network | none | everything | Application guard is a feasibility instrument only; externally enforced network isolation is required for H0-01 qualification |
| B3 disclosure | field classification | recipient view | default deny; denial audit at `internal-audit` visibility |
| B4 evidence claim | source records | recipient decision | carried `source_verdict` and `identity_preserved`; decisions `NOT_RECORDED` |
| B5 package | manifest and artifacts | recipient | SHA-256 binding; undeclared files refused |

### 4.2 Design decisions

| ID | Decision | Rationale | Revisit trigger |
| --- | --- | --- | --- |
| D-01 | Python 3.10+ standard library, no third-party runtime dependency | The brief's proposed technology; avoids supply-chain and licence work before feasibility is shown | Performance or format support proves inadequate |
| D-02 | Versioned JSON documents, major-version compatibility check | Matches ICD-020/021 record orientation; machine-checkable | SRS or architecture pins another schema language |
| D-03 | Strict JSON Schema subset implemented in-repo | No dependency; rejects unknown keywords so the checker cannot silently under-validate | Schema needs exceed the subset |
| D-04 | Canonical JSON (sorted keys, compact separators, UTF-8) for digests and identity | Reproducible package identity independent of output path | A signed canonicalisation standard is adopted |
| D-05 | Read-only inspection is enforced by workflow and verified by before/after snapshots | Filesystem permissions are host-dependent and cannot be the only control | A real adapter is built for an OS with enforceable mounts |
| D-06 | C0 only; no evidence identifiers in the declaration | H0 has no independent or physical evidence; claiming more would be false | Independent verification exists |
| D-07 | No runtime or embedded code in this increment | Architecture approval and hardware admission are outstanding | DD-010 readiness and review approval |

## 5. In scope

- Fixture-driven local inspection, validation, traceability, impact and disclosure.
- Portable package generation and offline verification with refusal paths.
- Reproducible negative stimuli (digest, missing data, incompatible schema,
  conflicting revision, unknown optional value).
- Machine-readable execution evidence labelled `SYNTHETIC_HOST`.
- Unit and integration tests for every module.

## 6. Out of scope

- Real supplier exports, real recipient handoff, or any external system.
- Zephyr, embedded runtime, typed binary codecs, timing measurement.
- Performance claims, HIL/SIL, physical evidence, independent assessment.
- A stable product API, UI, hosted service or long-term data migration.
- Changes to requirements or the architecture package.

## 7. Known limitations

1. The fixture is authored by the same team that wrote the oracle; independence is
   procedural (manual transcription), not organizational.
2. Read-only enforcement is verified in-process; the demo uses a copied tree with
   write permissions removed attempted via best effort, and the check is reported.
3. The schema subset is intentionally small; unsupported keywords fail closed.
4. No concurrency, scale or performance behaviour is demonstrated.
5. `known optional value` handling is annotation-driven and applies to one field in
   the fixture.

## 8. Exit criteria for this increment

- H0-01..H0-04 execute with the published expected outcomes.
- All 15 H0 requirements have a code and test allocation (DD-006).
- `verify-package` passes on an untouched package and refuses tampering.
- Evidence is labelled synthetic and acceptance is `NOT RUN` in every artifact.
- DD-010 records readiness and remaining blockers.
