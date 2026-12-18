# Source quality verification and review control

Candidate development controls; frozen requirements and acceptance states are unchanged.

Run from a clean Git checkout on Linux:

- `python3 -m unittest discover -s tests -t . -p test_source_quality.py -v`
- `python3 -m engineering.tooling.verification.source_quality --out build/source-quality --analyze`

The existing requirements workflow installs the analysis tools, records versions and runs these checks. Preserve the report and logs even on failure. Package resolution is recorded, not fully locked or qualified; use a controlled toolchain for formal evidence. The report binds every tracked regular file to its Git blob and records text line counts (binary artifacts use null). No generated inventory is a manual review.

## Repository cleanup controls

The existing source quality check reports tracked root build output, local website assets, Python caches, local coverage output and editor or operating system temporary files as cleanup findings. These findings fail the check. Identical Git blobs are grouped in the report for review only: separate target configurations, test fixtures and license records may intentionally contain identical bytes.

A cleanup review must account for imports, command entry points, build manifests, workflow callers, publication links, controlled traceability, evidence pins and externally documented usage. Retain the controlled requirements revision, license and governance records, independently needed verification, published tags and historical commits. Generated work products belong under the ignored build directory unless a controlled publication or reproducible fixture requires tracking. Reconcile dependent records and demonstrate applicable exact-revision regression results before merging deletions. The automated path check does not establish that a file is unused.

## Manual review

For each tracked file examine its entire text or binary artifact, applicable requirements, contracts, boundary cases, error behavior, concurrency, resource use, test sufficiency, maintainability and provenance. Record findings, severity, reviewer identity, evidence reference and resolution; unresolved findings stay OPEN. Generated and third-party artifacts require provenance and integration review. Use an independently reviewed evidence repository or controlled artifact; do not commit fabricated CLOSED records.

Attestation JSON contains source_commit, manual and misra arrays. Manual rows contain path, blob, lines (exact inventory count, or null for binary), reviewer, evidence and decision (OPEN or CLOSED). A changed source revision or blob invalidates the supplied record. Each row represents a claimed complete review, not a tool-certified review.

## Coding standards and static screening

First-party Python, C, C++, headers, JavaScript, shell, assembly, linker scripts and CSS must use UTF-8 without BOM or NUL, LF, final newline and no trailing whitespace. Python indentation must not use tabs. Only the two identified minified vendor JavaScript files are excluded from first-party coding checks; they remain in the manual queue. Existing terminology, naming, syntax, unit and native build checks remain applicable. Findings fail CI; fix deliberately, avoid mass formatting of controlled artifacts.

Pyflakes, ESLint (selected correctness rules), ShellCheck and Cppcheck run over tracked Python, first-party JavaScript, shell and C/C++ translation units respectively. Generic Cppcheck screening is not analysis of every compiler configuration or separately verified header. Build-specific compile databases, target configurations, deeper style rules and other languages require additional assessment. Missing tools, failures or timeouts are not passes. Independent analyzer processes execute concurrently (three by default; `--jobs` accepts 1 through 6). Each analyzer retains a separate log and deterministic report entry. This is bounded parallel screening, not parallel human review or tool qualification.

## MISRA assessment

Proposed target editions: MISRA C:2025 and MISRA C++:2023 TC1:2026; confirm applicability with the responsible engineering and safety leads. Apply the MISRA Compliance process (https://misra.org.uk/compliance/), including a guideline enforcement plan, applicable language and build configurations, rule coverage, findings resolution, deviations and external component disposition. Open-source Cppcheck MISRA addon screening is partial and is not an assessment of these complete editions. Do not copy licensed rule text into the repository.

Every tracked C/C++ translation unit and header is in the MISRA review scope. MISRA rows contain path, blob, reviewer, evidence, decision, standards (list of applicable editions), configuration, guideline_plan, deviation_register and scope_rationale. Shared headers must account for every relevant language and build context. Evidence references must identify independently reviewed rule results, configuration and approved deviations; the validator checks the presence and structure of declarations, not the authenticity of evidence or their technical correctness.

After review closure, run on the exact revision with approved attestations:

```sh
python3 -m engineering.tooling.verification.source_quality --out build/source-quality-release --analyze --attestations /path/to/controlled-attestations.json --require-attestations
```

This completion gate fails on missing/open attestations, coding findings or failed automated screening. Passing verifies declared evidence completeness only. Independent review, guideline enforcement coverage, build-context analysis and release approval remain necessary. Acceptance remains NOT RUN.

## Closure evidence and review handoff

Partition the exact-revision inventory into nonoverlapping review batches; account for every tracked file, including generated publications, third-party artifacts and non-code configuration. The batch evidence records the reviewed blob, text line range or full binary scope, applicable obligation and design references, findings and disposition. Reconcile all batches against the inventory and keep changed, missing, open and unreviewed entries visible. A scanner, line count or generated inventory is not evidence that a person inspected the content.

For native files, identify each applicable build configuration and language context, the approved guideline enforcement plan, applicable rules, analysis results and manually assessed rules, deviations and external-component decisions. Keep unresolved rule coverage and configuration gaps open. An independent reviewer must verify the retained evidence and scope before a quality approval; neither the structural attestation check nor a generic analyzer pass establishes MISRA compliance. Retain the evidence outside the reviewed source snapshot where appropriate to avoid self-referential review identities.

Native host fixtures use the test-only `ZARC_TEST_CHECK` helper where test
expressions contain state transitions. Its expressions remain active in
release builds with NDEBUG, evaluate exactly once, and abort on failed
checks. The native-core workflow builds the helper regression in C11 and
C++17 with NDEBUG and requires both passing and deliberately failing paths.
This change is not a suppression of production diagnostics or a claim that
all remaining static-screening findings are closed.
