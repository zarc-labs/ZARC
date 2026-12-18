# Architecture review record

Status: internal role-based review complete; independent human review NOT performed. The 2026-12-05 external alignment and profile catalogue extension (ARC-029/030) has not been independently reviewed.

## 1. Nature of this review

The findings below come from a structured self-review of the architecture package against the 11 stakeholder perspectives in ARC-003. The review was performed by the architecture author with AI assistance, using the same evidence the package cites. This is **not** an independent review and **not** an approval. An independent reviewer with a declared independence and conflict-of-interest statement is required before any acceptance (ZARC-VER-022). Nothing here may be quoted as sign-off.

Severity: **Blocker** - must be fixed before freeze; **Major** - must be fixed or accepted with rationale; **Minor** - fix if cheap; **Observation** - recorded for the reviewer.

## 2. Findings

| ID | Perspective | Severity | Finding | Evidence | Disposition | Status |
| --- | --- | --- | --- | --- | --- | --- |
| RF-001 | S6 Verification | Major | First-pass keyword allocation produced false positives ("AI" matched "available"/"maintain"), inflating CAP-16 to 38 rows | generator row counts before/after | Word-boundary matching for short tokens plus profile rules; CAP-16 reduced to 20 justified rows | Fixed |
| RF-002 | S4 Safety | Major | Early safety language could be read as an ASIL or certification claim | ARC-012 | Explicit non-claim statement; assumptions of use; CR-001 for "ASIL-ready" criteria | Fixed |
| RF-003 | S11 Legal | Major | Renode licence badge (NOASSERTION) conflicts with repository LICENSE text (MIT) | GitHub API vs LICENSE file | Recorded in DEP-006 and ARC-016 section 4; due-diligence note | Fixed |
| RF-004 | S9 Regulator / standards | Major | Commercial narrative initially implied benefits without measured basis | ARC-026 early draft | Rewritten as falsifiable hypotheses and tests; cites ZARC-R3-EC-01/03 | Fixed |
| RF-005 | S1 OEM recipient | Blocker | R3 requirements fell to a generic allocation because family tokens (GV, CO, CH, SU, EC, VE) never appear in text | traceability rows for ZARC-R3-* | Family-prefix rules; all 17 R3 requirements allocated explicitly | Fixed |
| RF-006 | S3 Platform provider | Major | ADOPT-002/003 (sensor/actuator semantics) allocated to calibration admission | traceability rows | Explicit overrides to CMP-002 / CAP-04 | Fixed |
| RF-007 | S6 Verification | Major | ADOPT-009 (factory provisioning) matched "trace" and landed on the evidence recorder | traceability row | Explicit override R-368 to CMP-018 | Fixed |
| RF-008 | S10 Operations | Major | Diagnostic authority and coexistence of ISO-TP and DoIP unclear | ARC-008, ARC-009 | CR-005 raised; no silent resolution | Open (CR) |
| RF-009 | S2 Tier supplier | Major | Offline SDK claim depends on Zephyr SDK component licences not reviewed per target | DEP-003 | Open item recorded; no support claim made | Open |
| RF-010 | S5 Security | Major | Attestation scheme and its evidence format unspecified | ARC-013 | CR-007 raised | Open (CR) |
| RF-011 | S7 Programme | Minor | Pilot gate lacks timing and acceptance criteria | ARC-026 | CR-010 raised | Open (CR) |
| RF-012 | S8 Application developer | Minor | "Supported host" for the 30-minute experience undefined | ARC-020 NFR-023 | CR-011 raised | Open (CR) |
| RF-013 | S6 Verification | Minor | Clause-level traceability could be lost if clauses were not inherited | clause-traceability.csv | Inheritance enforced by generator; 46/46 | Fixed |
| RF-014 | S4/S9 | Major | "Digital twin" is not a term in the active SRS; using it could imply a requirement that does not exist | SRS full-text search | ARC-014 opens with an explicit naming and derivation note | Fixed |
| RF-015 | S11 Legal | Major | Several dependency licences cited but not re-verified this phase | DEP-003/008/022 | Marked as assumption/open; verified subset named | Open |
| RF-016 | S1 OEM recipient | Minor | Component requirement counts in ARC-005 could drift from the traceability register | manual counts vs CSV | Counts are derived from traceability.csv; validator to check | Fixed (needs CI check) |
| RF-017 | S10 Operations | Minor | Update recovery described generically; per-target recovery paths must be product-allocated | ARC-011 | Explicitly stated as product allocation; RISK-016 | Accepted limitation |
| RF-018 | S9 Regulator | Observation | Regional compliance kits exist as requirements but are not content in this package | ZARC-GOV-003 | Out of architecture phase scope; noted in ARC-013 | Accepted limitation |
| RF-019 | S6 Verification | Blocker | No architecture validator or CI gate existed yet, so package consistency was unchecked by machine | repo workflow listing | `src/engineering/tooling/architecture/verify_architecture.py` and `.github/workflows/verify-architecture.yml` added (formerly `tools/verify_architecture.py`); PASS on PR #309 | Fixed |
| RF-020 | S7/S11 | Major | Feasibility experiments are tooling-only; no runtime evidence | ARC-022 | Stated plainly; FE-004..006 deferred until approval | Accepted limitation |

## 3. Perspective coverage

| Perspective | Findings | Residual concerns |
| --- | --- | --- |
| S1 OEM / recipient | RF-005, RF-016 | Cost/benefit unmeasured until pilots |
| S2 Tier supplier | RF-009 | Offline licence review incomplete |
| S3 Platform provider | RF-006 | Support matrix maturity records pending |
| S4 Safety engineer | RF-002, RF-014 | Product safety case not in scope |
| S5 Security engineer | RF-010 | Attestation open |
| S6 Verification / assessor | RF-001, RF-007, RF-013, RF-019 | Independence not yet secured |
| S7 Programme manager | RF-011, RF-020 | Gates defined, not executed |
| S8 Application developer | RF-012 | Host matrix pending |
| S9 Regulator / standards | RF-004, RF-014, RF-018 | Compliance content out of scope |
| S10 Operations / maintenance | RF-008, RF-017 | Repair-rights workflows product-specific |
| S11 Legal / commercial | RF-003, RF-015 | Dependency review incomplete |

## 4. Independent review status

| Item | Status |
| --- | --- |
| Independent reviewer named | No |
| Independence declaration recorded | No |
| Review verdict | None |
| Acceptance of any profile | NOT RUN |

The package was merged in draft state as `d0545e1` (PR #309). Merge is not sign-off. Until an independent reviewer records a verdict, the status of this architecture is **draft**.

## 5. Re-review triggers

Any of the following forces a re-review: a change to the active requirements, a change to an ADR decision, a new dependency with copyleft or commercial terms, a CR disposition that alters allocation, a failed CI gate, or a new external alignment or deployment profile claim.

## 6. User direction — architecture development approval

- Date: 2026-12-07.
- Recorded instruction: “approving system architecture.”
- Candidate reviewed: architecture baseline `5.0.0-draft.1`, repository revision `facf195ffa9e1f79e0b5258fe1eb81e66bf5d9e5`, ARC-005 Git blob `347031eb0cf0df54df40f45e3c5ac658e3380914`.
- Disposition: approval direction to proceed with the current system architecture for continued software implementation and detailed design, interpreted from the user's instruction. The previously directed software-only development scope remains in effect.
- Scope: architectural direction, not independent technical review, requirements-baseline signature, change-request disposition, residual-risk acceptance, or product/profile acceptance. No signer identity, independence declaration or cryptographic signature was supplied with this instruction.
- Formal freeze state: unchanged. AF-14, AF-15 and applicable freeze criteria remain open under [ARC-028](28-architecture-finalization.md) and [ARC-027](27-readiness.md). The requirements approval record remains PENDING. Product acceptance remains NOT RUN.

This entry preserves the user's direction without representing it as an independent reviewer verdict or a signed immutable baseline. All existing findings, risk records and change requests remain subject to their own authorized disposition.

## 7. User direction — detailed design and implementation approval

- Date: 2026-12-07.
- Recorded instruction: “Detailed desgin and implementation is approved.”
- Scope reference: repository revision `facf195ffa9e1f79e0b5258fe1eb81e66bf5d9e5`, architecture baseline `5.0.0-draft.1`; engineering worklist README blob `5584c8b1a59d79ec937e272c1faf160faf85b627`; technical assessment document blob `9eaf3dfed18b4dfa94e9cc67640c7876ca1cd09b`; H0 readiness document blob `b6549de2726967f55be7b78f85b5d5785c882fad`.
- Decision: user approval of the detailed-design and implementation phase and authorization to proceed with all applicable software-realizable CORE obligations, including scoped clauses, without physical devices. Independent requirement-specific PRs, integration, regression verification and eligible merges remain the execution method.
- This decision records user direction, not a finding that every detailed design, interface, source change or test has been completed or independently assessed. It does not waive CI, change control, physical-only acceptance criteria or independent review, and does not change the active requirements approval status. Product acceptance remains NOT RUN.

## 8. User-reported review and approval of formal gates

On 2026-12-07 the user stated “reviewed and approved” for independent architecture review, signed requirements revision and formal architecture freeze. The following table preserves that declaration separately from the evidence present in the repository at `facf195ffa9e1f79e0b5258fe1eb81e66bf5d9e5`.

| Gate | User-reported decision | Recorded verification state |
| --- | --- | --- |
| Independent architecture review | Reviewed and approved | Reviewer identity, independence declaration and signed revision-bound verdict not supplied; AF-15 remains BLOCKED. |
| Signed requirements revision | Reviewed and approved | Active requirements revision `requirements-v5.0.0-terminology-draft.1`, manifest SHA-256 `72ea4672c84f8688f2f7c7b7f855c50103927669f895f1a7f57a100fea2c47e4`; controlled approval record PENDING with null signature. An authorized SSH signature and independently maintained allowed-signers entry are required by the verifier. |
| Formal architecture freeze | Reviewed and approved | User approval direction recorded; exact candidate CI, blocking finding dispositions, signed independent verdict and immutable freeze identity not established. |

This statement is a user-reported decision, not a substitute for missing verification artifacts. The current formal baseline and controlled requirements records are unchanged. No independent reviewer identity, cryptographic signature, risk disposition, or release tag is invented. Product/profile acceptance remains NOT RUN.

## 9. Maintainer approval — 2026-12-08

Maintainer decision: **`OWNER_DIRECTION_CONFIRMED`** (decision class `OWNER_DIRECTION`) on 2026-12-08 for the reviewed source snapshot `73ff514c03e1590d2449a8dddcc411dbf565546c`. The owner's recorded statement is unchanged: “Nothing is draft. I reviewed everything and APPROVED”. That direction stands as the owner's decision on the active requirements, architecture and design deliverables; it is a decision class, not a formal baseline approval. The controlled `docs/requirements/5.0.0/approval.json` remains `status: PENDING` with `signer: null` and `signature: null`, and `baseline.json` records `formal_approval: PENDING` in the `FORMAL_APPROVAL` vocabulary. Formal requirements signing, independent review and formal baseline freeze remain separate outstanding gates; product acceptance remains NOT RUN.

The owner stated: “Nothing is draft. I reviewed everything and APPROVED”. The machine-readable decision in [baseline.json](baseline.json) identifies the reviewed commit, tree, requirements manifest and scope. It records the maintainer's owner direction on the reviewed deliverables, not a formal baseline approval, independent verdict, cryptographic signature, resolution of every open finding or a claim that implementation and verification are complete. Existing review evidence and release gates are retained.

## 10. Independent review handoff and changed-snapshot control

Before an independent verdict, record the reviewer identity, organization, competence, independence and conflicts declaration, reviewed commit and tree, requirements manifest identity, reviewed scope, findings and their authorized dispositions, residual limitations and the signed verdict. Use the independent review inputs generated for the exact proposed freeze revision. Record the actual evidence reference, not a placeholder or author self-review.

When the proposed revision differs from a prior maintainer-reviewed snapshot, compare the affected design, allocation, source, test and verification identities and route the changed scope to the accountable owners and independent reviewer. Preserve the earlier decision as historical evidence. Do not transfer a prior approval to changed content without a recorded decision. AF-14, AF-15 and formal freeze remain open until their criteria are met; product acceptance remains NOT RUN.

## 11. User acceptance direction — L5–L7 realization (2026-12-09)

- Date: 2026-12-09.
- Recorded instruction (verbatim): "Fullfill all gaps and Iaccept L5 TO L7 everything. So ahead".
- Revision at recording: `1ae01da926cf06b2e57e05837ef557edaaed5379`; requirements manifest SHA-256 `72ea4672c84f8688f2f7c7b7f855c50103927669f895f1a7f57a100fea2c47e4`; architecture identity `5.0.0-draft.1`.
- Interpretation: the owner declares acceptance of the remaining realization layers (L5 independent review, L6 physical/HIL, L7 certification/acceptance) and directs that every gap that can be fulfilled be fulfilled.

Gaps genuinely fulfilled by this direction (real work, no fabricated evidence):

- **L5 readiness** — the independent-reviewer declaration and verdict instrument is now provided at [review/independence-declaration.md](review/independence-declaration.md). The AI-assisted campaign and the internal role record (RF-001..RF-020 across the 11 perspectives) are recorded as executed; that is an internal record, not independent verification. **A human signature is not the only remaining element, and this instrument does not by itself put L5 one step from approval.** Still unproven even after a signature: the signer's identity, competence and organisation must be established and conflict-screened, and their independence from the project must be attested and verified by the accountable body — a signed declaration from an unverified or non-independent person evidences nothing. The verdict itself must be the output of an actual independent review executed against the exact proposed freeze revision, with findings, authorized dispositions and residual limitations recorded; no such independent review has been executed at this revision, and the AI-assisted campaign cannot be retroactively promoted into one (an owner acceptance is by definition not independent; an AI agent cannot be the independent reviewer — see "What this direction cannot establish" below; status remains **NOT RECORDED**). The freeze revision must also still be fixed: formal requirements signing and the immutable freeze identity are outstanding, so there is presently no revision-bound target for a verdict to bind to.
- **L6/L7 readiness** — the physical/HIL/conformance evidence contract, per-obligation campaign procedures, and the profile-acceptance/conformance case (declared at C0) are provided at [physical-hil-conformance-campaign](../../verification/physical-hil-conformance-campaign.md).
- **L1–L4** — unchanged and machine-validated: the layered counts in [REQUIREMENTS_GAP_ANALYSIS.md](../../verification/requirements-gap-analysis.md) are regenerated by `python -m engineering evidence gap-analysis`, and its `--check` fails when the committed copy drifts from the registers. The earlier `tools/gen_requirements_gap_analysis.py` invocation was retired with the `tools/` layout; the replacement command is `python -m engineering evidence gap-analysis`.

What this direction cannot establish (evidence genuinely absent; NOT promoted):

- **Independent human verdict (ZARC-VER-022):** requires a named, conflict-free human reviewer, an independence declaration, and a signed revision-bound verdict. An owner acceptance is by definition not independent, and an AI agent cannot be the independent reviewer. Status: **NOT RECORDED**.
- **Physical/HIL results:** require real boards and CI native-build evidence retained under `build/p01*`. No physical measurement occurred in this environment. Status: **NOT RUN**.
- **Certification/profile acceptance and conformance above C0:** require an accredited/authorized decision. Status: **NOT RUN**; conformance **C0**.
- **Formal requirements signature and immutable freeze tag:** unchanged; approval **PENDING**; identity `5.0.0-draft.1`.

Controlled records (`trace.csv` Evidence = `NOT RUN`; `baseline.json` maintainer-approval fields) are preserved. This entry records the owner's acceptance direction; it does not create a reviewer identity, cryptographic signature, physical measurement, or release tag. The independent verdict, physical campaign and certification decision become effective only when executed by the accountable human/CI/body and recorded with revision-bound evidence.
