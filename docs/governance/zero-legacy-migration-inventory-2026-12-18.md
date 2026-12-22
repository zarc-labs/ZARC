<!-- SPDX-License-Identifier: Apache-2.0 -->
# Coordinated zero-legacy migration inventory — issue #1269 checklist item 1 (2026-12-18)

Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-18`.

This is the authoritative revision-bound **element/owner-disposition** inventory for
[#1269](https://github.com/zarc-labs/ZARC/issues/1269) checklist item 1, spanning
zarc-labs/OAIF, zarc-labs/ZARC and zarc-labs/ZARC-Studio: the 13 legacy-structural
elements and their owner dispositions recorded below are the view of record. When this
document was authored the sentence read "the single revision-bound migration inventory";
that unscoped claim is superseded — the leg/path/identity view of item 1 is the
machine-readable register
[`zero-legacy-migration-inventory.json`](zero-legacy-migration-inventory.json), whose
index [`zero-legacy-migration-inventory.md`](zero-legacy-migration-inventory.md) carries
the single authoritative reconciliation of the two views ("Authority and
reconciliation"). Neither view supersedes the other. It extends
[`docs/governance/structural-migration-status-2026-12-17.md`](structural-migration-status-2026-12-17.md),
which records (item "What remains for #1269 acceptance", point 1) that no such single
artifact existed at the revisions inspected there. A full-tree search for
`migration inventory`, `zero-legacy` and `legacy structural` across all three
repositories at the revisions bound below found no competing inventory: the only hits
were this repository's master task register rows, the 2026-12-17 status snapshot named
above, issue titles, and a Studio audit snapshot that merely records issue #1269's title.
That search result is retained as the record of its moment; the machine-readable leg
register postdates it. The status snapshot remains the coordination point it claims to
be.

**Scope boundary:** #1269 item 3 (the actual OAIF authority/consumer cutover) is hard-gated
on OAIF #16 (normative admission, OPEN) and OAIF #60 (shared release consumption and
cross-repository cutover, OPEN). This inventory performs no cutover and promotes no DRAFT
contract. No reviewer, approver or review_date is recorded; product acceptance remains
NOT RUN.

## Bound revisions (all verified on the remote, 2026-12-18)

Verification method per SHA: `gh api repos/zarc-labs/<repo>/commits/<sha>` returned the
same SHA (HTTP 200), and `git rev-parse origin/main origin/pre-main` in each local clone
matched. A SHA that exists on no remote is never cited here.

| Repository | Bound SHA | Branch state at binding |
| --- | --- | --- |
| zarc-labs/ZARC | `2eb68bfb2e12ce7890c8d2c401d35dc739f3e151` | `origin/main` at binding; `origin/pre-main` has since advanced to `df9745a8ca1e1eecaf4ff8911652d64faff45f05` with two Dependabot action-version merges (#1426, #1427), neither touching any element below |
| zarc-labs/ZARC-Studio | `9944724da405417140c670660f76036323dab529` | `origin/main` == `origin/pre-main` |
| zarc-labs/OAIF | `0ca442da3ea61d6a2673d86fd63c2f3dbef164bb` | `origin/main` == `origin/pre-main` |

The cross-repository duplication surface referenced below is additionally bound to the
reviewed Studio pin `41e472837b1c8a1ef99c171ccc27e155fd959c28`
(`.github/zarc-studio-pin.json`, recorded in
[`prog-e/duplication-cross-repo-baseline.json`](prog-e/duplication-cross-repo-baseline.json)
at ZARC `3d2b7269ebe3da4ff17d90ca7436db63aba3788b`); that pin lags Studio main by 36
commits at binding time, within `max_commits_behind_main: 50`.

## Legacy-structural elements

Owner status: DEFINED means a single authoritative owner is already recorded in an existing
register or issue and is restated here; OWNER-DECISION-REQUIRED means the question is
recorded below and deliberately not decided.

### ZARC (bound `2eb68bfb`)

| ID | Legacy-structural element | Action | Owner status | Responsible issue/PR |
| --- | --- | --- | --- | --- |
| ZL-Z1 | DRAFT-based OAIF consumer integration: `src/engineering/simulation/oaif_review.py`, `oaif_host_review.py`, `oaif_collection_review.py`; 12 `*oaif*` modules under `src/engineering/tooling/verification/` (`check_oaif_consumer_review.py`, `check_oaif_governed_history.py`, `check_oaif_numeric.py`, `check_oaif_provider_graph.mjs`, `check_oaif_provider_mapping.mjs`, `oaif_compatibility_campaign.c`, `oaif_governed_history.py`, `oaif_provider_graph.mjs`, `oaif_provider_graph_native.py`, `oaif_provider_graph_probe.c`, `oaif_provider_mapping.mjs`, `oaif_provider_mapping_probe.c`); 3 `tests/simulation/test_oaif_*.py`; pins `docs/oaif-review-manifest.json`, `docs/oaif-review-pin.json` | HOLD: retain as-is; do not promote to normative status until OAIF #16 and #60 land. Cutover is #1269 item 3 and is out of scope here. Compatibility obligation: consumer records keep `normative_admission: false`; the review pins stay bound to DRAFT contracts. Consumers: the ZARC offline review gate selection and verification tooling. | DEFINED — ZARC engineering | ZARC #1231 (OPEN); OAIF #16, #60 (both OPEN) |
| ZL-Z2 | 63 `src/**/*.py` files without an inline SPDX header (measured at `343a7e5b`; appendix of [`license-aggregate-disposition-2026-12-17.md`](license-aggregate-disposition-2026-12-17.md)); queued under LC-01-B/C provenance screening | Complete the header migration for the remaining files under the LC-01 dispositions; the MIT aggregate remains the intentional dual-posture fallback until cleared. | DEFINED — ZARC maintainers | LC-01 queue; issue #1370 dual-posture disposition |
| ZL-Z3 | Naming exception register [`docs/standards/naming-exceptions.json`](../standards/naming-exceptions.json): 30 file and 5 directory retained-exception paths | Retain as reviewed exceptions; re-review every entry at each migration increment. These are sanctioned deviations, not defects. | DEFINED — repository maintainers, as recorded per entry in the register | naming checker (`test_repository_naming.py`) |
| ZL-Z4 | Current physical layout versus the target layout: [`docs/standards/naming-conventions.md`](../standards/naming-conventions.md) states "The current layout does not yet match the target" | Continue migration in reviewed increments, keeping callers, imports, build paths, links, tests, generated output and CI coherent; do not create competing hierarchies. No new register (per #1269 item 2 reuse instruction). | DEFINED — ZARC engineering | naming-conventions.md status line |
| ZL-Z5 | Byte-identical duplicate vehicle profile `simulation/virtual-lab/target-boot/vehicle-profile.json` | RESOLVED — removed at `e79abc02` via merged PR #1218 ("Reuse canonical P01 vehicle profile in target boot campaign"); the single profile of record is `simulation/virtual-lab/models/vehicle-plant/p01-profile.json`. Recorded here so the inventory reflects the true state; no action. | DEFINED — ZARC simulation | PR #1218 (MERGED) |

### ZARC-Studio (bound `9944724d`)

| ID | Legacy-structural element | Action | Owner status | Responsible issue/PR |
| --- | --- | --- | --- | --- |
| ZL-S1 | Parallel requirements-quality analyzers: `tools/requirements_quality.py` (Studio) versus `src/engineering/tooling/verification/requirements_quality.py` (ZARC), differing input/output contracts | Retain both per the #1208 audit baseline ("preserve their differing input/output contracts and licensing obligations"), but the #1208 addendum language strategy directs consolidating Python engineering libraries under the ZARC engineering engine. **OWNER-DECISION-REQUIRED (ODR-1): which instruction controls — keep the two analyzers as sanctioned parallel implementations, or consolidate under ZARC and keep Studio's as a thin adapter?** Not decided here. Consumers: each repository's own quality gates only; no cross-repository import exists. | OWNER-DECISION-REQUIRED | ZARC #1208 (WP03); registry entry CMP-X05 |
| ZL-S2 | Integrity-pinned vendored contract copies `contracts/zarc-interfaces/**` with `contracts/integrity.json`, `contract-package.mjs`, `schema-subset.mjs` | Retain: sanctioned, drift-controlled vendoring of the 16 ZARC contract files (see [`prog-e/e01-contract-authority.md`](prog-e/e01-contract-authority.md)). Refresh pins only through the ZARC contract publication process; clean-clone/offline operation must be preserved. | DEFINED — ZARC-Studio (consumer side); ZARC (authoring side) | #1208 WP02/WP03; ZARC #1231 |
| ZL-S3 | Bridge/IPC stack `runtime/bridge.py`, `runtime/bridge.mjs`, `desktop/ipc.mjs`, `core/contracts.mjs`: independent validation versus negotiation responsibilities per #1208 finding 2 | Retain distinct responsibilities; unify protocol definitions, ranges, enumerations, serialization, error semantics and shared test vectors only through #1208 CON-07 after the overlap inspection. No consolidation on line counts alone. | DEFINED — ZARC-Studio | ZARC #1208 CON-07 |
| ZL-S4 | Studio naming, architecture and quality audits incomplete: Studio #463, #467, #469 all OPEN at the bound revision | Complete before any Studio-side final structural disposition; this inventory records the open audits as the Studio structural-closure gate. | DEFINED — ZARC-Studio | Studio #463, #467, #469 |

### OAIF (bound `0ca442da`)

| ID | Legacy-structural element | Action | Owner status | Responsible issue/PR |
| --- | --- | --- | --- | --- |
| ZL-O1 | OAIF full-tree per-file classification not performed: no RETAIN/REFACTOR/RENAME/RELOCATE/CONSOLIDATE/REPLACE/COMPLETE/REMOVE/GENERATED/CONTROLLED EVIDENCE disposition exists for OAIF tracked files | HOLD: the OAIF element-level inventory cannot be finalized until OAIF #24 runs its full-tree classification. This inventory records only OAIF structural elements derivable from open issues and direct tree inspection; it does not claim completeness for OAIF. | DEFINED — OAIF maintainers | OAIF #24 (OPEN) |
| ZL-O2 | All 20 OAIF specification documents are DRAFT (`specifications/draft-*.md`; 21 tracked entries including `README.md`) | Retain DRAFT status until the OAIF #16 admission decision; consumers must not treat them as normative (paired obligation with ZL-Z1). Compatibility: no unapproved external breaking changes. | DEFINED — OAIF | OAIF #16 (OPEN) |
| ZL-O3 | `candidates/0.1.0-candidate.1` and `research/` trees sit in the OAIF production root | **OWNER-DECISION-REQUIRED (ODR-2): should `candidates/` and `research/` remain in the OAIF production tree as controlled records, or be relocated/excluded when #24 closure lands, per #1269 item 5 ("No archival dumping grounds in production trees")?** Not decided here. | OWNER-DECISION-REQUIRED | OAIF #24, #25; ZARC #1269 item 5 |

### Cross-repository

| ID | Legacy-structural element | Action | Owner status | Responsible issue/PR |
| --- | --- | --- | --- | --- |
| ZL-X1 | 46 cross-repository exact-blob groups (governance records and the vendored contract package) accounted in [`prog-e/duplication-cross-repo-baseline.json`](prog-e/duplication-cross-repo-baseline.json); single-source hosting for the governance-record copies is not yet assigned | The coordinated migration must assign a canonical hosting repository for each identical record group; this is tracked as OWNER-DECISION-REQUIRED (companion registry entry CMP-X22, question ODR-R1) under #1208 WP02 and is not decided here. The baseline gate stays green meanwhile; no baseline entry is modified. | OWNER-DECISION-REQUIRED | ZARC #1208 (WP02); registry CMP-X22 |

## Counts and open decisions

- Legacy-structural elements enumerated: **13** (5 ZARC, 4 ZARC-Studio, 3 OAIF, 1 cross-repository), of which 1 (ZL-Z5) is already resolved and 2 (ZL-Z1, ZL-O1/ZL-O2) are gated on OAIF admissions.
- Rows flagged OWNER-DECISION-REQUIRED: **3** (ZL-S1, ZL-O3, ZL-X1). Decisions originating in this inventory: **2** — ODR-1 (ZL-S1, analyzer consolidation) and ODR-2 (ZL-O3, OAIF `candidates/`+`research/` production-tree placement). ZL-X1's decision is registered once in the #1208 companion registry (CMP-X22) and is not double-counted.
- Item 3 (cutover) is not attempted: gated on OAIF #16 and #60, both OPEN at binding time.

No historical tags, approved SRS 3.0.0 records, signed approvals or verification records
were modified. Independent recheck of final trees remains a later #1269 acceptance step
after the gated items land.