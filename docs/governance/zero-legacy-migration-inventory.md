<!-- SPDX-License-Identifier: Apache-2.0 -->
# Zero-legacy structural migration inventory — issue #1269 item 1

## Authority and reconciliation (single authoritative statement)

This section is the authoritative division of record for #1269 checklist item 1 across
the zero-legacy inventory artifacts, and `tests/test_zero_legacy_inventory_consistency.py`
fails if the records below contradict it again:

- [`zero-legacy-migration-inventory-2026-12-18.md`](zero-legacy-migration-inventory-2026-12-18.md)
  is authoritative for the **element/owner-disposition view**: the 13 legacy-structural
  elements and their owner dispositions. Its original "single revision-bound migration
  inventory" sentence is scoped by this section to that view only.
- [`zero-legacy-migration-inventory.json`](zero-legacy-migration-inventory.json)
  (schema `zarc.zero-legacy-migration-inventory/1`), described by this file, is
  authoritative for the **machine-readable leg/path/identity view**: from/to paths,
  revision pins, blob identities, consumer locators and measured state per leg.
- Neither view supersedes the other, and no other artifact may claim to be the whole of
  #1269 item 1. Historical records that predate the JSON (including the 2026-12-18 prose
  register and the branch-consolidation row that calls it "the single revision-bound
  inventory") are retained as evidence of their moments; where they conflict with this
  division, this section governs.

Machine-readable register:
[`zero-legacy-migration-inventory.json`](zero-legacy-migration-inventory.json)
(`zarc.zero-legacy-migration-inventory/1`).

This is the machine-readable revision-bound leg register that
[#1269](https://github.com/zarc-labs/ZARC/issues/1269) checklist item 1 asks for: one
artifact enumerating every structural migration leg across OAIF, ZARC and ZARC-Studio
that the zero-legacy programme depends on, with what moves, from which path to which
path, which revision pins it, which consumers read it, and its measured state.

A prose companion already exists:
[`zero-legacy-migration-inventory-2026-12-18.md`](zero-legacy-migration-inventory-2026-12-18.md)
(merged via PR #1441) enumerates 13 legacy-structural *elements* with owner dispositions.
It carries no per-leg from/to path pairs, no blob identities and no consumer locators, and
the revisions it bound have all moved since. The two registers are kept deliberately
separate rather than merged: that file is the element/owner view, this one is the
leg/path/identity view, and `related_registers` in the JSON names both plus the
component-ownership registry and the cross-repo duplication baseline. Nothing here
supersedes the prose register's owner decisions, and no owner decision of ours is recorded
in either file.

It closes the "what remains" item 1 of
[`structural-migration-status-2026-12-17.md`](structural-migration-status-2026-12-17.md),
which recorded that no such artifact existed and bound revisions that are no longer tips.
That document stays in place as a historical coordination snapshot; this register is the
live leg/path/identity inventory (see "Authority and reconciliation" above).

## Bound revisions

Measured 2026-12-18T03:29:27Z. Everything in the register is relative to these identities.

| Repository | Branch | Revision |
| --- | --- | --- |
| ZARC | `pre-main` | `7ab94793ed9c9c8b043895d5a0d1e939f025a640` (tree `99f12b69bbe66b157a4d51be14aa35be106e355e`) |
| ZARC | `main` | `7ab94793ed9c9c8b043895d5a0d1e939f025a640` |
| ZARC-Studio | `main` | `ccb43586ebf98da40e9c10fd898de2d7106e6186` (tree `36eb61f12984822014bd05a39f8bf7da74b7cf4b`) |
| ZARC-Studio | `pre-main` | `ccb43586ebf98da40e9c10fd898de2d7106e6186` |
| OAIF | `main` | `f235db18928c68dc77ad7c9b0363644cc68cb1d1` (tree `683228d048f8490a9c84339fdf7704588ca8f2c7`) |
| OAIF | `pre-main` | `f235db18928c68dc77ad7c9b0363644cc68cb1d1` |

`pre-main` moves. Re-measure before citing this register at another revision.
`revision_binding.rebinding.chain` preserves every binding this artifact has carried rather
than overwriting the last one: the initial authoring (`134ae105` / Studio `9944724d` /
OAIF `7a57eeba`, SUPERSEDED_BEFORE_SHIP), the binding this file held while it sat
uncommitted in an orphaned worktree (`121d6d8a` / Studio `75bd6feb` / OAIF `f235db18`,
SUPERSEDED_BY_REBIND_2), and the current re-binding above (CURRENT). Each chain entry
carries its own reason and reverification.


## Identity forms

This estate pins structural revisions with **both** forms, so a reader who greps for
one will conclude the other is absent. Each entry names the form its upstream register
actually uses:

- **40-hex git blob SHA-1** (`git rev-parse <rev>:<path>`) —
  `docs/oaif-review-pin.json`, `.github/zarc-studio-pin.json`,
  `docs/governance/prog-e/duplication-cross-repo-baseline.json`.
- **64-hex SHA-256 over exact bytes** —
  `docs/design/engineering-services/implementation-assessment-pin-drift.json`
  (414 records), Studio `contracts/integrity.json`.
- **Both in one register** — the assessment drift ledger also carries 14 `git-blob-sha1`
  records; `docs/oaif-review-manifest.json` and Studio `contracts/integrity.json` carry
  both per file.

The register therefore records `git_blob_sha1` and `sha256` side by side wherever both
were computable, plus `identity_form` saying which one the upstream gate consumes.

## Legs at a glance

| ID | Leg | Action | State at `7ab94793` |
| --- | --- | --- | --- |
| ZL-LEG-01 | Contract authority ZARC → OAIF replacement | NOT-STARTED | BLOCKED-ON-OWNER-ADMISSION |
| ZL-LEG-02 | `interfaces/schemas/**` → Studio `contracts/zarc-interfaces/**` | RETAIN-AND-RE-PIN | 16/16 in sync; pin base 717 commits behind |
| ZL-LEG-03 | Governance publication trio duplicated in both repos | RETAIN | byte-identical; no removal leg |
| ZL-LEG-04 | OAIF candidate manifest mirrored into ZARC | RE-PIN | in sync with its pin; pinned OAIF revision 486 behind |
| ZL-LEG-05 | `.github/zarc-studio-pin.json` | RETAIN | current within tolerance (lag 7 of 50) |
| ZL-LEG-06 | Legacy ZARC browser workspace → Studio `legacy/portal` → retired | RETAIN-FROZEN-ANCHOR | migrated upstream; ZARC holds a 40-hex anchor only |
| ZL-LEG-07 | Two parallel OAIF-facing surfaces inside ZARC | REVIEW-REQUIRED | NO-MIGRATION-DECISION-RECORDED |
| ZL-LEG-08 | Inline SPDX headers for first-party Python (LC-01-B/C) | CONTINUE | 74 of 1116 uncovered; per-file provenance outstanding |
| ZL-LEG-09 | Layout and naming convergence | CONTINUE | first increment; 30 file + 5 directory exceptions |
| ZL-LEG-10 | Inline digest sites → shared serialization helper | CONTINUE | 12 migrated, 14 deferred, ledger verified 14/14 |
| ZL-LEG-11 | Assessment evidence pin freshness | CONTINUE | 1675 drifted pins in 326 of 428 records |
| ZL-LEG-12 | Runtime `domain_compat` compatibility layer | RETAIN | four live consumers verified; removal not available |
| ZL-LEG-13 | OAIF internal codename paths → semantic names (OAIF PR #173) | MONITOR-NO-ZARC-CONSUMER-PATH | completed upstream; 0 ZARC references, 1 Studio file names 5 renamed paths |


## Recorded absences

`absent_legs` states, with the measurement that proves each, that:

- no OAIF source path is scheduled to move into ZARC;
- the target-layout directories `config`, `examples`, `tools`, `scripts`, `deploy` and
  `reports` do not exist and are not debt;
- no machine-readable revision-bound leg register existed before this artifact, though the
  prose element register merged via PR #1441 did (recorded as PARTIALLY with both
  identities, not glossed over);
- the `staged_migration` modules are a product feature under issue #896, not a
  repository migration despite the name collision;

- the dated audit-snapshot registers and the 2026-12-17 status snapshot have no
  programmatic readers and are retained historical evidence, not migration inputs;
- ZARC pins Studio revisions but never copies Studio source into its own tree.

Where the honest answer was "no such leg exists", the register says so rather than
carrying a fabricated stub row.

## Traceability rule

Every row is traceable to a file, register, workflow or documented decision in the
tree at the bound revisions, and every digest was recomputed rather than copied from
prose. `measurement` lists the commands that produced the numbers; `limitations` and
`non_claims` bound what the register does not say.

No reviewer, review date or approval disposition is recorded anywhere in this artifact.
Independent review: NOT RUN.
Three legs (`ZL-LEG-01`, `ZL-LEG-07`, `ZL-LEG-08`) need an owner or upstream admission
and are recorded as blocked with their blocking scope stated, not resolved.
Product acceptance for every leg is NOT RUN.

The re-binding that produced this revision changed measured values in three places
(`ZL-LEG-02` lag, `ZL-LEG-05` pin lag, `ZL-LEG-11` drift counters) and corrected two
figures that could not be reproduced at any revision (`ZL-LEG-11` pinned-source-path count,
`ZL-LEG-13` rename count and its Studio-reference claim). No leg `state` changed; each state
was re-derived from a fresh measurement and is stated in that leg's `evidence`. See
`limitations` and `non_claims` in the JSON for the full list, including
`build/inv-verify/verify_inventory.py`, which was NOT RUN at this binding.

## Landing note — 2026-12-18, after the register was written

The register binds itself to the tips measured at `2026-12-18T03:29:27Z`. Those tips moved once
more while the file was landing, so `landing_addendum` in the JSON records the tips at landing and
the result of re-resolving every reference. The measured bindings themselves are unchanged: this
is a landing record, not a re-measurement.

Independent re-verification performed at landing, from the checkouts named by each entry's own
`repository` field, resolving every `<revision>:<path>` with `git cat-file -e` after stripping an
optional `:<line>` suffix:

| measure | value |
| --- | --- |
| repository/revision/path references in `legs` + `absent_legs` | 71 |
| resolve exactly at the revision the entry cites | 64 |
| deliberate prose locators (measured counts, not files) | 2 |
| descriptive entries carrying no revision | 5 |
| unresolvable paths | 0 |

Two points of honesty about that number. First, the count of 64 is not 71 because two `paths`
entries name *counts* rather than files (`74 tracked *.py files without an inline SPDX identifier:
63 under src/, 8 under tests/, 3 under simulation/` and `docs/standards/naming-exceptions.json
entries: 30 file exceptions and 5 directory exceptions`) and five carry no revision at all; they are
recorded in the addendum as they are, not rewritten to look resolvable. A strict machine consumer
should therefore treat `paths` as a mixed locator list, per `reading_rule`. Second, the earlier
claim in this file that `build/inv-verify/verify_inventory.py` was NOT RUN at this binding remains
true — that script was scratch and is not committed, so the table above is the landed evidence, and
it was produced by the resolution rule quoted, not by the uncommitted script.

`zarc-labs/ZARC#1269` is **not** discharged by this artifact: three legs (`ZL-LEG-01`, `ZL-LEG-07`,
`ZL-LEG-08`) remain blocked on owner or upstream admission with their blocking scope stated.
Independent review: NOT RUN. Product acceptance: NOT RUN.

Provenance: DELEGATED_AGENT_EXECUTED_2026-12-18
