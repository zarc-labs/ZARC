# ZARC 5.0.0 - Requirements Realization Gap Analysis

**Generated:** 2026-12-09 12:31 UTC  
**Baseline:** ZARC 5.0.0 - 380 requirements + 46 clauses = 426 controlled obligations  
**Commit:** `1ae01da926cf06b2e57e05837ef557edaaed5379`  
**Sources (read-only):** `requirements.csv`, `clauses.csv`, `trace.csv`, `needs.csv`, `candidate-implementation-links.json`, `implementation-assessments.json`, architecture traceability `--check`.  
**Historical generator:** [historical script](https://github.com/zarc-labs/ZARC/blob/69bcacce7b4f9faa0a9d655793781e1e10d76ee9/tools/gen_requirements_gap_analysis.py) (retired from the active tree)  
**Method:** every count below is computed from the registers; cross-references are validated in section 1. Realization is reported in explicit layers (section 3); the controlled verification state (`Evidence = NOT RUN`, `Status = DRAFT`, conformance C0) is preserved and is NOT promoted here.

## Executive summary

- **Structural realization (L1 allocate/trace):** **100.0%** of requirements allocated and bidirectionally traceable; 46 clauses allocated; 0 unallocated (validated by `gen_architecture_traceability.py --check`).
- **Implementation linkage (L2):** design 100.0%, source 98.6%, test 83.3%, full tri-artifact (design+source+test) **83.3%**.
- **Engineering assessment (L3):** **100.0%** of obligations carry a disposition.
- **Assessment maturity:** 176 PARTIAL, 134 NOT_VERIFIED, 114 NOT_DEMONSTRATED, 1 PHYSICAL_GATE, 1 EXTERNAL_GATE.
- **Verification / acceptance (L5-L7):** **0 of 380 requirements verified.** All `trace.csv` Evidence rows are `NOT RUN`; conformance is C0; requirements approval is PENDING. 387/426 assessment records explicitly state independent review is not recorded; 421/426 state exact-revision execution is not verified.
- **Executable-now population:** 136/380 requirements (35.8%) are in host/sim scope (LAB/H0). The remaining 244 require design review, multi-host portability, an independent recipient, or physical hardware.

## 1. Cross-reference integrity

| Check | Value | Expected | Result |
|---|---|---|---|
| requirements in trace | 380 | 380 | PASS |
| trace Evidence all NOT RUN | 380 | 380 | PASS |
| obligations in links | 426 | 426 | PASS |
| obligations assessed | 426 | 426 | PASS |
| clause parents exist | 46 | 46 | PASS |
| no orphan link ids | 0 | 0 | PASS |
| needs referenced <= declared | 0 | 0 | PASS |
| needs covered | 54 | 54 | PASS |

Family->domain mapping covers all 24 requirement families; no obligations fall outside the ten review domains.

## 2. Register distributions

### 2.1 Scope (requirement level)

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
| Independent review and test when the acceptance criterion specif | 18 | No - needs independent signer |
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

## 3. Realization layers (honest ceiling)

| Layer | Definition | Status |
|---|---|---|
| L1 Allocated/traceable | req/clause -> capability/component/subsystem | **100.0%** (validated) |
| L2 Implementation-linked | design+source+test present | **83.3%** tri-artifact |
| L3 Assessed | engineering disposition recorded | **100.0%** |
| L4 Dev-executed host/sim | a real suite ran and passed | scenario-referenced reqs: **8**; network model scope: **6**; repo integrity validators: PASS (scoped, not per-req acceptance) |
| L5 Independent review | named human verdict (ZARC-VER-022) | **0 / 380** - gated on a person + independence declaration |
| L6 Physical / HIL | real board or hardware-in-loop | **0 / 380** - gated on hardware + CI native builds (158 reqs physically scoped; 17 HIL) |
| L7 Certification/acceptance | profile acceptance, conformance | **0 / 380** - conformance C0, approval PENDING |

> A green host/sim capability demonstration is **not** per-requirement verification. The controlled `trace.csv` remains authoritative for acceptance state, where every row is `NOT RUN`.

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

> Basis note: sections 5-6 are **requirement-level** (380 reqs); sections 1-4 and 3 are
> **obligation-level** (426 = 380 reqs + 46 clauses). Hence PARTIAL totals 163 here vs
> 176 across all obligations, and linked is 83.7% (req) vs 83.3% (obligation) - the same
> data at different scopes, not a discrepancy.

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

## 7. Critical missing items per domain

- **Virtual Hardware Lab:** 58 physically-scoped ADOPT reqs need real ECUs + CI native-build evidence (`build/p01*`); `p01_gate.py` returns BLOCKED/NOT RUN until retained native artifacts + physical correlation exist.
- **Runtime Core:** Approved physical workload timing + full-system footprint (RISK-001/002); CR-002 config identities not pinned.
- **Network/Communication:** Protocol validation is model-only; per-protocol physical/HIL conformance + independent-peer interop (CR-012) not run.
- **Platform/Host:** Cross-platform + performance characterization on target hosts not executed.
- **Engineering Services:** Independent supplier H1 handoff + formal configuration audit not performed.
- **Verification/Validation:** 0/380 requirement verification executed; H0 batch then H1/H2 campaigns outstanding; ZARC-VER-022 independent review not assigned.
- **Architecture/Design:** ARC-027 F1/F14 (freeze + independent human review) not met; 28 ICDs are DRAFT_CANDIDATE; CR-001..017 proposed, not dispositioned.
- **Standards Compliance:** Standards identified/aligned (ARC-029/030) only; conformance/profile testing by an accredited body not run (C0).
- **Assurance/Safety:** Safety/security concepts exist (ARC-012..015) but no assessment, qualification or certification; CR-001/007/016/017 open.
- **Support/Maintenance:** Service framework structured; support/maintenance procedures + diagnostic coverage not executed.

## 8. What closes each remaining layer (owners from register)

| Layer | Action | Owner (register) | Prerequisite |
|---|---|---|---|
| L4 | Run CI native-build jobs to emit `build/p01*` evidence; regenerate `p01_gate.py` | Platform Owner / CI | hardware toolchain runners |
| L4 | Execute H0 host/synthetic requirement batch; record results in `trace.csv` via approved process | Verification Owner | test authoring per req |
| L5 | Assign named independent reviewer + independence declaration (ZARC-VER-022) | Quality Owner | a person |
| L6 | Physical/HIL campaign for P+R-scoped + HIL-method requirements | Safety/Platform Owners | hardware procurement |
| L7 | Profile acceptance + conformance decision by accredited body; requirements board disposes CR-001..017 | Program Owner / boards | L5+L6 evidence |

## 9. L5-L7 readiness (prepared vs accepted)

Owner acceptance direction recorded 2026-12-09 (review-record §11). Readiness instruments
below make the layers executable; they do NOT by themselves close them.

| Layer | Readiness artifact | Prepared? | Authoritative state |
|---|---|---|---|
| L5 independent review | independence-declaration.md (signable verdict instrument) | YES | NOT RECORDED (needs a named independent human) |
| L6 physical/HIL | physical-hil-conformance-campaign.md (evidence contract + procedures) | YES | gate FAIL locally (build/p01* absent; needs hardware + CI) |
| L7 certification/acceptance | campaign §5 acceptance/conformance case | YES | product_acceptance NOT RUN; conformance C0 |

- Requirements formal signature: **NOT RECORDED**; approval PENDING; architecture identity `5.0.0-draft.1`.
- The acceptance direction is recorded as a **user decision**, not a fabricated reviewer verdict, physical measurement, or certification. See review-record §11.

## 10. Conclusion

ZARC 5.0.0 is **structurally complete**: 100.0% allocated/traceable, 83.3% implementation-linked, 100.0% assessed. A reproducible host/sim capability layer exists (VHL 18/18 scenarios, network model tests, integrity validators).

**Verification and acceptance remain genuinely unstarted by design:** 0/380 requirements verified, conformance C0, approval PENDING. 136/380 requirements (35.8%) can progress to L4 with the existing host/sim harness + CI; the remaining 244 are gated on physical hardware, an independent human reviewer, and a certification/acceptance decision. Those are not achievable - and must not be claimed - by self-execution alone.

Reproduce from the pre-cleanup revision using its historical generator; see `build/realization/REALIZATION_DASHBOARD.md` for the run-time verifier evidence.
