# Architecture phase execution report

Phase: ZARC 5.0.0 System Architecture and High-Level Design.
Branch: `design/5.0.0-system-architecture` (deleted after merge). Pull request: #309, merged as `d0545e1` in draft state by the repository owner. Merge is not approval.
Evidence date: 2026-12-04. No item below claims acceptance; acceptance is NOT RUN.

This is a historical phase-execution record. Original counts, results and decisions below describe the named historical execution, not the current inventory. For the current controlled architecture inventory and maintainer decision, see [README.md](README.md), [baseline.json](baseline.json) and [27-readiness.md](27-readiness.md). For exact-revision development results, see [integration status](../../verification/integration-status.md).

## 1. Previous requirements release verified (historical)

Requirements tag `requirements-v5.0.0`, commit `ceec6f6`, APPROVED by `zarc-release-delegate-5.0.0`; acceptance NOT RUN. Original hashes are recorded at the historical release tag. The active revision has a separate pending approval record and current hashes.
Evidence: `python docs/verify_requirements_5.py --require-approved` → PASS, hashes match.

## 2. Historical architecture execution: original requirements release not modified

No file under `docs/requirements/5.0.0/` is changed by this branch. Issues that might need requirement changes are raised as CRs, not edits.
Evidence: branch diff contains no requirements files; verifier hash comparison PASS.

## 3. Controlled architecture package created

Deliverable register ARC-001..ARC-027 with artefact links, status and reproduce commands in `README.md`; identifier conventions in `conventions.md`.
Evidence: validator resolves every register link.

## 4. All 380 requirements analysed and allocated

Scope counts: H0 15, H1 17, D 29, LAB 121, P 153, PORT 40, R 5. Families include ADOPT 72, ENG 35, CON 30, RT 29, SVC 25, ASR 21, VER 19, PL 19, STD 18, R3 17, OUT 16, SYS 16, HOST 15, TEC 12, SUP 10, NET 9, plus PRF/INT/EVD/GOV/DX/SAF/SEC/ADP.
Evidence: `traceability/requirements-traceability.csv` has 380 rows; generator check PASS.

## 5. Capability, component and interface model

23 capabilities (CAP-01..CAP-23), 30 components (CMP-001..CMP-030), 28 interfaces (INT-001..INT-028). Every capability and component is referenced by at least one requirement.
Evidence: registers; validator zero orphans.

## 6. Architecture decision records

ADR-0001..ADR-0020, each with context, decision, consequences, alternatives considered and requirements addressed; index maps ADR to requirements.
Evidence: `adr/` and `adr/README.md`; validator finds 20 ADRs, 0 unknown references.

## 7. Alternatives assessment

Four alternatives (contract-centric/Zephyr core, AUTOSAR-centric, cloud-native SDV, hypervisor-first) evaluated against eight pass/fail gates derived from frozen requirements, plus twelve weighted criteria. Only the selected alternative passes all gates. Weighted totals 82/50/41/47 out of 84.
Evidence: `17-alternatives.md`; totals recomputed from the published matrix.

## 8. Evidence-based technology evaluation

28 technologies evaluated with source links and explicit status: verified in phase (Zephyr Apache-2.0, FreeRTOS MIT, SIL Kit MIT, Renode MIT per licence file, CARLA MIT simulator, SOAFEE official site), cited, or assumption. Rejected options are stated with reasons.
Evidence: `16-technology-evaluation.md`; GitHub API and licence-file checks dated 2026-12-04.

## 9. Stakeholders and views defined

Eleven stakeholder perspectives S1-S11 from SRS needs; 22 views with stakeholders and concerns; concerns architecture cannot close are listed.
Evidence: `03-stakeholders-views.md`.

## 10. Diagrams authored and rendered

22 Mermaid sources and 22 rendered SVGs; render command documented; source is normative.
Evidence: `views/` contains 22 `.mmd` and 22 `.svg` files; validator confirms each SVG is present and plausible.

## 11. Interface inventory and ICD plan

28 interfaces with schema, lifecycle, invocation, events, manifest, validation, timing, evidence and authority columns; ICD-001..ICD-028 planned with owners. Open ICD topics raised as CR-003/004.
Evidence: `interfaces.csv`, `08-interfaces.md`.

## 12. NFR allocation without invented thresholds

26 NFRs. Five values come from frozen requirements (10 ms G1 deadline, 100 ms UART admission, 20 percent headroom, 80 percent queue occupancy, 30-minute developer experience). The rest are declared product-allocated parameters with measurement and evidence paths.
Evidence: `20-nfr-allocation.md`.

## 13. Safety and security architecture

ASIL-ready mechanisms, assumptions of use, FTTI-linked reactions, end-to-end protection allocation, security lifecycle, identity, crypto agility and update integrity. No certification, ASIL rating or compliance claim is made.
Evidence: `12-safety.md`, `13-security.md`; over-claim risk tracked as RISK-019 and RF-002.

## 14. Simulation, twin and AI boundaries

Virtual providers behind contracts, deterministic replay, fidelity labels, outbound-only twin exchange (the term is not in the frozen SRS and is declared as an architecture construct), and an AI boundary where inference produces proposals only and never holds direct physical authority.
Evidence: `14-simulation-twin.md`, `15-ai.md`; AI gate requirements ZARC-ADOPT-054/059 and ZARC-OUT-014.

## 15. Machine-readable bidirectional traceability

380/380 requirements and 46/46 clauses allocated; dispositions 313 COMPONENT, 38 PROCESS, 11 DOCUMENT, 18 OUTCOME; no unallocated, orphan, duplicate or unknown-reference entries. Bidirectional checks derive from the same register.
Evidence: `traceability-report.md`; `python -m engineering.tooling.architecture.gen_architecture_traceability --check` → PASS.

## 16. Risk and change-request registers

RISK-001..RISK-020 with probability, impact, triggers and owner roles. CR-001..CR-015 raised to the requirements owner with evidence and proposed dispositions; none modifies the SRS.
Evidence: `23-risks.md`, `24-change-requests.md`.

## 17. Feasibility experiments documented honestly

FE-001 baseline verification PASS in 0.676 s; FE-002 traceability check PASS in 0.24 s; FE-003 diagram toolchain installed (exit 0). No runtime, timing or footprint experiment was performed.
Evidence: `22-feasibility.md`; command outputs.

## 18. Commercial feasibility stated honestly

No revenue, price or market-share forecast. Value claims are hypotheses with tests; cost drivers are categories without invented magnitudes; failure of the commercial case is explicitly possible until paid pilots publish measured outcomes.
Evidence: `26-commercial.md`; depends on ZARC-ADP-001 and ZARC-R3-EC-01/03.

## 19. CI quality gates added, existing gates unchanged

New workflow `.github/workflows/verify-architecture.yml` runs the requirements verifier, traceability check and architecture validator. On PR #309 and at merge commit `d0545e1`: `verify`, `verify-architecture`, CodeQL and all Analyze jobs pass. No gate was disabled or bypassed.
Evidence: PR #309 checks; workflow file.

## 20. Readiness, review and PR

Freeze criteria F1-F15 defined; F1-F13 and F15 met, F14 (independent human review) not met. Review record contains RF-001..RF-020 from 11 perspectives; this is internal role review, not independent approval. PR #309 was opened with scope, baseline, decisions, traceability, validation, risks, clarifications, limitations and readiness, and merged as `d0545e1` in draft state by the repository owner. The merge is not approval; the architecture baseline remains `5.0.0-draft.1`.
Evidence: `27-readiness.md`, `review-record.md`, PR #309.

## Summary

Architecture deliverables are complete as a draft: full coverage, machine-checked consistency, honest limitations, open clarifications routed to the requirements owner, and no acceptance claim. The remaining gates are independent human review and, after approval, the bounded lab experiments FE-004..FE-006.

## Addendum 2026-12-05 - external alignment and profile catalogue

Adds ARC-029 (external SDV and AI-defined vehicle alignment) and ARC-030 (deployment profile catalogue), VIEW-023/024, NFR-027, CR-016/017, RISK-021/022/023 and DEP-027/028/029; amends ADR-0007/0010/0011/0014 and the chapters that carry the affected flows. The current registers are 24 views, 23 risks, 17 CRs and 27 NFRs; the counts recorded in sections 9-10, 12, 16 and 20 above describe the 2026-12-04 package and are retained as history.

This addendum does not change the frozen SRS, does not disposition any CR, does not perform independent review and does not create acceptance or physical evidence. AF-15 and F14 remain NOT MET; the baseline remains `5.0.0-draft.1`.
