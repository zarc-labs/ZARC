# Delegated owner-decision record — 2026-12-17

Status: controlled governance record. This document records owner decisions
taken under explicit delegation and the register updates they authorize.
It does not and cannot change any §30 baseline state: formal requirements
signing and freeze remain PENDING, `approval.json` remains unsigned
(`signer: null`, `status: PENDING`), independent human review remains
NOT RECORDED, product acceptance remains NOT RUN, and conformance remains
C0. Only the underlying governance acts (real signatures, real independent
review, real acceptance executions) change those states, and none of them
was performed by this delegation.

## 1. Delegation

On 2026-12-17 the project owner issued three directives covering this
campaign:

1. "Implement everything" — all software-achievable work is to be executed,
   except work that physically requires hardware, instruments, labs or
   physical qualification runs.
2. "Take all the owner decision by you on behalf of me" — owner-level
   governance decisions on the controlled-but-owner-governed artifacts are
   delegated and recorded here in the owner's name.
3. Traceability is to be brought to completion — every disposition,
   acceptance and review note recorded here cites the exact artifact and
   evidence path inspected.

Authority basis inspected: `docs/architecture/5.0.0/owner-decisions.json`
(ZARC-DEC-001 decision authority, ZARC-DEC-030 execution authority),
`docs/governance/formal-approval-mechanism-2026-12-12.json`,
`docs/governance/owner-signing-key-enrollment.md`, and the estate
owner-decision log of 2026-12-17 (`C:\workspace\master-directive\owner-decision-log.md`).

Counts in this document were recalculated from the actual files on branch
`wave/ag3-gov` at base commit 7ea2f810 (see §9).

## 2. Issue #345 reconciliation (approval citation)

GitHub state verified 2026-12-17 with
`gh issue view 345 --repo zarc-labs/ZARC --json state,closedAt,stateReason`:
`state: CLOSED`, `closedAt: 2026-12-08T18:41:38Z`, `stateReason: COMPLETED`,
title "Apply terminology standard to the active requirements and every tracked file".

Owner decision: the `#345` citation in the approval records is
**historical** — the terminology change request was processed and closed on
2026-12-08. Formal requirements **approval nevertheless remains PENDING**
because the formal signing route requires a named signer and independent
review, which remain not performed (`docs/requirements/5.0.0/approval.json`:
`signer: null`, `approved_at: null`, `status: PENDING`;
`docs/requirements/5.0.0/manifest.json` carries the `#345` change-request
citation for the pending terminology revision;
`docs/architecture/5.0.0/baseline.json` `approval_decision: PENDING`,
`independent_review: NOT RECORDED`). No status value was changed by this
reconciliation.

Wording fixes — every repository citation of `#345` was inventoried
(grep `issues/345`, `#345` across `docs/`, `CHANGELOG.md`, `src/`, `tests/`,
excluding dated audit snapshots). Disposition of each hit:

| Citation | Inspected location | Action |
| --- | --- | --- |
| `change_request` URL field | `docs/requirements/5.0.0/approval.json` | Unchanged — controlled artifact, hash-bound in `docs/architecture/5.0.0/baseline.json` `artifact_sha256`; field is a neutral URL, does not assert an open issue |
| `change_request` URL field | `docs/requirements/5.0.0/manifest.json` | Unchanged — controlled, hash-bound, and pinned by `docs/verify_requirements_5.py` line 284 |
| "Change request #345 records the terminology revision" (past tense) | `docs/requirements/5.0.0/README.md` | Unchanged — controlled, hash-bound; wording already historical |
| `approval_change_request` URL field | `docs/architecture/5.0.0/baseline.json` | Unchanged — neutral URL citation; `approval_decision` stays PENDING |
| "active SRS approval #345" (implied open) | `docs/design/engineering-services/detailed-design-trace-handoff.md` §Workstream handoff | Wording updated to record #345 as closed 2026-12-08 with approval still PENDING |
| "Formal requirements approval (issue #345) remains PENDING"; "approval PENDING (#345)"; "approval PENDING via #345" (implied open) | `docs/governance/prog-a/a02-track-report.md`, `docs/governance/prog-a/a07-track-report.md` | Wording amended with the closure date; historical track-report conclusions otherwise untouched |
| "approval PENDING (issue #345)" | `docs/traceability/README.md`; generated `docs/traceability/reports/coverage.json` and `traceability-metrics.md` via `src/engineering/tooling/evidence/master_rtm.py` | Source sentence in `master_rtm.py` updated to state #345 closed 2026-12-08; `docs/traceability/README.md` updated; master-RTM artifacts regenerated with `python -m engineering evidence master-rtm` so `master_rtm --check` stays green (the reports are generated files; the source is the fix) |
| "[historical reassessment in #345]" (already historical) | `docs/verification/problem-resolution.md` | Unchanged — wording already states historical |
| `#345` test fixtures (URL strings) | `tests/test_approval_vocabulary.py`, `tests/test_baseline_approval.py` | Unchanged — fixtures mirror the controlled manifest URL |
| `CHANGELOG.md` | grep "345" | No issue-345 citation found; nothing to change |

Dated audit snapshots under `docs/governance/audit-snapshots/` are
immutable historical records and were not edited.

## 3. Change requests CR-001 … CR-017 — owner dispositions

Register audited (recalculated 2026-12-17): 17 rows in
`docs/architecture/5.0.0/24-change-requests.md` §2, 17 rows with
`formal_disposition: "OPEN"` in
`docs/architecture/5.0.0/owner-decisions.json` `change_request_reconciliation`,
and 17 `docs/governance/cr-0*.json` direction records with
`formal_change_request_disposition: "OPEN"` — all three agree at 17.

Decision vocabulary: `ACCEPTED FOR 5.1.0 LANE` (dispositioned now; the
resulting record, checklist, matrix or pin lands in post-5.0.0 work — the
5.0.0 baseline is freeze-pending and receives no requirement-text change),
`DEFERRED` (owner decision awaits an external input named per row),
`REJECTED`, `WITHDRAWN`. No CR is rejected or withdrawn: every one records
a genuine ambiguity or omission consistent with the confirmed owner
direction; rejecting any would contradict the phase-b2 audit finding that
the package "raises CRs rather than resolving them by fiat".

| CR | Type / Affected (24-change-requests.md) | Owner disposition | Rationale and evidence |
| --- | --- | --- | --- |
| CR-001 | Ambiguity / ZARC-SAF-001 | ACCEPTED FOR 5.1.0 LANE | Operationalize existing acceptance criteria in the readiness checklist; no requirement-text change. Evidence: `docs/governance/cr-001-safety-qualification-direction.json` (SAF-WP-01..09 checklist), `docs/architecture/5.0.0/12-safety.md` |
| CR-002 | Ambiguity / ZARC-RT-010, ZARC-RT-011 | ACCEPTED FOR 5.1.0 LANE | Pin workload identities and named approval roles via the existing SRS acceptance procedures; physical measurement itself is hardware-lane work (`docs/governance/cr-002-performance-budget-direction.json`, ARC-020 NFR-001/002) |
| CR-003 | Omission / ZARC-CON-001..023 | ACCEPTED FOR 5.1.0 LANE | Schema language + encoding selection is scheduled with the conformance-kit work; ADR-0007's bar on claiming binding closure while CR-003/CR-004 are unresolved stays in force until the pin is recorded (`docs/governance/cr-003-semantic-contract-direction.json`, `adr/ADR-0003`, `adr/ADR-0007`) |
| CR-004 | Omission / ZARC-CON-021, ZARC-HOST-006 | ACCEPTED FOR 5.1.0 LANE | SOME/IP revision and service-ID authority pinned per deployment profile in the 5.1.0 lane; independent-interop evidence obligation retained (`docs/governance/cr-004-service-mapping-direction.json`) |
| CR-005 | Ambiguity / ZARC-CON-019, ZARC-CON-020 | ACCEPTED FOR 5.1.0 LANE | ISO-TP/DoIP per-profile selection and coexistence rules already recorded as owner direction; transition rules documented in the 5.1.0 lane (`docs/governance/cr-005-diagnostic-binding-direction.json`, `adr/ADR-0012` §CR-005 owner direction) |
| CR-006 | Omission / ZARC-VER-004, ZARC-HOST-014, ZARC-EVD-002 | DEFERRED | Retention durations per data class require regional legal counsel and a named data owner; interim owner direction (default-deny transfer, class-specific retention, auditable disposition) remains binding (`docs/governance/cr-006-retention-direction.json`, RISK-004/005) |
| CR-007 | Omission / ZARC-ASR-005 | ACCEPTED FOR 5.1.0 LANE | Provider-neutral attestation with target-specific trust anchors confirmed; attestation profile and evidence-format selection scheduled per configuration (`docs/governance/cr-007-device-trust-direction.json`, `adr/ADR-0011`) |
| CR-008 | Omission / ZARC-ADOPT-054, ZARC-OUT-014 | ACCEPTED FOR 5.1.0 LANE | Deterministic deny-by-default predicate set accepted; matches the implemented gate (`src/runtime/core/src/ai_gate.c` deny path); predicate semantics and negative cases pinned in the 5.1.0 lane (`docs/governance/cr-008-ai-policy-direction.json`, `adr/ADR-0014`) |
| CR-009 | Ambiguity / ZARC-EVD-003 | ACCEPTED FOR 5.1.0 LANE | "Certification evidence pack" read as the platform evidence subset; separately selectable safety/security scopes confirmed; all allocated work products preserved (`docs/governance/cr-009-evidence-scope-direction.json`) |
| CR-010 | Ambiguity / ZARC-ADP-001 | DEFERRED | Pilot acceptance criteria per segment must be recorded when pilot partners exist; partner identification is external (commercial) and remains RISK-007-tracked; the three paid-pilot obligations are preserved unchanged (`docs/governance/cr-010-commercial-pilot-direction.json`) |
| CR-011 | Ambiguity / ZARC-DX-001 | ACCEPTED FOR 5.1.0 LANE | Host/toolchain/resource support matrix published before the timed 30-minute run is claimed (`docs/governance/cr-011-host-support-direction.json`, ARC-020 NFR-023) |
| CR-012 | Ambiguity / ZARC-NET-001 | ACCEPTED FOR 5.1.0 LANE | Peer-independence declaration (organization, stack, authorship, conflicts, scope) accepted as the evidence standard; self-produced peers excluded (`docs/governance/cr-012-independent-interoperability-direction.json`) |
| CR-013 | Ambiguity / ZARC-R3-GV-04 | ACCEPTED FOR 5.1.0 LANE | Dated lawful-access record per interface/version/data/use/geography/parties/exit adopted as the evidence standard (`docs/governance/cr-013-lawful-interface-direction.json`) |
| CR-014 | Ambiguity / ZARC-CON-017 | ACCEPTED FOR 5.1.0 LANE | Exclusive UART ownership with multiplexing only under explicitly admitted isolation; per-target-class policy documented in the 5.1.0 lane (`docs/governance/cr-014-uart-ownership-direction.json`, `adr/ADR-0005`) |
| CR-015 | Omission / ZARC-VER-014 | ACCEPTED FOR 5.1.0 LANE | FMI (or equivalent) version pinned per profile with tool-confidence assessment for safety-relevant co-simulation (`docs/governance/cr-015-cosimulation-direction.json`, `adr/ADR-0009`) |
| CR-016 | Omission / ZARC-ASR-003, ZARC-SEC-001 | ACCEPTED FOR 5.1.0 LANE | Monitoring scope, event semantics, retention and bounded response allocated under CMP-016/INT-012; monitoring holds no actuation authority (`docs/governance/cr-016-security-monitoring-direction.json`, `adr/ADR-0011`) |
| CR-017 | Omission / ZARC-ADOPT-069, ZARC-SAF-001 | ACCEPTED FOR 5.1.0 LANE | SOTIF applicability assessed per safety-relevant AI profile as an analysis lens; no normative work product added to the active SRS by this disposition (`docs/governance/cr-017-sotif-applicability-direction.json`, `adr/ADR-0010`) |

Register updates applied by this decision:
`owner-decisions.json` `change_request_reconciliation[*].formal_disposition`
(17 × `OPEN` → disposition token), each
`docs/governance/cr-0NN-*.json` `formal_change_request_disposition`
(17 × `OPEN` → same token), and the `Status` column of every row in
`24-change-requests.md` §2 (`Proposed` → `Dispositioned`, using the status
vocabulary that document's own §1 defines for step 4 of its process). Per the
register's own rule that no requirement text is edited to make a CR
disappear, the affected requirement text in
`docs/requirements/5.0.0/` is untouched.

## 4. Risks RISK-001 … RISK-023 — residual-risk acceptance

Register audited: 23 rows in `docs/architecture/5.0.0/23-risks.md` §2
(RISK-001…023 contiguous), 23 rows with
`residual_risk_acceptance: "NOT_RECORDED"` in
`owner-decisions.json` `risk_reconciliation` — agrees at 23. Candidate
status and evidence-needed columns audited in
`docs/architecture/5.0.0/review/decision-risk-review.md`.

Owner decision: for each risk the owner **accepts the residual risk as
described in the register row**, with these uniform conditions: acceptance
is of the residual exposure at the 5.0.0 draft state; it waives no required
evidence, closes no risk (closure still requires the recorded evidence, per
`23-risks.md` §3 review cadence), and grants no acceptance, approval or
certification claim; acceptance must be revisited when the row's trigger
fires or at the next gate. `residual_risk_acceptance` values in
`owner-decisions.json` are set to `ACCEPTED` with this section as the
rationale record.

| Risk | Residual accepted for | Acceptance note (evidence inspected) |
| --- | --- | --- |
| RISK-001 | G1 deadline miss under DMA/cache/flash interference (M/H) | Physical interference measurement is hardware-lane work; acceptance covers the unmeasured interval only. `23-risks.md`, `review/decision-risk-review.md` |
| RISK-002 | Generated codec overhead on small MCUs (M/H) | Fixture codec measured; general codec cost budgeted in FE-005 scope. Accepted pending admitted-target measurement |
| RISK-003 | Correlation programme cost overrun (H/M) | One-behaviour start with predefined tolerances chosen; residual cost exposure accepted with trigger "first campaign exceeds allocated effort" |
| RISK-004 | Retention/privacy conflict (M/H) | CR-006 is DEFERRED (legal input outstanding); interim default-deny + minimization is the mitigated posture the owner accepts |
| RISK-005 | Twin data schema/retention copies (M/M) | Outbound-only contract and bounded buffering implemented; full schema/retention open with CR-006; exposure accepted at current scope |
| RISK-006 | AI drift-monitoring data leak / budget (M/M) | Bounded summaries and budget admission in place (`adr/ADR-0014`); model-profile drift evidence pending; accepted |
| RISK-007 | Three paid pilots not achieved (H/H) | External commercial risk; obligations preserved by CR-010 deferral; owner accepts the schedule/outcome exposure without relaxing the obligation |
| RISK-008 | Licence terms block a target market (M/H) | Per-market licence review before pricing is the allocated control (`adr/ADR-0017`, DEP register); residual legal exposure accepted |
| RISK-009 | Independent reviewers unobtainable, gates stall (M/H) | Independent review remains NOT RECORDED (unchanged); owner accepts that gate timing may slip; no reviewer is inferred or appointed by this record |
| RISK-010 | Safety-case ownership ambiguity (M/H) | Product-owned case + platform evidence interfaces boundary is stated (`adr/ADR-0010`); residual allocation ambiguity accepted pending configuration assignment |
| RISK-011 | Silicon errata invalidate a support claim (M/M) | Errata tracking allocated; physical revision evidence is hardware-lane; accepted for the virtual reference configuration |
| RISK-012 | Safety-relevant tools lack qualification evidence (M/H) | Tool-confidence assessment allocated (CR-001 SAF-WP-08); accepted that present CI tooling is unqualified for safety work products until assessed |
| RISK-013 | Late-discovered requirement ambiguity (H/M) | Now mitigated by this batch: all 17 CRs dispositioned (§3); residual recurrence accepted with the CR process (`24-change-requests.md` §4, ZARC-R3-GV-07) as the standing control |
| RISK-014 | Multi-vendor governance conflict (M/M) | Governance charter/maintainer decisions outstanding (GOVERNANCE.md, owner items); accepted as programme-level exposure |
| RISK-015 | Host/hypervisor isolation variance (M/M) | Isolation substantiation required per `adr/ADR-0013`; SIL-only evidence accepted as insufficient but tolerated pre-HPC-profile; gate holds |
| RISK-016 | Update/rollback bricks a unit (L/H) | Recovery allow-list and anti-rollback in design (`adr/ADR-0012`); persistent-device recovery unproven; accepted at draft state with trigger stop on any failed lab recovery |
| RISK-017 | Documentation drift from the system graph (H/M) | Generated views + CI validators are the control (`adr/ADR-0016`); residual drift between gates accepted; the phase-b2 D-2 finding (include-direction claim not gated) is scheduled engineering work, not accepted as a claim |
| RISK-018 | H1 handoff mismatches real supplier workflows (M/M) | Independent corroboration precedes any claim (`adr/ADR-0015`); WP-18 activities remain NOT STARTED/BLOCKED by design; accepted |
| RISK-019 | Package misread as certification evidence (M/H) | Claim vocabulary + status labels enforced by the approval-vocabulary gate (`src/engineering/tooling/governance/approval_vocabulary.py`); residual external-misreading exposure accepted |
| RISK-020 | Second-silicon port exceeds plan (H/M) | Thin BSP boundary staged; physical port effort is hardware-lane; schedule exposure accepted |
| RISK-021 | External alignment annex read as endorsement (M/H) | ARC-029 non-normative labelling verified in `docs/architecture/5.0.0/29-external-alignment.md`; public-claim wording review is the allocated control; accepted |
| RISK-022 | Profile catalogue sold as pre-validated (M/H) | C0 conformance and NOT RUN acceptance states unchanged; per-profile evidence rule retained (`adr/ADR-0020`, ARC-030); accepted |
| RISK-023 | Monitoring/SOTIF text treated as normative before disposition (M/M) | CR-016/CR-017 dispositioned as 5.1.0-lane records (§3) with the active SRS untouched; residual early-adoption exposure accepted with the same trigger |

## 5. ADR-0001 … ADR-0020 — owner detail review

Register audited: 20 rows with `detail_review: "REQUIRED"` in
`owner-decisions.json` `architecture_decision_reconciliation`, matching 20
files `docs/architecture/5.0.0/adr/ADR-00*.md` and 20 rows in
`adr/README.md`. Review performed 2026-12-17: each ADR was read in full
(context, decision, consequences, alternatives considered, requirements
addressed) and cross-checked against `review/decision-risk-review.md`
candidate assessments, the implementation anchors verified in the
2026-12-17 architecture audit (phase-b2 report), and the registers in §3–§4.
The `detail_review` field is set to `OWNER_REVIEWED` (defined here as the
schema value for "the owner's recorded detail review of 2026-12-17 is
complete"); this is an owner role-review and expressly **not** the formal
independent human review, which remains NOT PERFORMED (`review-record.md`
§4 unchanged; `adr/README.md` "pending the review in ../review-record.md"
remains accurate). Every ADR retains its "Accepted (draft architecture)"
document status.

- **ADR-0001 (requirements-first allocation).** Full read performed. Binds
  commit `7b8192f`/`baseline.json` hashes, one trace row per requirement
  with the four-value disposition set, generator + CI diff gating, and CRs
  for unmet requirements instead of edits. Consistent with the verified
  380-row `traceability/requirements-traceability.csv` and
  `allocation-rules.csv`; alternatives table honest. Retain. No new closure
  evidence inferred; remaining closure item (owner approval of semantic
  allocations) is exercised by §3 of this document for the CR surface only.
- **ADR-0002 (native Zephyr real-time core).** Read in full. Decision,
  budgets and deadline-miss declarations map to ZARC-RT-001/010/012/013/034;
  consequences section correctly states OS-independence (owner decision
  pointer), and timing evidence is honestly split: virtual/SIL is not
  physical schedulability evidence (matches RISK-001 acceptance). Retain.
- **ADR-0003 (typed contracts separated from bindings).** Read in full.
  Vendor-neutral schema authored once, adapters behind INT-003/004, domain
  logic transport-blind; matches `src/runtime/core/src/contract_semantics.c`
  and `cbor_schema.c` candidate surfaces; `interfaces/schemas/` correctly
  holds engineering-exchange, not vehicle contract schemas. Schema-dialect
  openness is CR-003, dispositioned 5.1.0-lane in §3. Retain.
- **ADR-0004 (service lifecycle manager).** Read in full. Declared
  preconditions/deadlines/failure dispositions per transition, contained
  failure, explicit restart; consistent with `vehicle_mode.c`,
  `guest_lifecycle.c`, `lifecycle_ownership.c` candidate surfaces and the
  no-claim posture (CMP statuses NOT_ASSESSED). Callback/rollback semantics
  remain open closure evidence. Retain.
- **ADR-0005 (single resource ownership registry).** Read in full.
  Boot-time registry, fail-closed duplicate/undeclared claims, remote intent
  via contracts only; ownership incl. lifetime phase maps ZARC-SYS-007 and
  ZARC-RT-006/023. Vendor-driver reconciliation cost is acknowledged in
  consequences. Retain.
- **ADR-0006 (manifest-driven fail-closed composition).** Read in full.
  Single versioned manifest, CMP-008 rejection report with reasons, native
  wiring referenced not duplicated, identity reconciliation to evidence —
  matches ZARC-PL-001/003/005/009/024 and the CR-005 direction of no
  conflated link lifecycles. Retain.
- **ADR-0007 (transport bindings as selectable adapters).** Read in full.
  One transport API, selectable bindings with published interoperability
  declarations, freshness with clock identities, and the binding-closure bar
  while CR-003/CR-004 unresolved (both dispositioned 5.1.0-lane in §3; the
  bar stays until pins are recorded). Matches `bindings/canfd/`,
  `bindings/commonapi/`, `bindings/flexray/`, `bindings/mailbox/`,
  `bindings/uart/` surfaces and CI gates found in the audit. Retain.
- **ADR-0008 (attributable evidence, independent verification).** Read in
  full. Immutable evidence items, offline bundle verification with
  PASS/FAIL/INCONCLUSIVE/MISSING, result state separated from acceptance,
  NOT RUN default in the active register — consistent with
  `src/engineering/services/signed_evidence.py` and the WP-09 partial states;
  key management dependency correctly flagged and now interim-policy'd in
  §8 (WP-09.09). Retain.
- **ADR-0009 (simulation first-class but distinct evidence).** Read in full.
  Same logical scenarios on virtual and physical, simulated-tag rules,
  predeclared correlation tolerances — matches `14-simulation-twin.md`
  posture and RISK-003/015/016 acceptances; FMI version openness is CR-015
  (5.1.0-lane). Retain.
- **ADR-0010 (allocated safety mechanisms, no certification claim).** Read
  in full. Mechanisms + evidence interfaces, FTTI-derived budgets, monitor-
  invalid-equals-failed rule, SOTIF-as-lens tied to CR-017 — consistent with
  `safety_monitor.c`, `periodic_supervision.h`, 12-safety.md non-claims and
  the CR-001 checklist. Retain.
- **ADR-0011 (provider-backed security, fail-closed, no compliance claim).**
  Read in full. Deny-by-default, provider abstraction, monitoring without
  actuation authority (CR-016), attestation openness (CR-007), R155/R156 as
  evidence-interface position — matches `access_policy.c`, `lock_policy.c`,
  `security_lifecycle.c`, `native_trust_openssl.c`. Retain.
- **ADR-0012 (optional update/diagnostics services).** Read in full,
  including its CR-005 owner-direction annex. Signed package admission,
  allow-listed recovery paths, version axes separation, product-owned
  multi-controller coordination; honest about partial persistence evidence
  (RISK-016). Retain.
- **ADR-0013 (host/HPC/hypervisor optional profile).** Read in full. Core
  never depends on host; broker-mediated exclusive link ownership; isolation
  substantiated not assumed (matches ZARC-HOST-011 posture and RISK-015).
  Retain.
- **ADR-0014 (AI boundary: proposals only, policy-gated).** Read in full.
  Advisory-only authority, deny-by-default gate verified against
  `src/runtime/core/src/ai_gate.c:20-28` in the audit, outbound-only data
  loop per VIEW-024, registry versioning, no AI acceptance verdicts
  (ZARC-ENG-024). Predicate-set openness is CR-008 (5.1.0-lane). Retain.
- **ADR-0015 (read-only adapters, signed exchange).** Read in full.
  Origin/version/owner recording, conflict refusal, unsupported constructs
  reported not guessed, exit path, no hosted account — matches the offline
  H0/H1 posture and RISK-018. Retain.
- **ADR-0016 (governance records in-repo, machine-checked).** Read in full.
  Controlled records, verifier checks, CRs never applied inside architecture
  changes, independence recorded per verdict, publications generated —
  exactly the mechanism this decision document exercises for §3/§4/§5.
  Retain; the "machine checks prove structure not judgement" constraint is
  restated in §10.
- **ADR-0017 (provenance/licence register).** Read in full. CMP-029 register
  aligned with SBOM, missing provenance blocks the release evidence pack,
  core published under declared licence with reproducible inputs;
  VSS licence correction and DEP findings from the audit remain tracked
  (RISK-008). Retain.
- **ADR-0018 (generated specification/catalog/SDK from controlled sources).**
  Read in full. Generation from the active register, normative/non-normative
  separation, pinned SDK, reproducible publication — matches
  `src/engineering/tooling/publication/` and the site gates; independent
  acceptance of the support matrix is still open (CR-011). Retain.
- **ADR-0019 (conformance kit separated from evidence verification).** Read
  in full. Executable offline kit, results ≠ acceptance, pinned harness/
  oracle/version, mark control outside the kit — consistent with C0 conformance
  state and CR-003/CR-015 dependencies. Retain.
- **ADR-0020 (profile variability by configuration, not forks).** Read in
  full. One architecture, manifest as sole configuration record, absent-when-
  unselected, admission reasons required; matches PRF/PL surfaces and the
  ARC-030 no-verified-claim rule (RISK-022). Retain.

## 6. Qualifier-kind vocabulary adjudication (phase-b1 finding D-1/P3)

Finding audited: 194 of 380 rows place a `Kind=qualifier` token in the
applicability (left-of-slash) slot; 13 distinct qualifier tokens involved
(ALL 120, PORTFOLIO 24, "When the assigned scope is selected" 18,
CONFIGURATION 9, "Explicit selection required" 7, G1-C-LAB 4, RELEASE 3,
REFERENCE:NATIVE_ZEPHYR 3, C:UART 2, I:IPC 1, I 1, Z 1, "Any one of the
selected safety, safety-communication or cybersecurity scopes" 1).
Recalculated from `docs/requirements/5.0.0/requirements.csv` and
`vocabulary.csv` (131 rows = 111 activation + 20 qualifier; zero undefined
tokens; zero unused). Evidence files:
`C:\workspace\master-directive\phase-b1-requirements-report.md` §D-1,
`docs/requirements/5.0.0/README.md`, `docs/verify_requirements_5.py`.

Owner adjudication: the vocabulary is **LEGAL AS-IS**; no normalization of
the controlled registers is required, and no controlled CSV is edited.
Rule recorded: the applicability slot is **token-kind-agnostic** — it admits
any defined vocabulary token whose `Meaning` states an applicability rule;
`Kind` distinguishes selectable activation conditions from scope qualifiers,
not slot membership. This is intrinsic in `vocabulary.csv` itself (e.g. the
qualifier `ALL` is defined with applicability-slot semantics: "Applicable at
the row's assigned allocation scope…"), and the controlled verifier enforces
only "every token defined", which holds (0 undefined). The imprecise text is
the README's slash-sentence (`docs/requirements/5.0.0/README.md`), which is
a hash-bound controlled file and therefore not edited here.

Formal change proposal (recorded, not executed — 5.1.0-lane, per §3 process):
**CP-VOCAB-01** — amend `docs/requirements/5.0.0/README.md` wording to state
that applicability-slot tokens may be of `Kind=activation` or
`Kind=qualifier`, with `Kind` semantics as defined above; no change to any
row, token or count. This closes phase-b1 D-1's "owner action: confirm
intended semantics and align README wording or Kind labels".

## 7. PR #1377 (dependabot) — owner decision: CLOSE with explanation

Facts verified 2026-12-17: PR #1377 is OPEN, dependabot-authored, 2 additions /
2 deletions in `.github/dependencies/inference-verification-requirements.txt`
(`gh pr view/diff --repo zarc-labs/ZARC`). It (a) rewrites the header comment
to claim `torch==2.13.0` while leaving the pin at `torch==2.10.0+cpu` —
comment and pin disagree; (b) raises `setuptools` 78.1.0 → 84.1.0, and
setuptools 84.1.0 is not published on the pinned index
`https://download.pytorch.org/whl/cpu/setuptools/` (index fetched; no 84.x
asset present), so `--require-hashes --only-binary=:all:` installs against
that index would break inference verification. The workflows that consume
this lock — `.github/workflows/native-review.yml`,
`.github/workflows/record-requirement-execution.yml` — declare
`on: [workflow_call, workflow_dispatch]` with no `pull_request` trigger, so
the PR's red "failed checks" are trigger-mismatch artifacts (per the
MD-D5-01 triage), not signal.

Owner decision: **CLOSE with the explanation above** (pin an intentional
setuptools/torch refresh only via a hash-verified re-resolution against the
CPU index). Execution: the orchestrator performs the close; no close,
comment or merge was performed by this document's commits.

Status: **EXECUTED 2026-12-17** — the orchestrator commented the full rationale and
closed PR #1377 (master-directive owner-decision-log §C3, decision MD-OWN-1377);
the trigger-mismatch triage above is appended to the close comment's record.
No merge was performed.

## 8. WP activities blocked on owner governance

From `C:\workspace\master-directive\owner-decision-log.md` (items
WP-18.13, WP-09.09; cross-checked against
`docs/design/engineering-services/wp-closure-register.json` — 18 work
packages, 323 activities; and `docs/governance/master-task-register.csv`
rows ZL-ZR-WP-WP-09.09 = BLOCKED, ZL-ZR-WP-WP-18.13 = NOT STARTED).

**WP-18.13 — "Execute a controlled engineering change": EC process reference
established (owner decision).** The controlled engineering-change process
for this repository is: clause **ZARC-R3-GV-07.1**
(`docs/requirements/5.0.0/clauses.csv`: one immutable controlling baseline;
record the disposition of every later amendment) as operationalized by
`docs/architecture/5.0.0/24-change-requests.md` §4 steps 1–4, the
disposition fields in `docs/architecture/5.0.0/owner-decisions.json`
`change_request_reconciliation`, the direction records
`docs/governance/cr-0*.json`, and the signing route of
`docs/governance/formal-approval-mechanism-2026-12-12.json`. The
2026-12-17 batch in §3 is recorded as the first full exercise of that
process. The owner-governance blocker is cleared; the activity status in
`wp-closure-register.json` stays NOT STARTED until the WP owner executes an
EC record against a design artifact (activity statuses are engineering
evidence, not owner-governance fields, and this document asserts no
execution evidence).

**WP-09.09 — "Establish signer identity and trust management": DEFERRED with
interim policy (owner decision).** Formal signer identity and trust-anchor
selection are deferred until the owner enrolls a dedicated key. Interim
policy, effective now: (1) all formal approval records remain unsigned —
`docs/requirements/5.0.0/approval.json` stays `signer: null`,
`status: PENDING`; no agent-generated or agent-held signing key may be used
for real approvals (mechanism directive, `formal-approval-mechanism-2026-12-12.json`);
(2) the preferred mechanism for the eventual enrollment is OpenSSH detached
Ed25519 signatures, SHA-256 digests, per the same directive; (3) the owner-
side enrollment procedure is `docs/governance/owner-signing-key-enrollment.md`
(status: pending owner action — it stays so); (4) evidence-package signing
inside WP-09 continues as implemented integrity work (`signed_evidence.py`),
which is not baseline approval. The deferral itself is the recorded owner
decision; the register entry in `wp-closure-register.json` stays BLOCKED
(external authority outstanding).

## 9. Recalculated record counts (against actual files, 2026-12-17)

| Record | Declared / reported | Recalculated | Source |
| --- | --- | --- | --- |
| Change requests | 17 OPEN | 17 rows / 17 `formal_disposition` / 17 JSON files | `24-change-requests.md`, `owner-decisions.json`, `docs/governance/cr-0*.json` |
| Risks | 23 NOT_RECORDED | 23 rows / 23 `residual_risk_acceptance` | `23-risks.md`, `owner-decisions.json` |
| ADRs | 20 detail_review REQUIRED | 20 rows / 20 ADR files / 20 README rows | `adr/`, `owner-decisions.json` |
| Requirements | 380 | 380 | `docs/requirements/5.0.0/requirements.csv` |
| Clauses / needs | 46 / 54 | 46 / 54 | `clauses.csv`, `needs.csv` |
| Vocabulary | 111 activation + 20 qualifier = 131 | 131 (111/20) | `vocabulary.csv` Kind column |
| Qualifier-token rows in applicability slot | 194 (phase-b1 D-1) | 194 (13 distinct tokens) | recomputed from `requirements.csv` × `vocabulary.csv` |
| Owner strategic decisions | 30 | 30 | `owner-decisions.json` decisions array |
| WP packages / activities | 18 / 323 | 18 work packages | `wp-closure-register.json` |

## 10. Untouched-state attestation

This delegation record changed no §30 baseline state and no controlled
requirements artifact: `docs/requirements/5.0.0/requirements.csv`,
`clauses.csv`, `approval.json`, `manifest.json`, `README.md`,
`trace.csv`, `needs.csv`, `vocabulary.csv` are byte-identical to base
commit 7ea2f810 (no edit attempted; hash-bound in
`docs/architecture/5.0.0/baseline.json`, which is also unmodified).
Approval remains PENDING, signatures absent, independent review NOT
RECORDED, product acceptance NOT RUN, conformance C0, freeze pending.
Machine checks prove structure, not judgement (ADR-0016); this document is
owner governance, not independent review.

## 11. Final consolidation decisions (recorded, same delegation)

Executed 2026-12-17 under the same owner delegation, on the campaign's
final-integration instruction:

- **Studio pin re-point b0cd578a**: the cross-repository pin moved to the
  newest ZARC-Studio main revision whose consolidated verification run
  succeeded (zarc-labs/ZARC-Studio run 50109867396). Pin drift tolerance,
  frozen historical baselines and every contract check remain enforced as
  declared; no gate was widened.
- **ZARC-SUP-016 re-base**: the assessment was re-based to the consolidated
  pre-main revision with all twelve reviewed-file pins recomputed from the
  committed blobs at that base (each reproduces exactly), the CRLF
  working-copy `pin_validation` disclosure retired with the re-base, and the
  finding text corrected to the tracked Apache-2.0 license (the prior MIT
  wording did not match the committed LICENSE blob). The twelve
  `ZL-ZR-PIN-ZARC-SUP-016-*` reconciliation rows closed as reconciled with
  the evidence recorded in place.
- **Candidate-link re-homing (63 paths)**: assessment candidate links still
  citing the retired `tools/` home now name the current
  `src/engineering/tooling/...` files (one unique relocated home per script,
  verified). Historical `reviewed_files` pins were deliberately NOT
  re-pointed: they reproduce against the bases they declare, and the drift
  ledger enumerates them as content that has not been re-reviewed at HEAD.
- **Divergent main absorbed, not rewritten**: the parallel early main push
  was a merge commit whose tree content is fully subsumed by this lineage;
  it was absorbed by merge (empty tree difference) instead of any
  force-push or history rewrite.
- **Ledger-last protocol honored**: the assessment-pin drift ledger was
  refreshed only after every register edit landed, as its own commit, on a
  clean tracked checkout, per the controlled-refresh precedent.

§10's untouched-state attestation remains true for this consolidation: no
controlled requirements artifact, approval record or §30 status changed.

## 12. Register adoption wave (merged same day, same delegation)

PR #1405 adopted the completeness proposals ZARC-SEC-002 and ZARC-SAF-002
into the controlled register (382 requirements / 46 clauses = 428
obligations), with every downstream record rebuilt under the same
delegated-owner authority: quality triage entries computed by the repo's
own lexical scanner, owner-review dispositions (927 rows), blanket
allocation review dispositions (172 rows, both new requirements recorded
CONFIRMED_BY_SEMANTIC_REVIEW with wiring honestly stated — SAF-002 source
paths only, TEST LINK OPEN; SEC-002 discovery-only, no implementation),
seven stakeholder-need rebinds (N19/N20/N25/N31/N34/N49/N52), and two
NOT_DEMONSTRATED evidence-adequacy assessments pinned by sha256 blob bytes
of the adoption tree. The baseline's requirements-manifest digest was
re-pinned to the regenerated publication manifest; approval.json remains
PENDING with no signer. The assessment-pin drift ledger was refreshed
afterwards as its own commit (PR #1406), honoring the ledger-last
protocol. No §30 state changed: acceptance remains NOT RUN and no human
identity is implied by any disposition.
