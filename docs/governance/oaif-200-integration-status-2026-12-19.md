# OAIF 2.0.0 migration — integration status report

Record class: `MILESTONE_A_STATUS`. Measured 2026-12-19 against live remote refs. Agent-authored;
provenance `DELEGATED_AGENT_STATUS_2026-12-19`. **Not** a review, approval, qualification or
acceptance record, and no reviewer is named because none was supplied.

Milestone A means: the OAIF-native candidate development and integration path is built and
verified, pinned to exact revisions, kept explicitly isolated from the authorized path, and has a
tested cutover and rollback plan. It does **not** mean any production pin, tag or artifact moved.

## 1. Estate state

| Repo | `pre-main` | `main` | Open PRs | Merged today |
| --- | --- | --- | --- | --- |
| ZARC | `1001e27a` | `708d5788` | 0 | 50 |
| ZARC-Studio | `fbc8c8dc` | `539d1196` | 0 | 24 |
| OAIF | `9fedd057` | `9fedd057` | 6 (255–260, all Dependabot) | 47 |
| .github | `70126824` | `70126824` | 0 | 4 |

`main` did not move on either product repo. **No cutover occurred.** The merge counts span every
concurrent session today, not one author.

OAIF's six open PRs are automated dependency bumps (`actions/setup-node`, `uvicorn`, `pyyaml`,
`numpy`, `pydantic-core`, `cryptography` 50.0.0→51.0.1), not migration work, and they are not
mergeable as-is: `requirements-verification.txt:25` is one of the 142 `(path, size, sha256)` rows in
`governance/baseline-2.0.0.json`, so any requirements bump changes a byte the freeze record binds.
No OAIF source file references `cryptography` at all (0 hits), so the version-guard repair class that
ZARC needed for the same bump does not apply here — the baseline re-cut does. Retiring or re-cutting
that record is an owner act on the frozen authority, not consumer migration work.

OAIF notes, because they bound the pins: the frozen candidate `932cdee7d47ff94adbf844ca27daca90bb932a30`
still resolves to tree `69285762bd0720a38ba51d8f2b89a501153d3cf2`; `main` and `pre-main` are 216
commits past it; and OAIF's only version tag is `v1.0.0` at `234a1cda`, an **ancestor** of the
candidate. So 2.0.0 exists in no published release — which is what `FROZEN_REVIEW_CANDIDATE` means.

## 2. What this session landed

ZARC:

- **#1562** (`3c297041`) — the candidate-pin validator was a dead check. `pin.py` demanded a schema
  and status that appear nowhere in the estate, so `load_candidate_pin()` refused the repository's
  own pin and all 17 tests errored in `setUpClass`: **the module's other expectations had never
  executed once.** Correcting the two constants made the suite run, which exposed that the
  expectations named fields the record has never carried at any revision since `594e1f57`. The
  validator now checks the fields that exist, recomputes what is computable from committed bytes,
  and lists the 5 claims it cannot reproduce as `unverified` rather than passing them.
  `35 passed, 343 subtests`. Fail-closed behaviour was relocated, not relaxed: a pin that moves
  toward approval is still refused, per field.
- **#1565** (`ec95daa5`) — closed register rows RI-03 and RI-05. RI-03: the ownership registry's
  bound revision is a **historical anchor that its own gate says it never rewrites**, so it was left
  alone; the real falsity was an unnamed revision band, now added as
  `bound_revisions.oaif_2_0_0_frozen_review_candidate`. RI-05: `verify_upstream` needs an object
  store rather than a worktree, so the named CI step provisions one; non-vacuity measured four ways
  (pass, zeroed blob, dead root, omitted root).
- **#1568** — this record plus `oaif-200-cutover-rollback-plan-2026-12-19.md` and
  `oaif-200-authority-graph-2026-12-19.md`. Three definition-of-done items that did not exist: a
  cutover/rollback plan, an authority diagram, and a consolidated status report.

ZARC-Studio:

- **#830** (`f90f2224`) — the four `pre-main` reds left by the #825/#826 landing gap: a missing
  browser-graph allowlist row, a code-unit gate firing on a literal inside a stale duplicate test
  file, and stale-reference register drift.
- **#832** (`0a8edbbf`) — a gate whose relieved site had vanished. #831 rewrote a negative control to
  name its comparator, so `tests/oaif200-canonical-order.test.mjs`'s exact-site exemption went stale
  and two legs went red **on `pre-main` itself**. The exemption list shrinks to one site and the
  policing leg now demands the harder property: the file must be clean *without* relief. Measured
  8/2 → 10/10, and non-vacuity proven by re-breaking the control (back to 8/2) then restoring it.
- **#833** (`b4e4b712`) — the canonical ordering residual. `approvalDigest` sorted members and then
  rebuilt the document through `Object.fromEntries`, so the engine re-asserted numeric key ordering
  for integer-like member names and Studio digested the wrong bytes. Both sites now emit canonical
  **text**. The OAIF-facing artifact reader used native `JSON.parse`, which cannot enforce
  `core.md:24` (duplicate member is last-write-wins, no nesting bound); it now uses the strict
  decoder, and `tests/oaif-deep-consumer.test.mjs` still reports all 7 consumption areas consumed
  over 43 planned artifacts with `MISSING`, `DIGEST_MISMATCH` and `BYTE_COUNT_MISMATCH` each 0.
- **#836** (`fbc8c8dc`) — Studio's peer for the YAML refusal set, landed as three additive files
  (+2189/−0). The source branch also deleted a canonical-depth suite and regressed `safety-approval.mjs`;
  those were refused, not merged.

## 3. Verification state, stated honestly

**Studio's `pre-main` tip has a completed green consolidated verdict. ZARC's does not.** Runs
measured on the remote at the time of writing:

| Run | Repo | Ref | State |
| --- | --- | --- | --- |
| `50480971871` | ZARC | `793ef67a` | **completed: failure** — 6 red jobs, on a ref superseded by later merges, so it says nothing about the current tip. The one leg this record can attribute is `smoke/smoke`, which refuses on baseline governance ("the baseline approval does not verify, so there is nothing to freeze"), i.e. the owner-side signed-baseline gap, not a migration defect |
| `50485519211` | ZARC | `3c297041` | **completed: cancelled** — superseded, never reached a conclusion |
| `50480495161` | Studio | `2da64103` | **completed: failure** (2335 tests, 4 fails) — this is the evidence that motivated #830 |
| `50486534716` | Studio | `b4e4b712` | **completed: failure** — one `not ok` in each of `verify` and `lab-browser`: `maturity: Publication drift: docs/maturity-ladder.json is stale; run python tools/maturity.py --generate`. #833 landed without the maturity regen; the gate that catches this class is #834's |
| `50487711122` | Studio | `fbc8c8dc` | **completed: success** — the Generated-surface drift gate, fired by the `pre-main` push, which is exactly the property `50486534716` failed |
| `50487740384` | Studio | `fbc8c8dc` | **completed: success** — the consolidated verdict for Studio's current `pre-main` tip |

A queued or in-flight run is not verification. What *was* measured, locally, at the exact
revisions that landed:

- ZARC `pre-main` `9bd75c22` (detached): `test_oaif200_legacy_token_adjudication` +
  `test_oaif200_format_token_coverage` + `test_oaif200_candidate_pin` → **69 passed, 343 subtests,
  0 failed**; `oaif_format_tokens --check` → `"status": "PASS"`.
- ZARC pin path: `VENDORED_PIN_VERIFIED_NOT_AUTHORIZED`, 0 blocking, 5 named unverified claims.
- Studio `pre-main` `fbc8c8dc` (detached, clean, the current tip): `generated-surface-drift` 10/10,
  `oaif200-yaml-refusals` 10/10, `oaif200-canonical-order` 10/10, `oaif200-stale-reference` 12/12,
  `maturity-ladder` 5/5, `de-test-manifest` 5/5, `ci-main-consolidation` 4/4,
  `oaif-deep-consumer` 16/16 — 0 failed, 0 skipped across all eight.
- Studio `pre-main` `dbaf64a2` (the immediately prior tip): derived chain consistent 7/7 (473 suites,
  3207 tests, register 46 rows / 0 unclassified).

Three CI-model facts govern how any of the above must be read, each re-verified at the tip named
below rather than recalled:

- **ZARC's required pre-merge check runs ten unittest modules, 141 tests.** This corrects the
  sentence this record carried from a draft — "the required pre-merge check runs no tests" — which
  was false when written. `PREMERGE_GATES` at `aggregate_verification.py:275` is four gate *names*,
  and `GATE_WORKFLOWS` resolves each to a workflow that executes real modules:
  `verify-architecture.yml` lines 33, 35, 43, 56, 62, 64, 66 (seven modules);
  `verify-clause-review.yml` line 29; `verify-requirement-review.yml` lines 22 and 27;
  `verify-package-layering.yml` names no `unittest` module but runs a generated-import census and
  an approval-state reconciliation as separate jobs. Measured at this tip, each module run
  individually with `PYTHONPATH=src`: 8 + 35 + 3 + 23 + 15 + 41 + 3 + 6 + 4 + 3 = **141 tests, 0
  failed, 0 skipped**. The seventh architecture module, `tests.test_review_register_currency`,
  arrived with PR #1574 and is the reason the register cannot go stale on `pre-main` again.
- **ZARC does gate pull requests, but only with that subset.**
  `premerge-verification.yml` has `pull_request: branches:[pre-main]` plus `workflow_dispatch`, so a
  structural break is refused before it lands — including the record-integrity regressions above.
  What it does not refuse is anything needing provisioning beyond `setup-python`: native builds,
  Renode/SIL Kit, target images, installed-candidate checks, Studio journeys, and the dated
  inventory legs are all deferred by the workflow's own header, and the subset is not the
  consolidated verdict. 13 of ZARC's 59 workflow files mention `pull_request`; this is the one with a
  real PR trigger.
- **Studio has no PR trigger at all.** Its 3 mentioning files are prose or `workflow_call` inputs;
  `generated-surface-drift.yml` fires on `push:[pre-main]`, which is why that gate has a completed
  green run at `fbc8c8dc` without anyone dispatching it, and `main-verification-pilot.yml` fires on
  `push:[main]` + `workflow_dispatch` only.

Consequence: a merged PR is not a verified branch on either repo. Truth comes only from a
consolidated run dispatched at, or pushed to, the ref you intend to promote from — and a run that is
queued or in flight is not verification either.

## 4. Superseded rather than merged

- **ZARC #1561** — closed unmerged. The token register it re-derived landed through #1566/#1567/#1569
  while it was still measuring, and its head `5e613ff3` deletes
  `.github/scripts/verify-studio-pin-green.py`, which is live at `1001e27a`: the path is absent from
  that head's tree and present in `pre-main`'s. 72 novel objects, none of them unlanded semantics.
  Branch retained on the remote; the authoring agent's in-flight edits were also checkpointed to a
  rescue ref before it finished, so no measurement depends on a branch name surviving.
- **ZARC #1570** — closed unmerged at `12:46Z`, superseded rather than rejected. It declared SPDX
  headers on `oaif200_token_census.py` and `oaif200_reference_sweep.py` because the licensing
  inventory had them as `UNDECLARED_OR_AGGREGATE_REVIEW`. A parallel session landed the identical
  header change through #1571 (`743b3e15` → `1001e27a`), so both files now read
  `DECLARED_LICENSE_REVIEW` with `spdx_header: ["Apache-2.0"]`, verified by re-running
  `licensing_inventory` at each tip. The stale register commit it also carried was already superseded
  by #1568's re-publish. Non-vacuity held: 977 files remain `UNDECLARED_OR_AGGREGATE_REVIEW` at the
  same tip, so the gate is live and these two moved out of it.
- **Studio `origin/oaif200/s3-chain-merged`** — flagged landable by a branch sweep at `b4e4b712`, then
  superseded at `dbaf64a2` when #834 landed the same generated-surface drift gate. Re-measured rather
  than trusted.
- **OAIF** — a 19-ref content sweep found **nothing unlanded**; every candidate ref is byte-identical
  to, or older than, content already on `pre-main`. Two local-only tips were published as rescue refs.
- A ZARC per-blob sweep across every non-`pre-main` ref reached the same verdict: 0 unlanded blobs,
  with the four rejected near-miss classes named in that report.

## 5. Blocked pending approval — not implementation gaps

Milestone B is blocked by state, not by unfinished code. From the candidate pin, verbatim:
`normative_admission NOT_APPROVED`, `release_authorization NOT_GRANTED`,
`consumer_cutover NOT_AUTHORIZED`, `formal_approval NOT_RECORDED`, `independent_review NOT_RUN`,
`production_qualification NOT_RUN`, `hardware_and_runtime_qualification NOT_RUN`,
`independent_implementations NOT_RUN`, `external_binding_qualification NOT_RUN`,
`global_binding_completion BLOCKED`, `rights_clearance NOT_RECORDED`. The step-by-step consequences,
and who may change each, are in the cutover plan.

## 6. Residual list, prioritised

1. **`MIGRATED_CANDIDATE`** — the whole OAIF 2.0.0 surface on both product repos: implemented,
   pinned to exact revisions, verified against committed bytes, isolated from the authorized path.
2. **`PRESERVED_AUTHORIZED_PATH`** — `docs/oaif-review-pin.json` (`REVIEW_ONLY`, 0.1.0-candidate.1) and
   `src/engineering/integration/oaif_consumer/`. Untouched and still in force.
3. **`BLOCKED_PENDING_APPROVAL`** — everything in §5.
4. **`NOT_RUN`** — any target needing hardware, a real vehicle, an external peer, a second
   independent implementation, or a runtime/host state unavailable here. Synthetic fixtures and local
   simulation are what the candidate path is built from.
5. **`VERIFIED` (open owner decision, not code-red)** — Studio's code-unit sweep treats
   `compareCodeUnits` as a code-point escape hatch, so a line spelling `.sort(compareCodeUnits)`
   escapes a detector whose purpose is to find code-unit ordering. Measured three such sites, all
   deliberate negative controls, so nothing production-facing escapes today. Closing it changes gate
   semantics and needs an owner decision; recorded in #832 rather than slipped into a currency fix.
6. **`FAILED` then repaired** — Studio `50486534716` at `b4e4b712` is a completed failure, and it
   **was** introduced here: #833 changed canonical-text emission without re-running
   `python tools/maturity.py --generate`, so `docs/maturity-ladder.json` was stale. Attributed from the
   single `not ok` in the log, not from the job colour. Repaired downstream by #834's drift gate,
   re-measured at `fbc8c8dc`, and now closed by a **completed green** consolidated run at the current
   Studio tip (`50487740384`). ZARC's run at `793ef67a` completed **failed** on six jobs at a
   superseded ref, including one leg that refuses on baseline governance rather than on tests; the
   verdict for ZARC's actual tip is dispatched, not yet concluded, so nothing is claimed from it.
7. **`NOT_RUN` (CI-verification residue)** — ZARC has no completed consolidated verdict at
   `1001e27a` as of writing. That is a pending measurement, not a red, and not a gap in the
   implementation.
8. **`RED-AT-BASE` then repaired (gate hygiene, dated 2026-12-19f)** — `tests/test_terminology_inventory.py`
   `::InheritedVendorPathRetentionTests::test_the_candidate_vendor_index_is_read_from_real_bytes` was
   failing on `pre-main` **before** #1575: `.github/scripts/verify-studio-pin-green.py`, landed through
   `19f664a8`, is a hyphenated `.py` path, and the gate requires every terminology-violating tracked
   path to be either vendor-indexed at its current blob or exception-listed. Measured: exactly 1 of 24
   violating paths was unmapped, and it was that script. Repaired by renaming it to
   `verify_studio_pin_green.py` rather than by adding an exception row, because the directory's
   hyphenated siblings are `.sh` and the `.py` grammar is `[a-z0-9_]+` — an exception would have
   exempted a name that never needed to be hyphenated, weakening the gate instead of satisfying it.
   All four callers were repointed (3 workflows, 1 test) and the test's own assertions were moved to the
   new token so its non-vacuity survives the rename. Its `User-Agent` string is unchanged: it is request
   metadata, not a path. Verified green in the same checkout with the pin gate: 38 passed, 27 subtests.

9. **`NOT_GATED` (residual M34, measured at `7223e889`)** — the OAIF-2.0.0 contract suites are
   reachable only through the aggregate campaign, so a PR that re-breaks the pin vocabulary still
   lands green. `git grep -l "tests.test_oaif200" HEAD -- .github/` returns **empty** (positive
   control: the same pattern matches files under `docs/governance/` at the same revision), and the
   regenerated command map lists one executor for each of them —
   `.github/scripts/full-python-campaign.sh`, which reaches them by `python -m unittest discover -s
   tests -t .` at line 101 and runs inside `native-review.yml`, i.e. after merge. **All ten** mapped
   `test_oaif200_*` suites are in this state, read out of
   `docs/verification/test-command-map.json` as committed at this tip: `candidate_pin` (41
   tests), `cross_repo_inventory` (20), `canonical_anchors`, `contract_surface`,
   `format_token_coverage`, `legacy_token_adjudication`, `read_dialect_differential`,
   `representation`, `source_rules`, `yaml_refusals`. The cheap fix is #1574's shape — a module step
   inside one of the four already-called gate workflows plus an anti-regression guard — and it is
   **not** blocked by the pre-merge honesty rule, which only restricts adding a new *gate*. Adding
   these as a new `PREMERGE_GATES` entry would violate that rule, because no admitted consolidated
   gate owns them.

   **Partly closed by #1578; M34 remains open for four of the ten, recorded as item 11 (M36).** Six of
   the ten suites are now steps inside `verify-architecture.yml` — an already admitted consolidated gate
   (`main-verification.yml:35`) that the subset already calls — so no gate was added and
   `PREMERGE_GATES` is unchanged. The stated reason a new gate was not used is measured rather than
   stylistic: `premerge_budget` reports 55 declared minutes against `PREMERGE_MAX_TOTAL_TIMEOUT = 60`, so
   a fifth called workflow breaches the budget on arrival.

   The first attempt wired all ten and CI refused it. At `8d48d99d`, run `50493444446`,
   `Assert the canonical anchor set the candidate contract is keyed on` failed in under a second with
   `engineering.integration.oaif_candidate.source.SourceToolUnavailable: tool-unavailable: pyyaml is not
   installed; controlled YAML sources cannot be read and no substitute parser was applied`, and the eight
   later steps were cancelled without running; `candidate_pin` had passed in 11 s. The gate passed
   `heavy_gate_findings` while containing steps that could not execute, because that function reads
   workflow text and the dependency is a Python import three frames below the test.

   The partition is now established by execution rather than by claim. The last step of the block runs
   `python3 -m engineering.tooling.verification.aggregate_verification premerge-admissibility`, which
   probes every `tests/test_oaif200_*.py` in the tree in a child interpreter with PyYAML withdrawn —
   the profile this gate really runs in — and refuses unless the wired set equals the admissible set.
   Measured at `a79eaace`, after merging #1579: admissible `candidate_pin` (41),
   `cross_repo_inventory` (25),
   `format_token_coverage` (22), `legacy_token_adjudication` (12), `representation` (13), `source_rules`
   (31, of which 14 skip with `NOT_RUN: pyyaml is not installed`); not admissible `canonical_anchors`,
   `contract_surface`, `read_dialect_differential`, `yaml_refusals` (which collects no tests and refuses
   in `setUpClass`: "PyYAML is absent, so every refusal below would be an import error wearing a test's
   clothes; that is a finding, not a pass"). After the change the map lists two executors for each of the
   six and one for each of the four, `discovery_rules` stays 52, `suites_only_in_aggregate_campaign`
   218 → 212 and `suites_with_one_executor` 238 → 232; the gate's pre-merge surface becomes 275 tests
   across 13 modules, ~60 s of measured local runtime for the six added suites. Re-measuring the probe
   after merging #1579 is what caught that `cross_repo_inventory` had grown from 20 tests to 25 on the
   sibling branch: the partition (six admissible, four not) held, the numbers did not.

   Provisioning the reader inside the gate was measured and rejected, not assumed: `HEAVY_GATE_EVIDENCE`
   lists `pip install`, so a one-line `python3 -m pip install pyyaml` step makes
   `heavy_gate_findings(verify-architecture.yml)` return `['pip install']`, which `premerge_selection_findings`
   reports as "pre-merge gate needs provisioning" and the subset then drops this gate — converting a
   partial fix into the loss of all 141 pre-merge tests the gate already carried.
10. **`FIXED-IN-CAMPAIGN` (residual M35, found while doing item 9)** — `generate_test_command_map`
   scanned every line of every CI source with no comment filter, so an explanatory `#` line quoting the
   campaign's discovery command registered a **real discovery rule** for that workflow. Measured effect
   of one comment block: `discovery_rules` 52 → 53, `suites_only_in_aggregate_campaign` 218 → **0**,
   `suites_with_one_executor` 238 → 20 — the generated artifact claimed a minutes-scale gate executes
   218 suites it never runs, and `test_discovery_rules_are_all_attributable_to_a_file` stayed green
   because the bogus rule was still attributable to a real file. `collect_rules` now skips comment-only
   lines, matching the filter `aggregate_verification._runnable_lines` already applies to the
   heavy-gate decision, and `test_a_comment_never_registers_a_ci_command` pins it. Boundary: this is a
   comment filter, not a parser — a command inside a quoted string still registers.
11. **`MECHANISM_GAP` (residual M36, found while doing item 9)** — the estate has no way to declare,
   check or derive a pre-merge gate's **Python-level** dependencies, so pre-merge admissibility is only
   discovered by the run failing. Three measured facts at `8d48d99d` / run `50493444446`:
   `heavy_gate_findings` reads `_runnable_lines` of workflow text alone, so a step whose suite imports an
   unavailable package passes the screen and dies at run time; a text predicate over the test file
   mispredicts in both directions (`source_rules` mentions yaml 52 times and calls `parse_yaml` 15 times
   yet is admissible because it skips with `NOT_RUN`, while `contract_surface` calls no `parse_yaml` in
   its own file and still fails 36 cases through `src/engineering/integration/oaif_candidate/source.py:168`);
   and the only way a workflow can obtain the reader — a `pip install` step — is itself the token the
   screen refuses on, so using it forfeits the gate. Consequence: four OAIF 2.0.0 YAML guards
   (`canonical_anchors`, `contract_surface`, `read_dialect_differential`, `yaml_refusals`, i.e. the D09
   refusal class) are certified only after merge, so a pull request that re-breaks YAML refusal semantics
   still lands green pre-merge. What #1578 changes is that the boundary is now machine-checked on every
   pull request (`premerge-admissibility`, plus the guards in `tests/test_aggregate_verification.py`)
   rather than living in a comment. What it does not change is the decision itself, which is owner-level:
   admit a pinned pure-python dependency to the fast path and relax "nothing beyond `setup-python`", or
   give those four guards a JSON-readable fixture so no YAML reader is needed, or accept post-merge-only
   certification for the D09 class and state it as a scope limit of Milestone A.

## 7. Explicit non-claims

- No cutover, retarget, tag or publication occurred. `main` is unmoved on both product repos.
- No file in the frozen OAIF candidate was modified; the estate's pins bind to its exact revision.
- Nothing here is evidence of real target interoperability, and no reference exercise, schema pass,
  simulated exchange or agent-written review is presented as qualification.
- No deterministic or hardware conformance claim is made, because no measured evidence exists.
- Register and manifest digests were regenerated by their generators, never hand-merged; the review
  register is the last commit on each branch because its rows are blob-pinned.
