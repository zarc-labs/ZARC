# Whole-baseline review worklist — OAIF integration candidate

Status: engineering metadata audit only; acceptance **NOT RUN**.
Reference: `1b485c8be1be90acf230c160b343ed2a6927914c` (ZARC PR #1306). Compare base:
`3cad0ff986021a4b5589db3f9db37ba283847c04` (pre-main).

The accompanying [worklist](oaif-baseline-review-worklist-2026-12-15.csv)
contains one row per requirement and independently scoped clause. It is
a dated derived review snapshot, not another controlled register or a
replacement for the existing bidirectional/deep obligation trace,
gap-analysis, assessment or evidence reconciliation tools. No source
semantics, historical pin bytes or execution results are inferred merely
from a declared path. The current terminology revision approval is
PENDING, with null signer and signature.

## Inputs (Git blob identities retrieved from the reference)

- `docs/requirements/5.0.0/requirements.csv`: `ca1cb795f040ca570d81c2a241ca0770ec75cb7a`
- `docs/requirements/5.0.0/clauses.csv`: `6a3c80f21acb57b63022d2da17c5518ecadc6719`
- `docs/requirements/5.0.0/trace.csv`: `2de7ab245fb60030bf156d7d7eb1c797afcaf5db`
- `docs/requirements/5.0.0/needs.csv`: `6791f76f6362de2fc360db328b20dd532c4cab67`
- `docs/requirements/5.0.0/manifest.json`: `c65474ec631c24de0965c477aeeeff53bb473060`
- `docs/architecture/5.0.0/traceability/requirements-traceability.csv`: `90107dabe5fa6e70b44267567276eb90d4f3df43`
- `docs/architecture/5.0.0/traceability/clause-traceability.csv`: `ab083f7089b9cddbbb508005ac48bc7d59e8fee5`
- `docs/architecture/5.0.0/review/allocation-review.csv`: `c6c6c5423e04f5d4e04bf566f7b97e88f0c44c15`
- `docs/design/engineering-services/candidate-implementation-links.json`: `1a56c4a5817c6b0a460fa2a73b620b1986fb66a3`
- `docs/design/engineering-services/implementation-assessments.json`: `275a6aa276c90fd19fe8baaf088abb7c042416ac`
- `docs/requirements/5.0.0/approval.json`: `caf64f6261756d0e332fe61703adc0c9655809bd`
- `docs/design/engineering-services/implementation-assessment-pin-drift.json`: `0775ea3a4c3170dcda0c89873e011a0bff249e4e`

## Inventory and cross-reference results

- 380 requirements, 46 clauses, 54 needs, 380 unique verification IDs.
- Every requirement has its reserved trace ID and matching method; each
  clause has an existing parent and independent allocation. All needs are
  referenced. The four parsed controlled-file pins and counts agree
  with the manifest.
- All 426 obligations have a unique candidate link, design reference,
  nonempty source list, architecture allocation and recorded assessment.
  The recorded assessment text, acceptance criterion and reviewed allocation
  match the respective controlled/allocated row in this comparison.
- All 380 requirements remain DRAFT / NOT RUN, and all 380 trace verdicts
  remain NOT RUN. The 46 clauses have no separate controlled verification
  ID; no parent test result or owner authority is inherited.
- The recorded assessment dispositions are historical review records:
  PARTIAL 188, NOT_DEMONSTRATED 106, NOT_VERIFIED 130, PHYSICAL_GATE 1, EXTERNAL_GATE 1.
  No row has an IMPLEMENTED or NOT_APPLICABLE disposition.

## Worklist gaps (overlapping, not additive)

| Finding | Obligations |
| --- | ---: |
| No declared test artifact | 49 |
| No explicit unit/workflow selector | 51 |
| No primary workflow | 51 |
| Raw current candidate row differs from recorded assessment candidate | 416 |
| Has drift entry in existing committed pin ledger | 423 |
| Unreviewed blanket requirement allocation | 170 |
| Blanket clause allocation context | 19 |
| Candidate diff touches a candidate/assessment path | 1 |
| Acceptance NOT RUN | 426 |

The raw snapshot comparison includes metadata, retired workflow references
and added fields; it is not the existing assessment engine's validated
freshness result. The differing fields are exposed row by row to support
reconciliation without re-pointing review history.

| Raw differing field | Rows |
| --- | ---: |
| retired_workflow | 412 |
| workflow_test_refs | 411 |
| workflow | 409 |
| scope | 388 |
| source_paths | 211 |
| test_paths | 151 |
| design | 108 |
| requirement_id | 108 |
| reviewed_base | 70 |
| reviewed_files | 70 |
| unit_test_ids | 54 |
| native_source_anchors | 53 |
| retired_workflow_test_refs | 48 |
| retired_source_paths | 1 |
| retired_test_paths | 1 |

The committed pin-drift ledger records 1995 drifted pins
across 423 records (1931
changed, 64 absent). This audit reads those
counts, not a fresh full-tree recomputation. The current OAIF PR changes
34 paths versus pre-main; direct comparison finds only
ZARC-RT-025 referencing a changed path, src/runtime/core/tests/test_numeric.h.
Its historical reviewed-base blob 7bc6b574bd25c09ec0411fef3484c610bb1c50ba
already differed from pre-main d9ee10e7504e68c532871843a0a732582573787c,
and the review candidate is 01b9baaceda1db721273630e2d0c6072a2ce78e7.
Thus this particular path stays in the changed-at-head category; do not
refresh its review pin. The new review files and transitive dependencies
need semantic allocation review independently of direct-path overlap.

## First verification-route queue

The 51 selectorless obligations include 42 requirements and nine clauses.
49 lack a test artifact; two have test paths but no explicit selector.
For each, decide whether an executable fixture or an explicit
analysis/inspection/physical/independent route is required by its
acceptance criterion. Do not assign arbitrary test selectors to make a
coverage percentage increase.

| Component | Open selector routes | Requirement | Clause |
| --- | ---: | ---: | ---: |
| CMP-028 | 14 | 10 | 4 |
| CMP-016 | 8 | 6 | 2 |
| CMP-019 | 6 | 6 | 0 |
| CMP-015 | 5 | 5 | 0 |
| CMP-024 | 4 | 3 | 1 |
| CMP-030 | 4 | 4 | 0 |
| CMP-026 | 3 | 2 | 1 |
| CMP-022 | 2 | 2 | 0 |
| CMP-002 | 1 | 0 | 1 |
| CMP-005 | 1 | 1 | 0 |
| CMP-009 | 1 | 1 | 0 |
| CMP-018 | 1 | 1 | 0 |
| CMP-027 | 1 | 1 | 0 |

## Next gate actions

1. Reconcile test/analysis routes in the selectorless queue, with each
   exact criterion and independently scoped clause reviewed.
2. Review changed candidate snapshots and the existing drift ledger
   using the existing assessment and pin verification tools; preserve
   original review identities until a new review actually occurs.
3. Review the 170 unsigned blanket allocations and 19 clause contexts.
4. Execute the exact-revision three-checkout review and native/browser
   suites, then independently qualify applicable target and external
   obligations. No full checkout execution or independent acceptance
   was performed by this metadata audit.

All input registers, controlled trace, assessments, ledger, production
pins, signatures and published tags are left unchanged. This worklist
does not claim semantic completeness or certify any product.

## Targeted inspection of the two test-linked, selectorless entries

| Obligation | Inspected candidate | Decision |
| --- | --- | --- |
| ZARC-TEC-007 | test_diagnostic_event.h (7ce55c7776df575a697729d2997d691dc4f4ef15) | Diagnostic qualification, storage and history tests do not establish authorized repair/data-access, retrofit or multistage vehicle responsibilities. Keep the route open for qualified responsible-party review of selected-market/product rights, obligations, exclusions and non-applicability. No selector assigned. |
| ZARC-TEC-001.1 | test_core.c (5b2487361118e2cc98c5cf883ad9fdd372cceda9), test_cbor_schema.h (06889da3c97ef7a2b832deac571dd51eae5321a2), CTest manifest (acd178c351a22744612297d6d194a316efd85845) | Native core/CBOR fixtures are a contribution, but their existence does not establish two implementations of the same bound engineering contract without shared proprietary runtime/hosted service/ZARC-specific OS. Keep the explicit two-implementation route open, pin the common contract and fixtures, review the independent tool/runtime boundaries and execute both. No selector assigned. |

This is a focused inspection of the declared test artifacts and controlled
criteria, not a complete review of every source in the candidate lists.
Earlier native numeric execution counts were not independently reproduced
during this audit. No execution verdict, candidate mapping or assessment
pin was changed to account for these findings.
