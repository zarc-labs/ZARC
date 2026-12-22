# E01 — Shared contract authority (transition preparation)

Programme E track E01. Plan §7.1 (Wave 1 — integration preparation).
Repository: ZARC, branch `prog-e/e01-contract-authority`, base `8101c5bd`.

**Status: ZARC contract authority is NOT retired.** This document prepares
the OAIF transition only. The transition is governed by ZARC issue #1231
coordinated through issue #1219; the OAIF-side replacement is Programme D
scope and is referenced here, never duplicated. Until OAIF's approved
replacement exists AND both consumers (ZARC, ZARC-Studio) have established
compatibility against it, ZARC `interfaces/schemas/**` remains the single
published contract authority.

**Candidate identity correction (2026-12-19).** The OAIF candidate ZARC
refers to in §1 and in its public claim boundaries is **OAIF 2.0.0**, frozen
at `932cdee7d47ff94adbf844ca27daca90bb932a30`. That candidate is
**review-only and not authorized for consumer use**: OAIF's own
`governance/release-gates.json` records `normative_admission NOT_APPROVED`,
`release_authorization NOT_GRANTED` and `consumer_cutover NOT_AUTHORIZED`,
and `governance/design-freeze.md` states verbatim that *"Consumer use in
ZARC or other projects is not authorized by this freeze."* The earlier
`0.1.0-candidate.1` tree that this document's wave referenced no longer
exists at that revision. None of this changes the conclusion above: ZARC
contract authority is **NOT retired**. Renaming which candidate is being
looked at is not an admission of it. See §8 for the measured detail and
[`../oaif-2.0.0-consumer-fail-open-2026-12-19.md`](../oaif-2.0.0-consumer-fail-open-2026-12-19.md)
for why ZARC has not in fact exercised its consumer surface against 2.0.0.

## 1. Contract ownership map

| Artifact | Owner / authority | Location | Role |
|---|---|---|---|
| 16 published contract files | ZARC (source of truth) | `interfaces/schemas/**` | Authoritative published package; every change is deliberate and gate-recorded |
| Coverage manifest | ZARC | `interfaces/schemas/coverage-manifest.json` | Machine-readable coverage statement; every file carries exactly one status; unrecorded changes are refused |
| Schema registry | ZARC | `interfaces/schemas/local-engineering/registry.json` | Current versions and supported majors per record schema |
| Vendored copies (16) | ZARC-Studio (consumer, read-only mirror) | `contracts/zarc-interfaces/**` (sibling repo) | Byte-identical vendored copies; Studio never edits them |
| Integrity pins | ZARC-Studio (consumer gate) | `contracts/integrity.json` | Byte pins (git blob SHA-1 + SHA-256) over the vendored bytes; `contracts/contract-package.mjs` recomputes and refuses mismatch |
| Dialect validator | ZARC-Studio (consumer) | `contracts/schema-subset.mjs` | Mirrors the keyword subset and semantics of ZARC `src/engineering/local_exchange/json_schema.py` so both repositories apply one dialect |
| Provider bridge protocol | ZARC (published), Studio runtime (consumer) | `interfaces/schemas/studio-bridge/provider-protocol.json` | Local Studio bridge provider discovery and session requests; not a transport, security or product acceptance claim |
| OAIF replacement contract | Programme D (OAIF) — candidate exists, NOT approved | OAIF repository, `specification/` + `schemas/` at 2.0.0 | Review-only candidate as of 2026-12-19; not an authority. Must be approved and proven compatible with both consumers before any transfer |

Ownership rule: a contract change is authored in ZARC only. Studio consumes
via the vendor + integrity-pin refresh described in §4. No consumer may
fork, patch, or locally reinterpret a shared contract file.

## 2. Version identities (as published at base 8101c5bd / Studio e09625b)

| File | Identity |
|---|---|
| `local-engineering/registry.json` | `zarc.schema-registry/1.0.0`, `api_version: 1.0.0` |
| 12 record schemas (`workspace`, `needs`, `inventory`, `requirements`, `design`, `verification`, `evidence`, `permissions`, `change-request`, `conformance`, `exchange-package`, `case`) | `$id: zarc.<type>/1.0.0`, `current: 1.0.0`, `supported_major: [1]` |
| `coverage-manifest.json` | `zarc.interface-coverage-manifest/1.0.0`, package basis commit `923972b09ee1bc4521e9ac8781caed6195a28d1b`, 16 published files |
| `engineering-exchange/delivery.json` | JSON Schema, title "Synthetic one-to-many delivery version 1"; `$defs`: observation, observation_envelope, check, recipient, recipient_envelope |
| `studio-bridge/provider-protocol.json` | `zarc.studio-provider-bridge-protocol/1`, `protocol_version: 1.0.0`, supported range 1.0.0–1.0.0, compatibility `exact_major_within_supported_range` |
| Studio `contracts/integrity.json` | `zarc.studio-contract-integrity/1.0.0`, source repo `zarc-labs/ZARC`, source commit `65268916e223012287b5a90c1415287ffe0bb6be`; pin identities: git blob SHA-1 (same identity ZARC governance pins use) + SHA-256 over exact bytes |

The 16-file byte-parity between ZARC `interfaces/schemas/**` and Studio
`contracts/zarc-interfaces/**` is verified at base and is asserted by
`tests/test_e01_contract_parity.py` (E01), which discovers the parity set
programmatically and fails with exact paths on any drift. The sibling Studio
root resolves from env `ZARC_STUDIO_ROOT` (default: the first existing
candidate among `../ZARC-Studio` and `../../ZARC-Studio` relative to the
repository root); if no candidate resolves the test SKIPs
with an explicit reason and never silently passes.

## 3. Compatibility rules

1. **Byte identity is the current parity rule.** All 16 shared files must be
   byte-identical across the two repositories; there is no tolerated
   "equivalent but reflowed" state.
2. **Major-version discipline.** Every record schema declares
   `supported_major: [1]`; a consumer may only accept majors it declares.
   The provider bridge protocol is `exact_major_within_supported_range`.
3. **One dialect.** Studio validates with `contracts/schema-subset.mjs`,
   which must mirror ZARC `src/engineering/local_exchange/json_schema.py`
   keyword subset and semantics; a dialect divergence is a compatibility
   break even when bytes match.
4. **Fail-closed gates.** Studio `contract-package.mjs` refuses any vendored
   file whose recomputed digest mismatches `contracts/integrity.json`;
   ZARC's coverage manifest refuses unrecorded package changes.
5. **Change control.** A contract change requires: ZARC authorship, coverage
   manifest update (status, bytes, git_blob, sha256), and a coordinated
   Studio refresh (§4). Consumers never change shared files in place.
6. **OAIF compatibility precondition.** OAIF's replacement contract does not
   acquire authority until (a) Programme D lands an approved replacement and
   (b) both ZARC and ZARC-Studio establish and record compatibility against
   it. Until then ZARC authority stands (issue #1231 via #1219).

## 4. Consumer migration sequence (ZARC → Studio refresh)

Per the coverage manifest `consumption_mechanism.refresh`, the sanctioned
refresh path is:

1. ZARC publishes a new contract revision; the coverage manifest records the
   new package basis (`package_commit`) and per-file bytes/blob/sha256.
2. Studio copies all package files from an exact published ZARC revision
   whose non-manifest blob pins match that basis.
3. Studio records the actual published revision and manifest digest
   separately from the schema basis in `contracts/integrity.json` pins.
4. Studio verifies offline against both the manifest and the pins
   (`npm test` contract gates); no Studio network fetch is required.
5. Both repositories run their parity gates; the E01 parity test
   (`tests/test_e01_contract_parity.py`, run with `PYTHONPATH=src`) must
   report 16/16 byte-identical before the refresh is considered complete.

For the future OAIF transition, the same sequence applies with the roles
re-mapped only AFTER the §3 rule-6 precondition holds: OAIF replacement
approved → ZARC compatibility established and recorded → Studio
compatibility established and recorded → ownership map updated in this
document under issue #1231/#1219 coordination.

## 5. Rollback plan

- **Contract drift discovered after a refresh:** Studio's integrity gate is
  fail-closed — restore the previous vendored revision (the prior
  `integrity.json` pins identify it exactly) and re-run the gates. ZARC's
  authority is unretired, so rollback never requires re-authoring a
  replacement; it reverts to the last published revision both consumers
  proved compatible with.
- **Bad ZARC publication:** revert the ZARC package change (revert commit or
  re-publish the prior `package_commit` basis); the coverage manifest makes
  the basis explicit and auditable.
- **OAIF transition rollback:** because ZARC authority is NOT retired, any
  OAIF transition failure rolls back to the state documented above — ZARC
  remains the authority and both consumers continue on the current
  16-file parity set. No consumer is left without a contract source.
- **Evidence:** every rollback target is identified by immutable git blob
  pins and SHA-256 digests recorded in the coverage manifest and Studio
  integrity pins, so a rollback is verifiable, not assumed.

## 6. PENDING / NOT RUN

- OAIF replacement contract: PENDING — Programme D scope, no approved
  replacement at base; referenced, never duplicated here.
- Integrated three-way (ZARC + Studio + OAIF) execution: NOT RUN — missing
  dependency: merged B/C/D increments and the approved OAIF replacement
  (issue #1231 via #1219).
- Emulator/browser/hardware-dependent contract checks: NOT RUN — none
  applicable to byte-parity verification.
- ZARC consumer execution against the OAIF 2.0.0 candidate: NOT RUN — and
  not merely unexecuted by choice; the consumer surface silently skips
  against a 2.0.0 checkout (§8). The `PENDING` status of the replacement
  contract above is unchanged by the candidate's existence.

## 7. Integration items

- B-track PR #1356 (B02) surrounds the same 16 files with native contract
  gates; E01 treats them strictly read-only and adds no edits to them.
- Studio-side refresh tooling and pin updates live in the Studio repository
  (sibling, read-only for this track) — any change there is a Studio-track
  or C-track integration item.
- The E01 parity test requires the sibling checkout at test time; CI
  integration (if desired) is an owner decision — a workflow change would
  touch `.github/workflows/**`, which is forbidden for this track.

## 8. OAIF 2.0.0 candidate as actually consumed (measured 2026-12-19)

Added 2026-12-19. Provenance `DELEGATED_AGENT_EXECUTED_2026-12-19`; no
reviewer, approver or review date is recorded here, none was supplied. This
section records identity and non-authorization. It transfers no authority
and retires nothing.

### 8.1 Identity

| Item | Measured value |
|---|---|
| Frozen reference commit | `932cdee7d47ff94adbf844ca27daca90bb932a30` (== OAIF `origin/main`) |
| Candidate version | `2.0.0` |
| Candidate status | `FROZEN_REVIEW_CANDIDATE` |
| Tree at that commit | `specification/` 10, `schemas/` 13, `tests/` 19, `bindings/` 2, `examples/` 41, `oaif/` 13, `governance/` 5 — 114 tracked files |
| Trees no longer present | `candidates/`, `specifications/`, `conformance/`, `test-vectors/`, `registry/` — 0 entries each |
| Consumer authorization | **NOT_AUTHORIZED** |

Version identities stay distinct and are not interchangeable: ZARC software
`1.0.0`, ZARC requirements `3.0.0`, OAIF candidate `2.0.0`, and ZARC-Studio's
own version. Nothing in this section bumps any of them.

### 8.2 Gate state, verbatim from OAIF `governance/release-gates.json`

`owner_design_direction RECORDED` · `normative_admission NOT_APPROVED` ·
`rights_clearance NOT_RECORDED` · `independent_review NOT_RUN` ·
`independent_implementations NOT_RUN` · `external_binding_qualification
NOT_RUN` · `hardware_and_runtime_qualification NOT_RUN` ·
`production_qualification NOT_RUN` · `release_authorization NOT_GRANTED` ·
`consumer_cutover NOT_AUTHORIZED` · `binding_reference_slice_campaign
LOCAL_PASS` · `global_binding_completion BLOCKED` · `design_baseline_freeze
OWNER_DIRECTED_CANDIDATE_FREEZE`.

`LOCAL_PASS` on the binding slice campaign is a local result at OAIF, not a
ZARC qualification. `governance/baseline-2.0.0.json` reports
`planned_not_tested 55` against `fully_qualified 0`, so nothing in the
candidate's own numbers supports a compatibility or qualification claim.

### 8.3 What this means for the §3 rule-6 precondition

Rule 6 requires an approved replacement plus recorded compatibility from
both consumers before OAIF acquires any authority. Against 2.0.0 the first
condition is unmet (`normative_admission NOT_APPROVED`) and the second has
never been evaluated (`consumer_cutover NOT_AUTHORIZED`; ZARC's own consumer
suite skips — see the fail-open record). The precondition therefore does not
hold, and §1, §4 and §5 stand unchanged: ZARC `interfaces/schemas/**` is
still the single published contract authority.

### 8.4 The consumer surface does not currently exercise 2.0.0

`src/engineering/integration/oaif_consumer/contracts.py:107` requires both
`schemas/` and `specifications/` (plural). 2.0.0 ships `specification/`
(singular), so the gate classifies a healthy 2.0.0 checkout as `incomplete`,
`resolve_oaif_root()` returns `None`, and
`tests/test_e02_oaif_contract_surface.py` reports `OK (skipped=12)` over all
12 of its tests. A green result here means the comparison did not run. This
is tracked as a fail-open condition requiring code-owner correction, not as
an E01 finding to be closed by documentation.
