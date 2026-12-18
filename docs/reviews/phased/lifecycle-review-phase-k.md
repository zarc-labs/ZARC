# Phase K — Complete Engineering Lifecycle Review (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-k/lifecycle-20261212`
**Scope:** Engineering lifecycle capabilities — requirements management, build, test, safety, security, evidence, governance — directive Phase 11

---

## 1. Executive Summary

The ZARC repository implements a comprehensive engineering lifecycle with requirements management (380 requirements at v5.0.0), architecture baseline (30 deliverables), build system (CMake for C runtime, setuptools for Python tooling), test infrastructure (425 test files, 14 Zephyr test configs, CI workflows), safety concept (ARC-012), security concept (ARC-013), evidence capture and verification (INT-008/009), and governance records (CMP-028).

**Key findings:**

- **Requirements management:** 380 requirements at v5.0.0 with machine-readable traceability CSV, allocation rules, and bidirectional trace verification
- **Build system:** Dual build — CMake (C runtime with Zephyr), setuptools (Python tooling). CI builds both on ubuntu-latest
- **Test infrastructure:** Python unittest for tooling, CTest for runtime, Renode-based simulation tests, virtual lab verification
- **Safety concept:** Heartbeat supervision, plausibility checks, safe state declaration (ARC-012). Safety mechanisms component (CMP-015) with 14 requirements
- **Security concept:** Identity, keys, crypto, access services (ARC-013). Security services component (CMP-016) with 16 requirements
- **Evidence system:** Immutable evidence packages (INT-008) with configuration digest, requirement IDs, method, environment tag, observations, and artifact digests. Offline verifier (INT-009) recomputes digests and checks signatures
- **Governance records:** Baseline, change, review, provenance (CMP-028) with 30 requirements — the highest-allocated component

---

## 2. Lifecycle Capability Assessment

### 2.1 Requirements Management

| Capability | Implementation | Status |
|---|---|---|
| Requirement register | `docs/requirements/5.0.0/` | Active — 380 requirements |
| Machine-readable trace | `traceability/requirements-traceability.csv` | Generated from allocation rules |
| Allocation rules | `traceability/allocation-rules.csv` | Active — component allocation |
| Bidirectional trace | `verify_architecture.py` | Automated check |
| Change requests | `24-change-requests.md` (17 CRs) | Tracked |
| Terminology consistency | `terminology-check.yml` workflow | CI enforcement |
| Clause review | `review/clause-review.csv` | Structured review records |
| Allowed signers | `.github/allowed-signers/requirements-v5.0.0` | Signature verification |

### 2.2 Build System

| Component | Build System | CI Workflow | Notes |
|---|---|---|---|
| C runtime | CMake + Zephyr | `verify-native-core.yml`, `verify-renode.yml` | Cross-compiled for target |
| Python tooling | setuptools 84.1.0 | `verify.yml`, `verify-local-engineering.yml` | Python 3.12 |
| Virtual lab | Docker | `docker/dockerfile` | Ubuntu 24.04 base |
| Website | Python generator | `publish-engineering-portal.yml` | Static site |

### 2.3 Test System

| Level | Implementation | Count | Notes |
|---|---|---|---|
| Unit (Python) | `tests/` | 425 files | unittest-based |
| Unit (C) | `src/runtime/core/tests/` | Package consumer tests | CTest |
| Zephyr integration | `zephyr-tests/` | 14 configs | con-023, rt-*, svc-* |
| Simulation | `tests/simulation/` | TSN, peripheral, vehicle | Renode-based |
| Virtual lab | `simulation/virtual-lab/tests/` | Orchestration tests | Lab verification |
| Conformance | `tests/fixtures/conformance/` | Conformance kit | Cross-platform |
| CI workflows | `.github/workflows/` | 37+ workflows | Path-filtered triggers |

### 2.4 Safety Lifecycle

| Aspect | Implementation | Assessment |
|---|---|---|
| Safety concept | ARC-012 | Draft — heartbeat, plausibility, safe state |
| Safety mechanisms | CMP-015 (14 requirements) | Design-intent |
| Safe state | Product-defined, not invented by ZARC | Correct boundary |
| Fault containment | Declared dependents stop, independent functions continue | Well-defined |
| Safety verification | `verify-signed-records.yml` | Signature verification |

### 2.5 Security Lifecycle

| Aspect | Implementation | Assessment |
|---|---|---|
| Security concept | ARC-013 | Draft — identity, keys, crypto, access |
| Security services | CMP-016 (16 requirements) | Design-intent |
| Dependency integrity | SHA-256 hash pins in `.github/dependencies/` | Strong |
| Allowed signers | `.github/allowed-signers/` | Git commit signature verification |
| Supply chain | REUSE.toml for license compliance | SPDX annotations |

### 2.6 Evidence and Governance

| Aspect | Implementation | Assessment |
|---|---|---|
| Evidence recorder | INT-008 | Immutable packages with digests |
| Evidence verifier | INT-009 | Offline recomputation of digests |
| Provenance register | CMP-029 (13 requirements) | Tracked provenance |
| Governance records | CMP-028 (30 requirements) | Baseline, change, review |
| Signed records | `verify-signed-records.yml` | CI verification |

---

## 3. Gap Analysis

| Gap | Severity | Description |
|---|---|---|
| No mutation testing | Medium | No mutation testing framework for Python or C code |
| No coverage aggregation | Medium | Separate coverage for C runtime and Python tooling |
| ICDs not implemented | High | All 28 ICDs at "Planned" status |
| No FMI integration | Medium | Co-simulation interface not implemented |
| Formal baseline pending | High | Architecture still at Draft maturity |
| No product acceptance evidence | High | All profiles retain `acceptance: "NOT RUN"` |

---

## 4. Findings and Recommendations

| ID | Severity | Finding | Recommendation |
|---|---|---|---|
| K-001 | WARNING | No mutation testing framework | Add mutmut or cosmic-ray for Python; consider C mutation tools |
| K-002 | WARNING | Architecture baseline not formally frozen | Complete independent review and freeze |
| K-003 | SUGGESTION | No unified coverage report | Aggregate coverage across C and Python into a single dashboard |
| K-004 | NOTE | Evidence system is well-designed | INT-008/009 with digest verification provides strong provenance |
| K-005 | NOTE | Governance record allocation is highest (30 reqs) | Reflects the importance of traceability and change control |
