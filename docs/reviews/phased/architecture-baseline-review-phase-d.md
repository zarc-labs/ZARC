# Phase D — Professional Architecture Baseline Review (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-d/architecture-baseline-20261212`
**Scope:** Architecture deliverables at `docs/architecture/5.0.0/` — 30 ARC deliverables, 28 interfaces, 30 components, dependency rules, error propagation, resource ownership, time/clock contracts

---

## 1. Executive Summary

The ZARC architecture baseline at v5.0.0 is comprehensive in scope, covering 30 deliverables from context and scope (ARC-001) through deployment profiles (ARC-030). The architecture defines a layered, contract-centric embedded platform with 30 components (CMP-001 through CMP-030) and 28 interfaces (INT-001 through INT-028). All deliverables are recorded at **Draft** maturity. Separately, the owner has recorded an `OWNER_DIRECTION` decision on the snapshot (`docs/architecture/5.0.0/baseline.json` `maintainer_approval`, whose verbatim statement reads "Nothing is draft. I reviewed everything and APPROVED"); that record's own `statement_scope` says it is an owner direction decision and **not** a formal signed baseline approval. The two statements are therefore not in conflict, and neither one is a formal freeze: formal requirements signing, independent review and formal baseline freeze remain unrecorded.

**Key findings:**

- **Strong layering model:** Seven-layer module structure with a stated dependency direction (portable domain → service infrastructure → contract runtime → binding adapters → platform integration → evidence → offline tooling). This is the design intent for the target runtime; no gate in this repository measures `#include` direction in `src/runtime/`, and the Python package census measures reciprocal imports instead — see [package layering §3 and §3.1](../../architecture/5.0.0/package-layering.md).
- **Complete component inventory:** 30 components with explicit requirement counts (total 380 requirements at v5.0.0)
- **28 interfaces defined** but all 28 ICDs are at "Planned" status — no detailed interface contracts exist yet
- **Error model is well-defined:** Six error classes (admission, contract, transport, service fault, safety fault, evidence error) with explicit fail-closed/fail-contained/fail-safe principles
- **Time/clock contracts** are specified at the architecture level (INT-028) but detailed synchronization semantics are deferred to ICD phase
- **Resource ownership** model (CMP-006, INT-027) is declared with single-owner arbitration and authority phases

---

## 2. Architecture Deliverable Assessment

### 2.1 Maturity Status

All 30 deliverables are at **Draft** maturity. The owner confirmed the direction on the source snapshot on 2026-12-08 against commit `73ff514c`; that act is recorded as `OWNER_DIRECTION`, and it does not by itself constitute a formal baseline approval. Formal requirements signing, independent review, and baseline freeze remain outstanding.

### 2.2 Deliverable Completeness

| Deliverable | Status | Assessment |
|---|---|---|
| ARC-001 Context and scope | Draft | Complete — defines product boundaries, realization paths |
| ARC-002 Principles | Draft | Complete — modelling conventions, layering rules |
| ARC-003 Stakeholders and views | Draft | Complete — view catalogue with VIEW-001 through VIEW-024+ |
| ARC-004 Capabilities | Draft | Complete — capability model with CSV |
| ARC-005 System architecture | Draft | Complete — 22 functions, 30 components, 9 deployment classes |
| ARC-006 Software design | Draft | Complete — 7-layer module structure, execution model, error model |
| ARC-007 Hardware architecture | Draft | Complete — reference platform, MCU/SoC deployment classes |
| ARC-008 Interfaces | Draft | Complete — 28 interfaces, 28 ICD plan entries (all "Planned") |
| ARC-009 Network architecture | Draft | Complete — CAN, Ethernet, FlexRay, host link |
| ARC-010 Data architecture | Draft | Complete — information model |
| ARC-011 Deployment runtime | Draft | Complete — profile catalogue |
| ARC-012 Safety | Draft | Complete — safety concept, heartbeat, plausibility, safe state |
| ARC-013 Security | Draft | Complete — identity, keys, crypto, access |
| ARC-014 Simulation/twin | Draft | Complete — virtual execution as provider, twin boundary (INT-017) |
| ARC-015 AI boundary | Draft | Complete — proposal/policy gate, model registry |
| ARC-016 Technology evaluation | Draft | Complete — evidence-based evaluation framework |
| ARC-017 Alternatives | Draft | Complete — assessed alternatives |
| ARC-018 ADRs | Draft | 11+ ADRs recorded (ADR-0001 through ADR-0011+) |
| ARC-019 Traceability | Draft | Machine-readable CSV with bidirectional traces |
| ARC-020 NFR allocation | Draft | Complete — budget allocation per component |
| ARC-021 V&V strategy | Draft | Complete — verification hierarchy |
| ARC-022 Feasibility | Draft | Complete — technical feasibility assessment |
| ARC-023 Risks | Draft | Complete — risk register |
| ARC-024 Change requests | Draft | 17 change requests recorded (CR-001 through CR-017) |
| ARC-025 Dependencies/licensing | Draft | Complete |
| ARC-026 Commercial | Draft | Complete |
| ARC-027 Readiness | Draft | Complete — detailed design readiness assessment |
| ARC-028 Finalization | Draft | Complete — work package and status register |
| ARC-029 External alignment | Draft | Complete — SDV and AI-defined vehicle alignment |
| ARC-030 Deployment profiles | Draft | Complete — profile catalogue |

---

## 3. API Contract Assessment

### 3.1 Versioned APIs

The architecture defines typed contracts with major/minor version compatibility (ARC-006 §4). The contract runtime (CMP-002) enforces:
- Schema validation before invocation
- Major version incompatibility refusal (not silent translation)
- Minor version backward-compatible extension
- Encoded size, collection length, and nesting depth checks before allocation

**Gap:** No runtime API implementation exists yet. The C runtime (`src/runtime/core/`) provides the structural foundation (bindings, SDK, CMake) but the full typed invoke/event contract runtime is design-intent, not production code.

### 3.2 Stable Schemas

Interface schemas in `interfaces/schemas/` use JSON Schema draft 2020-12:
- `engineering-exchange/delivery.json` — synthetic one-to-many delivery (284 lines)
- `local-engineering/` — 12 schemas at version 1.0.0, registered in `registry.json`

**Assessment:** Schemas are well-structured with `$defs`, `const`/`enum`, pattern validation, and `$ref` composition. All schemas are at 1.0.0 and internally consistent.

---

## 4. Dependency Direction Rules

The architecture enforces strict dependency direction (ARC-006 §1):

| Rule | Enforcement | Verification |
|---|---|---|
| Portable domain depends on contract API only | Header include check | ZARC-TEC-001, ZARC-PL-002 |
| Bindings are leaves (never depend on services) | CMP-002/009/010/011 rule | Architecture validator |
| CMP-022 cannot call CMP-010/011/015 directly | AI boundary isolation | Contract-mediated proposals only |
| CMP-015 may stop safety-relevant services through declared interfaces | Safe-state authority | Interface-only control |
| Evidence recorder (CMP-012) never controls timing or lifecycle | Record-only path | INT-008 separation |

**Assessment:** Rules are well-defined and testable. The `verify_architecture.py` tool checks structure, identifier uniqueness, allocation completeness, and bidirectional trace. No automated header-include enforcement exists for the C runtime yet.

---

## 5. Error Propagation Model

Six error classes with explicit propagation rules (ARC-006 §6):

1. **Admission error** → fail closed before start
2. **Contract error** → typed error response, no silent drop
3. **Transport error** → binder-specific mapping to contract error
4. **Service fault** → contain and apply declared policy
5. **Safety fault** → supervision reaction toward declared safe state
6. **Evidence error** → reject bundle, report inconclusive

**Invariant:** No component may convert an error into a success result. Unknown outcomes remain unknown (ZARC-CON-008).

---

## 6. Resource Ownership and Time/Clock Contracts

### 6.1 Resource Ownership (CMP-006, INT-027)
- Single-owner arbitration with declared authority phases
- Resource claims resolved at lifecycle start (CMP-003 depends on CMP-006)
- Double ownership fails admission

### 6.2 Time/Clock Contracts (INT-028)
- Monotonic counter with defined wrap
- Synchronization status exposed with uncertainty (ZARC-RT-008, ZARC-ADOPT-014)
- Co-simulation has exactly one declared logical time authority per run
- Seed, event order, and configuration must be recorded

---

## 7. Findings and Recommendations

| ID | Severity | Finding | Recommendation |
|---|---|---|---|
| D-001 | WARNING | All 28 ICDs at "Planned" status | Prioritize ICD development for critical interfaces (INT-001 through INT-010) |
| D-002 | WARNING | Architecture baseline still Draft maturity | Complete independent review and formal freeze |
| D-003 | SUGGESTION | No automated header-include enforcement for C runtime | Add CI check for dependency direction violations |
| D-004 | SUGGESTION | 17 change requests tracked but not all resolved | Complete CR reconciliation before baseline freeze |
| D-005 | WARNING | ZARC independently buildable without Studio — verify | Confirm runtime builds independently; document build isolation |
