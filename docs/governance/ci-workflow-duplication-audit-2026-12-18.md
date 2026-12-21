<!-- SPDX-License-Identifier: Apache-2.0 -->
# Consolidated CI duplication and optimization audit (2026-12-18)

Provenance: `DELEGATED_AGENT_EXECUTED_2026-12-18`.

Directive: check every GitHub Actions workflow in the estate for duplication and
optimization, then fix what the measurement supports. Six pull requests landed on
`pre-main` ([#1483], [#1484], [#1485], [#1486], [#1487], [#1488]) plus two in Studio and
one in OAIF (§8); this record states what was measured,
what was changed, and - equally important - which plausible optimizations were
**rejected by evidence** so they are not proposed again without new data.

Every figure below is marked with how it was obtained:

- **M** - re-measured in this session against the revision named in the row.
- **C** - carried forward from an earlier audited run of this campaign and not
  re-measured here; treat as a claim until re-derived.

## 1. Inventory (M)

| repository | revision measured | `.github/workflows/*.yml` | distinct workflows called | called-graph headroom (cap 50) |
|---|---|---|---|---|
| `zarc-labs/ZARC` | `1097c8d8` (`pre-main`) | 57 | 50 | **0** |
| `zarc-labs/ZARC-Studio` | `0a2a0cdb` (`main` = `pre-main`) | 23 | 22 | 28 |
| `zarc-labs/OAIF` | `dd02e12b` (`main`) | 3 | 0 (no reusable graph) | 50 |
| `zarc-labs/.github` | - | 0 (no `workflows/` directory) | - | - |
| **total** | | **83** | | |

ZARC's aggregate call graph is `main-verification.yml` → 47 direct `uses:` plus 3 further
workflows reached through 7 intermediate callers, giving 50 unique files - exactly the
platform limit. The mechanism is documented in-workflow at
[`.github/workflows/verify-offline-review-gates.yml`](../../.github/workflows/verify-offline-review-gates.yml)
l.45 and enforced by `consolidated_gate_inventory` plus
[`tests/test_aggregate_verification.py`](../../tests/test_aggregate_verification.py).

## 2. Constraints that decide what may change (M)

| constraint | measured |
|---|---|
| ZARC reusable-workflow graph | 50/50 - a new `workflow_call` file is illegal; a composite action or shell script is cap-neutral |
| digest-locked workflow files | 10 of 57: `verify.yml`, `verify-native-core.yml`, `native-review.yml`, `verify-local-engineering.yml`, `verify-engineering-services.yml`, `verify-synchronized-simulation.yml`, `verify-zephyr-runtime-virtual.yml`, `verify-vehicle-demonstrator.yml`, `verify-native-binding.yml`, `verify-simulator-readiness.yml` (from the 859 `reviewed_files` paths in `docs/design/engineering-services/implementation-assessments.json`) |
| ZARC workflow files free to edit | 47 of 57 |
| Studio byte-locked workflow | `verify.yml` only - `tests/source-trace.test.mjs` l.42-71 admits **action-revision-line** edits on top of blob `abc58ee622099980b013664978b5b44f6c89657c`, which is the live blob at `0a2a0cdb` |
| new test file | requires `docs/verification/test-command-map.{md,json}` regeneration in the same PR (`tests/test_generate_test_command_map.py`) |
| ZARC consolidated verdict trigger | `push: [main]` + `workflow_dispatch` only - pushes to `pre-main` cost zero compute |
| Studio pilot verdict trigger | `push: [main]` + `workflow_dispatch` only - `pre-main` costs zero compute |
| OAIF verdict trigger | `main`, `pre-main` and `pull_request` |

The `origin/main..origin/pre-main` delta after all four PRs was intersected with the 859
digest-pinned paths: 14 changed files, **0 pinned hits**. Nothing in this campaign can
trip the assessment-record gate at promotion.

## 3. Duplicates found and removed

| PR | duplication | before (M) | after |
|---|---|---|---|
| [#1483] | the cross-repo Studio pin rule (ancestor check + lag vs tolerance) re-implemented inline | 4 copies: `verify-offline-review-gates.yml`, `verify-repository-inventory.yml`, `verify-studio-journeys.yml`, `verify-studio-paired-native.yml` | one script `.github/scripts/verify-studio-pin.sh`, 4 callers, plus `tests/test_studio_pin_shared_gate.py` holding the fan-out |
| [#1484] | verification commands repeated across jobs | `docs/verify_requirements_5.py` in 3 executors, `architecture verify` in 3, `architecture gen-architecture-traceability --check` in 2, and the `package-layering --check`/`--verify-reproducible` pair duplicated from `verify-package-layering.yml` into `smoke-test.yml` (where `tests.test_package_layering` was additionally named twice in one job) | each command runs once, in the job whose name declares it |
| [#1485] | one action pinned at two releases | `actions/upload-artifact`: 47 uses @ `cf430e03` (v7.0.2, 2026-10-07) + 1 @ `ea165f8d` (v4.6.2, 2025-03-19) | 48 uses @ v7.0.2; `tests/test_action_pin_consistency.py` pins one SHA per action, no unpinned `uses:`, owner allowlist `actions/` |
| [#1486] | the offline-gate selection names held in three copies + five wrappers | 12 names × 3 copies, unchecked | `tests/test_offline_gate_selection_parity.py` asserts the three sets are identical, every named selection guards a real job, and each wrapper selects its own name |

Two stale claims were corrected in the same pass: `docs/reviews/phased/`**`verification-review-phase-o.md`**
§4.2 recorded the pin set as `upload-artifact` v4.6.2 and `download-artifact` v4.2.1
"Current" when the tree had v7.0.2 (47:1) and v8.0.2; and [#1483] had landed
`tests/test_studio_pin_shared_gate.py` without regenerating the test-command map, which
[#1484] repaired.

## 4. Measured cost baseline (M)

Run `50269921039` (`Consolidated main verification`, revision `0e288210`, conclusion
success, 09:49:39Z → 10:56:28Z):

| metric | value |
|---|---|
| wall clock | 66.8 min |
| jobs | 84 |
| Σ job-minutes (sum of step durations) | 208 |
| longest job | `verify-studio-recordings / synthetic-soak` 60 min |
| second longest | `verify-renode / p01-hpc` 56 min |
| third | `verify-renode / sil` 8 min, `verify-studio-journeys / synchronized / clock` 8 min |

Σ job-minutes is not the delivery latency. The two 50+-minute jobs are off the critical
path of the verdict that gates a release only in the sense that they still must finish;
shortening a job on the fan-in path is the only wall-clock lever, and the fan-in here is
`verify-renode` → `p01-hpc` (56 min) alongside `synthetic-soak` (60 min), so the two
longest jobs are near-balanced. Removing ~9 s of duplicated step work out of 208
job-minutes (#1484, C from that PR's measurement) buys nothing measurable; it was done
for attribution - a red job should name one cause - and to stop a rule drifting between
copies of itself.

## 5. Reviewed and deliberately kept

| proposal | verdict | evidence |
|---|---|---|
| collapse the 5 dispatch wrappers into direct `gh workflow run` calls | **keep the wrappers** | M: each wrapper is `on: workflow_dispatch` only, nobody `uses:` them, and each calls `verify-offline-review-gates.yml` which is *already* in the called-graph → deleting them frees **0** of the 50 slots and removes 5 named signals from the manual surface. They are also the only place the selection names are exercised as *callers*, which [#1486] now fences. |
| run `selection: all` once instead of 11 guarded jobs | **rejected** | M: `main-verification.yml` l.75-77 already calls it with `selection: all`; the 11 `if:` guards exist so a wrapper can run **one** job. Removing the guards would make every dispatch run all 11. |
| unify ZARC runner labels to cut image variety | **rejected** | C: `verify-host-guest-compatibility.yml` l.12-30 asserts OS diversity between jobs on purpose; unification breaks that assertion, it does not simplify the graph. |
| add new `workflow_call` wrappers to split monolithic gates | **illegal** | M: 50/50 consumed. Composite actions or `.github/scripts/*.sh` are cap-neutral, which is why #1483 used a shell script. |
| hoist shared steps into an org-level composite action | **deferred, owner decision** | C: needs a canary workflow and cross-repo trust decision; no measured duplication remained that only this would fix. |
| cache `Provision pinned Zephyr and Renode` | **deferred** | C: 2,114 s across 8 executions, and 4 of the 7 files involved carry `reviewed_files` digest pins, so the change is pin-expensive. Cheapest large compute lever, not the cheapest change. |
| gate or trim `synthetic-soak` | **deferred, owner decision** | C: ~2,957 min/week of the estate total; M: it is 60 of 208 job-min in a single run, and trimming it saves compute, not wall clock, while weakening the soak evidence class. |
| scope the static `studio-public-pages` / `zarc-public-pages` / `oaif-public-pages` concurrency groups | **no change** | M: all three are publish workflows with `cancel-in-progress: false`; a static group serializes deploys, which is the intent. Scoping them per-run would allow concurrent Pages deployments. |
| add `npm` caching to Studio's 19 `actions/setup-node` uses | **rejected after measurement** (see §8) | Written as "deferred until measured": Studio had **0** `cache:` lines, and a cache key that misses silently is worse than none. The timing pull was done the same day and it removed the item rather than confirming it. |

## 6. Cross-repository asymmetries recorded, not changed (M)

| surface | ZARC | Studio | OAIF |
|---|---|---|---|
| `actions/checkout` | `11bd7190` v4.2.2 ×82 | `3d3c42e5` v7.0.1 | - |
| `actions/setup-python` | `a26af69b` v5.6.0 ×48 | `6d4fd22b` v7.1.0 | - |
| `actions/upload-artifact` | `cf430e03` v7.0.2 ×48 | `cf430e03` v7.0.2 ×24 | - |
| `actions/deploy-pages` | `d6db9016` v4.0.5 ×1 | `368f8252` **v5.0.1** ×1 | - |
| `actions/upload-artifact` retention declared | 48/48 steps | 21/24 steps | - |
| third-party action owners | `actions/` only, all SHA-pinned | `actions/` only, all SHA-pinned | - |
| per-PR CI | none (main-only) | none (main-only) | yes (`pull_request`) |

Two of these are deliberate and two are open. `checkout`/`setup-python` sit three and two
majors behind upstream in ZARC across 130 call sites: bumping them changes runner and
action runtime requirements estate-wide and belongs to a single supply-chain change
verified by a consolidated verdict, not to CI de-duplication - the reasoning is recorded
in §4.2 of `docs/reviews/phased/verification-review-phase-o.md`. Studio's 3 upload steps
without `retention-days` are `runtime-bridge.yml` (`studio-native-firmware-evidence`) and
two in `verify.yml` (`studio-reference-performance`, `studio-offline-install-evidence`);
the `verify.yml` pair is blocked by the byte-lock admission chain until a successor pin is
recorded there.

## 7. Remaining queue and block classes

| item | repository | class |
|---|---|---|
| `npm` cache timing study before any `cache:` is added | Studio | needs measurement |
| `playwright` 1.58.2 (5 node workflows) vs `playwright==1.58.0` (`standalone-python-regressions.yml` l.91) | Studio | small fix, unblock on go |
| `tools/run-tests.mjs` l.7 says the python gate is "called directly by `main-verification-pilot.yml` and by `verify.yml`" - the pilot does **not** call it directly (only Studio `verify.yml` l.14 does) | Studio | **fixed** in Studio [ZARC-Studio#779](https://github.com/zarc-labs/ZARC-Studio/pull/779) |
| `runtime-bridge.yml` upload missing `retention-days` | Studio | small fix; the `verify.yml` half is byte-lock blocked |
| hoist 3 repeats of `oaif-0.1.0-candidate.1-review.zip` (`standalone-review.yml` l.70, 84, 90) into one env var | OAIF | small fix |
| `cancel-in-progress: ${{ github.event_name == 'pull_request' }}` on the two event-scoped groups | OAIF | small fix; must stay false for `main`/`pre-main` so a push never destroys a verdict |
| `release-staging.yml` has never produced a run | OAIF | **owner decision** (delete, schedule, or document as manual) |
| promote this campaign to `main` as one batch | ZARC | blocked on the pending `main` verdict at `37a06e21` |

## 8. Studio and OAIF dispositions (same day, after §1-§7 were written)

The audit's Studio/OAIF queue was executed against measurement rather than kept as a
plan. Recorded here so §5 and §7 above read as they were written at the time:

| item | outcome | evidence |
|---|---|---|
| Studio duplicated upstream-checkout recipe | **fixed** - [zarc-labs/ZARC-Studio#778](https://github.com/zarc-labs/ZARC-Studio/pull/778) | M: the "clone the pinned ZARC revision into `$RUNNER_TEMP/<dir>`" recipe existed at **12 sites** in 9 workflows and had already diverged - 9 of 12 asserted `rev-parse HEAD` equality, 5 of 12 validated the 40-hex shape, and the variable name differed at one site. Now one `tools/ci-checkout-zarc-revision.sh` + `tests/ci-zarc-checkout-shared.test.mjs`; two clone-without-checkout sites (`upstream-candidate-plan.yml`, `upstream-obligations.yml`) are an explicit allowlist. This was the largest genuine duplication found in the estate, bigger than any ZARC item in §3. |
| Studio §5 row "npm caching, deferred until measured" | **retracted as a lever** | M: pilot run `50290725416` (`0a2a0cdb`, success) = 27 jobs, **41 Σ job-min**, 7.8 min wall; aggregating step durations by name, no `npm ci`/`npm install` step appears in the top costs at all - the largest are `Execute actual diagnostic render matrix` 677 s ×2, firmware-cache *restore* 179 s ×3 (a cache already exists), `Provision exact upstream Zephyr, SDK and Renode` 168 s ×3, `npx playwright install` 122 s ×4, and 26 × `actions/checkout` = 72 s total. Seven workflows do run `npm ci`, outside the measured top costs. Caching node modules therefore cannot move either the compute or the latency budget here. |
| Studio `runtime-bridge.yml` upload without `retention-days`, and the stale CI-path claim | **fixed** - [zarc-labs/ZARC-Studio#779](https://github.com/zarc-labs/ZARC-Studio/pull/779) | M: 24 upload steps, 21 bounded; the third `runtime-bridge.yml` step now matches its two siblings. The other two are in `verify.yml` and stay **blocked** by the §2 byte-lock until a pin-admission change exists. |
| Studio `playwright` 1.58.2 (node) vs 1.58.0 (python) | **rejected - not fixable as stated** | M: PyPI offers only `1.58.0` in the 1.58 line (`latest: 1.66.0`); npm has `1.58.2`. The patch does not exist for the python package, so "one version" would be a capability bump, not de-duplication. |
| OAIF `oaif-0.1.0-candidate.1-review.zip` stated four times | **fixed** - [zarc-labs/OAIF#181](https://github.com/zarc-labs/OAIF/pull/181) | The literal is the *rendered* form of `governance/build_review_bundle.py` `ARCHIVE = f"oaif-{VERSION}-review.zip"`; the workflow now resolves it once into `REVIEW_ARCHIVE`. Verified the resolved string is byte-identical to the literals it replaced. |
| OAIF `cancel-in-progress` for `pull_request` | **rejected by census** | M: last 100 runs → 46 `pull_request` runs of `standalone-review.yml`, 42 min of combined lifetime, and **46 distinct head SHAs** - no same-commit pile-up exists to cancel. §5's earlier framing ("190 of 191 PR runs superseded", C) was not reproduced at this window and is superseded by this count. |
| OAIF `VERSION = "0.1.0-candidate.1"` vs the 1.0.0 release target | **owner decision, flagged** | Bumping it renames the published review artifact and the fields derived from it (`versionInfo`, `packageFileName`). Out of CI scope. |
| OAIF `release-staging.yml` never produced a run | **owner decision, flagged** | Delete, schedule, or document as manual. |
| how the Studio increment got verified at all | **dispatch is the only route, and it earned its keep** | M: Studio `pre-main d4825145` has no trigger (§2), so the pilot was dispatched against it. The first dispatch `50303660834` (`30d4b5c0`) was **red** on exactly one assertion - `tests/architecture.test.mjs` l.36: `docs/architecture-boundaries.md is stale: run python tools/architecture.py --generate`, because [#778](https://github.com/zarc-labs/ZARC-Studio/pull/778) regenerated `evidence/test-manifest.json` for its new test file but not the boundaries publication (test layer `456` → `457` plus one `imports: none` row). `verify / verify` failed only as a *derived* verdict, so this was one cause, not two. Repaired by [ZARC-Studio#780](https://github.com/zarc-labs/ZARC-Studio/pull/780) (`d4825145`), with the fix proven locally before promotion - `node --test tests/architecture.test.mjs` 15/15 pass at that tip, and `python tools/architecture.py --generate` is the only writer of the 2-line delta. Re-verification dispatched as `50305840546`. Lesson for the Studio regen chain, which has more than one link: **a PR adding a `tests/**` file must regenerate both published views of the tree** - `node tools/de-test-manifest.mjs` *and* `python tools/architecture.py --generate`. |
| which verdicts actually ran for this campaign | **three of four arms are green-backed, one is dispatch-only** | M: OAIF [#181](https://github.com/zarc-labs/OAIF/pull/181) carries a real PR verdict (`50302624212` success) and its merge moved `pre-main 4155359` with `50303167735` **success**, because OAIF is the one repository that runs CI on `pull_request` and `pre-main`. Studio's arms (#778, #779, #780) have **no** automatic verdict at any stage before `main`. ZARC's [#1483]-[#1488] ran no CI on `pre-main` either; the gates were re-executed locally against the merged tip (`test_action_pin_consistency`, `test_offline_gate_selection_parity`, `test_studio_pin_shared_gate`, `test_generate_test_command_map` - 16 tests) and the consolidated verdict is what promotion to `main` produces. |

## 9. Non-claims

- Nothing here was verified by a build; per the standing directive, GitHub Actions is the
  builder. Local verification was the named suites plus two mutation experiments that
  prove the new gates fail before they pass.
- No conclusion in this record depends on a workflow run that had not completed at
  13:00Z 2026-12-18. The `main` verdict for `37a06e21` was still queued when this was
  written, and `50289937444` (`1a3f3bed`) was still running. The Studio re-verification
  dispatch `50305840546` is named in §8 as the run that will re-check `d4825145`; it was
  queued when §8 was written and no finding here rests on its outcome - the repair is
  backed by the local `node --test tests/architecture.test.mjs` result instead.
- No reviewer, review-date, acceptance or release disposition is recorded here or by any
  PR in this campaign. Promotion and the `1.0.0` tag remain owner actions.
- The claim "no duplicates remain" is scoped to the classes enumerated in §1-§3 of the
  directive surface (repeated commands across jobs, repeated shell rules across
  workflows, split pins of one action, untracked copies of one name list). It is not a
  claim about semantic duplication of *source*, which is gated elsewhere and recorded in
  [`docs/governance/duplication-semantic-dispositions-2026-12-18.md`](duplication-semantic-dispositions-2026-12-18.md).

## 10. Addendum, 2026-12-18 (later that day): the shared advisory review adoption and what it broke

Written by a delegated agent after §1-§9 had been merged. It corrects one §6 row and records a
supply-chain admission; both are append-only corrections, so §6 is left standing as measured.

**What happened.** The same day the estate adopted the organisation-owned advisory source review
in `zarc-labs/.github` (ZARC [#1493], Studio #787, OAIF #185) by adding a 12-line
`.github/workflows/shared-free-quality-review.yml` to each repository. The wrapper's single job is
`uses: zarc-labs/.github/.github/workflows/shared-free-quality-review.yml@c274b6b43efcc26043f8bc4026ad30e547c53c19`.
It cannot be replaced by dispatching the org workflow directly: that review checks out the
repository in whose context it runs, so a plain `workflow_dispatch` on `zarc-labs/.github` would
analyse the profile repository and nothing else. Only a call from the reviewed repository's own
context makes the advisory leg see this tree.

**The §6 row "third-party action owners: `actions/` only" is superseded for ZARC and Studio by that
adoption, and was never true of OAIF, which has no owner-allowlist gate.** Measured at `824d7930`
(`pre-main`), the adoption broke three ZARC machine-checked inventories, and each was repaired by
classifying the file rather than by relaxing the inventory:

| gate | measured failure at `824d7930` | repair |
|---|---|---|
| `tests/test_action_pin_consistency.py::test_only_actions_org_is_referenced` | `['actions', 'zarc-labs'] != ['actions']` | owner set extended to `["actions", "zarc-labs"]` with this record as the deliberate basis; two new assertions scope the admission to one repository, one file, no `with:`/`secrets:` surface |
| `tests/test_aggregate_verification.py` (consolidated graph) | `ValueError: reusable entry point unavailable: shared-free-quality-review.yml`, then `ValueError: unsupported or conditional reusable workflow call` | the file joins `MANUAL_ONLY_WORKFLOWS` (so the graph does not require a call site) and joins the wrapper-loop exemption beside `publish-engineering-portal.yml`, because its delegation target is an org workflow that `_calls()` cannot resolve as a local gate |
| `tests/test_workflow_actions.py::test_the_isolated_set_is_what_l_13_measured` | `'ZARC-DISPATCH-ONLY:' not found` | the file carries both L-13 markers and joins the pinned isolated list |

**Why classification and not pilot wiring.** Reaching the advisory review from
`main-verification.yml` would make an organisation-owned, non-approving check an admitted leg of
`Required consolidated verification verdict`, so an upstream edit or a runner-tool absence could
turn consolidated verification red for a surface that records no approval. Studio took the same
decision by name, not by pattern: `tests/ci-main-consolidation.test.mjs` keeps an
`advisoryOnly` set and asserts the traded guarantees (no `workflow_call`, dispatch-only, read-only
permissions, exactly one pinned delegation, nothing granted, nothing published). ZARC now asserts
the equivalent shape in `test_the_advisory_delegation_stays_inert_and_pinned`, so the exemption is
checked rather than assumed in either repository.

**Residual risk, recorded not accepted away.** `zarc-labs/.github` is maintained by the same agent
identity as these three repositories, so the admitted call is first-party trust and not independent
assessment; the pinned revision is reachable from the org `main` and byte-identical to that branch's
copy (both 5190 bytes, `sha256 3a31db82a7bc…`), measured 2026-12-18 against `01c4d647`, so the pin
is not a stranded branch tip; and the review's own report text states it "is not a test, acceptance
or release decision", which is why it gates nothing here.


## 11. Addendum, 2026-12-21: the org copy of the shared advisory review moved off the pinned bytes

Written by a delegated agent. Append-only, so §10 is left byte-intact including its
byte-identity sentence, which was true as measured on 2026-12-18 against `01c4d647`.

**What changed on the org side.** `zarc-labs/.github` commit
`d21f4b4b4efaef473720175a4326ba04e29d5e71` ("fix(workflows): align the shared advisory
checkout pin with the estate", 2026-12-21 22:35 +0100, one file, +1/-1) moved
`.github/workflows/shared-free-quality-review.yml` line 17 from
`actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683` (v4.2.2) to
`actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` (v7.0.1). Read as remote state,
not from a local ref: `git ls-remote origin refs/heads/main` returns
`bdde780e70b84889f577b91e06fbb768715ab2cb`, and `git merge-base --is-ancestor d21f4b4
origin/main` is true.

**Which half of the §10 sentence no longer holds.** Re-measured 2026-12-21 by hashing the
git blobs directly. Both copies are still 5190 bytes - the edit replaces one pin string with
another of equal length - but the digests differ. The pinned `c274b6b4` copy is
`sha256 3a31db82a7bc607eaca508a0f4f3532a0a46333df83c78ab4e7914dff5c8fc80`; the org `main`
copy is `sha256 8732e3996ac77c4fcc506122345451c3c99e12934d6e505b589beb8e36f89ab3`. "Byte-identical
to that branch's copy" is therefore false from 2026-12-21 onward, and must not be read as
implying that a consumer run executes current org default-branch content.

**The org change is inert to every consumer until each caller is re-pinned.** Each consumer
repository carries its own same-named wrapper, and measured at each repository's own HEAD all
three still delegate to the pinned revision
`zarc-labs/.github/.github/workflows/shared-free-quality-review.yml@c274b6b43efcc26043f8bc4026ad30e547c53c19`
(ZARC `.github/workflows/shared-free-quality-review.yml:27`, ZARC-Studio, OAIF). GitHub runs the
reusable workflow at the pinned SHA, so the bytes each wrapper executes remain §10's `3a31db82…`,
not `8732e399…`. The org edit reaches a consumer run only when that pin moves.

**Why the coordinated consumer re-pin was deliberately not performed in this wave.** Re-pinning
the three wrappers edits three tracked blobs. ZARC's every-file review register is keyed to a
git-blob identity over every tracked path, so the edit invalidates it and forces a re-publish as
the final commit of its own change; OAIF's side is gated by its own revision-keyed governance
baseline, which any edit trips and only an owner re-pin can move (not re-measured in this session,
carried as the recorded reason). Folding that into a documentation-correctness wave would couple
this record to two regeneration tranches that have their own sequencing. No gate resisted:
`tests/test_action_pin_consistency.py` asserts pin *shape* for reusable calls (full SHA, an
organisation-owned repository, a path inside that repository's own `.github/workflows/`), not
identity with the org default branch, so nothing here needed weakening, and no existing check was
relaxed, skipped or deleted. The same superseded byte-identity prose also sits in
`tests/test_action_pin_consistency.py` at the 2026-12-18 admission comment; it is left for the
owner because that file is itself tracked and register-pinned, and a test-source edit changes a
blob the registers digest for no consumer-facing benefit. This addendum is the correction of record.

**Still advisory, still gating nothing.** Unchanged, and machine-checked rather than asserted in
prose: `src/engineering/tooling/verification/aggregate_verification.py` keeps
`shared-free-quality-review.yml` in `MANUAL_ONLY_WORKFLOWS`, excludes it from
`OFFLINE_GATE_WRAPPERS` by name, and records that it "reports advisory findings and can gate
nothing" and may not be called from the consolidated graph. Nothing in this section is a review,
approval, certification or compliance statement about the org workflow or about any consumer
wrapper; it records pin drift and its blast radius, and no verdict is claimed for it.


[#1483]: https://github.com/zarc-labs/ZARC/pull/1483
[#1484]: https://github.com/zarc-labs/ZARC/pull/1484
[#1485]: https://github.com/zarc-labs/ZARC/pull/1485
[#1486]: https://github.com/zarc-labs/ZARC/pull/1486
[#1487]: https://github.com/zarc-labs/ZARC/pull/1487
[#1488]: https://github.com/zarc-labs/ZARC/pull/1488
[#1493]: https://github.com/zarc-labs/ZARC/pull/1493
