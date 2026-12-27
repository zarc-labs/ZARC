# OAIF 2.0.0 candidate — cutover and rollback plan

Record class: `MILESTONE_A_PLAN`. This document authorises nothing. It is a plan with a
prerequisite list, written so that a later reader can tell exactly which conditions are
unmet today, and so that no one has to invent an approval in order to act on it.

Provenance: `DELEGATED_AGENT_CUTOVER_PLAN_2026-12-19`. Agent-authored; **not** an
independent human review, and it becomes one neither by being committed nor by being
merged. No reviewer, approver or approval date is recorded here because none was supplied.

## 0. The state this plan starts from, measured

Every number below was read from the tree at `pre-main` `ec95daa5`, not from a branch URL.

| Fact | Value | How to re-measure |
| --- | --- | --- |
| Candidate revision pinned | `932cdee7d47ff94adbf844ca27daca90bb932a30` | `docs/oaif-2.0.0-candidate-pin.json` `.candidate_commit` |
| Its tree | `69285762bd0720a38ba51d8f2b89a501153d3cf2` | `git rev-parse <commit>^{tree}` in the OAIF clone |
| Candidate still unreleased | yes — the only OAIF version tag is `v1.0.0` at `234a1cda`, and `932cdee7` is **not** an ancestor of it | `git merge-base --is-ancestor 932cdee7 <v1.0.0>` → non-zero |
| Vendored artifact files | 44 | `ARTIFACT_SET_COUNT` in `oaif_candidate/checkout.py` |
| Pin gates carried | 13 of 13 declared upstream | `.authorization_completeness.omitted_gate_count` = 0 |
| Claims the pin cannot reproduce locally | 5: `candidate_tree`, `license.spdx`, `upstream_declared_source_revision`, `staleness`, `upstream_ci_evidence.at_candidate_commit` | `vendored_pin_verification()["unverified"]` |
| Vendored verdict today | `VENDORED_PIN_VERIFIED_NOT_AUTHORIZED`, 0 blocking | same call |

The last two rows are the point of the record: the candidate path now *verifies* what it
carries and still reports itself as unauthorised. That distinction is what Milestone A is
for, and no later step may collapse it.

## 1. What stays in force regardless of this plan

Retirement of an existing authority is not part of Milestone A and is not implied by any
step below.

- `docs/oaif-review-pin.json` — `oaif.consumer-review-pin/1`, `REVIEW_ONLY`, against OAIF
  `0.1.0-candidate.1` (`9040bd3f…`). This remains ZARC's authorized interface pin.
- `src/engineering/integration/oaif_consumer/` — the consumer path built on it, live on
  `pre-main` and merged.
- Every signed or controlled baseline, requirement row, approval record and trace edge.
  None of them is rewritten by the candidate path, and none may be rewritten to make a
  migration look complete.

## 2. Rollback plan

Rollback is cheap here *by construction*, and that construction is the reason the candidate
path was built additively. Nothing in Milestone A retargets an existing pin, tag, artifact or
baseline, so reversing it removes files rather than restoring them.

### 2.1 Full rollback of the candidate path

Ordered; each step names what it undoes and how to prove the rollback was complete.

1. Remove the candidate package: `src/engineering/integration/oaif_candidate/` (source plus
   its 44-file vendored artifact set). Nothing imports it in the authorized path — verify
   before deleting:
   `git grep -l "oaif_candidate" -- src tests | grep -v "src/engineering/integration/oaif_candidate/"`
   must list only candidate-path consumers, and each must itself be candidate-only.
2. Remove the candidate pin: `docs/oaif-2.0.0-candidate-pin.json` and
   `docs/governance/oaif-2-0-0-candidate-pin.json`. **Leave `docs/oaif-review-pin.json`
   byte-identical.** Proof: `git diff <pre-candidate-revision> HEAD -- docs/oaif-review-pin.json`
   is empty.
3. Remove the dated governance records that exist only to describe the candidate:
   `docs/governance/oaif-200-*` and `docs/governance/oaif-2.0.0-*` for 2026-12-19.
4. Remove the candidate test modules `tests/test_oaif200_*.py`,
   `tests/test_oaif_candidate_authority.py`.
5. Re-derive the generated surfaces that enumerate the removed files, in this order, and
   commit the output rather than editing it by hand:
   `generate_test_command_map --write` (removing a test file **requires** a same-revision
   regen), `package_layering --update` (package membership changes), then
   `review_register --write --replace-existing --revision <tip>`.
6. Prove the tree is back to the authorized state: `test_e02_oaif_consumer.py` and
   `test_oaif_consumer_review.py` pass, and `load_candidate_pin` is gone from the import
   graph.

### 2.2 Rollback of a partial cutover

If a future consumer change has already been repointed at the candidate (it has not today),
roll back by repointing the pin file, not by editing consumers:

1. Restore `docs/oaif-review-pin.json` as the only pin the consumer reads.
2. Keep the candidate records, renamed to a dated `wip-archive-` or `archive/` ref so the
   evidence survives — rollback must not destroy the history that justifies it.
3. Re-run the register and command-map derivation from §2.1 step 5.

### 2.3 Data that must survive any rollback

Published tags and releases; `archive/*`, `rescue-*` and `wip-archive-*` refs; controlled
requirement rows; signed baselines; and any evidence record already cited from an external
system. If a rollback cannot preserve all of these, the rollback is not complete and the
step must not be taken. Deleting a published tag also deletes its GitHub Release — that is a
loss, not a cleanup.

## 3. Cutover checklist (Milestone B) — prerequisites, none of them met

The candidate pin states its own blockers verbatim. A cutover is exactly the act of turning
those lines over, so each row below names the gate that must change first and who may change
it. No row is satisfied today; nothing here is a suggestion that it will be.

| # | Prerequisite | Today | Who can satisfy it |
| --- | --- | --- | --- |
| 1 | `normative_admission` | `NOT_APPROVED` | OAIF maintainers, as a published decision record |
| 2 | `release_authorization` | `NOT_GRANTED` | OAIF release owner |
| 3 | `consumer_cutover` | `NOT_AUTHORIZED` | ZARC owner, after 1 and 2 |
| 4 | `formal_approval` | `NOT_RECORDED` | a human approver acting, not an agent transcribing |
| 5 | `independent_review` | `NOT_RUN` | a reviewer independent of the authoring agent |
| 6 | `production_qualification`, `hardware_and_runtime_qualification`, `independent_implementations`, `external_binding_qualification` | `NOT_RUN` | measured evidence on real targets; a schema pass or a simulated exchange does not satisfy any of them |
| 7 | `global_binding_completion` | `BLOCKED` | upstream |
| 8 | `rights_clearance` | `NOT_RECORDED` | legal owner |

**Step 0 fails closed before anything else.** Any command that would retarget a production
pin must refuse while rows 1–4 hold their current values, and that refusal is the property to
test — not an obstacle to route around.

Mechanical steps that follow a genuine authorization, in order:

1. Re-cut nothing that is published: add a new tag rather than moving one.
2. Repoint the consumer to the candidate pin, in one change, with the predecessor recorded.
3. Regenerate every revision-bound digest at the *tagged* tip — an artifact whose name embeds
   a 40-hex revision is only valid at that revision.
4. Publish artifacts, then the release, then update the pins that reference them, then re-pin
   the review register **last**, because its rows are blob-pinned.
5. Announce with the residual list attached, not a summary number.

## 4. Why a green pre-merge check is not evidence for steps above

Measured at `pre-main` `ec95daa5`, `PREMERGE_GATES` in
`src/engineering/tooling/verification/aggregate_verification.py:275` is exactly four jobs:
`Verify architecture package`, `Verify architecture clause review inventory`,
`Package layering documentation agreement`, `Verify requirement semantic review`. **None runs
the Python suite.** The consolidated truth lives in `main-verification.yml`, whose triggers are
`push: [main]` plus `workflow_dispatch` — it does not fire on a `pre-main` push.

Consequence for anyone executing this plan: a green
"Required pre-merge verification verdict (subset)" on a cutover PR says nothing about test
health. Before promoting, dispatch the consolidated run at the ref you actually intend to
promote from and wait for its conclusion:

    gh workflow run main-verification.yml --repo zarc-labs/ZARC --ref pre-main

Dispatching at `main` verifies `main`. A run that is queued or in flight is not verification
either; cite a completed conclusion or say the measurement is pending.

## 5. Explicit non-claims

- This plan does not authorize a cutover. It lists what would have to change first.
- No test, gate or qualification described as `NOT_RUN` above has been run on real targets,
  hardware, vehicles or external peers. Synthetic fixtures and local simulation are what the
  candidate path is built from.
- Catalog coverage in the candidate is representative, not universal. Nothing here is
  interoperability evidence, and a schema pass or an agent-written review is not target
  qualification.
- Deterministic and hardware conformance claims are not made, because no measured evidence
  for them exists in this estate.
