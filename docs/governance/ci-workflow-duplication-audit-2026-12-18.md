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

## 11. Addendum, 2026-12-21: three days later - what moved, what closed, and one measurement trap

Provenance: `DELEGATED_AGENT_CI_AUDIT_2026-12-21`.

Written by a delegated agent under the directive "fix everything using parallel subagents",
scoped to this record's surface. §1-§10 are left standing exactly as measured; every figure
below names its own revision, and where a §1-§10 row is superseded the original is cited and
left in place rather than edited - the pattern §10 itself uses.

Revisions measured at 2026-12-21: ZARC `main` == `pre-main` == `cd1940d1`; ZARC-Studio `main`
`6c5e8bd8`. OAIF and `.github` were read but not re-tipped in this session.

### 11.1 §1's inventory counts are stale (M)

| repository | §1 count | count at 2026-12-21 |
|---|---|---|
| ZARC | 57 | **59** |
| ZARC-Studio | 23 | **27** |
| OAIF | 3 | **8** |
| `.github` | 0 | **1** |
| total | 83 | **95** |

Recounted by directory listing of `.github/workflows/*.yml` at the revisions above. §10 is
already inconsistent with §1 on `.github` - it records the adoption of a wrapper file there -
so §1 was the stale side, not §10. The file count is not by itself a duplication signal: §2's
constraint set still holds, and ZARC still has exactly two automatically-triggered files.

### 11.2 The called-graph cap still has zero headroom (M)

`consolidated_gate_inventory` returns **50** entries at `cd1940d1`, against the cap asserted at
`tests/test_aggregate_verification.py:169` (`assertLessEqual(len(...), 50)`). Headroom **0**.

The accounting closes exactly: 59 files = 50 returned + 1 `CONSOLIDATED_FILE`
(`main-verification.yml`) + 7 `MANUAL_ONLY_WORKFLOWS` + 1 `PREMERGE_FILE`
(`premerge-verification.yml`), with nothing unaccounted. §4's reading is therefore confirmed
rather than weakened. Note that the function returns `seen - {CONSOLIDATED_FILE}`, so the cap
predicate's `len(seen) - 1` *is* the returned size: 50 passes `50 > 50` as false, and a 51st
entry trips it. There is no off-by-one of one slot.

Consequence: any added reusable workflow must displace one, and the only candidates are the
seven `MANUAL_ONLY_WORKFLOWS` - six operator dispatch entry points plus the advisory wrapper.
Freeing a slot that way trades a documented capability for headroom, which is why §5 kept them.

### 11.3 §4's cost baseline has moved, and the growth is attributable (M)

| | §4 baseline | 2026-12-21 |
|---|---|---|
| run | `50269921039` (attempt 1) | `50863584114` (attempt 2) |
| revision | `0e288210` | `cd1940d1` |
| conclusion | success | success |
| wall clock | 66.8 min | **76.1 min** (+9.3) |
| jobs | 84 | **93** |
| Σ job-min | 214.0 | **261.9** (+47.9, +22.4%) |

The +9.3 min of wall clock is **not** mostly compute. Decomposed against run creation
(`17:57:16Z`): queue wait grew from +0.1 min to **+6.0 min** (+5.9), and the job span grew from
66.8 min to 70.0 min (+3.2). The queue growth is the `cancel-in-progress: false` group
serialising behind the predecessor run `50849835402`, whose `updated_at` is exactly the
successor's first job start - the mechanism §4 documents as deliberate, now costing ~6 min of
every verdict. That is a concurrency-policy cost, not a workflow-content cost, and §4's
in-file justification for it (22 of the last 25 runs ended cancelled) still stands.

Of the +47.9 job-min, **+35.8** is two newly-activated gates rather than growth in existing
ones:

| workflow | §4 baseline | 2026-12-21 | delta |
|---|---|---|---|
| `verify-renode-peripherals` | 0.1 | 28.3 | **+28.2** |
| `verify-zephyr-runtime-virtual` | 0.1 | 7.7 | **+7.6** |
| `verify-renode` | 65.3 | 71.9 | +6.6 |

Ten jobs are new (41.8 job-min) and two were removed (0.3 job-min); the 82 same-name jobs net
only **+6.4** job-min. The run got longer because **more verification was admitted**, not
because existing verification got slower. One job is `skipped` and is excluded from all totals
(see §11.6).

### 11.4 §5's provisioning deferral is strengthened, not expired (M)

§5 deferred caching `Provision pinned Zephyr and Renode` on two grounds: cost ("2,114 s across 8
executions") and pin expense ("4 of the 7 files involved carry `reviewed_files` digest pins").
Re-measured, the first ground has grown and the **second has broadened**, so the deferral holds
more firmly than when written. An earlier draft of this addendum asserted the opposite - that the
deferral's input had expired - and that assertion is **retracted here**.

**Cost grew (M).** From step timings in the same two runs:

| revision | executions | total |
|---|---|---|
| `0e288210` (§5's figure) | 8 | 35.2 min = 2,114 s - reproduces §5 exactly |
| `cd1940d1` | **13** | **61.3 min** = 3,678 s |

The step grew **+26.1 min**, which is **54% of the +47.9 job-min growth** and **23.4% of the
whole run**. Thirteen executions is the count; an earlier reading of ten was wrong.

**The pin obstacle is larger than §5 recorded (M).** `reviewed_files` in
`docs/design/engineering-services/implementation-assessments.json` is a path-to-sha256 map and
pins only some of the files carrying the step, which is what §5's "4 of the 7" approximated. But
a **second** register exists: `docs/governance/automation-surface-pin-register.json`
(schema `zarc.automation-surface-pin-register/1`, `pin_algorithm: sha256-file-bytes`) pins
**all 50** reached workflows - exactly the cap quantified in §11.2. Verified file by file:
`verify-renode.yml`, `verify-renode-peripherals.yml`, `verify-wp04-native-ecu.yml`,
`verify-native-binding.yml`, `verify-native-core.yml`, `verify-simulator-readiness.yml`,
`verify-synchronized-simulation.yml`, `verify-vehicle-demonstrator.yml` and
`verify-vhl-target-boot.yml` are **all** in it. Every execution of the step therefore sits in a
digest-pinned file, and
`tests/test_automation_surface_pins.py::test_the_published_register_describes_this_checkout`
asserts `result["findings"] == []`, which any byte change to a pinned workflow trips. §5's
obstacle was real but partial; the actual obstacle is complete.

**The saving is compute-only, and modest (attributed).** A warm-cache path already exists in
exactly one ZARC workflow - `verify-vhl-target-boot.yml`, `actions/cache/restore` at l.64 and
`actions/cache/save` at l.153, both pinned to
`55cc8345863c7cc4c66a329aec7e433d2d1c52a9` (v6.1.0) - so caching is not a new mechanism there.
Its `/ native` job (`157041101199`, confirmed present in this run with both cache steps and both
`success`) is the single warm data point: a read-only agent's log extraction put provision at
83.2 s against a cold average of 282.6 s, i.e. **~2 min net per execution**, roughly 26 min of
the 61.3. That figure is **attributed and was not re-derived in this session**; its caveat is
that this workflow's provision body is narrower (no Renode tarball, no renode-test pip), so
83.2 s is a lower bound. The workflow's own comment at l.42-43 cites 4m25s for a *different* run
(`50413326666`), so that comment and this reading are not measurements of the same thing and
should not be treated as contradicting each other.

**Zero wall-clock effect (M).** Neither critical-path job runs the step. Parsing
`verify-renode.yml`'s jobs: `p01-host` **no**, `sil` **yes**, `p01-hpc` **no**,
`lab-peripherals` **yes** - and `verify-studio-recordings.yml`, which carries `synthetic-soak`,
has no such step at all. The two jobs that set the verdict floor (§11.5: 60.8 and 47.3 min) are
therefore untouched by this lever. This is compute-only, exactly the reasoning §5 already applied
to `synthetic-soak`.

**Verdict: the deferral stands.** What changed since §5 is the *size* of the prize and the
*completeness* of the obstacle - both against acting - not the soundness of the decision. A real
implementation would touch all 12 provisioning workflow files plus a 50-digest register refresh
and the gate that consumes it, for a compute saving that shortens no gate.

### 11.5 The verdict floor is still set by soak, so de-duplication cannot move it (M)

`verify-studio-recordings / synthetic-soak` runs **60.8 min**, and **92 of the 93 jobs complete
before it even starts** (baseline: 83 of 84). It is a fixed `--seconds 3600` window under
`timeout-minutes: 75` (`.github/workflows/verify-studio-recordings.yml:63-83`). Removing every
duplicate in the estate would not shorten the verdict by one minute; only §5's deferred soak
trim would, and that trades away the soak evidence class rather than duplication.

This is the durable reason the two directives are not the same task: **"avoid duplication"**
and **"shorten the release gate"** have disjoint levers here. §11.3-§11.4 identify where compute
went; §11.5 identifies what actually gates the wall clock.

### 11.6 A measurement trap that inverted a headline figure (M)

An intermediate reading of the §11.3 comparison reported Σ job-min as having **fallen** by
~10%. It had risen by 22%. Cause: `verify-distribution-packaging / Build the local lab image and
smoke-run its entrypoint` carries `conclusion: skipped` **along with placeholder timestamps**
(`started_at` 19:12:36Z, `completed_at` 18:03:27Z) - a **negative** duration of **-69.2 min** -
and was summed like any other job. One skipped row outweighed the entire real signal.

Two durable rules for any future duration work against this API:

1. **Exclude `conclusion: skipped` rows and clamp negative deltas**, then reconcile against a
   figure the record already cites. The reconciliation is what caught it here: the baseline
   step-minutes recomputed to 208.7 against §4's cited 208, which validated the pipeline and
   isolated the error to the single skipped row.
2. **A step-name grep run against job *names* returns zero and reads as "the step does not
   exist".** `Provision pinned Zephyr and Renode` lives in `steps[].name`, and both
   `gh run view --json jobs` and `gh api .../jobs` return `steps`. Note also the key-name split:
   `gh run view --json` returns camelCase (`startedAt`), `gh api` returns snake_case
   (`started_at`). Reading one file with the other's keys silently yields **zero rows**, not an
   error - a baseline recomputed this way measured 0.0 job-min over 0 jobs before the split was
   noticed.

The trap reproduced independently. A second reader working from the same API summed the current
run to **192.7** job-min instead of 261.9 and used the lower figure to challenge the higher one.
The difference is exactly the -69.2 min row, so that challenge inverted a correct finding rather
than correcting it; rule 1's reconciliation step is what separates the two readings.

### 11.7 §7's queue, row by row (M unless marked)

| §7 row | class as written | disposition at 2026-12-21 |
|---|---|---|
| `npm` cache timing study (Studio) | needs measurement | **discharged by §5/§8** - the timing pull was done the same day and removed the item; the row was never updated |
| `playwright` 1.58.2 (node) vs `playwright==1.58.0` | small fix, unblock on go | **contradicted by §5**, which records it as "rejected - not fixable as stated" (PyPI offers only 1.58.0 in the 1.58 line). The row's count is also stale: `playwright@1.58.2` now appears in **7** node workflows, not 5; the python pin is unchanged at `standalone-python-regressions.yml:91` |
| `tools/run-tests.mjs` l.7 wording | fixed | already closed by Studio #779 |
| `runtime-bridge.yml` upload missing `retention-days` | small fix; `verify.yml` half byte-lock blocked | **half closed**: `runtime-bridge.yml` now declares it **3/3** at `6c5e8bd8`; `verify.yml` remains **0/2** and stays blocked by the source-trace blob lock (§6) |
| hoist 3 repeats of `oaif-...-review.zip` | small fix | **closed by OAIF #181** (§5/§8 record it as fixed); the row still reads "small fix" |
| `cancel-in-progress` on OAIF event-scoped groups | small fix | **contradicted by §5**, which records "rejected by census" (46 `pull_request` runs across 46 distinct head SHAs - no pile-up to cancel) |
| `release-staging.yml` never produced a run | owner decision | **still open**, owner-only |
| promote this campaign to `main` as one batch | blocked on pending `main` verdict at `37a06e21` | **stale** - `37a06e21`'s verdict landed long ago; `main` is now `cd1940d1` |

Three of eight rows are discharged, two are stale, and two carry a class that contradicts §5's
measured disposition. **§7 is the least reliable section of this record** and should be read
through §5 and §8 before acting on any row.

### 11.8 OAIF's owner-allowlist gap is blocked, not merely open (M)

§10 states OAIF "has no owner-allowlist gate". That is accurate, but it must not be read as
"OAIF has no pin gate": `tests/test_cli_surface.py:1301-1307` already asserts that every `uses:`
reference is pinned to a 40-hex commit SHA. What is missing is the **owner allowlist** half.

It cannot land as a small fix. `tests/test_cli_surface.py` is one of the **448** paths in
`OAIF/governance/baseline-3.0.0.json`, whose `status` is `FROZEN_REVIEW_CANDIDATE`, and
`tests/test_freeze_integrity.py:177` compares every recorded `sha256`/`size` against the
committed blob. Editing the test therefore forces a re-freeze of the record, which is bound to a
settled verdict. **Blocked on the freeze lifecycle, not on engineering effort.** Recorded here so
it is not re-queued as a "small fix".

### 11.9 §6's action-version asymmetry has closed (M)

§6 recorded ZARC as sitting "three and two majors behind upstream ... across 130 call sites" -
`actions/checkout@11bd7190` (v4.2.2) ×82 and `actions/setup-python@a26af69b` (v5.6.0) ×48 - and
deferred the bump to a single supply-chain change verified by a consolidated verdict.

That deferral has since been executed. Measured at `cd1940d1` and `6c5e8bd8`, **both repositories
now carry identical full-SHA pins**:

| action | ZARC | Studio | old ZARC pin |
|---|---|---|---|
| `actions/checkout` | `3d3c42e5…` ×**90** | `3d3c42e5…` ×28 | `11bd7190` (v4.2.2) - **0 hits remain** |
| `actions/setup-python` | `6d4fd22b…` ×**51** | `6d4fd22b…` ×19 | `a26af69b` (v5.6.0) - **0 hits remain** |
| `actions/upload-artifact` | `cf430e03…` ×59 | `cf430e03…` ×28 | - |

So §6's deferral has been executed, and the asymmetry it recorded no longer exists. §6's
reasoning is left standing as the basis on which the bump was deferred; this row records only
that it was executed. The one §6 item still open is the Studio `verify.yml` `retention-days`
pair, which remains byte-lock blocked.

A second §6 item also no longer holds: Studio's automatic surface is larger than "no per-PR CI /
main-only" implies. `generated-surface-drift.yml` triggers on `push: branches: [pre-main]`
(lines 21-23), so Studio `pre-main` pushes **do** cost compute. Any estimate of the form "Studio
pre-main is free" is false.

### 11.10 Non-claims

- Nothing here was verified by a build. Per the standing directive GitHub Actions is the builder.
  Every figure in this addendum is a re-read of **completed** run data for runs that had already
  terminated (`50269921039` success, `50863584114` success); no conclusion rests on a queued or
  in-flight run.
- The +9.3 min wall-clock figure is decomposed in §11.3 but **no fix is claimed to have landed**.
  Nothing in this addendum was pushed, merged or promoted.
- No reviewer, review-date, acceptance or release disposition is recorded here. The §7 rows that
  are owner decisions remain owner decisions.
- This addendum does not re-open §5's rejected proposals, and §11.4 concludes that the one
  deferral it examined should **stand**. The retraction recorded in §11.4 is of this addendum's
  own earlier draft, which had asserted the opposite; §1-§10 were never edited.
- §11.4's ~2 min/execution saving figure is **attributed** to a read-only agent's log extraction
  and was not re-derived in this session. Every other figure in that section - the 13 executions,
  the 61.3 min, the 50-file pin register and the absence of the step on both critical-path jobs -
  was measured directly here.
- §11.1's counts describe file existence, not reachability. Reachability was not re-derived here
  beyond the cap accounting in §11.2.

## 12. Correction, 2026-12-21 (same day, later): §10's byte-identity clause is now false

§10 recorded, as the reason the shared-workflow delegation is first-party trust rather than an
independent assessment, that the pinned org revision "is reachable from the org `main` and
byte-identical to that branch's copy (both 5190 bytes, `sha256 3a31db82a7bc…`)", measured
2026-12-18 against `01c4d647`. Both halves were true when written. Only one half is true now, and
the sentence above is left in place rather than edited, because it is a dated measurement.

The org repository then changed the file. Org `main` moved to `bdde780`, whose only effect on this
path is one `uses:` revision on line 17 of `.github/workflows/shared-free-quality-review.yml`:

| side | measured |
|---|---|
| pinned revision (each wrapper's `uses:` line) | `c274b6b43efcc26043f8bc4026ad30e547c53c19` |
| line 17 at the pinned revision | `actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683` (v4.2.2) |
| line 17 at org `main` `bdde780` | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` (v7.0.1) |
| bytes, both sides | 5190 and 5190 |
| `sha256`, both sides | `3a31db82a7bc607e…` and `8732e3996ac77c4f…` |

So the equal-length action SHAs keep the **size** clause intact while the **digest** clause is
broken. Reachability still holds: `git merge-base --is-ancestor c274b6b4 bdde780` exits 0, so the
pinned revision remains an ancestor of org `main` and §10's "not a stranded branch tip" conclusion
stands. What no longer stands is the inference the sentence drew from byte-identity - that the
reviewed bytes are the bytes on the branch. Consumers execute the pinned blob, not org `main`, so
they still run v4.2.2; the v7.0.1 change is inert for them until the pin moves.

Two consequences worth stating plainly:

1. **§6's asymmetry has re-opened in a new form.** §11.9 measured that no consumer workflow pins
   `11bd7190` any more - re-checked here as 0 files carrying that string in all three repositories'
   `.github/workflows/`, against §11.9's own counts of 90 `3d3c42e5` call sites in ZARC and 28 in
   Studio - and read that as the asymmetry closing. The org branch has now moved past the pinned
   revision on exactly that action, so the *pin* is what is stale, not the consumers' own usage.
2. **The next re-pin is a coordinated act, not a housekeeping edit.** Advancing the wrappers from
   `c274b6b4` to a post-`bdde780` org revision changes the checkout action version inside a called
   workflow for all three repositories at once. That is the release-engineering decision §11.9
   left open; nothing here advances it.

### 12.1 A measurement trap on this specific comparison

The digest of a file at a revision is normally one command, but on this host
`git show origin/main:.github/workflows/x.yml` reached git as `origin\main;.github\workflows\…`:
MSYS converted both the `/` before `main` and the `:` separator into path characters. Git exited 128
and the pipeline still printed `0`, because `wc -c` of empty stdin is a valid answer. The symptom is
a byte count of `0` on a path that `git ls-tree -r --name-only` lists as a `100644` blob - which is
not absence, it is a mangled spec. Fix: `MSYS_NO_PATHCONV=1`, or address the revision by its own SHA
rather than a remote-tracking name. A `0`-byte read must never be reported as "the file is gone from
org `main`"; the positive control here is that `git ls-tree` and `git show bdde780:<path>` both
return the file.

### 12.2 Non-claims for §12

- Nothing in §12 was verified by a hosted run. Every figure is a direct read of committed blobs and
  remote refs as measured on 2026-12-21; no queued or in-flight run is cited as evidence.
- §10's sentence is not retracted, it is **superseded by a dated sibling**. The 2026-12-18 digest
  was correct against `01c4d647`, and this section says so rather than rewriting it.
- No reviewer, review-date, acceptance or release disposition is recorded here. Whether to advance
  the shared-workflow pin remains an owner decision, and §12 does not decide it.
- §12 does not claim the org change was wrong. It claims the durable record that justified admitting
  the delegation now rests on a comparison that has drifted, and says which half survives.

## 13. Correction, 2026-12-21 (later still): §11.9's one open §6 item has closed

§11.9 closed with: "The one §6 item still open is the Studio `verify.yml` `retention-days` pair,
which remains byte-lock blocked." That is no longer open. Studio `main` carries the pair now.

Measured at Studio `origin/main` (`c4e4355a`), `.github/workflows/verify.yml` is 6934 bytes and
declares the key twice - line 43 and line 59, both `retention-days: 14` - introduced by Studio
`3863f54c` ("ci: declare retention-days on the verify workflow upload steps"). So the file the item
was deferred behind has been edited since §11.9 was written.

§11.9's reasoning is left standing exactly as §11 left §6 standing: at the moment it was written, the
pair was blocked. What changed is the block, not the analysis. Two things this section deliberately
does **not** claim:

- It does not re-derive whether Studio's 56 `source_trace` pins over `verify.yml` were re-pinned in
  the same commit as the edit, which is the discipline that rule exists to enforce. That is the
  landing session's record to make, and a hosted verdict on that repository is the place it is
  attested, not here.
- It does not close §6's supply-chain item for ZARC. §6's 130 call sites were bumped by the
  coordinated change §11.9 recorded; this section only retires the one residual that §11.9 named.

Read together with §12, the same doc now records both halves of the same day's lesson: a pinned
shared-workflow digest can go stale underneath an unchanged byte count, and a byte-lock can be
broken by the very edit it was blocking. Neither is a reason to weaken either record; both are
reasons to re-measure a claim before repeating it.


[#1483]: https://github.com/zarc-labs/ZARC/pull/1483
[#1484]: https://github.com/zarc-labs/ZARC/pull/1484
[#1485]: https://github.com/zarc-labs/ZARC/pull/1485
[#1486]: https://github.com/zarc-labs/ZARC/pull/1486
[#1487]: https://github.com/zarc-labs/ZARC/pull/1487
[#1488]: https://github.com/zarc-labs/ZARC/pull/1488
[#1493]: https://github.com/zarc-labs/ZARC/pull/1493
