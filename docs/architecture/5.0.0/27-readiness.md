# ARC-027 - Detailed-design readiness and freeze criteria

Status: draft for formal freeze purposes. Maintainer approval of the reviewed snapshot is recorded in [baseline.json](baseline.json); formal independent approval requires the remaining process in section 4.

## 1. Readiness summary

| Area | State | Notes |
| --- | --- | --- |
| Active requirements identity and integrity | Maintainer decision recorded; formal signature pending | `baseline.json`; verify current files |
| Requirement coverage | Ready (structure) | 380/380 requirements, 46/46 clauses allocated; no unallocated rows |
| Traceability machine-readable and bidirectional | Ready (structure) | Generator `--check` PASS; report regenerated |
| Capability, component, interface registers | Ready | 23 capabilities, 30 components, 28 interfaces |
| ADR set | Ready | ADR-0001..ADR-0020 |
| Narrative architecture chapters | Ready for review | ARC-001..ARC-030 drafted |
| Views | Ready | 24 sources and SVGs rendered 2026-12-05 |
| NFR allocation | Ready | NFR-001..NFR-027; values fixed only where SRS fixes them |
| Safety/security concepts | Ready as concepts | No certification, assessment or acceptance claimed |
| Technology evaluation | Ready with open licence items | DEP-003/008/022/026/027 open |
| External alignment | Recorded, not conformance | ARC-029 and ARC-030; no certification or validated profile claim |
| Alternatives | Ready | Gate-driven decision recorded |
| Feasibility | Partially demonstrated | FE-001..FE-003 and subsequent development SIL experiments; physical FE-004..FE-006 not run |
| Risk register | Ready | RISK-001..RISK-023 |
| Change-request register | Open by design | CR-001..CR-017 proposed to requirements owner |
| CI gates | Development checks passed | See integration-status.md in docs/verification for revision-bound results; recheck the final candidate |
| Independent review | Not performed | No independent human reviewer has reviewed this package |
| Profile acceptance | NOT RUN | No acceptance verdict exists |

## 2. What "ready for detailed design" means here

Detailed design may start when:

1. All 380 requirements and 46 clauses remain allocated with zero unallocated, and the generator check is green.
2. Every identifier referenced in prose exists in the registers (checked by the architecture validator).
3. Every view source renders and is listed with a rendered artifact.
4. No open CR blocks a core design decision. CRs may remain open if the design can proceed behind a declared parameter.
5. No blocker-severity finding remains open in the review record.
6. The CI workflow runs the requirements verifier, the traceability check and the architecture validator, and all pass on the branch.

## 3. Freeze criteria for the 5.0.0 architecture baseline

| # | Criterion | Evidence required | Status |
| --- | --- | --- | --- |
| F1 | Active SRS approved and verified | valid approval and matching hashes | Not met (revision pending approval) |
| F2 | Full allocation, no orphans or duplicates | generator check, report | Met (generated) |
| F3 | Bidirectional traceability present | report sections | Met (structure) |
| F4 | All deliverables ARC-001..ARC-030 present | README register, file links resolve | Met |
| F5 | 24 views authored and rendered | views/ artifacts | Met |
| F6 | Interface inventory and ICD plan complete | interfaces.csv, ARC-008 | Met |
| F7 | NFR allocation with no invented thresholds | ARC-020 | Met |
| F8 | Safety/security/sim/AI boundaries documented without over-claiming | ARC-012..ARC-015 | Met |
| F9 | Technology evaluation and alternatives with sources | ARC-016, ARC-017 | Met with open licence items |
| F10 | Risk and CR registers populated | ARC-023, ARC-024 | Met |
| F11 | Commercial and feasibility honesty | ARC-022, ARC-026 | Met (negative results stated) |
| F12 | CI green with gates enabled | checks on current candidate | Pending final candidate checks |
| F13 | Review record with all 11 perspectives | review-record.md | Met (internal role review only) |
| F14 | Independent human review | signed verdict by named independent reviewer | **Not met** |
| F15 | PR submitted with required sections; merge state recorded | PR #309 merged as d0545e1 | Met (merge is not approval) |

A release candidate may be prepared for review once the technical inputs are available. Formal architecture freeze requires F1-F15 on the exact candidate revision, including a completed and recorded independent human review and signed decision under F14, disposition of all architecture-blocking findings and authorized CR decisions, and passing applicable CI. A scheduled reviewer is not approval. Only then may the approved immutable architecture identity be published. Profile acceptance remains separate and is NOT RUN.

## 4. Approval process (steps 1-2 complete; steps 3-5 not executed)

1. Open PR from `design/5.0.0-system-architecture` with scope, baseline, decisions, traceability, validation, risks, open clarifications, limitations and readiness. Done: PR #309, merged as `d0545e1` in draft state.
2. CI runs the three gates; results attached to the PR. Done: `verify`, `verify-architecture`, CodeQL and Analyze jobs pass at the merge commit.
3. An independent reviewer with a recorded independence declaration reviews the package (ZARC-VER-022). Not done.
4. The reviewer either approves, requests changes, or rejects with findings. Findings enter `review-record.md`. Not done.
5. On approval, the architecture baseline is tagged with an immutable identity and the freeze checklist is signed. Not done.

The draft merge is not approval and must not be cited as evidence of approval. The architecture baseline remains `5.0.0-draft.1`.

## 5. Known limitations carried into detailed design

- Development SIL runtime and host feasibility evidence exists (ARC-022 addendum); approved physical workload timing and full-system footprint remain unmeasured (RISK-001/002).
- All 28 [draft ICD candidates](../../design/engineering-services/interface-control-documents.md) have been authored for INT-001..028. Selected schema editions, numerical bounds, authority decisions, independent peer verification and approval remain open; the records are DRAFT_CANDIDATE with acceptance NOT RUN, not frozen contracts.
- Diagnostic, attestation, policy-gate and schema-language choices remain open (CR-003/005/007/008/016/017).
- Commercial case is untested (RISK-007).
- The package was prepared with AI assistance under ZARC-ENG-023/024 and ZARC-VER-019 controls; human review is mandatory before any use.

## 6. Remaining steps

The AF-01..AF-15 finalization register is [ARC-028](28-architecture-finalization.md). Candidate review records are collected in [architecture review](review/README.md). Historical CI and candidate experiments are not a final approval verdict.

1. Assign an independent reviewer with a recorded independence declaration; record the verdict or findings in `review-record.md`.
2. Address any findings and re-run the CI gates.
3. Schedule the bounded lab experiments FE-004..FE-006 only after architecture approval.
4. Tag the architecture baseline on approval; the current identity stays `5.0.0-draft.1` until then.
