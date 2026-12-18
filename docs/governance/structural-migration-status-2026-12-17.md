<!-- SPDX-License-Identifier: Apache-2.0 -->
# Structural migration status — issue #1269 (2026-12-17)

Coordination snapshot for [#1269](https://github.com/zarc-labs/ZARC/issues/1269)
(zero-legacy structural migration across OAIF, ZARC and ZARC-Studio). This document is
a revision-bound status snapshot, **not** a new register: the authoritative records named
below remain the registers of record, per the issue's instruction to reuse existing
architecture records instead of creating redundant ones.

## Revisions inspected (2026-12-17, `gh api .../branches/main`)

| Repository | main SHA |
| --- | --- |
| ZARC | `343a7e5bcbc489439e0f1c5c41f58ca0fd64a774` |
| ZARC-Studio | `e5e2561497fa984fcc99c2ba8a0cae49c4d6fcad` |
| OAIF | `d5e841f82bcedac9b63a7b71b7390f444e53927f` |

## Per-repository structural disposition

### ZARC

- Target layout and naming rules of record:
  `docs/standards/naming-conventions.md` (status: "first migration increment. The current
  layout does not yet match the target"), enforced by the repository naming checker with
  the reviewed exception register `docs/standards/naming-exceptions.json`.
- Branch and tree consolidation of record:
  `docs/governance/branch-consolidation-2026-12-16.md` (all product PRs merged; licensing
  candidate retained for separately reviewed scoped migration).
- Licensing/header structural migration: scoped and dispositioned —
  `docs/governance/apache-header-integration-2026-12-16.md` (1,479 migrated paths,
  deliberate residuals) and `docs/governance/license-aggregate-disposition-2026-12-17.md`
  (issue #1370 dual-posture disposition; 63 uncleared `src/**/*.py` files queued under
  LC-01-B/C).
- OAIF consumer integration exists in-tree: `src/engineering/simulation/oaif_review.py`,
  `oaif_host_review.py`, `oaif_collection_review.py` (3 modules), 12 `oaif_*`
  verification/check modules under `src/engineering/tooling/verification/`, committed
  fixtures under `tests/simulation/test_oaif_*.py`, and the Programme E track reports in
  `docs/governance/prog-e/` (`e02-zarc-oaif.md` records consumer-scaffold status against
  DRAFT contracts; normative admission recorded PENDING throughout).

### ZARC-Studio

- Task register and realization programme records at Studio main (task-register campaign;
  v0.3.0-candidate published) are the Studio-side status of record.
- Cross-repo pin of record: ZARC `.github/zarc-studio-pin.json` — `studio_commit`
  `98229d5288208a970c4ef9eff561bf520a5f99f6`, `max_commits_behind_main: 50`; current
  Studio main `e5e25614` is within the tolerance at the inspected revisions.
- Structural audit remediation is tracked under Studio issues #463–#469 (quality audit
  wave) — open at the time of writing.

### OAIF

- Open structural/authority issues at `d5e841f` (verified `gh issue list` 2026-12-17):
  #16 normative specification admission and legal release decisions; #24 standalone
  full-tree engineering audit and zero-legacy structural closure; #23 branch protection;
  #25 first official production release; #56 interface census; #58 conformance framework;
  #59 interoperability profiles; #60 shared release consumption and cross-repository
  cutover.
- The harmonization programme verdict (2026-12-17) is consolidate-existing-standards,
  pin-and-gate, **no OAIF authority migration** — recorded in the harmonization
  programme report; this snapshot asserts no authority transfer.

## What remains for #1269 acceptance

1. **Coordinated revision-bound migration inventory (checklist item 1)** — one inventory
   spanning all three repos with old/new paths and symbols, owners, consumers and
   compatibility obligations. No such single artifact existed at the inspected
   revisions; this snapshot was the coordination point, not the inventory itself.
   **Closed on 2026-12-18** by
   [`zero-legacy-migration-inventory.json`](zero-legacy-migration-inventory.json)
   (`zarc.zero-legacy-migration-inventory/1`, bound to ZARC `pre-main`
   `134ae105325d432545dbdd5f5884aa5241f3f5e3`), described by
   [`zero-legacy-migration-inventory.md`](zero-legacy-migration-inventory.md).
   The revisions in the table above are 2026-12-17 tips and have since moved; the
   inventory carries the current bound revisions.
2. **OAIF-side structural closure** — OAIF #24 (zero-legacy closure) and #23 (branch
   protection) must land before the "final structural disposition for OAIF" criterion.
3. **Cutover sequencing** — OAIF #60 (shared release consumption and cross-repository
   cutover) and #16 (normative admission) gate any consumer cutover; ZARC-side consumer
   integration remains DRAFT-contract-based with `normative_admission: false` until then.
4. **Independent recheck of the final trees** — required by the acceptance criteria after
   the above land; not performed by this snapshot.

No historical tags, approved SRS 5.0.0 records, signed approvals or verification records
were modified to produce this snapshot. Product acceptance remains NOT RUN.