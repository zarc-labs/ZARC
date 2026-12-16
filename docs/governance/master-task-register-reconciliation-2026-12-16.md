# Master Task Register Reconciliation — 2026-12-16 (Programme A, track A01)

Branch: `prog-a/a01-register-reconciliation` (based on `origin/main` 8101c5bd)
Register: `docs/governance/master-task-register.csv` — 9,898 data rows, 37 columns, schema and row order preserved, LF line endings.
Script: `python -m engineering governance reconcile-master-task-register --output build/reconciled-register.csv` (candidate output only; GitHub query cache kept in gitignored `build/`; sibling source roots configurable via `STUDIO_ROOT` and `OAIF_ROOT`).

## 1. Methodology

Every row was reconciled against the **current main** of its repository, never against the stale source pins:

| Anchor | Source pin (verified present via `git cat-file -e`) | Current main used |
|---|---|---|
| ZARC | `9b8d306a2a410421c0cf31d96795259f9c6de06c` | `8101c5bdc7be3fcffa1e932613a773f92b8531fa` |
| ZARC-Studio | `306e9d80415202ffe21dcb856a9ed6950d768491` | `592af3417d9f50385d424bf60f7f42991f2892f4` |
| OAIF | `73d355b2` | `4f92357c4863c4a8037816f509a55b9e241a589a` |

Resolution per row:

1. **Path references** (Source Reference / Source ID / composite `ID | path`): checked against a full `git ls-tree -r HEAD` blob map of the respective local clone; historical pins recorded in row Descriptions were compared blob-to-blob against current main.
2. **ZARC registers**: obligation rows looked up in `docs/design/engineering-services/implementation-assessments.json` (426 records); drift rows in `implementation-assessment-pin-drift.json` (`drift_by_record`); work-package rows in `wp-closure-register.json` activities.
3. **ZARC-Studio registers**: 1,207 task rows looked up in `requirements/tasks.json` by id (status, recorded tests, expected-evidence file existence); 71 requirement rows in `requirements/register.json`.
4. **OAIF registers**: requirement rows in `requirements/draft-increment-01/controlled-srs-review-018.json` and `srs-candidate-preview-026.json`; admission rows in `governance/admission-readiness.json`.
5. **GitHub references** (via `gh`, 50 issues + 1 Actions run, cached): issue state/stateReason/closedAt; checklist item text matched against the live issue body; the Actions run observed at its exact head revision.

Classification (exactly one per row): **REALIZED** (work verifiably exists at current main with concrete evidence), **STALE-SOURCE** (referenced file/path absent at current main), **OPEN** (nothing found; remains TO DO), **BLOCKED-CONFIRMED** / **BLOCKED-UNCONFIRMED** (blocking reason documented and still valid / no longer reflects recorded state or unconfirmable — flagged for owner review).

Honesty rules observed: no test was executed and no result fabricated; `Tests Executed` left empty everywhere; `CI Status` populated **only** for the 29 rows referencing Actions run `49667350823`, actually observed via `gh` as completed/`failure` at head `306e9d80` (the exact revision those rows reference); Owner/Claim/Blocker/Source columns never touched; no row deleted; Status promoted to `DONE` only where the row's own acceptance criteria are met by directly verifiable artifacts.

## 2. Class counts

| Repository | REALIZED | STALE-SOURCE | OPEN | BLOCKED-CONFIRMED | BLOCKED-UNCONFIRMED | Total |
|---|---|---|---|---|---|---|
| ZARC | 5 | 70 | 7,018 | 0 | 0 | 7,093 |
| ZARC-Studio | 9 | 0 | 1,436 | 634 | 122 | 2,201 |
| OAIF | 0 | 0 | 577 | 10 | 0 | 587 |
| Cross-repository | 0 | 0 | 17 | 0 | 0 | 17 |
| **Total** | **14** | **70** | **9,048** | **644** | **122** | **9,898** |

Status tally: before `TO DO 9,132 / BLOCKED 766`; after `TO DO 9,127 / BLOCKED 766 / DONE 5`.

## 3. Key findings

- **Studio task statuses did not change since the pin** even though `requirements/tasks.json` content changed (blob `18fef528` → `826b8ad6`, PR #624 feature completion): all 1,207 tasks keep their recorded statuses (616 IN_PROGRESS, 451 NOT_STARTED, 82 TESTED, 39 IMPLEMENTED, 18 BLOCKED, 1 NOT_APPLICABLE). The feature completion is therefore visible in `features.json`/test files, not as task-state transitions.
- **All 121 TESTED/IMPLEMENTED Studio task rows carry register Status BLOCKED** (workflow-state blocker). They are classified BLOCKED-UNCONFIRMED — the boilerplate blocker no longer reflects the recorded TESTED/IMPLEMENTED state — and flagged for owner review rather than silently promoted.
- **The 9 TESTED Studio requirements** (STU-GOV-001/002, STU-SIG-005, STU-EXT-002/004, STU-SDV-003, STU-DATA-001, STU-DOC-003, STU-TEST-002) are REALIZED with evidence anchors; they remain TO DO pending per-criterion re-verification (the second-run reproducibility clause cannot be verified from artifacts alone).
- **ZARC obligations**: 0 of 426 have a completed disposition at current main (188 PARTIAL, 130 NOT_VERIFIED, 106 NOT_DEMONSTRATED, 2 gate dispositions) — all remain TO DO with the current disposition recorded.
- **Pin bindings**: 64 binding targets (mostly `tools/*.py`) were already `PATH_ABSENT_AT_HEAD` at the source pin and remain absent at 8101c5bd → STALE-SOURCE. Of the remaining bindings checked blob-to-blob, some match their historical pin exactly (freshness established) and others drifted (e.g. `docs/architecture/5.0.0/06-software-design.md`, `src/engineering/simulation/diagnostic_events.py`).
- **File-review blob drift**: of single-path file-review rows with a recorded blob, 2,122 are unchanged and 1,504 changed at current main — consistent with the Apache-2.0 header migration (PR #1342) and subsequent reconciliation commits.
- **GitHub**: all 50 referenced issues are still OPEN; 5 checklist items (issue #1219 items 1–5) verified checked in the live issue body → the only 5 DONE promotions; 185 checklist items still unchecked; 20 checklist items not locatable in the current issue body (mapping stale).
- **OAIF**: all resolvable requirement records remain CANDIDATE / NOT_VERIFIED / NOT_APPROVED at 4f92357; all 8 admission decisions remain NOT RECORDED → 10 BLOCKED-CONFIRMED.

## 4. Manual spot-checks (39 performed, 39 passed)

Each check below was re-verified independently (direct `git`/`gh`/JSON reads), not via the reconciliation script's own output.

| # | Row(s) | Class | Independent verification |
|---|---|---|---|
| 1–3 | STU-GOV-001, STU-SIG-005, STU-DATA-001 | REALIZED | `register.json` status=TESTED at 592af34; row TO DO; Evidence anchor written |
| 4 | 2563–2567 (issue #1219 items .1–.5) | REALIZED→DONE | `gh issue view 1219` body: 5 `- [x]` items matching summaries verbatim |
| 5–7 | 8380 (EXEC-001), 8400 (REP-001), 8401 (REP-002) | BLOCKED-UNCONFIRMED | `tasks.json` status=TESTED; row BLOCKED; "flagged for owner review" note present |
| 8 | 8383 | BLOCKED-CONFIRMED | `tasks.json` status=IN_PROGRESS; "still valid" note present |
| 9 | 8745 (HW-026) | BLOCKED-CONFIRMED | `tasks.json` status=BLOCKED; note matches |
| 10–11 | contract-rights, release-authorization (OAIF) | BLOCKED-CONFIRMED | `admission-readiness.json` decisions state=NOT RECORDED |
| 12 | 9821 (OAIF-CV-12) | BLOCKED-CONFIRMED | `OAIF-CV-12` present in controlled-srs records, unadmitted |
| 13–15 | 2474, 2476, 2477 | STALE-SOURCE | `git ls-tree HEAD` empty for `bug_report.md`, `SCOPE.json`, `run-live.py`; renames confirmed (`bug-report.md`, `model-scope.json` exist) |
| 16–18 | 5099, 5218, 5222 | STALE-SOURCE | `tools/audit_provider_pair.py`, `tools/check_release_evidence.py`, `tools/test_category_gate.py` absent at 8101c5bd |
| 19–21 | 3930 (ZARC-SVC-015), 3932, 3934 | OPEN | assessments disposition=PARTIAL matches Next Action note |
| 22–23 | 4879, 4880 | OPEN (pin drift) | `git rev-parse HEAD:<path>` differs from recorded historical pin |
| 24–25 | 5245, 5246 | OPEN (pin match) | current blob equals historical pin (`ca1cb795f040…`, `6a3c80f21acb…`) |
| 26–27 | 3931, 3933 | OPEN | drift ledger `drift_by_record` count (4) matches annotation |
| 28–29 | 8057 (WP-01.01), 8058 (WP-01.02) | OPEN | wp-closure activity status unchanged (PARTIALLY IMPLEMENTED) |
| 30 | STU-GOV-003 | OPEN | `register.json` status=DRAFT; note present |
| 31 | EXEC-003 | OPEN | `tasks.json` status=NOT_STARTED; left unannotated (uniform) |
| 32–33 | OAIF-REQ-C001, OAIF-REQ-C002 | OPEN | record status=CANDIDATE at 4f92357 |
| 34 | 1269.2 checklist row | OPEN | item still `- [ ]` in issue #1269 body (gh) |
| 35 | 2488 (1269.1) | OPEN | item text not locatable in current #1269 body; flagged stale mapping |
| 36 | 9671 (Actions run row) | OPEN | run 49667350823 observed via `gh`: completed/failure @306e9d80 — matches CI Status note |
| 37 | 9884 (contract-package.mjs) | OPEN | path present at Studio main (earlier false STALE was a repo-resolution bug, fixed) |
| 38 | 9889 (TERM-ARTIFACT) | OPEN | `terminology-compliance-register-2026-12-16.md` present at ZARC main |
| 39 | README.md file-review row | OPEN | recorded blob `af623d3f…` ≠ current `18811130…` (Apache migration) — blob-drift stat corroborated |

## 5. What could not be reconciled (98 rows)

| Reason | Rows | Handling |
|---|---|---|
| Pin-binding path absent at current ZARC main (was already PATH_ABSENT at pin) | 64 | STALE-SOURCE; discrepancy recorded in Remaining Limitations; rows kept |
| Checklist item text not locatable in the current issue body (issue bodies rewritten) | 20 | OPEN; stale source mapping flagged in Remaining Limitations |
| File-review path absent at current main (renames/removals) | 6 | STALE-SOURCE; re-point guidance recorded |
| Cross-repository coordination tasks with no single artifact (Renode job, CI inventory, gates, paired runs, parity, release, register reconciliation) | 8 | OPEN; noted as coordination tasks requiring owner execution |

Additionally not verifiable from artifacts (kept TO DO, no promotion): the "second run reproduces" acceptance clause on Studio task rows; per-requirement re-verification of the 9 TESTED Studio requirements; CI-pass acceptance on 323 work-package rows; skipped-test dispositions for the 29 historical-run rows (run observed, per-test results not fabricated).

## 6. Delta summary vs pre-reconciliation register

- Rows: 9,898 → 9,898 (unchanged); columns: 37 → 37 (order preserved); LF preserved; csv-module parse verified; no CRLF.
- Status: `TO DO 9,132 → 9,127`; `DONE 0 → 5`; `BLOCKED 766 → 766` (no BLOCKED row promoted or unblocked — all flagged for owner review instead).
- Rows changed in diff: 5,726; untouched: 4,172.
- Evidence column populated: 43 (14 REALIZED rows + 29 observed-CI-run rows; the 5 DONE rows are within the REALIZED set).
- Next Action rewritten with specific findings: 4,438; Remaining Limitations populated: 1,308; CI Status populated: 29 (gh-observed only); Tests Executed: 0 (never fabricated).
- All annotations are prefixed `A01 2026-12-16:` for traceability. Owner/Claim/Approval/Blocker/Source columns byte-identical to the pre-reconciliation register.