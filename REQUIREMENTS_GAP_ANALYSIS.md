# ZARC 5.0.0 - Requirements Realization Gap Analysis

**Generated:** 2026-12-09 18:25 UTC  
**Baseline:** ZARC 5.0.0 - 380 requirements + 46 clauses = 426 controlled obligations  
**Commit:** `69bcacce7b4f9faa0a9d655793781e1e10d76ee9` - the revision the registers below were read at; the commit that adds this report is its child.  
**Sources (read-only):** `requirements.csv`, `clauses.csv`, `trace.csv`, `needs.csv`, `approval.json`, `candidate-implementation-links.json`, `implementation-assessments.json`, `traceability/clause-traceability.csv`, `architecture/5.0.0/baseline.json`.  
**Regenerate:** `python tools/gen_requirements_gap_analysis.py`; `--check` proves this report still matches those registers.  
**Method:** every figure below is computed from those records, and section 1 validates the cross-references; a failed check makes this run exit non-zero. This report records no execution of its own: development execution is recorded by `tools/realization_harness.py`, where each check carries its own exit status and retained output.

## Executive summary

- **Structural realization (L1 allocate/trace):** **100.0%** of requirements carry a traceability row; 46/46 clauses carry an architecture allocation row in the tracked traceability register.
- **Implementation linkage (L2):** design 100.0%, source 98.6%, test 83.3%, full tri-artifact (design+source+test) **83.3%** of 426 obligations; 0 obligations name a path that does not exist.
- **Engineering assessment (L3):** **100.0%** of obligations carry a disposition.
- **Assessment maturity:** 163 PARTIAL (requirements), 13 PARTIAL (clauses), 117 NOT_VERIFIED (requirements), 17 NOT_VERIFIED (clauses), 98 NOT_DEMONSTRATED (requirements), 16 NOT_DEMONSTRATED (clauses), 1 PHYSICAL_GATE (requirements), 0 PHYSICAL_GATE (clauses), 1 EXTERNAL_GATE (requirements), 0 EXTERNAL_GATE (clauses).
- **Verification / acceptance (L5-L7):** **0 of 380 requirements verified.** `trace.csv` records 380/380 rows `NOT RUN`; requirements `Status` is DRAFT 380; requirements approval is PENDING; conformance is C0. 0/426 assessment records name no reviewed base revision.
- **Executable-now population:** 136/380 requirements (35.8%) are in host/sim scope (LAB/H0). The remaining 244 require design review, multi-host portability, an independent recipient, or physical hardware.

## 1. Cross-reference integrity

| Check | Value | Expected | Result |
|---|---|---|---|
| requirements with a traceability row | 380 | 380 | PASS |
| trace rows recording an evidence verdict | 0 | 0 | PASS |
| clauses with an architecture allocation row | 46 | 46 | PASS |
| obligations with a linkage record | 426 | 426 | PASS |
| obligations with an assessment record | 426 | 426 | PASS |
| clause parents present in the register | 46 | 46 | PASS |
| linkage records without an obligation | 0 | 0 | PASS |
| assessment records without an obligation | 0 | 0 | PASS |
| linked design/source/test paths that exist | 426 | 426 | PASS |
| scenario requirement references that resolve | 31 | 31 | PASS |
| stakeholder needs referenced but not declared | 0 | 0 | PASS |
| stakeholder needs covered | 54 | 54 | PASS |
| requirements whose family maps to a review domain | 380 | 380 | PASS |

Family->domain mapping covers all 24 requirement families; no obligation falls outside the ten review domains.

## 2. Register distributions (requirement level)

### 2.1 Scope

| Scope | Count | Share | Realization meaning |
|---|---|---|---|
| P | 153 | 40.3% | physical - needs hardware |
| LAB | 121 | 31.8% | virtual lab - executable in host/sim now |
| PORT | 40 | 10.5% | portability - needs multiple hosts |
| D | 29 | 7.6% | design review - reviewable now |
| H1 | 17 | 4.5% | independent recipient - needs a person |
| H0 | 15 | 3.9% | host/synthetic - executable now |
| R | 5 | 1.3% | release - needs physical + acceptance |

### 2.2 Verification method

| Method | Count | Executable in host/sim? |
|---|---|---|
| Test and Inspection | 137 | Yes - review/test/analysis |
| Review and Analysis | 83 | Yes - review/test/analysis |
| Analysis and Test | 28 | Yes - review/test/analysis |
| Test and Analysis | 27 | Yes - review/test/analysis |
| Review and Test | 22 | Yes - review/test/analysis |
| Independent review and test when the acceptance criterion specifies a fixture | 18 | No - needs independent signer |
| Test and Simulation | 18 | Partial - simulation |
| Analysis, Test and HIL | 16 | No - hardware in loop |
| Test and Review | 11 | Yes - review/test/analysis |
| Simulation | 10 | Partial - simulation |
| Test | 6 | Yes - review/test/analysis |
| Review | 3 | Yes - review/test/analysis |
| Test and HIL | 1 | No - hardware in loop |

### 2.3 Owner

| Owner | Requirements |
|---|---|
| Platform Owner | 181 |
| Quality Owner | 51 |
| Program Owner | 48 |
| Product Owner | 31 |
| AI Owner | 18 |
| Safety Owner | 16 |
| Security Owner | 15 |
| Verification Owner | 11 |
| Developer Experience Owner | 6 |
| Safety and Security Owner | 2 |
| Tooling Owner | 1 |

### 2.4 Gate

| Gate | Requirements |
|---|---|
| G3 | 109 |
| G2 | 76 |
| G1 | 43 |
| G5 | 35 |
| G4 | 33 |
| D | 29 |
| H1 | 17 |
| H0 | 15 |
| G0 | 15 |
| R | 5 |
| P | 3 |

## 3. Realization layers (honest ceiling)

| Layer | Definition | Status |
|---|---|---|
| L1 Allocated/traceable | req/clause -> capability/component/subsystem | **100.0%** of requirements; 46/46 clauses |
| L2 Implementation-linked | design+source+test present and resolvable | **83.3%** tri-artifact of 426 obligations |
| L3 Assessed | engineering disposition recorded | **100.0%** |
| L4 Dev-exercised reference | a requirement referenced by a scenario or model suite | scenario-referenced requirements: **31**; network model-scope requirements: **6**; 21 scenario definitions. This is a reference count, not an execution result; `tools/realization_harness.py` records whether a suite ran and passed |
| L5 Independent review | named human verdict (ZARC-VER-022) | **0 / 380** - baseline records independent_review = NOT RECORDED |
| L6 Physical / HIL | real board or hardware-in-loop | **0 / 380** - 158 requirements are physically scoped and 17 select a HIL method; baseline records physical_acceptance = unavailable |
| L7 Certification/acceptance | profile acceptance, conformance | **0 / 380** - conformance C0, product_acceptance NOT RUN |

> A green host/sim capability demonstration is **not** per-requirement verification. The controlled `trace.csv` remains authoritative for acceptance state.

## 4. Executable-now vs externally-gated (the crux)

| Bucket | Requirements | Can close to L4 without new hardware/person? |
|---|---|---|
| Host/sim executable now (LAB, H0) | 136 | Yes |
| Design/review now (D) | 29 | Review yes; independent no |
| Portability, multi-host (PORT) | 40 | Partly - needs second/third host |
| Independent recipient required (H1) | 17 | No - needs a named person |
| Physical / release gated (P, R) | 158 | No - needs hardware + CI native builds |
| **Total** | **380** | |

## 5. Per-domain realization

> Basis note: this section is **requirement-level** (380 requirements); sections 1 and 3 count **obligations** (426 = 380 requirements + 46 clauses). PARTIAL therefore totals 163 here and 176 across all obligations, and tri-artifact linkage is 83.7% (requirement) vs 83.3% (obligation) - the same data at two scopes, not a discrepancy.

| Domain | Reqs | Linked (L2) | PARTIAL | NOT_DEMONSTRATED | NOT_VERIFIED | Host/SIM scope | Physical gated | Needs independent | Needs HIL |
|---|---|---|---|---|---|---|---|---|---|
| Virtual Hardware Lab | 72 | 75.0% | 30 | 28 | 13 | 3 | 58 | 0 | 3 |
| Runtime Core | 29 | 96.6% | 12 | 4 | 13 | 23 | 6 | 0 | 0 |
| Network/Communication | 12 | 91.7% | 3 | 2 | 7 | 6 | 5 | 0 | 2 |
| Platform/Host | 34 | 76.5% | 13 | 11 | 10 | 15 | 18 | 0 | 1 |
| Engineering Services | 102 | 88.2% | 50 | 20 | 32 | 40 | 24 | 0 | 2 |
| Verification/Validation | 22 | 100.0% | 12 | 2 | 8 | 15 | 3 | 0 | 0 |
| Architecture/Design | 33 | 100.0% | 8 | 5 | 20 | 18 | 3 | 0 | 1 |
| Standards Compliance | 18 | 44.4% | 3 | 10 | 4 | 0 | 8 | 18 | 0 |
| Assurance/Safety | 23 | 47.8% | 6 | 14 | 3 | 0 | 23 | 0 | 8 |
| Support/Maintenance | 35 | 100.0% | 26 | 2 | 7 | 16 | 10 | 0 | 0 |
| **TOTAL** | **380** | **83.7%** | 163 | 98 | 117 | 136 | 158 | 18 | 17 |

## 6. Per-family breakdown

| Family | Reqs | Clauses | Domain | Linked% | PARTIAL | Host/SIM scope | Phys | Indep | HIL |
|---|---|---|---|---|---|---|---|---|---|
| ADOPT | 72 | 10 | Virtual Hardware Lab | 75.0% | 30 | 3 | 58 | 0 | 3 |
| ENG | 35 | 4 | Engineering Services | 97.1% | 19 | 14 | 10 | 0 | 1 |
| CON | 30 | 0 | Engineering Services | 100.0% | 22 | 22 | 8 | 0 | 1 |
| RT | 29 | 0 | Runtime Core | 96.6% | 12 | 23 | 6 | 0 | 0 |
| SVC | 25 | 0 | Support/Maintenance | 100.0% | 20 | 16 | 9 | 0 | 0 |
| ASR | 21 | 0 | Assurance/Safety | 47.6% | 5 | 0 | 21 | 0 | 7 |
| VER | 19 | 4 | Verification/Validation | 100.0% | 11 | 13 | 3 | 0 | 0 |
| PL | 19 | 2 | Platform/Host | 78.9% | 6 | 15 | 3 | 0 | 1 |
| STD | 18 | 0 | Standards Compliance | 44.4% | 3 | 0 | 8 | 18 | 0 |
| R3 | 17 | 10 | Architecture/Design | 100.0% | 4 | 6 | 0 | 0 | 0 |
| OUT | 16 | 0 | Engineering Services | 68.8% | 2 | 0 | 0 | 0 | 0 |
| SYS | 16 | 2 | Architecture/Design | 100.0% | 4 | 12 | 3 | 0 | 1 |
| HOST | 15 | 0 | Platform/Host | 73.3% | 7 | 0 | 15 | 0 | 0 |
| TEC | 12 | 2 | Engineering Services | 83.3% | 5 | 2 | 5 | 0 | 0 |
| SUP | 10 | 1 | Support/Maintenance | 100.0% | 6 | 0 | 1 | 0 | 0 |
| NET | 9 | 0 | Network/Communication | 88.9% | 2 | 5 | 4 | 0 | 1 |
| PRF | 3 | 2 | Verification/Validation | 100.0% | 1 | 2 | 0 | 0 | 0 |
| INT | 3 | 3 | Network/Communication | 100.0% | 1 | 1 | 1 | 0 | 1 |
| EVD | 3 | 2 | Engineering Services | 66.7% | 0 | 0 | 1 | 0 | 0 |
| GOV | 3 | 3 | Engineering Services | 33.3% | 1 | 0 | 0 | 0 | 0 |
| DX | 2 | 0 | Engineering Services | 100.0% | 1 | 2 | 0 | 0 | 0 |
| SAF | 1 | 0 | Assurance/Safety | 0.0% | 0 | 0 | 1 | 0 | 1 |
| SEC | 1 | 1 | Assurance/Safety | 100.0% | 1 | 0 | 1 | 0 | 0 |
| ADP | 1 | 0 | Engineering Services | 0.0% | 0 | 0 | 0 | 0 | 0 |

## 7. Outstanding work per domain

The counts in each line are computed from the registers above; the sentence that follows them is editorial and names the engineering work, which no register records as complete.

- **Virtual Hardware Lab:** 72 requirements, 54 tri-artifact linked, 30 PARTIAL, 28 NOT_DEMONSTRATED, 13 NOT_VERIFIED, 58 physically scoped - physical ECU evidence and retained native builds for the physically-scoped requirements.
- **Runtime Core:** 29 requirements, 28 tri-artifact linked, 12 PARTIAL, 4 NOT_DEMONSTRATED, 13 NOT_VERIFIED, 6 physically scoped - approved physical workload timing and full-system footprint (RISK-001/002); CR-002 configuration identities are not pinned.
- **Network/Communication:** 12 requirements, 11 tri-artifact linked, 3 PARTIAL, 2 NOT_DEMONSTRATED, 7 NOT_VERIFIED, 5 physically scoped - per-protocol physical/HIL conformance and independent-peer interop (CR-012) are not run.
- **Platform/Host:** 34 requirements, 26 tri-artifact linked, 13 PARTIAL, 11 NOT_DEMONSTRATED, 10 NOT_VERIFIED, 18 physically scoped - cross-platform and performance characterization on target hosts is not executed.
- **Engineering Services:** 102 requirements, 90 tri-artifact linked, 50 PARTIAL, 20 NOT_DEMONSTRATED, 32 NOT_VERIFIED, 24 physically scoped - independent supplier H1 handoff and a formal configuration audit are not performed.
- **Verification/Validation:** 22 requirements, 22 tri-artifact linked, 12 PARTIAL, 2 NOT_DEMONSTRATED, 8 NOT_VERIFIED, 3 physically scoped - no requirement verification is executed; H0/H1/H2 campaigns and the ZARC-VER-022 independent review are outstanding.
- **Architecture/Design:** 33 requirements, 33 tri-artifact linked, 8 PARTIAL, 5 NOT_DEMONSTRATED, 20 NOT_VERIFIED, 3 physically scoped - ARC-027 F1/F14 (freeze and independent human review) are not met; 28 ICDs remain DRAFT_CANDIDATE; CR-001..017 are proposed, not dispositioned.
- **Standards Compliance:** 18 requirements, 8 tri-artifact linked, 3 PARTIAL, 10 NOT_DEMONSTRATED, 4 NOT_VERIFIED, 8 physically scoped - standards are identified and aligned (ARC-029/030) only; conformance and profile testing by an accredited body are not run.
- **Assurance/Safety:** 23 requirements, 11 tri-artifact linked, 6 PARTIAL, 14 NOT_DEMONSTRATED, 3 NOT_VERIFIED, 23 physically scoped - safety and security concepts exist (ARC-012..015) but no assessment, qualification or certification has been performed.
- **Support/Maintenance:** 35 requirements, 35 tri-artifact linked, 26 PARTIAL, 2 NOT_DEMONSTRATED, 7 NOT_VERIFIED, 10 physically scoped - support, maintenance and diagnostic-coverage procedures are structured but not executed.

## 8. What closes each remaining layer (owners from register)

| Layer | Action | Owner (register) | Prerequisite |
|---|---|---|---|
| L4 | Run the native-build jobs to emit `build/p01*` evidence; regenerate the gate report | Platform Owner / CI | hardware toolchain runners |
| L4 | Execute the H0 host/synthetic batch; record results in `trace.csv` through the approved process | Verification Owner | test authoring per requirement |
| L5 | Assign a named independent reviewer and record the independence declaration (ZARC-VER-022) | Quality Owner | a person |
| L6 | Physical/HIL campaign for P+R-scoped and HIL-method requirements | Safety/Platform Owners | hardware procurement |
| L7 | Profile acceptance, conformance decision by an accredited body, and disposal of CR-001..017 | Program Owner / boards | L5+L6 evidence |

## 9. L5-L7 readiness (prepared vs accepted)

Readiness instruments make the layers executable; they do not by themselves close them. Each `Prepared?` value is the presence of a tracked file, and each authoritative value is read from its record.

| Layer | Readiness artifact | Prepared? | Authoritative state |
|---|---|---|---|
| L5 independent review | independence-declaration.md (signable verdict instrument) | YES | NOT RECORDED (needs a named independent human) |
| L6 physical/HIL | physical-hil-conformance-campaign.md (evidence contract + procedures) | YES | physical_acceptance unavailable (needs hardware and retained builds) |
| L7 certification/acceptance | campaign section 5 acceptance/conformance case | YES | product_acceptance NOT RUN; conformance C0 |

- Requirements formal signature: **NOT RECORDED**; approval PENDING; architecture identity `5.0.0-draft.1`.
- Owner acceptance direction section 11 is present in `docs/architecture/5.0.0/review-record.md`; it is a recorded owner decision, not a reviewer verdict, physical measurement or certification.

## 10. Conclusion

ZARC 5.0.0 is **structurally complete in the register**: 100.0% of requirements allocated and traceable, 46/46 clauses allocated, 83.3% of obligations tri-artifact linked, 100.0% assessed. A reproducible host/sim capability layer exists, and its own execution record is `tools/realization_harness.py`.

**Verification and acceptance remain genuinely unstarted by design:** 380/380 trace rows are `NOT RUN`, conformance is C0, approval is PENDING. 136/380 requirements (35.8%) can progress to L4 with the existing host/sim harness; the remaining 244 are gated on physical hardware, an independent human reviewer, and a certification/acceptance decision. Those are not achievable - and must not be claimed - by self-execution alone.

Reproduce with `python tools/gen_requirements_gap_analysis.py`; `--check` reports whether this file still matches the registers.
