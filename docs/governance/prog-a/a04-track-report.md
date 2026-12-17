# A04 track report — Consolidated CI foundation and evidence integrity (cross-repo)

Programme A, track A04. This surface was recorded retroactively on 2026-12-17
(TR-23 DOC/GOV gap closure; TR-20 finding: Programme A tracks A01–A07 had no
`docs/governance/prog-a/` surface).

## 1. Status: executed in sibling repositories (merged); no ZARC-side deliverable

December 2026 Programme A PRs carrying track ID A04 (verified via `gh`,
2026-12-17):

| Repository | PR | Title | Merged | Merge commit |
|---|---|---|---|---|
| zarc-labs/ZARC-Studio | **#631** | Programme A (A04/A05): repair consolidated CI foundation | 2026-12-16T10:54:52Z | `e09625be` |
| zarc-labs/OAIF | **#126** | Programme A (A04/A05): restore OAIF evidence integrity | 2026-12-16T10:54:56Z | `8b700b63` |

**No ZARC-repository PR carries A04**, and no A04 deliverable was committed
to ZARC by this track. The delivering artifacts are in the two sibling
repositories; the canonical PR bodies and gate transcripts live there. This
ZARC-side record is an honest pointer, not a duplicate report.

Note on a task-brief discrepancy, recorded for the audit trail: an early
working note described PRs #631 and #126 as ZARC PRs merged via integration
PR #1363. Verification shows they are ZARC-Studio and OAIF PRs, merged
independently of ZARC #1363 (which merged 2026-12-16T15:01:45Z as `96cd55d2`
and consolidated ZARC #1343–#1362 only).

## 2. What the merged PRs delivered (per their PR bodies, in-repo in the sibling repositories)

- **Studio #631**: repaired three failing consolidated-CI guard tests on
  Studio main `592af34` (stale `docs/architecture-boundaries.md`
  publication; a `pull_request`-trigger policy desync between the
  consolidation guard and workflows `verify.yml`/`lab-browser.yml`; a stale
  source-trace successor expectation). Policy choice recorded: the PR
  triggers from PR #630 are the intended later policy; guards were
  reconciled, nothing reverted or weakened. Gates recorded in the PR body:
  `npm test` 1,173 tests / 1,138 pass / 0 fail / 35 skipped; all python
  gates (`register.py`, `features.py`, `tasks.py`, `architecture.py`,
  `reuse-catalog.py`, `baseline.py`, `verify.py`, `source_quality.py`) and
  the licence check exit 0.
- **OAIF #126**: restored the OAIF consolidated-evidence suite from
  2 failures + 2 errors to 251/252 pass at `4f92357` by classifying two
  unclassified governance paths in `governance/local-tree-disposition.json`
  and recording a reviewed successor pin for
  `governance/specification-governance.md`. The single remaining error
  (`test_installed_native_consumers`) is environmental (no `cc` on the
  Windows host) and was reported, not fixed. Conformance vectors re-run:
  38 + 17 passed.

## 3. Historical prior work under the same gate identity (removed)

An earlier wave added "A04 codec reviewer handoff" material to ZARC on
2026-12-03 (commits `f0e2cb71`, `79f4dcab`, `ddacc634`, `4e299ed6`:
`tools/aspice_codec_handoff.py`, `docs/aspice-codec-reviewer-handoff.md`,
`tests/test_aspice_codec_handoff.py`, a workflow file). That material was
removed from the tree by the clean-tree reset `d33a477e` and is absent at
current HEAD. It is recorded here as history only and is **not** claimed as
a current deliverable of the December Programme A execution.

## 4. Remaining / owner-pending

- The A04 gate in the `architecture-v1.0.0` release record — "Actual
  runnable/interrupt/callback inventory, supported timing analysis,
  approved workload and nonblocking owner behavior in the application" —
  remains **BLOCKED** (observed via `gh release view`, 2026-12-17). The
  merged PRs above repaired CI/evidence foundations; they did not close the
  gate's timing-analysis and workload-approval criteria.
- Timing-analysis and approved-workload items remain owner-pending.

## 5. Honesty statement

Merged status, timestamps and merge commits are verified facts. Gate totals
in section 2 are quoted from the merged PR bodies in the sibling
repositories; they were not re-executed here. No ZARC-side A04 test, gate or
acceptance is claimed.