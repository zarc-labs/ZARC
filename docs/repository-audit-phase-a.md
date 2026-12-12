# Phase A — Repository Audit (ZARC Runtime)

**Date:** 2026-12-12
**Branch:** `phase-a/repo-audit-20261212`
**Scope:** Complete inventory and classification of every tracked file in `zarc-labs/ZARC`

---

## 1. Executive Summary

The ZARC repository contains **2162 tracked files** spanning the runtime kernel, engineering tooling, simulation infrastructure, virtual laboratory, documentation, and CI/CD workflows. Phase Q (GitHub Foundations) has been completed, adding LICENSE, CODEOWNERS, governance templates and REUSE compliance. The repository is well-structured with clear separation between runtime C code, Python engineering tooling, Renode/QEMU simulation models, and the virtual lab orchestration layer.

**Key findings:**

- **Runtime core** (`src/runtime/core/`): 376 files — Zephyr-based embedded runtime with C sources, CMake build, bindings (CAN FD, FlexRay, UART, mailbox, native-app), SDK, and 14 Zephyr test configurations
- **Engineering tooling** (`src/engineering/`): 399 files — Python package covering local exchange, pipeline, platform, services, simulation, and extensive tooling (architecture, dependencies, evidence, governance, pipeline, publication, requirements, simulation, studio, verification)
- **Simulation** (`simulation/`): 494 files — peripheral models (13 types), processor profiles, providers (FlexRay, QEMU, SIL Kit, lockstep), Renode peripherals (15 types), vehicle models, virtual lab, OS profiles, typed observations
- **Tests** (`tests/`): 425 files — engineering services, platform, simulation, local exchange, fixtures
- **Documentation** (`docs/`): architecture (30+ deliverables at v5.0.0), design, guides, overview, requirements, research, standards, verification
- **CI/CD** (`.github/`): 37+ workflow files, 6 dependency files, issue/PR templates, allowed signers, scripts
- **Website** (`src/website/`, `website/`): engineering portal generator with architecture pages, evidence, overview

---

## 2. File Inventory by Area

| Area | Files | Classification |
|---|---|---|
| `.github/` | 50 | Active — CI/CD, templates, dependency pins, allowed signers |
| `docker/` | 6 | Active — virtual lab container |
| `docs/` | 360 | Active — architecture, design, guides, requirements, standards, verification |
| `interfaces/` | 14 | Active — JSON Schema contracts (draft 2020-12) |
| `simulation/` | 494 | Active — peripheral models, providers, Renode, vehicle, virtual lab |
| `src/engineering/` | 787 | Active — Python engineering tooling |
| `src/runtime/` | — | Active — Zephyr-based C runtime |
| `src/website/` | — | Active — portal generator |
| `tests/` | 425 | Active — test suites |
| `website/` | 11 | Active — static site assets |
| Root configs | — | Active — pyproject.toml, .gitignore, .gitattributes, REUSE.toml, CODEOWNERS |
| Root docs | — | Active — README, CHANGELOG, SECURITY, SUPPORT, CODE_OF_CONDUCT, AUTHORS, GOVERNANCE, CONTRIBUTING, LICENSE |

---

## 3. Component Classification

### 3.1 Active Components

| Component | Path | Purpose | Owner |
|---|---|---|---|
| Runtime core | `src/runtime/core/` | Zephyr-based embedded runtime with typed contracts | Platform |
| Runtime bindings | `src/runtime/core/bindings/` | CAN FD, FlexRay, UART, mailbox, native-app, commonapi | Platform |
| Runtime SDK | `src/runtime/core/sdk/` | Consumer SDK for host integration | Platform |
| Zephyr tests | `src/runtime/core/zephyr-tests/` | 14 isolated Zephyr test configurations (con-023, rt-002..020, svc-029) | Verification |
| Engineering tooling | `src/engineering/` | Python CLI and library for architecture, requirements, verification | Engineering |
| Local exchange | `src/engineering/local_exchange/` | H0/H1 engineering exchange (supplier ↔ recipient) | Engineering |
| Simulation models | `simulation/peripheral-models/` | 13 Renode peripheral models (ADC, CAN FD, DAC, flash, GPIO, I2C, I3C, IO fabric, MSPI, native media, QSPI, sensor, SPI, watchdog) | Simulation |
| Simulation providers | `simulation/providers/` | FlexRay, QEMU, SIL Kit, lockstep runtime providers | Simulation |
| Virtual lab | `simulation/virtual-lab/` | Orchestration, inventory, scenarios, topology, monitoring, verification | Simulation |
| Vehicle simulation | `simulation/vehicle/` | Vehicle firmware, ROS service, vehicle models | Simulation |
| Interface schemas | `interfaces/schemas/` | JSON Schema draft 2020-12 contracts (engineering-exchange, local-engineering) | Engineering |
| Portal website | `src/website/` | Engineering portal static site generator | Engineering |
| Docker lab | `docker/` | Ubuntu 24.04 container for virtual hardware lab | Infrastructure |
| CI workflows | `.github/workflows/` | 37+ GitHub Actions workflows | Infrastructure |

### 3.2 Shared Components

| Component | Shared Between | Notes |
|---|---|---|
| `docs/architecture/5.0.0/` | ZARC + ZARC-Studio | Architecture baseline referenced by both repos |
| `docs/requirements/5.0.0/` | ZARC + ZARC-Studio | Requirement register shared across repos |
| `interfaces/schemas/` | ZARC + ZARC-Studio | Schema contracts consumed by Studio tooling |

### 3.3 No Historical/Deprecated/Duplicate/Orphaned Components Identified

All tracked files serve an active purpose. The repository has been recently cleaned of legacy browser paths (migration commits in December 2026 retired duplicate browser Studio paths). No orphaned or duplicate file clusters were found.

---

## 4. Requirement Allocation

The architecture defines 30 components (CMP-001 through CMP-030) with requirement allocation tracked in `docs/architecture/5.0.0/traceability/requirements-traceability.csv`. Key allocations:

- **CMP-002 Contract Runtime**: 21 requirements (ZARC-CON-*, ZARC-RT-*)
- **CMP-004 Scheduler/Partitions**: 20 requirements (ZARC-RT-*)
- **CMP-022 AI Gate**: 19 requirements (ZARC-AI-*)
- **CMP-019 Host Adapter**: 18 requirements (ZARC-HOST-*)
- **CMP-008 Configuration Validator**: 17 requirements (ZARC-PL-*)
- **CMP-016 Security Services**: 16 requirements (ZARC-ASR-*)
- **CMP-003 Lifecycle Manager**: 16 requirements (ZARC-SVC-*)
- **CMP-018 Diagnostics**: 16 requirements (ZARC-SVC-*)
- **CMP-030 Reference Platform Kit**: 16 requirements (ZARC-PL-*)

19 process/document requirements are allocated through CMP-028 (Governance Records) or the programme.

---

## 5. Test Coverage Assessment

| Area | Test Files | Coverage Notes |
|---|---|---|
| `tests/local_exchange/` | Local exchange H0/H1 flows | Unit tests for engineering exchange |
| `tests/simulation/` | Simulation models | TSN, peripheral, vehicle model tests |
| `tests/platform/` | Platform configuration | Deployment profile tests |
| `tests/engineering_services/` | Engineering services | Service lifecycle tests |
| `tests/fixtures/` | Conformance and integration | Engineering services, local exchange, conformance fixtures |
| `src/runtime/core/tests/` | Runtime C tests | Package consumer tests |
| `src/runtime/core/zephyr-tests/` | 14 Zephyr test configs | con-023, rt-002..020, svc-029 |
| `simulation/virtual-lab/tests/` | Virtual lab tests | Lab orchestration verification |

**Gaps:** No mutation testing framework. No coverage aggregation across C runtime and Python tooling. Zephyr tests require cross-compilation and cannot run on Windows hosts.

---

## 6. Dependency and License Assessment

- **Build system:** setuptools 84.1.0 (Python), CMake (C runtime)
- **Python:** requires-python >= 3.10, targets 3.12 in CI
- **Runtime:** Zephyr v4.2.0, Zephyr SDK 0.17.2, Renode 1.17.1
- **License:** MIT (LICENSE + LICENSES/MIT.txt), REUSE.toml for SPDX annotations
- **Dependency pinning:** 6 dependency files in `.github/dependencies/` with SHA-256 hash pins (except platform-verification and studio-mdf-verification which note intentional hash omission)

---

## 7. Risk Register

| Risk | Severity | Mitigation |
|---|---|---|
| No runtime integration tests on Windows | Medium | CI uses ubuntu-latest; Windows developers cannot run Zephyr tests locally |
| Virtual lab requires Docker + Renode | Medium | Container-based lab reduces host dependency but requires Docker runtime |
| 28 interfaces all at "Planned" ICD status | High | Detailed design ICDs are needed before implementation can begin |
| Architecture baseline still "Draft" maturity | High | Formal baseline freeze pending independent review |
| No FMI/co-simulation integration | Medium | Architecture acknowledges this as an open item (ARC-014 §8) |

---

## 8. Prioritized Corrective Work Packages

| Priority | Work Package | Phase | Effort |
|---|---|---|---|
| P1 | Complete architecture baseline freeze | Phase D | High |
| P2 | Implement missing ICDs for critical interfaces | Phase D | High |
| P3 | Add timeout-minutes to all CI workflows | Phase Q (done) | Low |
| P4 | Establish bidirectional requirement traceability verification | Phase C | Medium |
| P5 | Add FMI/co-simulation provider | Phase J | High |
| P6 | Physical correlation campaign for simulation models | Phase F | High |
| P7 | Standards applicability matrix | Phase L | Medium |
| P8 | Security review of dependency chain | Phase N | Medium |
