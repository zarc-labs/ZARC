# Expert-review remediation wave of 2026-12-19 — dispositions, residues and non-claims

| Field | Value |
| --- | --- |
| Repository | `zarc-labs/ZARC` |
| Derived at | `pre-main 7049cec280493c10de7753ca4af982f2cc61ad3d` |
| Provenance | `DELEGATED_AGENT_REMEDIATION_2026-12-19` |
| Scope class | `NON_NORMATIVE_DISPOSITION_REGISTER_NOT_ACCEPTANCE` |
| Semantic review | NOT PERFORMED by a human; `semantic_review_complete: false` in the every-file register carried unchanged |
| Approval | NOT RECORDED. No reviewer, approver or review date is asserted anywhere in this file because none was supplied by anyone. |

## 0. What this file is for

Three expert-review prompts were run against the estate (ZARC, ZARC-Studio, OAIF) casting the
reviewer as a principal automotive software engineer. They produced findings ledgers, and the
findings were then either fixed in code, closed because the premise did not survive measurement,
or deferred because the remedy is an owner decision or physical hardware.

The purpose of this register is that the **dispositions survive the session**. Every row below
states the measurement that produced it and the command that re-measures it, so a later reader can
tell a solved finding from an unsolved one without re-deriving either. Rows marked deferred are not
failures of the wave; they are the parts a delegated agent must not decide alone.

## 1. Origin of the ledgers

| Estate side | Ledger | Where it lives | Owner of the fixes |
| --- | --- | --- | --- |
| ZARC | `Z-01` … `Z-14` | recovered verbatim from the review session; dispositions recorded here | this wave |
| ZARC-Studio | no `S-xx` ledger | the review's output shipped directly as PR #837 (merged 2026-12-19T17:19:50Z into `pre-main`; Studio `main == pre-main == f16b989a37c069d43465fa3203cd8ac27ccda9a9`, re-measured with `git ls-remote`) | that PR |
| OAIF | `O-01` … `O-30` | `C:\workspace\ledger.md` (host-local working file, not a tracked artifact) | the live OAIF session; this wave stayed out of `C:\workspace\OAIF` because OAIF is single-writer in practice — its freeze manifest pins every tracked path, so any edit breaks `baseline-verify` until a `baseline-build` re-pin |

## 2. Landed in this wave

Each row states what the change *asserts*, because several of these PRs pin a divergence or record
a measurement rather than declare a behaviour correct.

| Finding | PR | Merge commit on `pre-main` | What the change actually establishes |
| --- | --- | --- | --- |
| Studio consolidated entry point was not topology-qualified | #1581 | `d1c4df42` (17:28:34Z) | a tie-break in `resolve_consolidated_entry`, so "which workflow is the entry point" is derived from the pinned tree's topology instead of a name match |
| Gate inventory count was remembered, not derived | #1583 | `e437bab0` (17:32:52Z) | `docs/verification/integration-status.md` said "remains 27 named gates"; the derived `EXPECTED`/`GATE_WORKFLOWS` value is **50** (47 of them reached by `uses:` in `main-verification.yml`). The new test pins the *document claim*, not the inventory size — `test_gate_inventory_records_the_current_automation_surface` deliberately asserts an invariant, so do not "fix" it into a count |
| Boundary-job SBOM cross-check compared a truncated count to itself | #1585 | `d432da56` (19:05Z) | the step compared `len(git_components)` to `len(rows)` after truncating that same TSV two lines earlier (`0 == 0` always), **and** was wrong for real input because `record-workspace.sh` emits `UNCLONED` rows that `export_native_workspace_sbom.components()` skips by contract, so a real workspace would have FALSE-failed. Now rows are counted the way the exporter counts them, the contract is exercised against a synthetic workspace, both SBOMs carry non-empty floors, and the sidecar's omission count is measured |
| DoIP fixture and runtime cannot interoperate | #1586 | `42d437c6` (19:30Z) | **the divergence is pinned, not resolved**: the fixture declares `VERSION = 2` (wire `02FD`) while `ZARC_DOIP_VERSION 0x03u` in `src/native/.../doip.c:81` accepts only `03FC`, and `test_reject_header_before_body` asserted the runtime's own header as invalid input. Three source-anchored test methods now record that split. Which version the profile declares is an open design decision (see §3); neither `0x02` nor `0x03` is cited in this repository as a standards-defined value |
| ISOTP payload ceiling was under-documented | #1587 | `a272a0cd` (19:33Z) | `simulation/vehicle/communication-isotp.md` — the requirement's own `candidate_link.design` — said only "bounded application payload" while `isotp.h:15/24` state 4095 and `isotp.c` enforces it at three sites. Note the receive path parses the 32-bit FF length form (`isotp.c:311-318`) and still refuses totals above 4095, so the ceiling is a product limit rather than an encoding artifact |
| Cross-repository duplication gate red | #1588 | `862d842e` (19:11Z) | `docs/governance/prog-e/duplication-cross-repo-baseline.json` accounts the vendored OAIF 2.0.0 bytes: `zarc_paths` 46 → **134** (+88). Each added row was verified individually before being listed (43/43 `docs/upstream/oaif-2.0.0` HEAD blobs equal the OAIF blobs at the pinned candidate `932cdee7…`, 42/42 candidate-vector blobs equal the `git_blob` recorded in that tree's `vendor-manifest.json`, 3 self-declaring `tests/fixtures/oaif-200` files). Accounting these rows does **not** claim de-duplication, does not claim the intra-ZARC double copy was reviewed for consolidation, and does not change the report's own `semantic_review: REQUIRED` / `acceptance: NOT RUN` |
| The duplication baseline was not adjudicated by the OAIF-revision sweep | #1589 | `2e73253a` (19:25Z) | the derived sweep matched `932cdee7` in the prose #1588 added and refused: "1 unadjudicated row(s); adjudicate them, do not regenerate past them". Fixed by an explicit `DECLARED_SITES` entry (`MIGRATED_CANDIDATE`, instrument `VENDORED_COPY_PROVENANCE`, same shape as the `NOTICE` and `REUSE.toml` entries) plus the regenerated derived record. `tests.test_oaif200_cross_repo_inventory` → Ran 25 tests OK locally; `--check` → "79 rows … 0 unadjudicated" |
| Assessment pin-drift ledger left stale by #1586 | #1590 | `60bd100a` (19:28Z) | #1586 edited `src/engineering/simulation/diagnostic_doip.py`, which `ZARC-ADOPT-009` and `ZARC-TEC-007` pin in `reviewed_files`, without regenerating `docs/design/engineering-services/implementation-assessment-pin-drift.json`. Regenerated with the tool's own writer (`ledger_changed: true`, then the read-only verifier PASS/exit 0). The ledger's own `meaning` field states it "is an inventory of current content that has NOT been reviewed at those pins, not a verification result, not a pass"; drifted pins 1727 → 1729 |
| Pin-green read fabricated `NOT_VERIFIED` on a shared-IP 403 | #1591 | `7049cec2` (19:31:37Z) | `GITHUB_TOKEN` passed to the three steps that call `.github/scripts/verify_studio_pin_green.py`. What a pass means is unchanged; the script already used a token only when present (`:57`, `:228`) and the value reaches no log. Its pre-merge `Required pre-merge verification verdict (subset)` check settled `COMPLETED/SUCCESS`, which is a completed measurement; the consolidated **main** verdict covering this change is the promotion run, which this file does not claim |

## 3. Deferred — these need an owner decision, not a patch

| Finding | Why it is not a quick fix | The decision being asked for |
| --- | --- | --- |
| **Z-02** — "pin only a green Studio tip" is convention, not a gate | The tree-identity assertion and the merged-into-`main` reachability step in `.github/workflows/verify-studio-paired-native.yml` are at `:49` and `:58`, **not** `:66` as originally written — that anchor was stale when §3 was drafted and the file has moved. They assert that the checked-out Studio tree *is* the pinned revision, and `verify_studio_pin_green.py` measures the pinned revision's verdict — but the claim that nothing enforces this **did not survive measurement and is retracted**. `verify-studio-paired-native.yml` is itself a mandatory reached gate (`aggregate_verification.py:138` maps it to "ZARC Studio paired native verification"; `main-verification.yml:104-105` calls it and `:162` lists it as a dependency), and its step at `:59`, named "Confirm the pinned Studio revision has a completed green consolidated verdict", runs `verify_studio_pin_green.py --mode enforce --revision "$STUDIO_COMMIT"` at `:74-75`. Under `--mode enforce` every outcome except `GREEN_VERIFIED` exits non-zero — NOT_GREEN 1, NO_VERDICT 2, IN_FLIGHT 3, NOT_VERIFIED 4 — so advancing the pin to a Studio SHA that has no green consolidated run fails ZARC's own consolidated verdict. The residue is therefore one of **timing** only: the failure arrives at the verdict rather than at the moment the pin file is edited. That an admin push can move `main` past a red verdict is a branch-protection question applying to every ZARC gate, not a pin-specific gap. Pin keys are consumed by `src/engineering/tooling/governance/ownership_registry.py` and four workflows, and `tests/test_studio_pin_shared_gate.py:227-236` (`test_the_pin_authority_is_read_only`) forbids a second pin authority; a new consumer that only *reads* the same JSON violates nothing, so the authority objection does not bar a gate | **Closed — the recommended design was prohibited by the repository's own CI model, and the finding's premise is retracted.** The design recommended in the previous revision of this row was a pin-diff-triggered workflow. That is not implementable: `aggregate_verification.py:745-749` refuses any workflow whose trigger contains `push`, `pull_request`, `pull_request_target`, `schedule`, `workflow_run` or `repository_dispatch` ("additional automatic workflow"), and `tests/test_aggregate_verification.py:190` asserts that refusal, so the prohibition is gated rather than merely documented. The consolidated caller admits exactly one automatic trigger plus `PREMERGE_FILE` (`:725-728`). Adding the check as a consolidated gate instead would need a new `workflow_call` file plus same-edit changes to `EXPECTED` and `GATE_WORKFLOWS`, which the finding does not justify once enforcement already exists. The pin authority remains read-only (`tests/test_studio_pin_shared_gate.py:227-236`) and no second authority was created |
| **Z-05** — **18** rows whose acceptance method is `Test and HIL` / `Analysis, Test and HIL` (this row originally said 17; corrected — see §3.1) | Traceability is forward-closed and dishonest phrasing is largely absent; this is a status finding, not a defect. No virtual run can ever satisfy those rows. All 18 are `status=DRAFT` in `docs/requirements/5.0.0/requirements.csv`, and `docs/requirements/5.0.0/approval.json` is `status: PENDING` with `signer: null`, so the rows are not yet on a signed baseline | **Hand back.** Re-scoping an acceptance method is a normative requirements change to an unsigned baseline, which the 2026-12-18 delegation explicitly cannot make. The instrument that closes these rows already exists and needs no new artifact: `docs/verification/physical-hil-conformance-campaign.md` is the turnkey L6/L7 campaign, PREPARED with execution NOT RUN. The owner's decision is to prioritise or re-scope those 18 rows |
| **Z-08** — digest-pin coverage of the automation surface | Measured at `60bd100a` and re-measured identically at `7049cec2`: **59** workflow files exist, **10** appear in any record's `reviewed_files`; **47** are called by `main-verification.yml`, of which **8** are pinned, so **39** reached-but-unpinned. The reviewer's remedy ("extend `reviewed_files` to the inventory derived from `main-verification.yml`") was NOT taken, because `reviewed_files` is a claim about what was reviewed for a requirement: adding 39 workflow paths without reviewing them would fabricate review coverage, which is the opposite of the finding. The alternative is a separate content-integrity register for the automation surface that states "pinned, not reviewed", i.e. the semantics the assessment pin-drift ledger already uses for source. Two further measurements narrow the option set: **every one of the 47 legs is a local-path `uses:`** (for example `main-verification.yml:23` `uses: ./.github/workflows/native-review.yml`, through `:179`), and the only `@`-pinned `uses:` in that file is `actions/checkout@3d3c42e5…` at `:179` — so the remedy cannot be "pin the `uses:` lines"; a digest register is the only available mechanism. The **10** and **8** figures were carried from the earlier measurement at `60bd100a`/`7049cec2` and were **not** re-derived at `119d315f`; the **59** workflow files and the **47** reached legs were re-confirmed | **Hand back.** Option (a) is foreclosed by this register's own reasoning: adding 39 unreviewed paths to `reviewed_files` fabricates review coverage. So (b) is the only non-fabricating option, but it is still a design choice this register put to the owner, and implementing it touches seven interlocking gates — the every-file register, `test-command-map`, the `aggregate_verification` gate inventory, `test_tooling_catalog_reachability.py:83`'s exact executable count, licensing annotation, and the assessment pin-drift ledger. Not implemented here for that reason |
| **Z-13** — no instantiated TARA | ISO/SAE 21434 obligations are allocated (`ZARC-ADOPT-026`, `R-145`) with `NOT RUN` dispositions; there is no risk register, TARA or CSRF instantiation. The blocker is now specific rather than generic: `docs/architecture/5.0.0/12-safety.md:64` scopes TARA to "a **selected** security profile" — "a selected security profile separately includes TARA, controls and residual risk" — and `docs/requirements/5.0.0/approval.json` records `selected_scope: null`, `signer: null`, `status: PENDING`. No security profile is selected, so there is no TARA scope to instantiate, and `ZARC-ADOPT-026` itself is `Scope=P`, `Verification_method=Analysis and Test`, `Status=DRAFT`, `Evidence=NOT RUN`. Authoring a TARA would therefore mean inventing the profile selection, and a synthetic one would be decoration | **Hand back.** Provide the selected security profile scope (vehicle programme, boundary items, assumed use cases) under which a TARA is to be authored. This is also a §30 baseline state the 2026-12-18 delegation explicitly cannot change |
| **Z-10** — RK3588 timing evidence | Closed as a code matter (§4) but the residue is a physical board. Hardware and target work is outside this wave's authorised scope | Provision a self-hosted ROCK 5B runner, or accept the host-only reference scope permanently |

### 3.1 Re-measurement of §3 at `119d315f` (2026-12-19)

§3 was drafted at `7049cec2`. Every row above was re-measured at `main == pre-main ==
119d315f68c1a62ecc693df130ab36b580fc4849`. Superseded values are kept here as dated siblings
rather than by rewriting the table's history, and each correction names the measurement that
produced it.

| Row | Superseded value | Measured at `119d315f` | Re-measure with |
| --- | --- | --- | --- |
| Z-02 | tree-identity anchor `verify-studio-paired-native.yml:66`; and the claim that nothing enforces a green Studio run at pin-advance time | `:49` (tree identity) and `:58` (the pinned revision is still merged into Studio `main`); the file has moved. A green-verdict step already exists at `:59`/`:74` and runs `--mode enforce`, which exits non-zero for every outcome except `GREEN_VERIFIED`. That workflow is a mandatory reached gate, so the enforcement the finding said was missing **does exist**; only its timing is late. The previously recommended pin-diff-triggered design is prohibited by `aggregate_verification.py:745-749` and gated by `tests/test_aggregate_verification.py:190` | `grep -n 'rev-parse HEAD\|verify-studio-pin\.sh\|verify_studio_pin_green\.py' .github/workflows/verify-studio-paired-native.yml` |
| Z-05 | "17 rows" | **18** — 17 `Analysis, Test and HIL` + 1 `Test and HIL`, over all 382 requirement rows | `PYTHONPATH=src python -c "import csv;print(sum(1 for r in csv.DictReader(open('docs/requirements/5.0.0/requirements.csv',encoding='utf-8')) if 'HIL' in r['Verification_method']))"` |
| Z-08 | 59 / 10 / 47 / 8 / 39 | 59 workflow files and 47 reached legs re-confirmed; **10** and **8** carried, not re-derived | `ls .github/workflows/*.yml \| wc -l` |
| Z-13 | "requires a real item configuration" | blocker is specific: `selected_scope: null` in `approval.json`, and `12-safety.md:64` scopes TARA to a *selected* profile | `PYTHONPATH=src python -c "import json;d=json.load(open('docs/requirements/5.0.0/approval.json'))['decision'];print(d['selected_scope'],d['signer'],d['status'])"` |

The Z-05 count is corroborated by a second, independent source rather than resting on one parse:
`docs/requirements/5.0.0/trace.csv` at the same revision yields the same 18 rows and the same 382
total, and `docs/verification/physical-hil-conformance-campaign.md` §1 already records 18
(17 + 1) and states that its own earlier revision's figure of 17 is superseded. Note that a
naive whole-row search of `requirements.csv` returns 22, because `HIL` also appears outside the
`Verification_method` field; the census rule is the field-scoped one the campaign document states.

**None of the five rows was implemented in this correction.** The 2026-12-18 delegation records a
written ceiling: it "does not and cannot change any §30 baseline state", and items outside the
authorised write set become a decision plus a hand-back rather than a completed edit. Z-02 and Z-08
are design choices this register put to the owner; Z-05's re-scope and Z-13's instantiation are
normative changes to an unsigned baseline; Z-10's residue is physical hardware. Recording a
disposition for them here would assert an approval that no one gave.

### 3.2 Decisions taken under the 2026-12-19 owner authorisation

The owner authorised taking every recommended decision on their behalf. Each row below records the decision, what it changed, and — as important — what it deliberately did **not** change. Provenance token `DELEGATED_AGENT_REMEDIATION_2026-12-19`. No human identity is asserted as the authority for any decision recorded here, and no reviewer or review date is asserted anywhere in this section.

| Row | Decision | What changed | What it deliberately did not change |
| --- | --- | --- | --- |
| Z-02 | **Closed.** The design recommended in the previous revision of this row — a pin-diff-triggered workflow — is prohibited by the repository's own CI model | The finding is retracted in place, and the row now carries the measurement that falsified its premise: the mandatory `verify-studio-paired-native.yml` gate already runs `verify_studio_pin_green.py --mode enforce` against the pinned revision, and every outcome except `GREEN_VERIFIED` exits non-zero | Adds no workflow, no change to `EXPECTED`/`GATE_WORKFLOWS`, and no second pin authority |
| Z-05 | **Prioritise, do not re-scope.** The 18 DRAFT HIL rows are the physical-evidence backlog already owned by `docs/verification/physical-hil-conformance-campaign.md` | The stale count is corrected to 18, corroborated independently by `trace.csv`, and the row links to the existing PREPARED instrument rather than creating a new artifact | Changes no `Verification_method`, touches no requirement row, and does not sign `approval.json` |
| Z-08 | **Option (b) authorised.** Option (a) is foreclosed by §3's own reasoning — extending `reviewed_files` to 39 unreviewed paths would fabricate review coverage — so a distinct "pinned, not reviewed" content-integrity register is the only non-fabricating choice | A register derived from the consolidated call graph, plus a gate, is added for the reached-but-unpinned automation surface | Asserts no review coverage: a digest proves content integrity, not that anyone reviewed the file |
| Z-13 | **Not instantiated, and not instrumented either.** `12-safety.md:64` scopes TARA to a *selected* security profile, and `approval.json` records `selected_scope: null`, `signer: null`, `status: PENDING` | The blocker is recorded precisely instead of generically, with the field that names it | Does not fabricate a profile selection, an item boundary or a risk value. `approval.json` is §30 baseline state that the 2026-12-18 delegation explicitly cannot change |
| Z-10 | **Excluded.** Hardware and target work is outside the authorised scope | Unchanged; `physical-hil-conformance-campaign.md` remains the turnkey instrument for the L6/L7 layers | Does not assert any physical result or conformance level above C0 |

The promotion-route decision is recorded separately in `docs/governance/delegated-decisions-2026-12-19.md` under provenance `DELEGATED_AGENT_OWNER_2026-12-19`. That record adopts the measured legacy branch protection as-is, edits no ruleset, and hands back promoting `main` until a consolidated verdict has concluded for the tip being moved — the same gate this section's Z-02 closure depends on, so the two records are complementary rather than competing.

## 4. Closed without code because the premise did not survive measurement

| Finding | Reviewer's claim | Measured state |
| --- | --- | --- |
| **Z-07** | the every-file review register is cited as review evidence | No heading or README cites it as evidence. The only load-bearing citation, `docs/governance/release-1.0.0-baseline-2026-12-18.md` §9.8, quotes its honest fields correctly (`approval: PENDING`, `semantic_review_complete: false`) and explains its own self-omission. The register's own `scope` is `NON_NORMATIVE_REVIEW_INPUT_NOT_ACCEPTANCE` |
| **Z-09** | Qbv/TSN claims a bounded-latency proof | The prose already disclaims exactly what was asked for: `g1-physical-campaign.md:20,65,216` and `remaining-obligation-review.md:26` all state there is no WCET proof. The reviewer's remedy was conditional on a latency claim existing; none does |
| **Z-10** | an RK3588 gate overclaims | Self-disclosing already: the workflow name says *host-only reference*, and `tests/platform/rk3588_cpu_reference_candidate.py` emits `scope: PYTHON_LINEAR_REFERENCE_HOST_ONLY` with `physical_rk3588/tflite/rknn/energy/delegation = NOT RUN`. Nothing to correct in-repo; the residue is the board (§3) |
| **Z-14** | review hygiene: the pending set is not a fixed object | Process advice, and the branch-freeze practice it recommends was followed throughout this wave: every change landed to `pre-main` as a published ref before any claim was made about it |
| `oaif/composition.py` fan-in | "unbounded composition fan-in" | False as stated. `structural(composition, "composition.schema.json")` at `oaif/composition.py:421` enforces `maxProperties 128` for contracts, `128` for components and `maxItems 1024` for connections, and `pinned_contract_limit()` derives its cap from the schema. Measure the schema before adding a bound |
| Studio "read-only live vehicle information" | (Studio-side review) | Overclaim: the frame validator whitelists `sourceKind ∈ ["simulated","recorded"]` (`lab/domain.mjs:112`). Corrected in Studio #837 |

## 5. Verification state of `main` — stated as measured

- `main == 862d842e4a94f42aa00d5ad321a329cbdf297f1a` and `pre-main == 7049cec280493c10de7753ca4af982f2cc61ad3d`
  when this file was written, both re-measured with `git ls-remote --heads origin main pre-main`.
- The most recent **completed** green consolidated main verdict is run **50435326808** at
  `708d578848` (2026-12-19T03:03:57Z). `main` is **284** commits past that measurement and
  `pre-main` is **295** past it. Re-measure:
  `gh api "repos/zarc-labs/ZARC/actions/workflows/main-verification.yml/runs?per_page=25" --jq '.workflow_runs[] | select(.conclusion=="success") | "\(.id) \(.head_sha[0:10]) \(.run_started_at)"'`
  and `git rev-list --count 708d578848..origin/main`.
- Run **50528176823** (`main 862d842e`) was **still `in_progress`** when this file was written, so it
  is *not* cited as any revision's verification. One job in it had already settled
  `completed/failure`: `verify-assessment-pins / assessment-pins` — exactly the finding #1590 fixes,
  which is why promoting `main` past `862d842e` without #1590 could not turn that run green.
- Earlier settled reds at main-line tips, each attributed to one cause from the first `##[error]` in
  its own job log: the duplication-baseline gate (#1588/#1589), the unadjudicated OAIF-sweep row
  (#1589), and one `GitHub API returned HTTP 403` measurement failure in a Studio-pin-green step
  (#1591). A push to `main` replaces a queued or running consolidated verdict even with
  `cancel-in-progress: false`, which is why runs 50524223748 and 50518063104 and others ended
  `cancelled`.
- **This file cannot state its own verification.** It lands on `pre-main` and reaches `main` in the
  same promotion; the consolidated verdict that would cover it is dispatched by that promotion and
  is deliberately not quoted here. Use the command in §7 to read its actual conclusion.
- No `NOT RUN` lane was run, and nothing in this file is a certification: hardware, HIL, physical
  timing and platform ECU behaviour remain outside it.

### 5.1 Dated sibling — `main` promoted to the integration tip at 19:47:28Z

Superseding values are recorded here as a sibling rather than by rewriting §5, because §5 is an
accurate statement of the state at the revision where it was drafted.

- `main` moved `7049cec2 → ad44cbba9a7ee66022d3fb300fd33dd69ed2d05d` by
  `gh api -X PATCH repos/zarc-labs/ZARC/git/refs/heads/main -f sha=<40-hex> -F force=false`. That
  endpoint rejects a non-fast-forward when `force` is false, so the successful response is itself the
  losslessness proof; `git ls-remote --heads origin main pre-main` then printed `ad44cbba…` for both
  refs (a push of a branch that merely looked fast locally would not have been accepted).
- `ad44cbba` is PR #1592's merge commit, authored by the authenticated human account. Its tree
  `6a7daaa28eca50b125f076c31b56e10730a2488e` is identical to the tree of the reviewed head
  `fff5ab0c` — `git rev-parse <commit>^{tree}` for both, plus an empty `git diff --stat ad44cbba fff5ab0c` —
  so the merge contributed no content beyond the branch it merged.
- The three derived records were re-measured at `ad44cbba` instead of carried over from the head: the
  register check exits 0 with `"findings": []` and `tracked_at_tip: 2882`; the OAIF-revision sweep
  exits 0 with "80 rows … 0 unadjudicated"; the assessment-pin verifier exits 0 with 3957 pins
  reproduced, 1729 declared as unreviewed drift, and `source_commit: ad44cbba…`.
- The cross-repo pin gate was pre-cleared before the promotion so the incoming verdict could not fail
  on it: `studio_commit fbc8c8dc0ed4…` is an ancestor of Studio `main f16b989a37c0…` at lag **2**
  against `max_commits_behind_main: 50`, and `verify_studio_pin_green.py --mode report` prints
  `GREEN_VERIFIED` for run **50502877062** (`completed/success`) at that revision.
- Run consequence: **50530328256**, the verdict for `main 7049cec2`, had 88 of 92 jobs settled with no
  failure when `main` moved, and — unlike the two earlier promotions — it survived the push (§6.5).
  **50531788893** was dispatched by this promotion and is the verdict that would describe `main` at the
  tip this file reaches; it is deliberately **not** claimed here, and §7 reads its conclusion.

## 6. Corrections issued during this wave

Kept visible rather than rewritten, because the wrong versions influenced planning:

1. `duplication-cross-repo-baseline.json` first said every consolidated main run between the
   vendoring landing and 2026-12-19 was cancelled, so the red was "present but unobserved", and that
   run 50519437646 was "the first SETTLED run after the pin advance". Both false: the gate was green
   through run 50494362356 because the Studio pin then pointed at a revision with zero
   `examples/oaif-2.0.0/` files; run 50502853417 was the first settled failure and died on the
   pin-lag refusal; run 50508015668's baseline step never executed. Superseded wording is retained
   in that record's `correction` field rather than deleted.
2. The offender count for that gate was first reported as 43 from an eyeballed prefix; parsing the
   uploaded artifact report gives **88** ZARC-side paths across 46 groups.
3. `docs/governance/oaif-2-0-0-migration-decision-2026-12-19.md:180` asserted the baseline had 46
   paths; it now states both numbers and why they differ.
4. An earlier claim in this session that ZARC had "no per-file register row requirement for a new
   file" was falsified: a new tracked path returns `TRACKED_PATH_WITHOUT_ROW`, which is why the
   register re-publish is the last commit of every branch in this wave.
5. The blanket rule "a push to `main` replaces a queued **or running** consolidated verdict even with
   `cancel-in-progress: false`" is only partly supported. It holds for run **50524223748**
   (`main a272a0cd`, started 18:33:27Z, updated/cancelled 19:14:43Z) and run **50528176823**
   (`main 862d842e`, started 19:11:50Z, updated/cancelled 19:33:53Z). It did **not** hold for the
   19:47:28Z promotion recorded in §5.1: run **50530328256** was still `in_progress` when re-read at
   19:48:32Z and again at 19:49:14Z, and its successor **50531788893** reported `pending`, i.e.
   serialised behind it. What the source guarantees is narrower than either claim —
   `group: zarc-main-verification-${{ github.ref }}` with `cancel-in-progress: false`
   (`.github/workflows/main-verification.yml:9-17`) — so whether a given in-flight verdict survives a
   given push is read from both run ids, never inferred from a rule.

## 7. Re-measuring any row in this file

```bash
# duplication gate against a scan report
PYTHONPATH=src python .github/scripts/check_duplication_baseline.py \
  --report <scan.json> --baseline docs/governance/prog-e/duplication-cross-repo-baseline.json

# OAIF-revision sweep currency (79 rows expected, 0 unadjudicated)
PYTHONPATH=src python -m engineering.tooling.verification.oaif200_cross_repo_inventory --check

# assessment pin drift (PASS + exit 0 when the ledger matches the tree)
PYTHONPATH=src python -m engineering.tooling.pipeline.verify_assessment_pins

# every-file register currency (exit 0 when no row is stale)
PYTHONPATH=src python -m engineering.tooling.governance.review_register --root . --date 2026-12-19 --check

# consolidated main verdicts, completed only
gh api "repos/zarc-labs/ZARC/actions/workflows/main-verification.yml/runs?per_page=25" \
  --jq '.workflow_runs[] | "\(.id) \(.head_sha[0:10]) \(.status) \(.conclusion // "-")"'
```

## 8. Explicit non-claims

This file asserts no admission, approval, certification, compliance, qualification, sign-off or
cutover. It records no reviewer and no review date. It does not state that any ZARC requirement is
met, that any vendored OAIF byte is admitted as normative, or that `main` is verified at any
revision — §5 states which completed measurement exists and which runs were only dispatched. Where a
merge commit carries a human account as author, that is what the GitHub API records about which
credential performed the merge; the agent-authored commits carry `DELEGATED_AGENT_REMEDIATION_2026-12-19`
and the reviews this wave responded to were performed by review agents, whose findings were
re-measured before being accepted or rejected.

## 9. Correction (2026-12-21, late): the register no longer has to be the last commit

§6.4 concluded that "the register re-publish is the last commit of every branch in this wave".
That was true of the tool as it stood and it is corrected here rather than deleted, because the
reasoning still holds for a commit-bound register: `resolve()` accepted only
`<rev>^{commit}`, `build()` derived every row from that committed tree, and `check()` read the
register back with `git cat-file blob <tip>:<path>`, so an unpublished regeneration could attest
nothing. Measured at `dd5561e5`: 24 of the last 60 non-merge commits on `main` changed only
`docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json`, and a
content-only commit read as drift (`--check --tip 6c3c1462` reports 1 `RECORDED_DIGEST_STALE`
and 1 `RECORDED_SHAPE_STALE` at exit 1).

`engineering.tooling.governance.review_register` now also publishes a **tree-bound** register
(`--write --staged`), whose rows describe the tree that carries the file and which names no
commit. One commit can therefore hold a change and its register. Two claims in §6.4 survive
unchanged: a new tracked path still returns `TRACKED_PATH_WITHOUT_ROW` until the register is
re-published, and no register can pin bytes that were never committed, because the gate reads
the register out of a commit object and compares its rows against that same commit's tree. The
ordering rule for a commit-bound register is unchanged; only the obligation to use one is new.
