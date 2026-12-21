# OAIF 2.0.0 consumer migration decision

Provenance: `DELEGATED_AGENT_MIGRATION_2026-12-19`. Agent-authored; this record is not an
independent human review and does not become one by being committed or merged. No reviewer,
approver or review date is recorded here; none was supplied.

## 1. Scope and honest bottom line

OAIF cut a 2.0.0 clean sheet. The prior baseline `0.1.0-candidate.1` tree was retired upstream and
no compatibility shim is admitted. This record decides how ZARC and ZARC-Studio move onto the 2.0.0
review candidate.

The measured conclusion is narrower and more uncomfortable than "repoint the pins": **neither
consumer has ever consumed OAIF content.** What exists is revision identities quoted as strings, a
pin whose upstream anchor is a local file, and a runtime dependency on whatever happened to be
checked out next door. Moving to 2.0.0 therefore cannot be a find-and-replace of a SHA. It is the
first time an actual consumption path exists.

Consumer cutover remains **NOT AUTHORIZED** upstream. Nothing in this record grants it. Activated
paths are isolated development and integration candidates, not production authority, and no
existing ZARC product surface is retired by them.

## 2. Measured defects

Each item was measured at ZARC pre-main `708d5788` / Studio `539d1196` / OAIF `origin/main`.

**D1 — the pinned revision is never resolved.** `candidate_commit` appears in no file under `src/`
of ZARC (grep over `src/` for `candidate_commit` returns nothing). The only consumer of the pin is
`tests/test_interfaces_schema_package.py:80-101`, named `..._matches_local_delivery_bytes`, which
asserts the pin's schema id, a `^[0-9a-f]{40}$` regex on the commit, and git-blob equality of
**ZARC's own** `docs/oaif-review-manifest.json`. The shape of the identifier is checked; the
identifier is never used. A pin to a nonexistent commit would pass.

**D2 — `manifest_git_blob` attests the wrong repository.** The field sits beside
`candidate_repository: "zarc-labs/OAIF"` and `manifest_path:
"candidates/0.1.0-candidate.1/manifest.json"`, so it reads as an upstream anchor. It is not.

| repo | `manifest_git_blob` in pin | resolves to | OAIF's actual blob at path@`9040bd3f` |
|---|---|---|---|
| ZARC | `65bb2960d48e5007ce56d38935f23841f5069805` | ZARC `docs/oaif-review-manifest.json` | `1d8ac911d37173dacdb1122472ed6b91315c8fb4` |
| Studio | `d55400c13be632b4713f985f02fae5a9f3c9a4c2` | Studio `docs/oaif-review-manifest.json` | same `1d8ac911…` |

Verified by `git cat-file -t`: `d55400c1…` is absent from the OAIF object DB and is a blob in the
Studio DB; `1d8ac911…` is a blob in OAIF and is referenced by neither pin. It is recorded in a
non-gated audit snapshot (`docs/governance/audit-snapshots/2026-12-16-oaif-pin-parity-review.json:11`
as `candidate_manifest_blob`), so upstream parity was once reviewed and never wired into the gate.
The field is self-consistent, not fabricated — but it is a local-copy attestation carrying an
upstream-looking name, and it means **no digest anywhere links either consumer to upstream
content**. Positive control for the absent-object method: `git cat-file -t 1d8ac911…` → `blob`.

**D3 — contract authority is a mutable sibling directory.**
`src/engineering/integration/oaif_consumer/contracts.py:27,30,112-159` default to `../../OAIF` then
`../OAIF`, and `consumer.py:8` documents that "when the sibling checkout is absent the consumer
degrades". Resolution order is environment, then whichever candidate directory exists. The bytes a
gate validates are therefore a function of local filesystem layout, and absence degrades rather than
failing.

**D4 — the 0.1.0 tree is gone from the default branch.** `candidates/0.1.0-candidate.1/…` resolves
at `9040bd3f` but `git ls-tree origin/main candidates/` is empty. The stale revisions in D5 are all
still ancestors of OAIF `origin/main` and remain fetchable, so this is a semantic-obsolescence
problem, not an unresolvable-reference problem. Stating it as "dangling" would be wrong.

**D5 — multiple concurrent stale identities, no aggregator.** Named-OAIF revision constants in
ZARC: `3ccaa7a41f660ab4ba79da8fa35d23bc502d4b01` (4 occurrences, in
`tooling/verification/check_oaif_consumer_review.py:23`, `check_oaif_governed_history.py:19`) and
`0741c52b534628dc2db5bd291031c0db177e5a1f` (3, in `simulation/oaif_review.py:13`,
`check_oaif_consumer_review.py:25`, `check_oaif_numeric.py:14`), plus `9040bd3f…` in the pin. These
are per-tool constants with no single source of truth, which is why a single repoint cannot migrate
them.

**D6 — the frozen artifacts are already drifting on the branch that froze them.** Measured
2026-12-19 against OAIF `origin/main` at `7f8a8f6c`, comparing each of this pin's 26 artifact paths
between `932cdee7…` and that tip using `git cat-file blob` on both: **2 changed, 0 deleted, 24
byte-identical** — the two being `schemas/interface.schema.json` and `governance/baseline-2.0.0.json`.
`932cdee7…` is an ancestor of that tip, so these are live edits after the freeze, not an unreachable
reference. This is the direct justification for Decision 1: a consumer that followed `main` rather
than the pinned revision would already be reading a different interface schema than the one whose
semantic digests are recorded here. The measurement is revision-stamped rather than stated as
"current main", because `origin/main` moved twice during this work.

## 3. Decision

**Authority is one immutable revision per repo, anchored by content digests.**

1. **ZARC holds the cross-repo authority record**:
   `docs/governance/oaif-2-0-0-candidate-pin.json`, pinning OAIF
   `932cdee7d47ff94adbf844ca27daca90bb932a30` (merge commit of OAIF PR #213). It carries 26
   `artifacts[]` file-level SHA-256 digests, 13 `contract_digests[]` semantic digests, the verbatim
   upstream `governance/release-gates.json` gate set, and the `baseline-verify` report. Generated by
   reading a clean checkout at the frozen revision, not transcribed.
2. **Studio is a referenced consumer** and does not restate upstream facts as a second authority. It
   points at ZARC's authority record and carries its own distinct document.
3. **Consumption resolves from the pin, with digests verified**, and a sibling checkout is demoted to
   a cache that must pass digest verification. Absent or mismatched content is an explicit unresolved
   failure. Silent degradation on absence is removed.
4. **Canonicalization is implemented independently in each consumer** (Python in ZARC, Node in
   Studio) rather than shared as a library. Agreement between three independent implementations —
   upstream's, ZARC's, Studio's — on the same golden vectors is the evidence that the contract is
   understood identically. A single shared implementation would let one bug pass everywhere.
5. **`interfaces/schemas/` is not retired.** ZARC's 16 hand-maintained schema files are a separate,
   live product authority. This migration adds an OAIF-2.0.0-shaped surface next to them; it does
   not subsume or replace them. Retiring them requires the documented gates and an explicit approved
   consumer-cutover decision (ZL-LEG-01).
6. **The two parallel OAIF-facing surfaces are unified behind one authority rather than one deleting
   the other** — the disposition ZL-LEG-07 records as missing. `src/engineering/integration/oaif_consumer/`
   becomes the consumer path, re-anchored on the pin (D3). The review-projection family stays in place
   but obtains contract bytes through the same pin-verified resolver instead of its own constants:
   `simulation/oaif_review.py` (161 lines) holds all three private identifiers `OAIF_REVIEW_COMMIT`,
   `OAIF_PROFILE_BLOB`, `OAIF_VALIDATOR_BLOB` at lines 13-15, while `oaif_host_review.py` (213 lines) and
   `oaif_collection_review.py` (78 lines) carry **zero** hex literals of their own and import from it.
   The projection side therefore already funnels through one chokepoint and needs one change, not three.
   Those two reference contracts by draft-namespace identity strings such as
   `draft.oaif.resource-measurement/1` (`oaif_host_review.py:14`) — the same `draft.oaif.*` namespace
   Studio hand-restates. Neither hierarchy is deleted: the projection tools attest to historical review
   bases at their own recorded revisions, and falsifying those revisions to achieve tidiness would
   destroy the evidence they hold. What is removed is their independence from the authority record, so
   a future re-pin has one place to land.

## 4. What this deliberately does not do

- Does not set `status` to anything other than `CANDIDATE_NOT_AUTHORIZED`, and does not record a
  consumer-cutover approval. Editing a field in a pin is not a route to cutover; upstream
  `authorization.consumer_cutover` is `NOT_AUTHORIZED`.
- Does not touch `docs/requirements/5.0.0/`. That baseline is approval-PENDING and a gate asserts
  every row keeps `Status: DRAFT` / `Evidence: NOT RUN` while pending, so migration work must not
  write requirement status or evidence.
- Does not claim the 90 `OAIF-REQ-C*` rows in `docs/traceability/master-rtm.csv` gain evidence from
  this migration. They are `NOT_ANALYZED / NOT_PLANNED / NOT_INTEGRATED` with
  `CROSS_REPO_MIRROR_NO_ZARC_REVIEW`; closing them is separate work.
- Does not add a runtime dependency. The restricted YAML parser and canonicalizer are
  dependency-free on purpose, so the consumer path cannot drift by way of a package update.

## 5. Register: disposition of each stale reference

| ref | disposition |
|---|---|
| `docs/oaif-review-pin.json` (`0.1.0-candidate.1`) | superseded by the authority pin; retained as an explicit historical record, not silently rewritten |
| `docs/oaif-review-manifest.json` | retained; its `manifest_git_blob` semantics are documented as local-copy, not upstream |
| `check_oaif_consumer_review.py:22-26`, `check_oaif_governed_history.py:19-24`, `check_oaif_numeric.py:14-22`, `simulation/oaif_review.py:13-15` | per-tool historical attestations of their own review bases; they keep their revisions and gain a pointer to the single authority record rather than being repointed, because rewriting them would falsify what they measured |
| `contracts.py` sibling-root defaults | replaced by pin-verified resolution (D3) |
| `consumer.py:8` degrade-on-absent | replaced by explicit unresolved state |

## 6. Verification status

- ZARC `main` `4acf8985`, `pre-main` `708d5788`. The earlier prose repoint (PR #1533, 4 files,
  10 lines) landed on `pre-main`; it changed README, guides, ownership registry and review register
  prose only — it did not change any machine pin.
- A consolidated verification run was dispatched on `pre-main` at `708d5788`. It is **in flight at the
  time of writing and is not cited as verification of this record.** Claims here rest on the
  completed direct measurements in §2.
- The OAIF freeze revision carries its own completed green CI run (`50425732087`, 87 tests,
  conclusion `success`), recorded in the authority pin's `verification` block and re-measured on the
  remote rather than inferred from a local ref.
- The 26 artifact digests and 13 semantic digests in the authority pin were produced by hashing the
  verified clean checkout bytes, and `python -m oaif baseline-verify` at that revision reports 113
  files, `FROZEN_REVIEW_CANDIDATE`, `release_eligibility: BLOCKED`.
- **Independent re-verification against git, not the export.** Every digest was re-derived from the
  OAIF object DB via `git cat-file blob <rev>:<path>` rather than from the working export that
  generated them: 26/26 artifact SHA-256 and size match, and 13/13 semantic digests reproduce through
  upstream's own `contract.digest(contract.parse_yaml(...))` over git-fetched bytes. This matters
  because the generating export is not itself a git repository, so an export that was stale or
  tampered would otherwise have gone unnoticed. The first generation of the pin failed this check:
  `os.path.join` emitted Windows separators, making all 13 `examples/` artifact and digest keys
  unresolvable repository paths that no consumer could fetch. That defect is fixed in a follow-up
  commit and the generator now refuses non-POSIX paths, but it is recorded here because it is exactly
  the failure mode §2 D1 describes — a pin whose contents were never resolved against upstream.

## 7. Residual risk and owner-deferred items

- **ZL-LEG-01** (authority transfer) stays `BLOCKED-ON-OWNER-ADMISSION`.
- **ZL-LEG-07** was `NO-MIGRATION-DECISION-RECORDED`; this record is the decision it asked for, and
  the inventory row still needs updating to reference it. That update cannot happen before this record
  is on `pre-main`: `tests/test_migration_references.py` resolves every leg path at that leg's own
  `revision`, and both `from.revision` and `to.revision` for ZL-LEG-07 are
  `7ab94793ed9c9c8b043895d5a0d1e939f025a640`, where `git cat-file -e` reports this file absent. Adding
  the citation from a feature branch therefore makes `test_migration_references` and
  `test_zero_legacy_inventory_consistency` fail. Rebind `to.revision` to a commit that carries this
  record, then re-publish the review register last.
- Cross-repo duplication: `docs/oaif-review-pin.json` and `docs/oaif-review-manifest.json` are both
  in the accounted cross-repo duplication baseline (`docs/governance/prog-e/duplication-cross-repo-baseline.json`,
  46 paths when this decision was written; 134 after the 2026-12-19 vendoring extension listed in its
  `extension` object, whose `measured` field notes these two rows are in no cross-repository group at that revision),
  and the gate fails on a *new* cross-repo exact-blob group whose ZARC path is unlisted. Diverging
  existing entries is safe; a byte-identical new authority pin in both repos would trip it.
  Studio's consumer pin is therefore deliberately not a copy.
- `tests/test_dependency_shared_provisioning.py:127-128` asserts the exact text of the OAIF clone
  step, so any workflow rewording breaks it; treated as pinned content.
- Requirements 5.0.0 approval and the 90 RTM mirror rows are out of scope and stay open.

## 8. Addendum, 2026-12-21: the master-RTM path cited in §4

Append-only correction. The §4 bullet is left standing exactly as written on
2026-12-19, including its path.

That bullet cites the 90 `OAIF-REQ-C*` rows in `docs/traceability/master-rtm.csv`.
The path is wrong, and it was already wrong on the date this record was written: it is
not a citation that later went stale under a move. Measured 2026-12-21 against
`a47c7b3d35bf0d994e8e7ca3cf392ce9650a7b92`, the `main` tip at 2026-12-19 23:55 +0100:
`git cat-file -e a47c7b3d:docs/traceability/master-rtm.csv` fails with "path ... does not
exist in", while the same command against `docs/traceability/reports/master-rtm.csv`
resolves. The reports/ location was also verified to be the path carried here at
2026-12-17 by `6ec5ed36`, two days before this record.

The finding itself is unaffected and was re-derived independently rather than carried
forward: at `a47c7b3d` the matrix under `reports/` holds 90 rows matching `OAIF-REQ-C`,
and all 90 carry `CROSS_REPO_MIRROR_NO_ZARC_REVIEW`; the same two counts reproduce at the
2026-12-21 tree. So §4's statement that those rows gain no evidence from this migration
stands. The sibling record
`docs/governance/oaif-2-0-0-migration-residue-2026-12-19.md` §4 already carries this path
correction with its own positive control; this addendum exists so the decision document
does not point a reader at a path that has never resolved.

No machine record was re-pointed and no dated conclusion above was rewritten.
