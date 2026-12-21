# Delegated owner-decision addendum — 2026-12-21, Studio virtual-simulation wiring hand-backs

Provenance: `DELEGATED_AGENT_VSIM_WIRING_2026-12-21`

Status: controlled governance record. This is a **dated addendum**. It does not
edit, narrow or reverse any conclusion in
`docs/governance/delegated-decisions-2026-12-17.md`,
`docs/governance/delegated-decisions-2026-12-18.md`,
`docs/governance/delegated-decisions-2026-12-19.md`,
`docs/governance/delegated-decisions-2026-12-21-wave2-traceability.md` or
`docs/governance/delegated-decisions-2026-12-21-wave3-queued-dispositions.md`.
It records what the Studio virtual-simulation wiring wave landed, and files the
parts of the owner's request that could **not** be completed inside an agent's
authority as explicit hand-backs.

No human identity is asserted anywhere in this record. There is no `reviewer`,
`review_date`, `approver` or `signer` field, and none was written. An
agent-authored record is not an independent human review. The §30 baseline state
is untouched: `docs/requirements/5.0.0/approval.json` remains
`status: PENDING`, `signer: null`, `selected_scope: null`; `product_acceptance`
remains `NOT RUN`; conformance remains `C0`; formal requirements signing remains
`NOT RECORDED`. No input was fabricated. Hardware and HIL obligations are not a
simulated pass and none is claimed here.

## Measured bases

Every number below was re-measured inside the named worktree at the named
revision, not inherited from a brief. Other sessions commit concurrently to this
estate, so each block names its own re-derive command.

| Repository | Revision | Role |
|---|---|---|
| `zarc-labs/ZARC` | `ae50daa6587e758b3d9e6fbc29957009bf897c48` (`main` at measurement; `pre-main` was equal to it then) | measured base for §2 and §3 |
| `zarc-labs/ZARC-Studio` | `main` `6a83ec581f91df54eefc2385f73f660208d8234f`, `pre-main` `d1122cf6993b7d794eb16e19d8fb92cd0ebb1943` | the landed wiring (§1) |
| `zarc-labs/OAIF` | `main` `6724cbacfdce9e04fba6f257abe58d9b85117a29` | measured base for §4 |

Every revision above is a **branch head at a timestamp**, not a pinned
baseline. Two of them moved before this record was integrated: `pre-main`
advanced past `ae50daa6587e` by the merge that carried this record, and the
Studio `main`/`pre-main` pair advanced past the wiring lane. The OAIF row is a
branch tip and is declared as such in `DECLARED_ADJACENT` in
`src/engineering/tooling/verification/oaif200_cross_repo_inventory.py`, so the
sweep gate names it a decaying head rather than a revision.

Re-derive the revisions with `git ls-remote --heads origin main pre-main` in each
repository. Do not transcribe a revision id into a durable record without
re-running it.

## 1. What landed

A composition surface `studio/virtual-simulation.mjs` was added to ZARC-Studio and
wired into the shipped browser graph. It imports three engines that previously had
no production consumer — `lab/scenario-simulation.mjs` (deterministic scenario
run), `lab/simulation-fidelity.mjs` (declarative dynamics evaluation and fault
confinement) and `studio/scenario-editor.mjs` (the panel adapter whose own header
recorded the orchestrator integration pass as "never performed") — and is itself
imported by `studio/app.mjs`, served by `desktop/main.mjs` and hosted by
`index.html`.

Landed as ZARC-Studio PR #860 (`pre-main`, merge `d1122cf6`) and promoted by
PR #861 (`main`, merge `6a83ec58`). Both are `MERGED`; neither carries a review —
the shared agent identity authored and merged both, which is this repository's
established practice for the last four promotions to `main` (#856, #857, #858,
#859 all show `reviews=` empty).

Measured at the promoted tip:

- `node --test tests/virtual-simulation.test.mjs` — 11 tests, 11 pass, 0 fail.
- `node tools/run-tests.mjs` — 0 fail across both aggregates (2758 tests / 2720
  pass / 38 skipped, and 590 / 580 / 10 skipped).
- `python tools/reuse_catalog.py` — 142 components, 319 classified modules;
  `--self-test` — `8 negative catalog cases rejected`. One component entry was
  added (`virtual-simulation-composition`, decision `reuse`); no existing entry,
  decision, rationale or path changed. ARC-002 refuses any production module the
  catalog does not classify, so the new module cannot exist without it.
- `node tools/de-test-manifest.mjs` — regenerated in the same change: 484 suites,
  3306 tests. `tests/generated-surface-drift.test.mjs` — all 8 legs pass on the
  committed tree.
- `tests/surface-honesty.test.mjs` was **strengthened**, not relaxed: the
  dead-module ratchet's empty-importer leg for `studio/scenario-editor.mjs` became
  a test asserting the importer is present, is exactly one, is named in the module
  header, and that the header retains the superseded DEAD record.
  `studio/demo-cockpit-views.mjs` keeps its original no-importer assertion.

No runtime dependency was added. `package.json`, `package-lock.json`,
`contracts/`, `schemas/` and `architecture/boundaries.json` are untouched, so
`tools/dependency-change-gate.mjs` was never engaged.

**Verification status, stated honestly:** a consolidated verification run was
dispatched on `main` at `6a83ec58` (run `50836643951`, `Consolidated main
verification`, event `push`). At the time of writing it was `queued`. It is
cited as **dispatched**, not as a verification: no conclusion in this record
depends on it. ZARC-Studio has no `pull_request` CI, so the merge produced no
per-PR verdict.

## 2. Hand-back H-1 — ZARC publishes no virtual-simulation contract for Studio to bind to

The owner's request was that Studio's virtual simulation be "fully realized …
against what is offered by OAIF and ZARC". The ZARC limb cannot be completed by
an agent, because the contracts it would bind to are not published.

Measured at `ae50daa6`, `interfaces/schemas/coverage-manifest.json`
(sha256 `27f2037625e90a39c638d9587585b6506cc8b40ba0808fdb5b607038e87bc3a4`):

- `shared_record_types.total_identified` = **23**
- `shared_record_types.authoritative_schema_consumed` = **1**
- `shared_record_types.ad_hoc_pending` = **22**
- `coverage_claim.shared_record_types_unified` = `"1 of 23"`
- `coverage_claim.statement`, verbatim: *"One shared record schema is exercised by
  Studio contract tests and the read-only CLI structural preview of actual
  synthetic ZARC producer deliveries. The product count covers only this scoped
  preview; source authentication, semantics and recipient acceptance are not
  established. **The 22 ad-hoc shared record types remain defects.**"*
- `package` = `zarc.interfaces/schemas`, `package_commit` =
  `923972b09ee1bc4521e9ac8781caed6195a28d1b`

Re-derive: `python -c "import json;d=json.load(open('interfaces/schemas/coverage-manifest.json'));print(d['shared_record_types']['total_identified'],d['shared_record_types']['ad_hoc_pending'])"`.

**The hand-back.** Publishing, accepting and versioning the remaining 22 shared
record schemas — including whatever a virtual-simulation run record should be — is
an owner act against a frozen interface package. An agent cannot promote a schema
from `ad-hoc-pending` to `authoritative-schema-consumed`, and doing so would touch
`interfaces/schemas/`, which ZARC-Studio's `AGENTS.md` places behind an OWNER
approval record that a `DELEGATED_AGENT` record does not satisfy. Studio therefore
binds to the one published schema it has and renders everything else as its own
ad-hoc record type, labelled as such.

## 3. Hand-back H-2 — ZARC simulation evidence has zero in-tree artifact bindings

Measured at `ae50daa6`, `simulation/evidence-claims.json`
(sha256 `1cdf102f326f2a3d2416b444e3a756e98883107582db63d9543144f43ea31d4a`):

- `schema` `zarc.simulation-evidence-claims/1`, `status` `ACTIVE`,
  `qualifier_token` **"no retained artifact"**
- 43 claims: 34 `not_a_completion_claim`, 7 `qualified_assertion`, 2 `completion_claim`
- `retention_summary.in_tree_artifact_bindings` = **0**;
  `external_ci_run_bindings` = 2; both bindings carry status
  `RETAINED EXTERNALLY - NOT REPRODUCIBLE IN-TREE`
- `retention_summary.note`, verbatim: *"Zero in-tree bindings is the measured state
  at this revision, not a target."*
- 2 `unresolved_blockers`, both of which name a host or infrastructure the agent
  does not have: the Linux lab campaign (needs Renode 1.17.1, Zephyr SDK 0.17.2,
  Buildroot, QEMU and SIL Kit 5.0.8 on a Linux host) and the absence of any
  in-tree artifact binding for `ZARC-REV-000003`.

Re-derive: `python -c "import json;d=json.load(open('simulation/evidence-claims.json'));print(d['retention_summary'],d['qualifier_token'])"`.

**The hand-back.** Studio's virtual simulation cannot cite a retained ZARC
simulation artifact, because none is retained in the tree. Producing one — either
by committing CI artifacts or by a digest manifest a runner regenerates and
checks — is named by this record as an open owner-side act. It requires a Linux
host with the real toolchain, which is outside an agent's authority and outside
the hardware exclusion this delegation observes.

## 4. Hand-back H-3 — OAIF bindings are not admitted, and OAIF's own gate refuses an agent actor

Measured at `6724cba`, `governance/release-gates.json`
(`format` `oaif.release-gates/3`, `candidate_version` `3.0.0`, `status`
`FROZEN_REVIEW_CANDIDATE`):

- `normative_admission` = `NOT_APPROVED`
- `release_authorization` = `NOT_GRANTED`
- `consumer_cutover` = `NOT_AUTHORIZED`
- `global_binding_completion` = `BLOCKED`
- `rights_clearance` = `NOT_RECORDED`
- 7 gates at `NOT_RUN`: `independent_review`, `independent_implementations`,
  `external_binding_qualification`, `hardware_and_runtime_qualification`,
  `production_qualification`, `security_and_trust_qualification`,
  `supply_chain_integrity`
- `owner_design_direction` = `RECORDED`, `binding_reference_slice_campaign` =
  `LOCAL_PASS`, `design_baseline_freeze` = `OWNER_DIRECTED_CANDIDATE_FREEZE`
- `gate_state_provenance.self_attested` = `true`,
  `external_pinned_record` = `false`

`gate_state_provenance.limitation`, verbatim: *"Every gate state in this file is
enforced only by expected-value dicts in `tests/test_release_gates.py`, in the same
editable tree, so a single commit can move both the claim and the check together.
… a signed or externally pinned gate record does not exist yet, and **producing one
is an owner act that is still outstanding**. Until such a record exists, every gate
claim here is self-attested."*

The structural ceiling is measured too: `tests/test_release_gates.py:215` asserts
`assertNotIn("agent", record["actor"].lower(), "an agent-authored record is not an
independent human approval")`. No delegated record can satisfy it, and no gate was
weakened to route around it.

Re-derive: `python -c "import json;print(json.load(open('governance/release-gates.json'))['gates'])"`.

**The hand-back.** Admitting OAIF 3.0.0 bindings into Studio's product path
(`consumer_cutover`), granting release authorization, and producing the externally
pinned gate record are owner acts. Studio's OAIF-facing surfaces therefore stay on
the candidate path they are already on, and this record claims nothing beyond that.
Note also that OAIF carries no conformance C-band: its `C0` token means ASCII
control characters, not the ZARC conformance band. The two must not be conflated.

## 5. Hand-back H-4 — physical scene dynamics is an owner dependency decision

ZARC-Studio's `package.json` carries one runtime dependency (`babylonjs` 7.54.3)
and no physics plugin; a search for `physics`, `havok`, `cannon` and `ammo` in
`package.json` returns nothing at the promoted tip.

The recorded Studio direction already forbids an agent from changing that.
`docs/3d-vehicle-review-phase-g.md:286`, verbatim: *"Derive per-wheel compression
from acceleration and steering state (**not from a physics engine — the directive
says to consume simulation state, not add new physics**)."*

**The hand-back.** Real physical scene dynamics would need a new runtime
dependency, which `tools/dependency-change-gate.mjs` classifies under
`SENSITIVE_EXACT` (`package.json`, `package-lock.json`) and which requires an OWNER
approval record; `AGENTS.md` states that a `DELEGATED_AGENT` record does not satisfy
that gate and that an agent must not write an owner record on an owner's behalf.
The wiring wave therefore consumes simulation state, as directed, and adds no
physics.

## 6. Boundaries recorded rather than forced

Two surfaces in the owner's list were **not** wired, and the reason is measured
rather than assumed. Both remain `RETAIN-CATALOG-RECORDED` in
`docs/governance/module-graph-dead-code-disposition-2026-12-18.md`.

- **B-1 `studio/demo-shell.mjs`** self-boots against `/api/snapshot`, served only
  by `tools/demo-shell-server.mjs` (`SHELL_ADMITTED_PATHS`, default port 8761).
  `studio/app.mjs` has no demo-environment reference and cannot produce a
  `zarc-studio.demo-environment-report/1`. Injecting it into the shipped page would
  have required either a new server endpoint or a fabricated report.
- **B-2 `studio/demo-cockpit-views.mjs`** is already served and already a
  browser-graph entry, but its header records a deliberate decision that it is
  *"NOT injected into `studio/app.mjs`'s DOM lifecycle (no cosmetic controls, no
  weakening of the existing browser tests)."* Wiring it would reverse a recorded
  design decision, which is not an agent act. `tests/surface-honesty.test.mjs`
  still asserts its `unimplemented claim` label, so the boundary stays visible.

## 7. What this record did not do

- It did not publish, accept or version any ZARC schema, and did not move any
  record type out of `ad-hoc-pending`.
- It did not admit, authorize or cut over any OAIF binding, and did not produce a
  signed or externally pinned OAIF gate record.
- It did not add a runtime dependency, and did not touch `package.json`,
  `package-lock.json`, `contracts/`, `schemas/` or `architecture/boundaries.json`.
- It did not weaken, skip or silence any check. `tests/surface-honesty.test.mjs`
  and `tests/architecture.test.mjs` were both strengthened or re-published through
  their own generators.
- It did not change the §30 baseline state, and did not record any `reviewer`,
  `review_date`, `approver` or `signer` value.
- It did not claim qualification, certification, conformance, acceptance or
  product readiness for anything. Every Studio virtual-simulation output is
  `SIMULATED` and `VIRTUAL-ONLY`, the panel labels acceptance `NOT RUN`, and the
  honesty prose is taken from the engines that own it rather than restated.
- It did not promote anything to `main` in ZARC. This record is pushed on the
  feature branch `gov/studio-vsim-handbacks-2026-12-21` only, because a
  consolidated verification run was queued at ZARC's `main` tip
  (`ae50daa6`, run `50827150467`) when it was written, and promoting over a
  queued verdict at `strict: true` protection would strand it.
