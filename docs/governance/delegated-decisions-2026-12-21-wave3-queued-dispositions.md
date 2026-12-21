# Delegated owner-decision addendum — 2026-12-21, Wave 3 queued dispositions

Provenance: `DELEGATED_AGENT_DECISIONS_2026-12-21`

Status: controlled governance record. This is a **dated addendum**. It does not
edit, narrow or reverse any conclusion in
`docs/governance/delegated-decisions-2026-12-17.md`,
`docs/governance/delegated-decisions-2026-12-18.md`,
`docs/governance/delegated-decisions-2026-12-19.md` or
`docs/governance/delegated-decisions-2026-12-21-wave2-traceability.md`; it
records the decisions taken in Wave 3 from the queued-decisions register
(D-01 ZARC limb, D-02, D-03, D-04, D-16) and cross-references those records
where a premise was corrected.

Measured base: `pre-main` at
`116b92cd7019691abf112a496a03a67c2269c885`, re-measured with
`git rev-parse origin/pre-main` before any edit. Every claim below was
re-measured inside this worktree at that revision; the command is named per
section. Other sessions commit concurrently to this estate, so each decision
block was re-measured inside the block, not inherited from the brief.

No human identity is asserted anywhere in this record. There is no `reviewer`,
`review_date`, `approver` or `signer` field, and none was written. An
agent-authored record is not an independent human review. The §30 baseline
state is untouched: `docs/requirements/5.0.0/approval.json` remains
`status: PENDING`, `signer: null`, `selected_scope: null`;
`product_acceptance` remains `NOT RUN`; conformance remains `C0`; formal
requirements signing remains `NOT RECORDED`. No input was fabricated: no
decision below needed `selected_scope`, and none was invented.

---

## 1. D-01 (ZARC limb) — DLT is a deliberate exclusion from the 5.0.0 baseline

**Disposition: DELIBERATE EXCLUSION — an admitted gap with a named next
action. DLT was NOT enabled.**

Measurement at `116b92cd`:

- `src/runtime/core/bindings/commonapi/commonapi.ini:6` reads `dlt=false`,
  under `[logging]` (`sed -n '6p'`).
- `src/runtime/core/bindings/commonapi/vsomeip.json:9` reads `"dlt": "false"`.
  The wave brief cited this file as `bindings/commonapi/vsomeip.json:9`; the
  only tracked copy in the tree is under `src/runtime/core/bindings/commonapi/`
  (`find . -name vsomeip.json -not -path './.git/*'` returns exactly one
  path). The same file carries `"service-discovery": {"enable": "false"}` at
  lines 29-31, which §4 of this record relies on.
- `grep -icw dlt docs/requirements/5.0.0/requirements.csv` returns `0`. No
  requirement names DLT, and a broadened search of the register for a logging
  obligation returns none.
- The only files under `src/` naming `dlt`/`DLT` are the two configuration
  sites above (`grep -rln "dlt\|DLT" src/`).

An explicit negative reads as a disposition, not an omission: the tree states
that DLT is off. Enabling a logging transport across three repositories where
no requirement names DLT would be an unspecified normative change made
silently, so this record does not make it. The exclusion is recorded in ZARC's
own disposition vocabulary — the same ADMITTED GAP / NEXT ACTION form the Wave
2 addendum uses for obligations with no defensible realizer — applied here to
a capability rather than an obligation: the 5.0.0 baseline admits no DLT
logging transport, the configuration says so explicitly, and the gap is
owned rather than silent.

NEXT ACTION: if a future baseline revision admits a DLT logging profile, it
arrives as a requirement-derived selection — a new requirement naming DLT with
acceptance criteria and a verification method, dispositioned through the
change-request route and the requirements-freeze lifecycle — before any
configuration site is flipped. Until then `dlt=false` stands in both files.

Cross-references: OAIF's limb of this decision is in flight as PR #342 and is
not restated here; ZARC-Studio's limb is outside this wave. Nothing in this
section is an admission, qualification, enablement or support claim for DLT.

---

## 2. D-02 — XCP: the "0 test files" premise is false at this revision; reported, stopped

The brief directed: implement the XCP tests; if XCP already has tests, report
that and stop for this decision. Re-measured at `116b92cd`:

- `grep -in xcp docs/requirements/5.0.0/requirements.csv` returns exactly one
  mention: `ZARC-SVC-014` (line 230), "ZARC shall limit selected
  measurement/calibration interfaces, including XCP/A2L, to approved typed data
  and calibration operations within allocated authority". Premise TRUE.
- `grep -ril xcp src/` returns exactly two files:
  `src/engineering/services/engineering_client_access.py` and
  `src/engineering/simulation/diagnostic_workflow.py`. Premise TRUE. Both name
  XCP in disclaimers ("it is not an XCP/A2L transport"; "not XCP or CCP
  transport"); neither implements a transport, so the "weakly coded" framing is
  accurate as far as it goes.
- `grep -ril xcp tests/` returns no file: **0 test files name XCP**. But the
  premise's conclusion — that this is a test gap — does not follow, because
  both XCP-named modules have suites:
  - `tests/engineering_services/test_engineering_client_access.py` exercises
    `EngineeringClientAccess` over five tests: scoped read/measure/calibrate
    admission; refusal of unapproved operations, unapproved fields and foreign
    clients (`OPERATION_NOT_APPROVED`, `FIELD_NOT_APPROVED`,
    `CLIENT_MISMATCH`); value type/range refusal; and refusal of every
    operation under an unapproved authority record. That is the
    source-verifiable limb of `ZARC-SVC-014` — limitation of
    measurement/calibration interfaces to approved typed data and calibration
    operations within allocated authority — genuinely exercised. Executed at
    this revision with the two sibling modules: `Ran 21 tests`, `OK
    (skipped=4)`.
  - `tests/simulation/test_diagnostic_workflow.py` exists and is traced to
    `ZARC-ADOPT-018` and `ZARC-ADOPT-077`.
  - `ZARC-SVC-014`'s candidate link already carries
    `tests/engineering_services/test_calibration_records.py` with four unit
    selectors; that suite executed green inside the same run.

**Decision: reported and stopped, per the brief's own stop condition.** No new
XCP test was written. A duplicate of genuine coverage would harden nothing,
and the brief forbids manufacturing a test path that does not exercise the
obligation.

Finding recorded, not actioned: `test_engineering_client_access.py` is
**untraced**. `grep -c test_engineering_client_access
docs/traceability/mappings/requirements-to-tests.csv` returns `0`, and the file
appears nowhere in `candidate-implementation-links.json`. It is an orphaned
suite: real coverage of `ZARC-SVC-014`'s verifiable limb that the register does
not cite. NEXT ACTION: bind it to `ZARC-SVC-014` in
`candidate-implementation-links.json` and re-derive, as Wave 2 did for the four
D-16 obligations; the binding changes no normative surface. This wave did not
make that edit because the D-02 mandate is to stop once tests exist, and an
orphan-suite sweep is a separate decision with its own census consequences.

The XCP transport limb itself — an actual XCP/A2L transport, live measurement
authorization, an authenticated independent engineering-client peer — remains
open per `ZARC-SVC-014`'s assessment finding and is NOT_VERIFIABLE from
source. This section claims no progress on it.

---

## 3. D-03 — ASAM ODS / MCD / OPC UA: out-of-scope disposition for the frozen 5.0.0 baseline

**Disposition: OUT OF SCOPE for the frozen 5.0.0 baseline, with a named future
action. The normative addition is a hand-back: recorded here, not done.**

Measurement at `116b92cd`:

- `grep -in "asam ods\|measurement data\|opc ua\|OPC-UA"
  docs/requirements/5.0.0/requirements.csv` returns no match: **0 mentions**.
  Premise TRUE.
- `src/` hits, per term: `asam ods` 0, `MCD` 0, `opc ua`/`OPC UA` 0 — but the
  blanket **"0 hits in src/" premise is false for OPC UA**.
  `grep -ril opcua src/` returns two files:
  `src/engineering/integration/oaif_candidate/vectors/oaif200-candidate/schemas/binding-catalog.schema.json`
  (lines 100, 201) and `.../native-plan.schema.json` (line 27), each carrying
  the candidate profile token `opcua_variable_u32`. These are OAIF 2.0.0
  candidate-migration vector schemas — enumerated candidate profiles, not ZARC
  runtime or engineering implementation. ASAM ODS and MCD still have 0 `src/`
  hits. The correction changes the wording of the disposition, not its outcome.
- Docs-only presence, as the brief states, with one refinement.
  `docs/architecture/5.0.0/16-technology-evaluation.md:67` names "ASAM MCD-2 MC
  / ODX / SOVD" as interop targets for engineering exchange; that chapter does
  **not** name ASAM ODS or OPC UA. `docs/upstream/oaif-2.0.0/bindings/catalog.json`
  names "ASAM MCD-2 MC / A2L" (line 668) and "OPC UA and companion models"
  (lines 759-770, profile `opcua_variable_u32`, whose qualification text
  describes one address-space variable over unsecured opc.tcp loopback and
  lists subscriptions, methods, nodeset, companion profiles, a second vendor
  stack and security policies as still open).
- One further presence the brief did not name: ASAM ODS appears in
  `docs/governance/master-task-register.csv` as two mirrored **ZARC-Studio**
  task rows — `MCL-034` "Evaluate ASAM ODS integration" and `STD-025` "ASAM
  ODS" (lines 8879, 9266), both `NOT_STARTED`, owned by the Studio workstream.
  Those are Studio evaluation tasks, not ZARC baseline requirements, and the
  Studio limb is outside this wave.

Recorded disposition, in ZARC's vocabulary: none of ASAM ODS, ASAM MCD (beyond
the MCD-2 MC interop-target row ARC-016 already carries) or OPC UA is a
selected capability of the frozen 5.0.0 baseline. The baseline carries no
requirement for them; the tree carries no implementation beyond the OAIF
candidate vector schemas and the upstream catalog references. This is a scope
statement about a frozen register, not a rejection of the technologies.

**The register is not amended.** Adding a requirement to a frozen baseline
un-freezes it; that act's consequence is a new baseline revision, which is the
owner's, not an implementation task. NEXT ACTION (hand-back): if any of the
three is ever selected, it enters through a change request to a new baseline
revision with requirement text, acceptance criteria and a verification method,
disposed through the requirements-freeze lifecycle. The OAIF candidate OPC UA
profile's own qualification text would then be the starting evidence set, not a
support claim.

No requirement was added, no `src/` file was touched, and no assessment
disposition was changed.

---

## 4. D-04 — SOME/IP-SD: a candidate for the next baseline revision, on a corrected premise

**Disposition: CANDIDATE recorded for the next baseline revision; the
normative addition is a hand-back. The frozen register is not amended.**

The brief's premise — "the capability is real and tested, the specification is
absent" — is **half false**. Measured at `116b92cd`:

- `grep -in "some/ip-sd" docs/requirements/5.0.0/requirements.csv` returns no
  match: the literal token **SOME/IP-SD has 0 mentions**. Premise TRUE.
  Repo-wide the token appears exactly once, in
  `docs/upstream/oaif-2.0.0/bindings/catalog.json:185`.
- **But the specification is not absent.** `ZARC-CON-021` (requirements.csv
  line 235) specifies the capability in substance: "ZARC shall report versioned
  service instances, availability, subscription lifetime and restart behavior
  in selected SOME/IP discovery", with acceptance covering "service appearance,
  withdrawal, expiry, version mismatch and recovery without stale availability"
  — the SD protocol's offer/find/subscribe/expiry semantics. Its assessment
  record states "Discovery uses the selected SOME/IP SD parser" and
  dispositions it PARTIAL, with subscription lifetime, SD reboot/session
  identity, full service instances, an actual independent discovery peer and an
  approved production stack recorded as open.
- Tested, twice over: `tests/simulation/test_someip_discovery.py` is traced to
  `ZARC-CON-021` (a CANDIDATE_TEST_PATH row, one UNIT_SELECTOR row and one
  WORKFLOW_TEST_REF row in `requirements-to-tests.csv`), and
  `tests/test_b05_someip_discovery.py` exists — its docstring names ZARC-CON-021
  and it exercises the native discovery state candidate in
  `src/runtime/core/src/someip_service.c` through the B05 ctypes harness.
- `simulation/virtual-lab/verification/test_protocol_validation.py` does
  **not** evidence SD conformance: its own MODEL_SCOPE paragraph states it is a
  "behavioural-approximation, not protocol-conformant" suite kept under a
  historical name and "NOT a protocol conformance suite"; its SOME/IP section
  covers the stand-in models (`service_someip.py`, `someip_discovery.py`). The
  brief's citation of this file as SD evidence does not hold.
- `Fixture.fdepl` and `Fixture.fidl` exist at
  `src/runtime/core/bindings/commonapi/` (the brief's paths omitted the
  `src/runtime/core/` prefix).
- The selected binding configuration does **not** enable SD:
  `src/runtime/core/bindings/commonapi/vsomeip.json:29-31` carries
  `"service-discovery": {"enable": "false"}`.

What is genuinely absent, and therefore what the candidate records:

1. The literal protocol name "SOME/IP-SD" appears nowhere in the controlled
   register; the capability is specified descriptively under ZARC-CON-021
   without naming the protocol.
2. No requirement or profile selects an SD-enabled binding configuration; the
   only selected SOME/IP binding configuration in the tree disables service
   discovery.
3. The native SD state candidate's contract test (`test_b05_someip_discovery.py`)
   is untraced — and so is the whole B05 native family: all four
   `tests/test_b05_*.py` files, plus the shared `b05_native_harness.py`, return
   0 rows in `requirements-to-tests.csv` and appear nowhere in
   `candidate-implementation-links.json`. This is a systematic tracing gap
   outside this wave's mandate. NEXT ACTION: decide whether the B05 native
   track is bound per-obligation (as `ZARC-CON-023` already binds
   `src/runtime/core/tests/test_core.c`) or recorded as a work-package surface,
   and bind or record it deliberately either way.

CANDIDATE (hand-back): for the next baseline revision, an explicit SOME/IP-SD
protocol-level selection — naming the protocol in register terminology and/or
declaring an SD-enabled binding profile with protocol-conformance verification
— would close gaps 1 and 2. It is recorded here and **not** added to the frozen
register: the addition is a normative act whose consequence is a new baseline
revision. `ZARC-CON-021` remains the controlling specification for discovery
behaviour at this revision; nothing in this section re-dispositions it, and no
traceability row was rewritten.

## 5. D-16 — the nine listed requirements with no test path

Re-measured inside this decision block at the wave-3 base
`116b92cd7019691abf112a496a03a67c2269c885`, against
`docs/design/engineering-services/candidate-implementation-links.json` and
`docs/requirements/5.0.0/requirements.csv` plus `clauses.csv`.

**The brief's premise is false at this revision, in the direction of being
stale rather than wrong.** The brief lists nine obligations with no test
path. Four of the nine were already bound by the Wave 2 D-16 decomposition
(`ZARC-PL-014`, `ZARC-SAF-002`, `ZARC-STD-036`, `ZARC-STD-063` — each carries
a test path that genuinely exercises the obligation; the Wave 2 addendum
records the bindings and the census pins were re-measured then). The
obligation-level untraced population (no `test_paths`) measured **7** at the
base, not 9 and not 11: the brief's remaining five
(`ZARC-ADOPT-041`, `ZARC-ADOPT-045`, `ZARC-HOST-010`, `ZARC-STD-008`,
`ZARC-STD-062`) plus two clauses outside the brief's list
(`ZARC-ADOPT-041.1`, `ZARC-GOV-003.1`). The TR-05 requirement-only census
(`coverage.json` `test_path_gap`, denominator 382) measured 5 at the base
before this wave's binding and 4 after.

| Brief obligation | Measured status at wave-3 base | Wave-3 disposition |
| --- | --- | --- |
| ZARC-ADOPT-041 | source `docs/standards/terminology.json`; no test path | ADMITTED TEST-PATH GAP — recorded in the register scope (§5.2.1); no defensible test |
| ZARC-ADOPT-045 | no source, no test | ADMITTED GAP — Wave 2 record stands, re-confirmed (§5.2.2) |
| ZARC-HOST-010 | no source, no test recorded — but a native C surface exists | **DELIVERED** — bound to the real implementation and its proven contract tests (§5.1); a Wave 2 measurement-failure correction |
| ZARC-PL-014 | bound by Wave 2 | no action; re-measured |
| ZARC-SAF-002 | bound by Wave 2 | no action; re-measured |
| ZARC-STD-008 | no source, no test | ADMITTED GAP — Wave 2 record stands, re-confirmed (§5.2.3) |
| ZARC-STD-036 | bound by Wave 2 | no action; re-measured |
| ZARC-STD-062 | no source, no test | ADMITTED GAP — Wave 2 record stands, re-confirmed (§5.2.4) |
| ZARC-STD-063 | bound by Wave 2 | no action; re-measured |

### 5.1 ZARC-HOST-010 — delivered (correction of a Wave 2 measurement failure)

The Wave 2 `ADMITTED GAP` verdict on this record was a measurement failure.
The decomposition searched the Python platform modules
(`domain_lifecycle.py`, `intent_arbitration.py`, `physical_campaign.py`) and
recorded that zero `src/` and `tests/` files name the obligation. The native
C surface does:

- `src/runtime/core/include/zarc/host_services.h:58` names `ZARC-HOST-010`
  and declares the reviewed delegation surface (`struct zarc_delegation`,
  `zarc_delegation_table`, `zarc_delegation_grant`, `zarc_delegation_check`,
  `zarc_delegation_revoke`), with one-shot-per-(principal, capability)
  semantics, `ZARC_CONFLICT` on a repeat pair and terminal revocation.
- `src/runtime/core/src/broker_quota.c` implements `zarc_broker_delegate`
  with the one-shot grant rule.
- The header commits (`fcc99f8b`, `bb7c9028`) are ancestors of Wave 2's
  reviewed base `6b8cea80`, so the miss existed at Wave 2 time; it is not a
  later regression.

The bound tests are the obligation's contract tests over
principal-to-capability mapping, which the acceptance criterion names
("Independent review and contract tests verify principal-to-capability
mapping"):

- `src/runtime/core/tests/test_host_services.c::test_delegation` — grant
  refusal for principal 0 (`ZARC_INVALID`), denial for an unreviewed
  principal (`ZARC_DENIED`), `ZARC_OK` grant, `ZARC_CONFLICT` on a repeat
  pair, scoped check OK/DENIED, revoke-then-deny.
- `src/runtime/core/tests/test_broker_quota.c` — the broker delegate path.

Both were compiled and executed with the host C compiler
(`gcc -std=c11 -Wall -Wextra -Werror -pedantic`) inside this decision block,
with the binaries kept out of the tree (`build/w3proof/`, untracked):
`ZARC-HOST-SERVICES PASS` (exit 0) and `ZARC-BROKER-QUOTA PASS` (exit 0).
`tests/test_md_d1_runtime_hardening.py::DelegationRegrantTests` additionally
compiles and runs `test_host_services.c` inside the Python gate where a host
C compiler exists (`skipUnless`) and pins the MD-D1-08 re-grant guard
dispositions; it corroborates execution and is deliberately **not** bound on
this record.

Register conventions followed exactly:

- `unit_test_ids` stays absent — the bound tests are C contract tests with no
  Python unit selector, the convention `ZARC-CON-023` already uses for
  `src/runtime/core/tests/test_core.c` (62 records carry no such key).
- `workflow` stays `null`; a null workflow renders `-` in the mappings (the
  `ZARC-PL-014` precedent), and the C test paths flow in as
  `CANDIDATE_TEST_PATH` rows (the `test_core.c` precedent).
- `reviewed_base` stays `6b8cea80`: the six cited files are unchanged between
  that base and this revision (`git diff 6b8cea80..HEAD` over the six paths is
  empty), so SHA-256 pins were added for all six and the design-document pin
  retained. No review base was moved and no reviewer identity recorded.
- The edit was surgical, field-by-field on the raw text; the register was
  never JSON round-tripped (the `ZARC-TEC-001.1` duplicate-key defect,
  Wave 2 §1.1, is untouched — verified: exactly one raw occurrence remains).

Census movement, measured from the regenerated `coverage.json` and
`requirements-to-source.csv` / `requirements-to-tests.csv`:

| Measure | Base | After D-16 binding |
| --- | --- | --- |
| source_realization_traceability | 419/428 (97.9) | 420/428 (98.1) |
| test_path_traceability | 421/428 (98.4) | 422/428 (98.6) |
| test_path_gap (TR-05, denominator 382) | 5 | 4 |
| populated source_file, BASELINE_REQUIREMENT | 377 | 378 |
| populated test_file, BASELINE_REQUIREMENT | 377 | 378 |
| unit_selector_traceability | 324/382 | unchanged |
| unit_selector_gap | 58 | unchanged |
| row classes (REQUIREMENT/CLAUSE/CROSS_REPO, total) | 382/46/161 (589) | unchanged |

The mirroring invariants above each census in `tests/test_master_rtm.py` are
untouched, the `len(flagged) == 0` assertion is untouched, and the unit
selector pins are untouched. The census pins that moved were updated with
dated comments naming this decision. New mapping rows: four
`CANDIDATE_SOURCE` and two `CANDIDATE_TEST_PATH` rows for `ZARC-HOST-010`,
nothing else.

What this binding does **not** assert: the assessment disposition remains
`NOT_DEMONSTRATED`; re-reviewing it against the now-cited surface is an open
next action, not a claim made here. Independent review, physical principal
authentication and a production broker stack remain `NOT_VERIFIABLE` from
source. The obligation's `retired_workflow`
(`.github/workflows/verify-renode-host.yml`) stays retired.

### 5.2 The six re-confirmed gaps — recorded, not manufactured

For each, a test was looked for and either found defensible (none was, beyond
`ZARC-HOST-010` in §5.1) or the absence recorded. No test path was
manufactured: a pointer that does not genuinely exercise the obligation would
be a false traceability row, which the master RTM exists to prevent.

1. **ZARC-ADOPT-041** (requirement) and **ZARC-ADOPT-041.1** (clause).
   Acceptance: a reviewed Chinese and Korean glossary and quickstart preserve
   technical meaning; an independent bilingual review finds consistent
   requirement IDs, normative force and units across selected translations.
   Measured: no translation artifact, localized quickstart or
   translation-process record exists in the tree. The only terminology test
   surface, `tests/test_terminology_inventory.py`, exercises the inventory
   **checker** — scan binding to the committed tree, digest pinning,
   unresolved dispositions, register-archive handling — not the acceptance
   limb; binding it would manufacture a test path that does not exercise the
   obligation. The requirement's register scope now records the test-path
   gap explicitly (Wave 3 edit, this commit) with a NEXT ACTION: bind a test
   once a reviewed translation artifact exists to exercise, otherwise the
   acceptance case remains independent human review with no in-tree test. The
   clause keeps its Wave 2 `ADMITTED GAP` record unchanged.
2. **ZARC-ADOPT-045**. Acceptance: independent reproduction verifies at least
   50 configured representative signal contracts across published reference
   kits, enumerating physically exercised versus simulated channels
   separately. Measured: zero `reference_kit` surface in `tests/` or `src/`;
   no kit artifact exists to reproduce. Wave 2 `ADMITTED GAP` record stands;
   re-confirmed, no register change.
3. **ZARC-STD-008**. Acceptance: the package identifies the eligible route,
   sponsor, scope overlap, governance and IP records, test results and
   support; register submission and acceptance separately. Measured: the only
   `submission` surface in the tree is
   `src/engineering/platform/inference_benchmark_evidence.py`'s MLPerf
   workload field `submission_rules_met` — a benchmark evidence boolean, not
   a standards-organization submission package. Independent review is the
   acceptance act. Wave 2 `ADMITTED GAP` record stands; re-confirmed.
4. **ZARC-STD-062**. Acceptance: publish consented commitments or verifiable
   deployments and identify coverage gaps; a roadmap mention or company logo
   is insufficient. Measured: the only `consent` surfaces are
   `tests/studio_integration_gate.py` (approval-record consent, status stays
   PENDING) and `src/engineering/tooling/pipeline/verify_freeze_readiness.py`
   ("each revision authorizes its own signers; a historic file is not
   consent") — freeze governance, not adoption commitments from distinct OEM,
   supplier and tooling participants. Wave 2 `ADMITTED GAP` record stands;
   re-confirmed.
5. **ZARC-GOV-003.1** (clause; its requirement `ZARC-GOV-003` is traced).
   Acceptance: a qualified reviewer distinguishes an enacted requirement,
   guidance, draft and scoped pilot for two contrasting deployment cases over
   an extensible, dated jurisdiction **and vehicle-category** applicability
   register. Measured: `src/engineering/platform/compliance_kits.py` files
   obligation categories (privacy, export control, homologation,
   localization) — not vehicle categories — and
   `src/engineering/services/data_subject_inventory.py` models data subjects
   and jurisdictions. Neither is the required register; the acceptance act is
   a qualified human review. Wave 2 `ADMITTED GAP` record stands;
   re-confirmed.
6. **Census observation outside D-16's scope**: `ZARC-ADOPT-032` carries a
   test path but no source path (Automotive SPICE-aligned work products; the
   acceptance is an independent process gap assessment). It is a source-side
   gap, not a test-path gap, and is not actioned here; recorded so the census
   is not silently reinterpreted later.

## 6. Gates for this decision block (verbatim)

Commands run inside the worktree at the D-16 state:

- `PYTHONPATH=src python -m engineering evidence master-rtm` → exit 0,
  `WROTE:` lines for `requirements-to-source.csv`, `requirements-to-tests.csv`,
  `coverage.json`, `master-rtm.csv`, `traceability-metrics.md` and
  `manifest.json`.
- `PYTHONPATH=src python -m engineering evidence master-rtm --check` → exit 0,
  `CURRENT: 10 master traceability artifacts match the registers`.
- `PYTHONPATH=src python -m engineering evidence gap-analysis` → exit 0,
  `WROTE: docs\verification\requirements-gap-analysis.md`.
- `PYTHONPATH=src python -m engineering evidence gap-analysis --check` → exit 0,
  `CURRENT: docs\verification\requirements-gap-analysis.md matches the registers`.
- `PYTHONPATH=src python -m unittest tests.test_master_rtm` →
  `Ran 40 tests in 20.283s` / `OK` (exit 0).
- `PYTHONPATH=src python -m unittest tests.test_gap_analysis_report` →
  `Ran 8 tests in 0.613s` / `OK` (exit 0).
- `PYTHONPATH=src python -m engineering.tooling.verification.generate_test_command_map --check`
  → exit 0, `test-command-map current: 626 suites, 52 discovery rules`. No new
  test file was added, so no map regeneration was required; the check confirms
  it stayed current.
- Native contract tests for the binding (compiled with the host C compiler,
  binaries under untracked `build/w3proof/`): `ZARC-HOST-SERVICES PASS` and
  `ZARC-BROKER-QUOTA PASS`, both exit 0.
- `PYTHONPATH=src python -m engineering.tooling.governance.review_register --check`
  → exit 1 at this state, with findings `TRACKED_PATH_WITHOUT_ROW` (the Wave 3
  record file) and `RECORDED_DIGEST_STALE`
  (`docs/governance/oaif-200-cross-repo-inventory-2026-12-19.json`). Both are
  cured by the final register re-publish, which is the last commit of this
  wave (§7).

## 7. Pre-existing reds, proven before this wave touched anything

Two gates were already red at the base `116b92cd`, independent of any Wave 3
change. Both were re-proven verbatim inside this decision block:

1. **`review_register --check` — `RECORDED_DIGEST_STALE`** for
   `docs/governance/oaif-200-cross-repo-inventory-2026-12-19.json`. The
   register's declared revision is
   `21fcedd650316e87d8dd80ed8bfea8cf3470b282` (`docs(traceability):
   decompose the fallback bucket and bind real tests`, Wave 2), and the base
   commit `116b92cd` itself (`gov(register): re-derive the OAIF 2.0.0
   cross-repo inventory after the traceability wave`) changed that file after
   the declared revision. Zero Wave 3 commits touch the file
   (`git log 116b92cd..HEAD -- <file>` is empty). The final `gov(register)`
   re-publish of this wave re-derives the register at the new tip and cures
   it.
2. **`gap-analysis --check` — `STALE`**. Proven at the pre-D-16 tip
   `88fce073` (whose commits touch only the Wave 3 governance record, never a
   gap-analysis input):
   `STALE: docs\verification\requirements-gap-analysis.md does not match the
   registers; run python -m engineering evidence gap-analysis` (exit 1).
   D-16 edits the gap analysis's own input (the links register), so the
   legitimate regeneration in §6 also cures the drift. This is disclosed as a
   side effect of an input change, not a separate hand-fix: the committed
   stale report's input digest `sha256:6c61b685…` predates the registers it
   claims to summarise, and the regenerated report matches them.

No pre-existing red was weakened, skipped or silenced. The `review_register`
red persists until the wave's final commit, by design, because the re-publish
must be last.

## 8. What this wave did not do

- It did not enable DLT (§1), add XCP tests (§2 premise was false), add
  requirements to the frozen register (§3, §4 hand-backs), or write any test
  that does not genuinely exercise its obligation (§5.2).
- It did not re-review any assessment disposition; `NOT_DEMONSTRATED` and
  `NOT_VERIFIABLE` states stand unless §5.1 explicitly narrows one.
- It did not bind the B05 native test family (§4 next action), the orphan
  `tests/engineering_services/test_engineering_client_access.py` suite (§2
  next action), or the `ZARC-ADOPT-032` source-side gap (§5.2.6).
- It did not touch `docs/requirements/5.0.0/approval.json`
  (`status: PENDING`, `signer: null`, `selected_scope: null`), the §30
  baseline state, or any human identity record. No `reviewer`, `review_date`,
  `approver` or `signer` value appears anywhere in this wave's changes.
- It did not merge, push to `main` or `pre-main`, or force-push. Only the
  feature branch `wave3/queued-dispositions` is pushed, as a safety net.