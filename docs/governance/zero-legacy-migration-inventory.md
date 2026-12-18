<!-- SPDX-License-Identifier: Apache-2.0 -->
# Zero-legacy structural migration inventory — issue #1269 item 1

Machine-readable register:
[`zero-legacy-migration-inventory.json`](zero-legacy-migration-inventory.json)
(`zarc.zero-legacy-migration-inventory/1`).

This is the single revision-bound inventory that
[#1269](https://github.com/zarc-labs/ZARC/issues/1269) checklist item 1 asks for: one
artifact enumerating every structural migration leg across OAIF, ZARC and ZARC-Studio
that the zero-legacy programme depends on, with what moves, from which path to which
path, which revision pins it, which consumers read it, and its measured state.

It supersedes the "what remains" item 1 of
[`structural-migration-status-2026-12-17.md`](structural-migration-status-2026-12-17.md),
which recorded that no such artifact existed and bound revisions that are no longer
tips. That document stays in place as a historical coordination snapshot; this register
is the live inventory.

## Bound revisions

Measured 2026-12-18. Everything in the register is relative to these identities.

| Repository | Branch | Revision |
| --- | --- | --- |
| ZARC | `pre-main` | `134ae105325d432545dbdd5f5884aa5241f3f5e3` (tree `863fa3a9c95d13cb788a2b0c7b973dc1e73204bd`) |
| ZARC | `main` | `307f1d9af86d2bb77c12e7ed5a9bfc307c0db526` |
| ZARC-Studio | `main` | `9944724da405417140c670660f76036323dab529` |
| ZARC-Studio | `pre-main` | `4ab89ff99c3631ab96e3a42c150140a4026e8ca6` |
| OAIF | `main` | `7a57eeba6c6312cb84aad91c6ae1757366a470ff` |
| OAIF | `pre-main` | `bee693129c54d84ba9140efe381c6f9d175033f7` |

`pre-main` moves. Re-measure before citing this register at another revision.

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

| ID | Leg | Action | State at `134ae105` |
| --- | --- | --- | --- |
| ZL-LEG-01 | Contract authority ZARC → OAIF replacement | NOT-STARTED | BLOCKED-ON-OWNER-ADMISSION |
| ZL-LEG-02 | `interfaces/schemas/**` → Studio `contracts/zarc-interfaces/**` | RETAIN-AND-RE-PIN | 16/16 in sync; pin base 697 commits behind |
| ZL-LEG-03 | Governance publication trio duplicated in both repos | RETAIN | byte-identical; no removal leg |
| ZL-LEG-04 | OAIF candidate manifest mirrored into ZARC | RE-PIN | in sync with its pin; pinned OAIF revision 468 behind |
| ZL-LEG-05 | `.github/zarc-studio-pin.json` | RETAIN | current (lag 0 of tolerance 50) |
| ZL-LEG-06 | Legacy ZARC browser workspace → Studio `legacy/portal` → retired | RETAIN-FROZEN-ANCHOR | migrated upstream; ZARC holds a 40-hex anchor only |
| ZL-LEG-07 | Two parallel OAIF-facing surfaces inside ZARC | REVIEW-REQUIRED | NO-MIGRATION-DECISION-RECORDED |
| ZL-LEG-08 | Inline SPDX headers for first-party Python (LC-01-B/C) | CONTINUE | 74 of 1116 uncovered; per-file provenance outstanding |
| ZL-LEG-09 | Layout and naming convergence | CONTINUE | first increment; 30 file + 5 directory exceptions |
| ZL-LEG-10 | Inline digest sites → shared serialization helper | CONTINUE | 12 migrated, 14 deferred, ledger verified 14/14 |
| ZL-LEG-11 | Assessment evidence pin freshness | CONTINUE | 1626 drifted pins in 324 of 428 records |
| ZL-LEG-12 | Runtime `domain_compat` compatibility layer | RETAIN | four live consumers verified; removal not available |

## Recorded absences

`absent_legs` states, with the measurement that proves each, that:

- no OAIF source path is scheduled to move into ZARC;
- the target-layout directories `config`, `examples`, `tools`, `scripts`, `deploy` and
  `reports` do not exist and are not debt;
- no single revision-bound migration inventory existed before this register;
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
Three legs (`ZL-LEG-01`, `ZL-LEG-07`, `ZL-LEG-08`) need an owner or upstream admission
and are recorded as blocked with their blocking scope stated, not resolved.
Product acceptance for every leg is NOT RUN.
