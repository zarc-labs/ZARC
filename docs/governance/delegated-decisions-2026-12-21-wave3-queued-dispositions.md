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