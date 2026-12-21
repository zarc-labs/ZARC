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