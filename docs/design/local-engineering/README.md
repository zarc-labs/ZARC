# H0 detailed design register

Status: **Maintainer owner direction confirmed** (`OWNER_DIRECTION_CONFIRMED`) for the reviewed snapshot; formal approval and independent review remain outstanding. See the [decision record](../../architecture/5.0.0/baseline.json).
Baseline: ZARC requirements 5.0.0 (formal signature pending); architecture 5.0.0-draft.1 (independent review outstanding).
Scope: Phase A, H0 local engineering interoperability prototype only.

This directory contains the detailed-design work products DD-001 to DD-010 requested
before implementation of the first executable prototype. The implementation that
accompanies them is a feasibility instrument, not a ZARC product release and not
system acceptance.

## Documents

| ID | Title | File | Status |
| --- | --- | --- | --- |
| DD-001 | Prototype scope and architecture | `DD-001-prototype-scope.md` | Draft |
| DD-002 | H0 detailed software design | `DD-002-detailed-software-design.md` | Draft |
| DD-003 | Engineering contract and data model | `DD-003-engineering-contract.md` | Draft |
| DD-004 | Applicable Interface Control Documents | `DD-004-interface-control-documents.md` | Draft |
| DD-005 | Synthetic supplier and recipient scenario | `DD-005-synthetic-scenario.md` | Draft |
| DD-006 | Requirement-to-code-to-test allocation | `DD-006-requirement-allocation.csv` | Draft |
| DD-007 | Verification specification | `DD-007-verification-specification.md` | Draft |
| DD-008 | Development environment and build specification | `DD-008-development-environment.md` | Draft |
| DD-009 | Future embedded prototype configuration | `DD-009-embedded-prototype.md` | Draft (planning only) |
| DD-010 | Architecture review and implementation readiness | `DD-010-implementation-readiness.md` | Draft |

## What exists and what does not

The integrated H0 prototype contains `src/engineering/local_exchange/`, `interfaces/schemas/local-engineering/`, `tests/fixtures/local-engineering/` and `tests/local_exchange/`; The candidate implements the ten H0 functions named in the programme brief:

1. read-only input adapter,
2. versioned schema registry,
3. configuration validator,
4. traceability engine,
5. change-impact engine,
6. permission processor,
7. package generator,
8. offline verifier,
9. report generator,
10. test framework.

It does **not** implement Zephyr, embedded contracts, a demonstrator, a hosted service,
or any physical measurement. Those belong to Phase B and remain gated on architecture
approval (DD-009).

## Reproduce on the implementation branch

The following commands run from the repository root. Set PYTHONPATH as described in DD-008 before running them.

```sh
python -m unittest discover -s tests/local_exchange -t . -v
python -m engineering.local_exchange demo
```

The demonstration writes evidence to `build/h0/` (git-ignored) and prints
`Overall: PASS` only when H0-01..H0-04 pass, the package verifies, the source is
unchanged and no network attempt occurred.

For local retention and fresh restoration of an existing synthetic H0 exchange package, see the [archive retrieval procedure](h0-evidence-archive-retrieval.md). It retains original decisions and uses the existing package verifier; external and production retention evidence remain open.

For the selected versioned local engineering-tool binding, standards alternatives and independent H1 migration/substitution plan, see the [interchange profile selection](engineering-interchange-profile-selection.md). This is a candidate binding selection only; independent execution and approval remain outstanding.

## Evidence boundary

- H0 has integrated synthetic development tests. Historical PR #316 and subsequent CI report `SYNTHETIC_HOST` evidence; no independent H1 result is claimed.
- Requirement acceptance remains `NOT RUN`.
- Package conformance is `C0`: no evidence identifier is cited, no verdict is asserted.
- No independent reviewer or recipient decision is recorded.
- Architecture approval is outstanding.

## Scoped clauses and later obligations

DD-006 covers the 15 H0 parent requirements. The clauses register contains no H0-scoped clause rows, but eight clauses attach to these parents with later scopes. Their acceptance remains NOT RUN and is not waived by H0 feasibility:

| Clause | Controlled scope | Disposition |
| --- | --- | --- |
| ZARC-VER-003.1 | D | Deferred: build provenance and component inventory |
| ZARC-VER-021.1 | H1 | Deferred: independent controlled-change handoff |
| ZARC-R3-AD-01.1 | H1 | Deferred: separate inspection and delivery authorities |
| ZARC-R3-GV-05.1 | D | Deferred: normative-change identity and migration |
| ZARC-R3-GV-06.1 | H1 | Deferred: exact peer, transport, configuration and evidence gate |
| ZARC-R3-GV-07.1 | H1 | Deferred: immutable baseline and amendment dispositions |
| ZARC-PRF-003.1 | H1 | Deferred: separation of declaration and executed/independent evidence |
| ZARC-INT-002.1 | H1 | Deferred: independent importer semantics and explicit unknown handling |

These are scope-based dispositions, not a new gate assignment. The clause text and acceptance criteria remain authoritative; see #317 and #319.

## Document control

These documents are versioned with the code they describe. On change, the affected
document and `DD-006` allocation are updated in the same pull request. Documents do
not override the active requirements or the architecture; where they conflict, the
active requirement wins and the conflict is raised as a change request.
