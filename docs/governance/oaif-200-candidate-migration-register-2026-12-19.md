# OAIF 2.0.0 frozen review candidate — cross-repository consumer migration register

Companion prose for [`oaif-200-candidate-migration-register-2026-12-19.json`](oaif-200-candidate-migration-register-2026-12-19.json), which is the machine-readable record of authority. This file is readable summary only; where the two disagree, the JSON governs.

| Field | Value |
| --- | --- |
| Record class | Measured inventory and disposition record — not an approval, review disposition, verification verdict or release claim |
| Provenance | `DELEGATED_AGENT_AUTHORITY_PIN_2026-12-19`, `DELEGATED_AGENT_MEASURED_REGISTER_2026-12-19` |
| Measured | 2026-12-19, ZARC working copy, branch `master/oaif-200-authority` |
| Candidate status | `FROZEN_REVIEW_CANDIDATE` |
| Milestone A (build + verify candidate) | `PASS`, scope-bounded — see below |
| Milestone B (retire authority, retarget pins, publish, accept) | `NOT_AUTHORIZED` |
| Consumer cutover | `NOT_AUTHORIZED` |
| Normative admission | `NOT_APPROVED` |
| Rights clearance | `NOT_RECORDED` |
| Independent review | `NOT_RUN` |

## Scope of the `PASS`

Milestone A is recorded as `PASS` **with an explicit scope field**, not as a scope-free success. It establishes exactly three things:

1. the integrity of 71 vendored files totalling 301,724 bytes against the upstream-published record `governance/baseline-2.0.0.json` at candidate commit `932cdee7d47ff94adbf844ca27daca90bb932a30`;
2. that the pinned revision, tree, format token and gate-snapshot identities are reproducible from upstream git objects rather than from a copy of ZARC's own files;
3. a per-path disposition record for 36 surfaces spanning both OAIF bands.

It establishes nothing about admission, qualification, behaviour, cutover or interoperability. `python -m engineering.tooling.verification.oaif_vendor --check` prints `acceptance: NOT RUN` on every code path, and this register keeps that bound rather than paraphrasing it.

## Input revisions

| Repository | Revision | Role |
| --- | --- | --- |
| zarc-labs/OAIF | `932cdee7d47ff94adbf844ca27daca90bb932a30` | frozen review candidate, tree `69285762bd0720a38ba51d8f2b89a501153d3cf2`, version 2.0.0 |
| zarc-labs/OAIF | `0ba23e3cd3ebc0c19d977a0f68136360b3fefd78` | upstream-declared source revision, the head of upstream run `50424937942` |
| zarc-labs/ZARC | `708d578848f4400a84c175481a7f8ed420773a37` | revision the campaign branch started from, which was `pre-main` then and is `main` now |
| zarc-labs/ZARC | `9978ac1ada7d2382af59927d1862c59a805bac77` | `pre-main` re-read at campaign close (was `39e60daa`, then `b088e8d2`, both superseded by PRs #1541 and #1538) |
| zarc-labs/ZARC | `4acf89859f2972c096fc9a5a772660f6811e62e6` | `main` when the estate was first censused, before the promotion that moved it to `708d5788` |
| zarc-labs/ZARC-Studio | `539d1196a5d22b25d22a75361821060807714752` | `main` at campaign close |
| zarc-labs/ZARC-Studio | `a6d432e3f6b2849454545d2a354f6462785af352` | `pre-main` at campaign close — **no longer equal to `main`**, PR #811 landed there |

Re-measured at campaign close rather than carried, because two rows of the original table had gone stale in the
interval: ZARC `main` moved from `4acf8985` to `708d5788`, and Studio's `main == pre-main` stopped holding at
`a6d432e3`. `git merge-base HEAD origin/pre-main` now returns `9978ac1a` itself and
`git merge-base HEAD origin/main` returns `708d5788`, i.e. the campaign branch contains both live bases and is
17 commits ahead of `pre-main` — which is why PR #1540 merges against the live base instead of rebasing a head
that already produced a verdict.

Observed tips came from `git ls-remote https://github.com/zarc-labs/OAIF refs/heads/main refs/heads/pre-main` (and the ZARC, ZARC-Studio equivalents) run in the same session.

Two facts worth stating plainly. **The frozen candidate commit was, at measurement, also OAIF `main` — and it
is not any more.** Re-read at campaign close, OAIF `main` == `pre-main` == `33e3f914`, which
`gh api compare/932cdee7...33e3f914` reports as `ahead_by 124, behind_by 0`: the candidate is a strict
ancestor of live upstream, still reachable, its tree re-read unchanged at `69285762…`. The pin binds a
commit-and-tree hash pair rather than a branch name, so those 124 commits cannot silently change what ZARC
consumes, and the consumer checks still pass on the pinned bytes (`oaif_vendor --check` 71/71 files /
301,724 bytes / `failures []`, vectors `--check` `PASS` / `problems []`). That sentence about `main` is the
first thing in this register to go stale through no fault of its author, and it is why the drift rule below
says any row whose verification is a remote command must be re-run before quoting. Upstream counts here
(103 / 48 / 55 / 0) remain quoted at `932cdee7` and were deliberately **not** re-derived at the new head —
recorded as `RI-17`. **`33e3f914` is real forward work, not drift:** it merges PR #234, `feat/oaif-2-0-0-wave3f`,
which executes the PTPv2, EtherNet/IP and PROFINET native slices.

**OAIF `pre-main` had already moved from `a6baa636` to `711aa5ef` since the earlier estate census** — direct evidence for the campaign rule that no consumer reference may use a floating branch.

## The two-track strategy

The historical band and the 2.0.0 candidate are kept as separate, separately revision-bound records instead of being merged.

* **Track 1 — preserved.** `docs/oaif-review-pin.json` stays byte-identical, pinned to OAIF `9040bd3f0000dbefe908f42ac562205a54b2f9c0`, version `0.1.0-candidate.1`. Verified unchanged via `git diff --name-only 708d5788 HEAD -- docs/oaif-review-pin.json` (empty).
* **Track 2 — additive and gated.** The new pin, the vendored subset, the resolver module, the gate tests and this register. Nothing in track 2 re-derives or relabels a track 1 claim.

Why not simply retarget the old pin:

* Upstream removes the premise. `specification/architecture.md` in the candidate states that migrating the historical API and backwards compatibility with the earlier tree are out of scope for 2.0.0, so a `0.1.x`-era citation cannot be repaired by pointing it at 2.0.0 bytes.
* Retargeting would falsify the audit. This session measured **1,368 OAIF-mentioning lines** across `docs/governance`, `docs/traceability` and `requirements`, of which `docs/governance/audit-snapshots/2026-12-16-task-register-branch.csv` alone carries 174. The prior campaign note of "approximately 178 rows" was not reproducible as a single measured figure and is recorded as `NOT_VERIFIED` rather than repeated.
* A single shared pin would be an unapproved authority transfer: flipping it would silently re-endorse every dated record that cites it.

## Disposition vocabulary

Exactly one token per row, drawn from nine. A separate `verification` axis (`VERIFIED` / `NOT_VERIFIED`) records whether a row was established by a command, so a disposition is never mistaken for a measurement.

| Token | Meaning |
| --- | --- |
| `MIGRATED_CANDIDATE` | Surface resolves its 2.0.0 material from the pinned revision and vendored subset. Development and integration only; no authority transfer. |
| `PRESERVED_AUTHORIZED_PATH` | Left exactly as it is because its statement is true only for the revision it is bound to. Retention is correct, not an omission. |
| `BLOCKED_PENDING_APPROVAL` | Cannot proceed until a named gate changes state. Blocked ≠ failed. |
| `NOT_RUN` | No attempt in this change. Records an absence. |
| `FAILED` | An attempt ran and produced a rejecting result at the bound revision. |
| `VERIFIED` | A named command was run and its recorded output supports the row. |
| `UPDATE` | This change alters the surface; the new bytes are the current live claim. |
| `RETIRE_AFTER_AUTHORIZATION` | Conditional future action only if every named prerequisite is satisfied. Never present tense. |
| `NOT_APPLICABLE` | The surface has no members in the bound revision, established by an enumeration that returned empty. |

`APPROVED`, `ACCEPTED`, `CERTIFIED`, `QUALIFIED`, `ADOPTED`, `SUPPORTED`, `COMPLIANT`, `INTEROPERABLE`, `PRODUCTION_READY` and `VERIFIED_FOR_SCOPE` are **prohibited** as dispositions. The first nine are outcome claims this change has no authority to make. `VERIFIED_FOR_SCOPE` is additionally refused because `src/engineering/tooling/governance/approval_vocabulary.py` admits only fixed token sets, whose pass states are `PASS` and `FAIL` — scope-limited success is therefore expressed as `PASS` plus an explicit `scope` field, never as a blended token.

## Rows by disposition

38 rows, all carrying at least one `path:line`, command or run-id reference.

| Disposition | Rows |
| --- | --- |
| `PRESERVED_AUTHORIZED_PATH` | 12 |
| `MIGRATED_CANDIDATE` | 10 |
| `UPDATE` | 5 |
| `NOT_RUN` | 3 |
| `NOT_APPLICABLE` | 3 |
| `VERIFIED` | 2 |
| `BLOCKED_PENDING_APPROVAL` | 1 |
| `RETIRE_AFTER_AUTHORIZATION` | 1 |

Verification axis: 35 `VERIFIED`, 2 `NOT_VERIFIED` (`MR-21` the misnamed vendor file, which lives in ZARC-Studio and is outside this agent's ownership; `MR-32` the Studio consumer migration, deliberately not spoken for from ZARC).

`MR-32` carries a dated correction rather than a rewrite: it was measured against Studio `539d1196`, when that was both `main` and `pre-main`, and Studio's `pre-main` has since moved to `a6d432e3` with the OAIF 2.0.0 reference authority merged and consolidated run `50443352612` green at `c7d4e485`, whose tree is identical to the merged tip's. The original evidence lines stay because each was true at its bound revision, and the row's disposition is unchanged because this register still does not certify Studio's outcome — Studio's results belong to Studio's records and are re-measured in the compatibility matrix.

All 13 coverage areas named in the migration brief are covered.

## The shared vector set (`MR-35`) and the strict read path (`MR-36`)

`tests/fixtures/oaif-200/vectors.json` is the cross-repo half of the agreement: 22 vectors, 26,571 bytes, `sha256 7df67c787d14cbedb066326b5899e8429bf9f4bff3f4c85b4bd2fb9e90638993`, classes canonical 6 / read_refusal 8 / read_acceptance 1 / structural 5 / truthfulness 2. ZARC generates it and Studio copies it byte-for-byte, so the two consumers test against one artifact rather than two translations of it.

Two properties make the set worth more than a passing test run:

- **The expectations are not ZARC's opinion of the rules.** 11 rules carry verbatim quotations that the suite locates at the exact specification line each rule cites, and a deliberately moved quotation makes `--check` report `differs from the pinned authority` instead of passing silently. One vector, `C-01`, is an `INDEPENDENT_UPSTREAM_ANCHOR`: the digest it expects is the one OAIF itself publishes in `examples/temperature.binding.json` (`aa8a6ea7aef95749215713ea8e322f894f0a59082eae647356cb52f6d09fad03`), which ZARC's canonicaliser reproduces from the vendored `examples/temperature.json` bytes. Two are `STEWARD_TRANSCRIPTION`, recorded as agreement rather than independent evidence, and the truthfulness class exists so that distinction is inside the artifact instead of in prose.
- **A pass is not the absence of a check.** `docs/upstream/oaif-2.0.0` holds 32 JSON files; all 32 parse under the strict reader, so the authority material itself satisfies the dialect it governs. The stdlib control is in the suite because without it the test cannot distinguish a strict reader from a permissive one handed already-clean input: `json.loads` resolves a repeated member to the last value and accepts `NaN`, while `oaif_candidate_authority.loads` refuses both, attributed to `specification/core.md:24`, and the integer boundary is judged on both sides (`9007199254740991` accepted, `-9007199254740992` refused).

`MR-36` replaces reliance on `json.loads` for candidate authority material in this module: `schema()` and `digest()` route through the strict reader, so a vendored schema written in a forbidden dialect cannot load. Both rows are `MIGRATED_CANDIDATE` / `VERIFIED` for development and integration scope only; the set is compatibility evidence for a frozen candidate and qualifies no target.

Measured at this tip: `--check` → `PASS`, `problems []`, `vectors 22`, `executed 22`; `python -m unittest tests.test_oaif_200_shared_vectors` → **Ran 16 tests, OK**; no host path appears in the published fixture.

### The C-05 defect, and what found it

Studio's consumer run found a flaw in the published set itself, not in Studio. `C-05` asserted an authoring order of `b` then `a` in `expect.key_order` while its `input_text` was the already-sorted canonical text — so the ordering claim could not be reproduced from the artifact it shipped beside, which is the kind of unfalsifiable expectation this campaign exists to avoid.

The repair makes the claim demonstrable rather than deleting it: `C-05` now carries the unsorted source text, and `--check` gained an invariant that refuses any `expect.key_order` a vector's own `input_text` cannot show. Measured fail-then-pass, as the brief requires of a gate: run against the pre-repair fixture it printed `C-05: expect.key_order is not the order its own input_text shows, so the claim is undemonstrable from the set` with `status FAIL`, and after regeneration it reports `PASS` with `problems []`. The set digest moved from `18c62bca9316eb3c56c891e8fc6837fbcf6ccf5c5376fc29c8322acc8d23aed4` to `7df67c787d14cbedb066326b5899e8429bf9f4bff3f4c85b4bd2fb9e90638993` at the same 26,571 bytes, and `C-05`'s expected digest `975ef0cd466d2828974f57463c62b5bd930494392c91c64fba569d35aadbf9bc` did not change, because that vector's rule is the excluded trailing LF rather than the order of its input bytes.

## The compatibility matrix (`MR-37`)

The register says what was changed. [`oaif-200-compatibility-matrix-2026-12-19.json`](oaif-200-compatibility-matrix-2026-12-19.json) says what was **measured**, row by row, and its [prose companion](oaif-200-compatibility-matrix-2026-12-19.md) carries the same 22 dimensions with the commands that produced them. The JSON is the authority for values; the two were cross-checked mechanically (22 rows each, 0 status mismatches, 13 identity digests and revisions present in both) so they cannot drift silently.

The matrix uses six status tokens rather than pass/fail for one reason: a binary matrix would have to record untested rows as passes. `NOT_RUN` rows name their reason, and `AGREEMENT_NOT_INDEPENDENT` exists because two consumers transcribing the same upstream file corroborate nothing.

Three results from building it are worth stating here because they are not flattering:

- **D-14: our own pin is incomplete.** `docs/oaif-2.0.0-candidate-pin.json` carries 10 of upstream's 13 gates; the omissions are `owner_design_direction` (`RECORDED`), `independent_implementations` (`NOT_RUN`) and `binding_reference_slice_campaign` (`LOCAL_PASS`). Two of those are positive states, so a reader of the pin alone can infer they are unmet. Recorded as `RI-10`.
- **D-15: token coverage — denominator corrected to 13, instance coverage then measured 10 of 10; two dated corrections on 2026-12-19.** This row originally read *"3 of 10 on both sides"*: ZARC and Studio exercised `oaif/2.0.0`, `oaif.binding-catalog/2.0.0` and `oaif.release-gates/2`, and never the rest of the band present in the vendored tree. The RI-13 token census (`src/engineering/tooling/verification/oaif200_token_census.py`) re-enumerated the band with the optional dotted namespace and measured **13** distinct `format` tokens over the byte-verified vendored subset — the earlier probe keyed on the `"format":` property and missed `oaif.native-plan/2.0.0`, `oaif.qualification-report/2.0.0` and `oaif.review-payload/2.0.0`, which appear there only as JSON-Schema `const` values; the carried "3 of 11" and "10" notes each counted a subset of that population. The exercised count was then superseded the same day: `oaif_format_tokens --write` now measures **10 of 10** instance tokens exercised through ZARC consumer code — `oaif/2.0.0` as `AGREE_MEASURED`, the other nine as `SINGLE_SIDE_MEASURED` — in `oaif-200-format-token-coverage-2026-12-19.json` (its counts: 10 instance tokens, 3 schema-only, 13 total), and Studio's record of the same fixture byte classifies those nine as `AGREEMENT_NOT_INDEPENDENT`. The residual is therefore no longer breadth but independent corroboration: nine tokens have one consumer, and the three schema-only tokens remain `NOT_RUN` on both sides. SLOT: the D-15 owner restates the coverage fraction against the measured denominator of 13 and dispositions the three schema-only tokens; nothing here is their analysis.
- **RI-13: the legacy-token residue is now adjudicated per token, and the old counts were wrong.** This register carried "18 distinct non-2.0.0 tokens in ZARC and 17 in Studio". Re-measured: **17** in ZARC and **29** in Studio (35 across both, 11 shared, 205 hit sites). The Studio figure was materially wrong and no path rule reproduces 17. Cause, recorded because it is the reusable part: the census anchored on the literal `oaif` rather than the optional dotted namespace, which reported `draft.oaif.observation/1` with its `draft.` namespace stripped — a name that exists in neither tree. Per-token dispositions, owners and evidence are in [`oaif-200-legacy-format-tokens-2026-12-19.json`](oaif-200-legacy-format-tokens-2026-12-19.json), gated by `tests/test_oaif200_legacy_token_adjudication.py`. 27 tokens are `RETIRE_AFTER_AUTHORIZATION` and were **not** edited; 0 were `STALE_FIX`, because no token site says anything false about the present — the stale text was the prose counting them.
  **Dated pass, 2026-12-27, measured at ZARC `83d44a15`, actor `DELEGATED_AGENT_REMEASURED_2026-12-27`.** Re-measured with the same census module after the consolidation onto a single OAIF 5.0.0 contract package (`src/engineering/integration/oaif/`): **87** distinct out-of-band tokens over **3094** tracked files, of which **46** are pre-2.0.0-shaped, with **87 of 87** adjudicated and **0** unadjudicated (`python src/engineering/tooling/verification/oaif200_token_census.py . --check --adjudication docs/governance/oaif-200-legacy-format-tokens-2026-12-19.json` exits 0). The numbers this block first carried — **17** in ZARC and **29** in Studio, and the 40 and 41 out-of-band figures on the later 2026-12-19 passes — are carried verbatim as measurements of their own tips and are superseded here, not rewritten. What moved is the site population: `src/engineering/oaif2/`, `src/engineering/integration/oaif_consumer/`, `src/engineering/integration/oaif_candidate/`, `src/engineering/integration/oaif4/`, `src/engineering/tooling/verification/oaif_format_tokens.py` and the `tests/fixtures/oaif4` corpora were deleted, so every register row naming one of those paths was re-derived from the live census with its earlier site list preserved verbatim in `sites_recorded_before_2026_12_27`, and 8 rows were added for tokens the register had not enumerated — `draft.oaif.not-pinned/1`, `oaif.contract-readiness/1`, `oaif.capability-matrix/1`, `oaif.compatibility/1`, `oaif.contract-release/1`, `oaif.projection-cases/1`, `oaif.edition-scope/3`, `zarc.oaif.crosscheck/2` (see the RI-13 evidence item in the JSON counterpart). No token left the tree, so **nothing was retired by this pass** and the `RETIRE_AFTER_AUTHORIZATION` list stays at 27 rows: the consolidation moved those production paths, it did not authorise their retirement, and `would_resolve` above remains a Milestone B owner question. ZARC-Studio was not re-measured here — this worktree carries the ZARC tree only — so the Studio figures stay the 2026-12-19 record. No human reviewer, approval or sign-off is recorded, and no production token site was edited.
- **D-19's gate is not what its colour suggests.** `engineering pipeline verify-assessment-pins` reports `PASS` at `4ca59672` — 3,957 pins reproduced against the bases they declare, 0 identity failures — and simultaneously 1,727 drifted pins across 350 records as `CONTENT_CHANGED_AT_HEAD`. Green means no pin was silently refreshed, not that the ledger is current, and the matrix records both halves.

## What the pre-merge CI run found in this branch's own code

Run `50450294644` at `016412a4` came back red with one real failure, and the failure was this campaign's, not the platform's. The verdict job was derived; four tests in `tests.test_package_layering` failed on one cause:

```
count drift on tooling->local_exchange: documented 27, measured 29
```

Both extra edges came from commits on this branch, and one of them was a straightforward defect: `oaif_candidate_vectors.py` imported `engineering.local_exchange.serialization` and **never used it** — so the repository registered an architecture edge for a dependency that did not exist, and the gate caught a phantom import that no test would have. Removing it took the drift to `27 → 28`.

The remaining edge is real and worth stating rather than hiding: the candidate authority's `canonical_bytes()` and `document_digest()` **delegate** to `local_exchange.serialization`, a repository-wide helper that predates the 2.0.0 band. Checked against the clause, the helper genuinely satisfies `core.md:26` — `sort_keys` (Python compares `str` by code point), compact separators, `ensure_ascii=False`, `allow_nan=False`, UTF-8, no trailing LF — so the delegation is not an accident. But it means ZARC did not write a second implementation of the rule, and the matrix's `AGREE_MEASURED` on canonicalisation is independence **between repositories**, not between two from-scratch rule modules. That is carried as `RI-14`, and the matrix now says so in the row itself rather than only in the limitations.

The fix the gate prescribes was then applied — `python -m engineering architecture package-layering --update` — which changed 4 lines in the committed model and 2 in its generated block, after which `--check` and `--verify-reproducible` both pass and `tests.test_package_layering` runs **39 tests OK** (the same 39 that failed four). Writing a second canonicaliser to avoid the coupling would have been the wrong instinct: duplicating a canonicaliser is what rule 1 forbids, and `RI-11` is a live demonstration of what happens when the copies drift.

## A second candidate band landed underneath this one (`MR-38`)

While PR #1540 was in review, `pre-main` moved: `b088e8d2` merged PR #1541, which carried a
checkout-layout fix, its own review-register re-publish — and a **second** OAIF 2.0.0 candidate
implementation at `src/engineering/integration/oaif_candidate/`. Two paths conflicted. Both are generated
artifacts, so neither was hand-merged: `package-layering.json` was regenerated from the merged tree with
`--update` and confirmed by `--check` (`20 package edge(s) over 7 package(s)`) and
`--verify-reproducible`, and the review register was republished in the commit after the merge, per this
repository's ordering. The branch was **merged forward, not rebased**, because its head is published and
carries a verdict a force-push would strand.

Measured in the merged tree, not assumed: 28 tests OK across `test_oaif200_canonical_anchors` and
`test_oaif_200_shared_vectors` together; `oaif_candidate_vectors --check` still `PASS` with `problems []`
at digest `7df67c78…638993`; command map regenerated to 576 suites / 52 discovery rules and reported
current, with `uncovered_unexempt` an empty list rather than a suppressed gap.

The two bands turn out to **divide** semantic authority rather than duplicate it. This campaign publishes
22 synthetic rule vectors, byte-identical with Studio and re-derived by two implementations; #1541 publishes
31 anchors over *real upstream files* at `origin_commit 932cdee7`, each carrying path, format, version,
load, byte length, canonical digest and file digest. And `integration/oaif_candidate/representation.py`
independently reached the same rule-1 judgement this campaign recorded as `RI-14`: it "re-exports"
`engineering.local_exchange.serialization` "rather than creating a second implementation", because OAIF's
declared profile is byte-identical to it. Two work packages, one conclusion, which makes the shared-helper
coupling a repository pattern — and makes the owner decision about it more load-bearing, not less, since
two bands' digests now hang on one helper.

Two things the merge broke open, both recorded rather than smoothed over:

- **`RI-15`**: ZARC now has two implementations of the `core.md:24` **read dialect** — this campaign's
  strict reader in `tooling/verification/`, and theirs in `integration/oaif_candidate/source.py` with
  `unique_pairs`, `refuse_number`, `canonical_integer`, depth scanning and `check_tree`. Canonicalisation
  is shared; the refusal taxonomy is not, and theirs asserts ceilings and `-0` refusals this campaign
  neither claims nor tests. No test feeds one refusal vector to both readers, so a divergence is currently
  silent. Consolidating them moves another session's landed code, so it is an owner decision.

- **`RI-15` RESOLVED AS A MILESTONE-A CANDIDATE PATH, 2026-12-19 (later, under the directive that
  authorised the owner-deferred reader-authority decision).** `integration/oaif_candidate/source.py` is
  designated the one ZARC implementation of `core.md:24`; `tooling/verification/oaif_candidate_authority.py`
  reads through it and holds no rule of its own; and the third reader PR #1535 brought
  (`engineering/oaif2/canonical.py`) is registered as a *declared independent* reader rather than folded
  in, because its value is that it re-derives the clause independently - routing it through the authority
  would turn the second opinion into an echo. The divergence that used to be silent is now measured:
  20 cases across both source forms, **zero** accept/refuse disagreements, **five** citation differences
  enumerated in `oaif_read_dialect_readers.DECLARED_DIVERGENCES` and re-measured in both directions, so a
  repaired divergence has to be deleted from the record instead of quietly kept. Designating an
  implementation inside ZARC admits nothing: `normative_admission` is still `NOT_APPROVED`,
  `consumer_cutover` still `NOT_AUTHORIZED`, and no authorized path was retired (Milestone B).
- **`D-09` / `RI-12` said something the merge made false.** The row's reason was "ZARC's candidate path
  reads no YAML". Their `source.py` defines `parse_yaml` and `_parse_yaml_events`. The token stays
  `NOT_RUN` for a better reason: ZARC's YAML path has exactly one positive assertion
  (`parse_yaml("a: 1")`, `tests/test_oaif200_canonical_anchors.py:236`) and **zero** refusal assertions —
  all eight refusals there go through `parse_json` or `check_tree` — and Studio has no parser at all. The
  correction is in the row, dated, at merge head `ebfab285`.

## Upstream counts, quoted verbatim

Never re-labelled with ZARC vocabulary and never re-counted by a consumer: catalog entries **103**, executable slices **48** (wire 15, model 8, native 25), planned-not-tested **55**, fully qualified **0**.

## Genuine gaps, not hidden ones

Six blocked items. The five structural ones are the campaign's real limits:

1. **`BLOCK-01` — clock-quality and lock-state have no admitted 2.0.0 expression.** `required_extensions` entries are refused by the candidate checker (`specification/core.md:89`: "The candidate checker admits no external mandatory extension; `inspect` can report the declaration and its digest, but returns an unsupported status and nonzero exit"), and an informational extension may not carry obligation (`core.md:17`). The candidate exposes a clock only as `{id, kind}` under the timing facet, `kind` limited to monotonic/utc/simulation/external with `additionalProperties: false` — as `examples/embedded_speed.yaml:25-27` demonstrates. Measured across the whole vendored subset: **0** occurrences of `holdover` or `synchronized`, **0** of `draft.oaif`, and the 3 occurrences of `quality` are all unrelated (AI inference, output drift, ISO quality standards). The only `uncertainty` property sits under the `ai` facet as free text. Yet `specification/assurance.md:41` instructs consumers to measure "clock uncertainty" — the assurance text demands an obligation the facet model cannot carry.
2. **`BLOCK-02` — no binding record can carry an admitted classification.** `schemas/binding.schema.json:31` pins `status` to the const `"review_only"`. `global_binding_completion: BLOCKED` is therefore consistent with the schema, not merely a policy hold.
3. **`BLOCK-03` — 25 admitted native profiles exclude the estate's targets.** `schemas/native-plan.schema.json:10` has a 25-member enum. SOME/IP, CommonAPI, FlexRay, LIN (local interconnect network), J1939 and SIL (software-in-the-loop) Kit appear **nowhere** in it or in `schemas/profiles.json`, so each fails closed as `unsupported` rather than being mapped onto a nearby admitted name.
4. **`BLOCK-04` — no facet carries a CPU-time or bandwidth axis.** All **14** facets were enumerated on the vendored interface schema (`resource`, `timing`, `delivery`, `state`, `trust`, `safety`, `distribution`, `adaptation`, `ai`, `agent`, `compute`, `robotics`, `simulation`, `diagnostics`) and none has such a property: `resource` is `max_payload_bytes`/`max_memory_bytes`/`max_concurrency`/`allocation`, `timing` is `class`/`clock`/`deadline_ns`/`freshness_ns`/`jitter_ns`/`period_ns`/`on_miss`, `compute` is `devices`/`transfer`/`synchronization`/`lifetime`/`max_inflight`/`fallback`. **0** matches for `cpu_budget`/`bandwidth` across all vendored schemas and specification text — while `src/runtime/core/include/zarc/service_descriptor.h:54,56` carries `cpu_budget_us` and `bandwidth_budget_bps`, and `assurance.md:41` demands measuring "CPU and accelerator load" and "throughput".
5. **`BLOCK-05` — 9 outcome values versus 12 categories, so no 1:1 mapping may be claimed.** `enum zarc_result` (`core.h:23-24`) has 9 members; `specification/core.md:77` lists 12 common categories. `ZARC_FULL` has no category; accepted, succeeded, cancelled, timeout and unsupported have no distinct ZARC value. No crosswalk is recorded, because publishing one would convert an unmapped obligation into an assumed one.
6. **`BLOCK-06` — global binding completion** is `BLOCKED` in the candidate's own gate snapshot while the reference-slice campaign is only `LOCAL_PASS`.

## Mutable branch URLs: found and fixed

The brief predicted these would need fixing; the measured population was **3**, not a guess:

```
grep -rn "tree/main" README.md docs/guides/supplier-adoption.md      -> 3
```

All three were `https://github.com/zarc-labs/OAIF/tree/main/specification`, introduced by the merge of PR #1533 (`6bacff6b`) — truthful in direction but still floating. Each now reads:

```
https://github.com/zarc-labs/OAIF/tree/932cdee7d47ff94adbf844ca27daca90bb932a30/specification
```

`README.md:30`, `README.md:61`, `docs/guides/supplier-adoption.md:15`. Re-measured after the edit: **0** `tree/main` matches remain in `README.md` or `docs/` outside the vendored subset, and the vendored subset contained **0** to begin with.

Two further `tree/main` URLs exist but are out of campaign scope and recorded rather than edited (`RI-08`): a FreeRTOS documentation link in `simulation/os-profiles/freertos-mps2/README.md:10` and ZARC's own architecture link in `src/website/overview.py:188`. Neither is an OAIF reference.

**Naming correction.** The brief located the misnamed project title at `docs/vendor-neutrality-assessment.md:39` in this repository. That path does not exist in ZARC — `git ls-files | grep -i neutrality` is empty, the file is absent from `origin/main`, and `git grep -il "Interchange Format" HEAD` returns nothing. The defect is real but lives in **ZARC-Studio** at `docs/vendor-neutrality-assessment.md:39`, reading `(Open Asset/Architecture Interchange Format)`; it is the only such occurrence there. It is recorded as proposed edit `RI-04` for the Studio owner. ZARC itself already uses the correct *Open Automotive Interface Framework* at `README.md:59` and `docs/guides/supplier-adoption.md:15`.

**Applied 2026-12-19.** Studio commit `2eeda4bf` on PR #812 changed the parenthetical to the candidate's own title, which was read from the frozen revision itself — the contents API at `932cdee7` gives `README.md:1` as `# OAIF — Open Automotive Interface Framework` — rather than copied from another consumer. The same commit records, inside the candidate reference document, what `authority_digest_anchors.file_count = 13` counts: upstream `.schema.json` files, not the two anchor entries beside it.

## Blocking discovery: the vendored subset makes terminology CI red

This was found by measurement, not assumed. A full `check-terminology --enforce` scan of the pre-change tree (`build/terminology-baseline-probe.json`, 2,010,167,525 bytes, 2,770 tracked files, 474,230 scanned lines) yields **34** findings with gating action, of which 2 are the exempted pinned historical checklist quotation — leaving **32 gating findings, and all 32 fall under `docs/upstream/oaif-2.0.0/`**. The pre-existing tree contributes **zero**.

| Kind | Count |
| --- | --- |
| Filename convention (`avoid`) | 30 |
| Directory convention on `docs/upstream/oaif-2.0.0` (`avoid`) | 1 |
| Mapped two-word policy phrase, `docs/upstream/oaif-2.0.0/bindings/README.md:133` (`review`) | 1 |
| **Gating total from the vendored subset** | **32** |

Commit `594e1f57` therefore turned the terminology leg red on this branch. Renaming is not an available fix: these bytes must stay identical to the objects at `932cdee7`, which is the entire purpose of vendoring. Both classes were resolved in commit `ed7b2ef0` — 30 file entries and one directory entry in `docs/standards/naming-exceptions.json`, each carrying a reason and an owner, plus one blob-bound retention inside the gate so that a mapped review term is retained only while the tracked file still carries the `git_blob` its own vendor index records. Re-running the same scan at `ed7b2ef0` gives `avoid 0`, and prints the inherited phrase as retained rather than gating; the only line still gating there was this campaign's own test module, which had reproduced the phrase it guards against. At the final tip `9fb77145` the identical scan reports `avoid 0, review 3` and prints **no gating line at all**: the three `review`-action occurrences are the two pinned historical quotations plus the inherited import, each of them retained, and `tests.test_terminology_inventory` runs 16 tests OK. The final tip's CI verdict remains the arbiter, and the local run still reports a `pdftotext` extraction error that CI cannot reproduce because the job installs `poppler-utils`. Row `MR-34` is kept in this register so that nobody mistakes a green integrity gate for a green terminology gate.

**Environment caveat, stated rather than concealed.** The local run cannot produce a clean verdict at all: `pdftotext` on PATH here is Xpdf 4.06, which rejects the poppler stdin form `pdftotext - -` that the gate invokes, so `docs/requirements/software-requirements.pdf` yields one extraction error and `failed = bool(report["errors"]) or …` forces a nonzero exit **independent of any finding**. `.github/workflows/terminology-check.yml` installs `poppler-utils` first, so CI is the authoritative environment. The meaningful local measurement is the gating-finding delta, and this change's own delta is **0**.

## Terminology

Three tokens added: `MIGRATED_CANDIDATE`, `PRESERVED_AUTHORIZED_PATH`, `BLOCKED_PENDING_APPROVAL`.

They are added to **`review_words`**, not to `terms`, and the reason is in the gate's own code: `load_policy` admits only `avoid` and `review` for `terms` (`check_terminology.py:274`), and `GATING_ACTIONS = ("avoid", "review")` (`:35`). Putting a disposition token in `terms` would therefore make every legitimate use of it — including in this register — a **gating failure**. `review_words` yields `action: context-review`, which is reported and retained but is not in `GATING_ACTIONS`. The policy still validates: `load_policy` → `terms 34, review_words 17, acronyms 28`, schema key set unchanged.

One correction to the brief's premise: `check-terminology --enforce` does **not** maintain a closed allowlist that refuses unknown status tokens. It is a discouraged-phrase scanner plus a naming and acronym scan. None of the three tokens would have been refused before this edit — verified by checking `normalized()` collision (all three free) and by the baseline scan, in which no gating finding corresponds to any disposition token. Registering them in the policy is still the right act: it makes the vocabulary of record discoverable and turns each occurrence into a retained contextual candidate instead of an unpoliced string. Doing more than that would require changing the gate, which this agent does not own.

## Residual issues (prioritised)

| ID | Priority | Repository | Location | Disposition |
| --- | --- | --- | --- | --- |
| `RI-01` | blocker | ZARC | `docs/upstream/oaif-2.0.0/` (30 files) | `MIGRATED_CANDIDATE` — 31 exception rows applied at `ed7b2ef0`; consolidated run `50443471190` concluded `success` at `2b0614dc`, whose tree equals the `pre-main` tip tree |
| `RI-02` | blocker | ZARC | vendored directory + `bindings/README.md:133` | `MIGRATED_CANDIDATE` — directory exception plus blob-bound retention applied at `ed7b2ef0`; same green verdict and tree identity as `RI-01` |
| `RI-03` | major | ZARC | `component-ownership-registry.json:11` | `UPDATE` — stale `oaif` binding `0ca442da`, 143 commits behind. **Corrected 2026-12-19d:** implemented on the candidate path. The `oaif` value is retained unchanged because it is the 2026-12-18 historical anchor, and `engineering.tooling.governance.ownership_registry` treats a bound revision as "the historical anchor and is never rewritten by this gate"; the record's own `verification` clause and `recorded: 2026-12-18` attest to that SHA. The defect was not a wrong date, it was an unnamed band: `CMP-X20` cites the authoritative path `specification/`, which is **absent at `0ca442da`** (that revision carries plural `specifications/`, retired by the 2.0.0 clean sheet) and present at `932cdee7`, so the binding block could not resolve a claim its own component rows made. `bound_revisions.oaif_2_0_0_frozen_review_candidate = 932cdee7d47ff94adbf844ca27daca90bb932a30` is added alongside the preserved anchor, mapped to `zarc-labs/OAIF` in the gate, and the `verification` clause now states that this is a candidate-path identity binding — not an admission, approval, qualification or cutover — that `docs/oaif-review-pin.json` remains in force and unretired, and that `docs/oaif-2.0.0-candidate-pin.json` is the authoritative candidate pin record |
| `RI-04` | major | ZARC-Studio | `docs/vendor-neutrality-assessment.md:39` | `MIGRATED_CANDIDATE` — applied at Studio `2eeda4bf`; the expansion now matches the candidate's own `README.md:1`, read from the frozen revision |
| `RI-05` | minor | ZARC | `verify-repository-inventory.yml:55-63` | `UPDATE` — was `NOT_RUN`: no named leg for `--verify-upstream`. **Corrected 2026-12-19d:** a named leg now exists. `verify-repository-inventory.yml` gains the step "Re-derive the vendored OAIF identities from upstream objects (anti-tautology)", which runs `python3 -m engineering.tooling.verification.oaif_vendor --verify-upstream --oaif-root "$RUNNER_TEMP/migration-oaif"` and writes the JSON verdict to the job summary. No new clone and no worktree are required: `verify_upstream` reads the pinned revision only through `git ls-tree`, so the `--no-checkout` object store the preceding migration-references step already provisions is sufficient, and the leg reuses it. The leg is **not** vacuous — measured at this tip: green run `status PASS`, `upstream_paths 114`, `vendored_paths 71`, `failures []`, exit 0; zeroing one recorded blob id gives `status FAIL`, naming `bindings/README.md`, exit 1; an absent store gives `cannot list 932cdee7…`, exit 1; omitting `--oaif-root` raises, and `set -euo pipefail` aborts the step rather than falling through, so every non-verdict path is red. The first runner-executed verdict is this PR's own CI result and is not claimed before it is read |
| `RI-06` | minor | ZARC | `src/runtime/core/tests/test_numeric.h:5` | `PRESERVED_AUTHORIZED_PATH` — a fourth revision `0741c52b` in circulation |
| `RI-07` | minor | ZARC | `zero-legacy-migration-inventory.json:1037` | `PRESERVED_AUTHORIZED_PATH` — digests the pre-change terminology policy blob |
| `RI-08` | minor | ZARC | `simulation/…/README.md:10`, `src/website/overview.py:188` | `NOT_APPLICABLE` — non-OAIF floating URLs, out of scope |
| `RI-09` | minor | ZARC | `oaif-2.0.0-candidate-pin.json` | `PRESERVED_AUTHORIZED_PATH` — upstream CI run `50425732087` now covers the pinned commit; it attests to upstream only |
| `RI-10` | major | ZARC | `oaif-2.0.0-candidate-pin.json:authorization` | `UPDATE` — carries 10 of 13 upstream gates; the 3 omissions include 2 positive states, so the pin can be misread |
| `RI-11` | major | ZARC-Studio | `contracts/schema-subset.mjs:54` + 7 sites named in `tools/oaif-200-rule.mjs` | `BLOCKED_PENDING_APPROVAL` — code-unit vs code-point divergence measured (`28c95d1b` vs `87195453`); several sites feed pinned digests, so consolidation is an owner decision |
| `RI-12` | minor | ZARC | `specification/core.md:24` (YAML leg) | `NOT_RUN` — no YAML refusal exercised in either consumer. **Corrected at the merge head:** ZARC now has a YAML read path (`integration/oaif_candidate/source.py`, `parse_yaml` / `_parse_yaml_events`) exercised by exactly one positive assertion, `parse_yaml("a: 1")` at `tests/test_oaif200_canonical_anchors.py:236`, while all eight of its refusal assertions go through `parse_json` or `check_tree`. Studio still has no parser. "No parser" and "a parser whose refusals are unexercised" are different gaps, and the row names the second one now |
| `RI-13` | minor | ZARC + Studio | tracked source trees | `ADJUDICATED_PER_TOKEN` — **corrected count:** 17 (ZARC) and 29 (Studio) distinct pre-2.0.0 `format` tokens, not the 18/17 carried here. Every token now has a disposition in `oaif-200-legacy-format-tokens-2026-12-19.json`: 27 `RETIRE_AFTER_AUTHORIZATION` (production paths, untouched by Milestone A and listed for their owners), 4 `HISTORICAL_AUTHORIZED`, 3 `CONSUMER_OWNED_RECORD_SCHEMA`, 2 `INTENTIONAL_NEGATIVE_CONTROL`, 1 `CURRENT_2_0_0`, 0 `STALE_FIX` |
| `RI-14` | minor | ZARC | `oaif_candidate_authority.py:190,195` | `PRESERVED_AUTHORIZED_PATH` — canonicalisation delegates to `engineering.local_exchange.serialization` instead of implementing `core.md:26` locally; the helper satisfies the clause, but candidate digests now depend on it. Corroborated after the merge: `integration/oaif_candidate/representation.py`, written by another work package, re-exports the same helper on the same reasoning |
| `RI-15` | major | ZARC | `tooling/verification/oaif_candidate_authority.py` vs `integration/oaif_candidate/source.py` | `BLOCKED_PENDING_APPROVAL` — the merge left **two implementations of the `core.md:24` read dialect** in one repository. Canonicalisation is shared; the refusal taxonomy is not: theirs adds nesting/size ceilings and refuses `-0` as a non-canonical token, claims this campaign neither makes nor tests. No test feeds the same refusal vectors to both readers, so a divergence would be silent **RESOLVED 2026-12-19 as a Milestone-A candidate path:** the register row above carries the designation, the delegation and the measured matrix (20 cases, 0 verdict disagreements, 5 recorded citation differences); disposition moved to `MIGRATED_CANDIDATE` and the candidate's standing did not. |
| `RI-16` | major | ZARC | `src/engineering/oaif2/{canonical.py,yaml_subset.py,crosscheck.py}` at **open, unmerged** PR #1535 head `67af0dfc` | `BLOCKED_PENDING_APPROVAL` — a **third** canonicalisation implementation and a **second** YAML parser are in flight in this repository. Measured at that ref, not from a checkout: `canonical.py` writes its own encoder ("the encoder is written here instead of borrowing a generic JSON library's defaults") rather than re-exporting the helper `RI-14` records — yet its ordering is correct, `canonical.py:81` does `sorted(value)` over `str` keys, i.e. code-point order per `core.md:26`. Its suite already does what `D-09` says nobody does: `test_oaif2_canonical_core.py:154` refuses YAML decimal/exponent tokens and `:229` proves the no-trailing-LF rule through `parse_yaml`. `crosscheck.py` recomputes the pinned upstream contract digests from scratch — real capability, but on the ZARC-vs-upstream axis, **not** the reader-vs-reader axis `RI-15` names. Overlap with PR #1540 is confined to generated artifacts (`comm -12` of the two file listings: package-layering ×2, review-register snapshot, test-command-map ×2), no `src/` or `tests/` collision **PREMISE CORRECTED 2026-12-19:** PR #1535 merged as `fe96f42c`, so this describes landed code rather than an open branch. The read-dialect half is gated by RI-15; the canonicalisation half - `local_exchange.serialization`, the `representation.py` re-export and `oaif2/canonical.py` - is not measured by that matrix and stays blocked pending an owner decision. |
| `RI-17` | minor | OAIF (observed read-only) + both consumers | `docs/oaif-2.0.0-candidate-pin.json` vs OAIF `refs/heads/main` | `PRESERVED_AUTHORIZED_PATH` — the frozen candidate sits **124 commits behind** live upstream at campaign close (`main` == `pre-main` == `33e3f914`, `ahead_by 124 / behind_by 0`, candidate reachable with tree `69285762…` unchanged). The hash pin holds — vendored subset and vector digests re-verify — but every upstream figure in these records is a statement about `932cdee7`, not about current OAIF, and was not re-derived |

Seventeen items: 2 blocker, 6 major, 9 minor.

`RI-16` is the one item that describes code **not in this tree**. It is included because the campaign rule is
that a residual which will change a measured row gets named before it lands, not reconstructed from a merge
conflict afterwards — and its `prerequisite` says plainly that no row may be quoted from it.

`RI-09` closed as an evidence gap and reopened as an interpretation limit. The pin first carried only run `50424937942`, whose `head_sha` is `0ba23e3c` — the declared source revision, not the revision actually pinned. Commit `02f8255c` added run `50425732087` beside it, independently re-verified here as `conclusion success` with `head_sha 932cdee7d47ff94adbf844ca27daca90bb932a30` and 87 tests. What that pass cannot mean is anything about ZARC: it is upstream's own suite over upstream's own tree, and no `authorization` value in the pin moved when it was recorded.

Four distinct OAIF revisions are in circulation across the estate — `9040bd3f` (historical pin), `0ca442da` (ownership registry binding), `0741c52b` (runtime test header) and `932cdee7` (frozen candidate). This register is the single place that names all four.

## Integration, measured 2026-12-19 after the merges

Milestone A's candidate path is **landed on the integration branch** in both repositories: ZARC #1540 → `pre-main e62c8d30d002f141681a4275049038650dce1da0` at 06:42:12Z, ZARC-Studio #812 → `pre-main 78ff41f24b73148a6c97484b6d91f7c6b952b3dc` at 06:46:22Z. Each merge commit has the **same tree as the head that was verified** (`git rev-parse <merge>^{tree}` equal, `git diff --stat` empty), which is what lets the 38 rows above describe the merged tree instead of a branch that merely once passed checks. Neither branch was deleted, so every reviewed head stays reachable by name.

The gate battery was then re-run at the merged ZARC tip itself, and the shared vector set re-compared between the two *merged* tips — same blob, same bytes, same digest. Full measurements, the Studio job-log read-out and its `--allow-escape-sequences` measurement failure are in `integration` here and in `bound_revisions.integration_merged_2026_12_19` in the matrix.

**Landing a candidate is not admitting one.** `release-gates.json` at the frozen revision still reads `normative_admission: NOT_APPROVED`, `release_authorization: NOT_GRANTED`, `consumer_cutover: NOT_AUTHORIZED`, and the boundary holds where it can be looked at: ZARC `main` is still `708d5788`, Studio `main` is still `539d1196`, both re-read with `git ls-remote`; no `2.0.0` tag exists in any repository; OAIF's local checkout is clean and this campaign created no commit, branch, gate, signature, manifest or tag there. Two PRs stay open estate-wide and neither is this campaign's to decide: ZARC #1535 (`RI-16`) and Studio #810.

## Dated correction 2026-12-19c: the YAML leg of `D-09` is now measured on the ZARC side (`RI-12` narrows)

This section does not rewrite the `ebfab285`-dated correction above (`MR-38`) or the `RI-12` row of the
residual table; it records what has changed since. Both described the tree as it stood then: `source.py`
with one positive `parse_yaml` assertion and no refusal assertion, and Studio without a YAML reader.
Since then `tests/test_oaif200_source_rules.py` landed (via `4e9da360`) with direct `parse_yaml` refusal
assertions for anchors/aliases/tags, multi-document streams and directives, duplicate keys, `-0`,
padded/decimal/non-finite plain scalars and non-string keys, and Studio landed its own subset YAML reader
`core/oaif200-yaml.mjs` with its own refusal codes. The zero-refusal wording is now stale; the dated
corrections stand as history and are corrected here rather than edited.

What moves `D-09` off `NOT_RUN`: commit `5b191342` on `feat/oaif200-yaml-refusals-d09` lands
`tests/test_oaif200_yaml_refusals.py` plus the shared set `tests/fixtures/oaif-200/yaml-refusals.json`
(45 cases, edited blob sha256 `be621a2996cfae86ba8b319c93bea6baec8ec2ad0c2de4dde2ba45d2c577c01d` at that commit). The
suite drives the clause's refusals through the ZARC candidate read path itself: every named construct
refuses at a recorded stage (`OWN_RULE`, `THIRD_PARTY_READER`, `CHECK_TREE`, `BYTE_INTAKE`), every refusal
is paired with a permissive PyYAML control that accepts the same bytes and a minimal-sibling control that
drops only the offending construct, and the JSON leg of `core.md:24` is reused from the frozen vector set
and cross-checked through both strict ZARC readers. Measured at that commit: 23 tests, 356 subtests, green;

Re-derived on 2026-12-19 at the landing merge, not carried unchanged: RI-15 (pre-main `5bbdae18`)
designated `engineering.integration.oaif_candidate.source` as ZARC's single implementation of
`core.md:24`, and that resolution rewrote the refusal prose this set quotes. All 22 stale needles were
re-measured against the authority's current wording and every refused row now also records the structured
refusal code the error attaches -- the suite asserts that code together with the `OAIF2-004` rule and the
`core.md:24` clause on the exception, so the rows bind the dialect vocabulary rather than a sentence a
later edit may reword again. No outcome, stage, class or mandate moved, and the counts hold at 23 tests /
356 subtests, which is what makes this a re-derivation rather than a relaxation. The set bytes therefore
changed: `7055fc64d78d0d138015ebd3e6771a72139e36acf1f9abb6f26e8d8d5fa64e76` replaces the digest above as
what ZARC commits, and the Studio twin on `oa/studio-oaif200-yaml-fixture` still holds pre-RI-15 bytes that
must be re-derived before that twin lands.
a missing pyyaml fails the suite rather than skipping it. No reader semantics changed.

What it does not establish, and `RI-12` keeps as its residual: the set's `studio` column is a recorded
authoring expectation that no committed Studio suite reads; Studio's `pre-main` carries neither the fixture
nor a suite over it, and the Studio rescue ref `oa/studio-oaif200-yaml-fixture` holds the pre-edit blob
`b137c42b31d285976836a2cd3483638e684ec0e7` (the edit removed a provenance claim that was untrue for
Studio at landing), so the cross-repo byte identity the set was authored for is still open on the Studio
side. Two of the 35 measured refusals are the installed third-party reader's error text, not rules ZARC
authored. The set is clause-derived, not an upstream anchor: OAIF publishes no YAML refusal vectors. This
is a dialect-refusal measurement on the read path, not conformance, not qualification, not product
acceptance, and it claims no reviewer and no approver.

The matrix `summary_counts` block was found stale at this revision (published 11 `AGREE_MEASURED` / 5
`SINGLE_SIDE_MEASURED` while the rows carried 10 / 6, drift left by the earlier `D-15` flip). With the
`D-09` flip it is re-derived from the rows: 10 + 2 + 7 + 1 + 1 + 1 = 22.

## Dated correction 2026-12-19d: `RI-03` and `RI-05` are implemented on the candidate path

This section adds to the record; it does not rewrite the rows above, the `ebfab285`-dated `MR-38`
correction, or the `2026-12-19c` correction. Both rows were recorded by that campaign as *proposed*
edits that its agent had no ownership to make (`RI-03` "Proposed edit only", `RI-05` "outside this
agent's ownership"). They are now made, on `fix/oaif200-ri03-ri05` against `pre-main 793ef67a`, as a
Milestone A candidate path: no tag, no production pin change, no authority retirement, no approval
recorded, and no claim of admission.

### Facts re-measured rather than trusted

A dedicated `--no-checkout` clone of `zarc-labs/OAIF` was provisioned with
`.github/scripts/git-fetch.sh` and every figure below read from it, because a value copied from the
register would inherit the register's own staleness:

| Claim | Measurement | Result |
| --- | --- | --- |
| candidate revision | `gh api repos/zarc-labs/OAIF/git/commits/932cdee7…` | `sha 932cdee7d47ff94adbf844ca27daca90bb932a30` |
| candidate tree | same response, `.tree.sha` (not `.commit.tree.sha`, which returns null) | `69285762bd0720a38ba51d8f2b89a501153d3cf2` — equals `candidate_tree` in `docs/oaif-2.0.0-candidate-pin.json` |
| lag quoted by the row | `git rev-list --count 0ca442da..932cdee7` | `143` — the register's figure reproduces |
| relationship | `git merge-base --is-ancestor 0ca442da 932cdee7` | ancestor, so the historical SHA is reachable and still resolves |
| state / version | `docs/oaif-2.0.0-candidate-pin.json` | `FROZEN_REVIEW_CANDIDATE`, `2.0.0`, `authorization.consumer_cutover NOT_AUTHORIZED`, `normative_admission NOT_APPROVED` |

### `RI-03`: what the row actually is, and why the fix is additive

`docs/governance/component-ownership-registry.json:11` is a **historical snapshot**, and the
measurement that proves it is read that way and not as an authority is in its only consumer,
`src/engineering/tooling/governance/ownership_registry.py`: the bound-revision currency block comments
"Historical bound revisions must resolve; current tip movement is informational", records
`CURRENT_TIP` as "the bound revision is the historical anchor and is never rewritten by this gate", and
downgrades any foreign-repository doubt to the note `BOUND_REVISION_FOREIGN_UNCONFIRMED` — "reported for
the owner, not gated". Foreign paths resolve at every cited band and are `note`-only, so no gate reads
line 11 as a live consumption claim.

That is exactly why overwriting `0ca442da` with `932cdee7` would have made the record *less* truthful,
not more: the sibling `verification` clause and `recorded: 2026-12-18` both attest that the SHA set was
checked on 2026-12-18, so replacing the value while keeping that clause would falsify the date-scoped
verification claim.

The genuine falsity was different and is measurable. `CMP-X20` names `specification/` as the
authoritative path, and `CMP-X20`/`CMP-X21` evidence prose already cites `932cdee7` (retargeted by
PR #1533), while the binding block named only `0ca442da`. Reading the two trees shows the contradiction
is not cosmetic:

```
path            0ca442da   932cdee7
specification   MISSING    tree
specifications  tree       MISSING
```

So the registry asserted an ownership boundary over a directory that does not exist at the only OAIF
revision its own binding block admitted — SR-13's "would cite a revision its own binding block does not
name", now demonstrated. The fix therefore *adds* the missing band rather than moving the anchor:
`bound_revisions.oaif_2_0_0_frozen_review_candidate`, mapped to `zarc-labs/OAIF` in
`BOUND_REVISION_REPOSITORIES` so foreign OAIF paths resolve at both bands and the gate can confirm the
candidate's existence in the cited repository. Both bands are now named, the anchor is intact, and the
`verification` clause carries the candidate-path caveat explicitly.

Gate before and after: `ownership-registry: PASS - 0 violation(s), 23 reported finding(s)` →
`PASS - 0 violation(s), 24 reported finding(s)`. The single new finding is the informational
`BOUND_REVISION_FOREIGN_NOT_VERIFIED` row for the added band, which is the expected shape of a default
run that makes no network calls. `tests.test_component_ownership_registry_gate`: 28 tests, OK.

### `RI-05`: what the mode needs, and the fail-closed evidence

`oaif_vendor --verify-upstream` needs one thing beyond the repository itself: a git object store in
which `git ls-tree -r <candidate>` succeeds. It never reads an OAIF worktree, so `--no-checkout` is
sufficient and no sibling checkout, vendored path or `OAIF_REPO` environment variable is required. The
job already had that store; it simply had no step that used it for vendor identity.

The leg was added only after confirming it can produce a rejecting verdict. Four paths were measured at
this tip, each in the same `set -euo pipefail` shape the step uses:

| Condition | Observed | Exit |
| --- | --- | --- |
| truthful run | `status PASS`, `upstream_paths 114`, `vendored_paths 71`, `failures []` | 0 |
| recorded blob id zeroed | `status FAIL`, "upstream blob id for bindings/README.md is 20c7a05a…, vendor manifest claims 0000…" | 1 |
| `--oaif-root` pointing nowhere | `cannot list 932cdee7… in …: No such file or directory` | 1 |
| `--oaif-root` omitted | `--verify-upstream requires --oaif-root` | non-zero |

A green run is therefore evidence rather than absence of evidence: the authority it compares against is
upstream's own objects at the pinned revision, so a pin to a blob that does not exist upstream cannot
pass. `tests.test_repository_inventory`, `tests.test_workflow_actions`,
`tests.test_aggregate_verification`, `tests.test_migration_references`: 75 tests, OK.

### Inventory and pin work this change did and did not need

No workflow file was created and no job was added, so the declaration fan-out a new
`.github/workflows/*.yml` triggers (manual-only set, isolated-set markers, aggregate source lists) does
not apply: `aggregate_verification.py:126` already maps the display name
"Paired repository structural inventory" to this file, and the map's `CI_SOURCE_DIRS` counter keys on
workflow *files*, which did not change.

The file did carry one recorded identity worth naming.
`docs/governance/zero-legacy-migration-inventory.json` pins
`.github/workflows/verify-repository-inventory.yml` with `identity_form: git-blob-sha1` and
`git_blob_sha1: e4c41b3ff85780b3378d94842b3bac6eccc9d24b`. That value is already historical: the blob
at `pre-main 793ef67a`, before this change, is
`a82e6323f56709ceffb65eed689418a27ccd6544`. Nothing reads it as a gate —
`migration_references.py` resolves each reference with `cat-file -t <recorded revision>:<path>` and its
own report says "recorded content identities and consumer prose are not verified" — so re-pinning it
would convert a dated snapshot into a false currency claim. It is left alone. No `sha256`
`reviewed_files` digest pin covers either edited file.

### Standing after this change

`RI-03` and `RI-05` remain candidate-path work. Neither advances `normative_admission`
(`NOT_APPROVED`), `consumer_cutover` (`NOT_AUTHORIZED`) or `release_authorization` (`NOT_GRANTED`);
`docs/oaif-review-pin.json` is untouched and stays in force; no tag was created and no production pin
moved. Rows recorded by other work packages (`RI-01`, `RI-02`, `RI-04`, `RI-10`, `RI-11`, `RI-12`,
`RI-13`, `RI-15`, `RI-16`, `RI-17`) are not spoken for here.

## Reproducing the measurements

```bash
git ls-remote https://github.com/zarc-labs/OAIF refs/heads/main refs/heads/pre-main
git ls-files src/runtime/core | wc -l                     # 382
git ls-files simulation | wc -l                            # 510
git ls-files interfaces/schemas | wc -l                    # 16
git ls-files docs/upstream | wc -l                         # 72
git ls-files 'src/engineering/tooling/verification/check_oaif_*' | wc -l   # 5
git ls-files '.github/scripts/check_oaif_*' | wc -l        # 0
git grep -il oaif HEAD -- src/runtime/core | wc -l         # 4
git grep -in oaif HEAD -- docs/governance docs/traceability requirements | wc -l   # 1368
git grep -c OAIF-REQ-C HEAD -- docs/traceability/reports/master-rtm.csv            # 90
PYTHONPATH=src:. python -m engineering.tooling.verification.oaif_vendor --check
PYTHONPATH=src:. python -m engineering publication check-terminology --enforce --out build/terminology-audit.json
```

## Dated correction 2026-12-19e: the Studio twin of the D-09 set has landed

This section adds to the record. It rewrites nothing above: the `5b191342` account of the ZARC
landing, the RI-15 re-pin and the `2026-12-19d` correction all stay as written, including their
superseded statements, because they describe the estate at their own revisions.

What changes: the Studio-side residue this register left open is closed. `zarc-labs/ZARC-Studio`
merged PR #835 into its `pre-main` at `4b6dd83d14dd4134f9187b01c59136b6cfeb0240`, which lands

* `tests/fixtures/oaif-200/yaml-refusals.json` at the bytes ZARC pins -- sha256
  `7055fc64d78d0d138015ebd3e6771a72139e36acf1f9abb6f26e8d8d5fa64e76`, 53,909 bytes, 45 cases -- so
  the cross-repo byte identity the set was authored for is now established rather than intended,
* `tests/oaif200-yaml-refusals.test.mjs`, which re-derives the `studio` column of every row against
  those bytes with Studio's own reader (`core/oaif200-yaml.mjs`, then `core/oaif200-canonical.mjs`),
  and reports 37 refusals / 8 admissions, 36 refusals at the reader stage and 1 at the canonical
  walk, 17 refusal codes exercised, and divergence from ZARC on exactly the two rows the set names
  (`Y-DIV-01`, `Y-DIV-02`),
* `docs/governance/oaif-200-studio-yaml-twin-2026-12-19.md`, Studio's dated record of that measurement.

Three consequences are stated plainly. The rescue ref `oa/studio-oaif200-yaml-fixture` and its
pre-edit blob `b137c42b31d285976836a2cd3483638e684ec0e7` are no longer the thing Studio's twin waits
on; the claim that Studio ships no YAML parser and reads no suite is withdrawn; and the set's own
`provenance` prose, which still carries the pre-landing wording, was deliberately not edited because
those bytes are digest-pinned by both twins -- the fixture is a shared document, not a local note.

What this does not do: `D-09` keeps `SINGLE_SIDE_MEASURED` in the compatibility matrix. No test in
this repository runs Studio's engine, so the row still records one consumer's measurement plus the
other repository's report, and calling that cross-repo agreement would be a claim ZARC has not
verified. `RI-12` narrows to the set's clause-derived origin, the two third-party-reader refusals
inside the 35, and the two pinned divergences. No reviewer, approver, acceptance or release
disposition is recorded here or implied by this landing, and no completion gate moved.

## Deliberate non-claims

* No file asserts OAIF 2.0.0 is supported, compatible, adopted, certified, qualified, compliant, interoperable or production-ready.
* No human reviewer, `review_date`, approval or acceptance disposition appears anywhere. Provenance tokens are agent-scoped and dated.
* No gate value was flipped; every authorization field is carried forward verbatim from the candidate pin.
* `docs/traceability/manifest.json` is untouched, so candidate paths cannot leak into its input digest.
* The RTM and the 3.0.0 requirement baseline are untouched, including all 90 `OAIF-REQ-C` rows.
* `review-register --write` was **not** run. The register re-publication is the campaign's final commit and belongs to the coordinator; `MR-31` records it as `NOT_RUN` on purpose.
* A schema pass or a synthetic exchange is not real target interoperability, and no row presents one as such.
