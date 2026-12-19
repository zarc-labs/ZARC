# Phase A — Repository Audit (ZARC Runtime)

Historical review snapshot; counts and findings describe the dated audit, not the current main tree. For current status and verification sources, see [integration status](../../verification/integration-status.md).

**Date:** 2026-12-12
**Branch:** `phase-a/repo-audit-20261212`
**Scope:** Complete inventory and classification of every tracked file in `zarc-labs/ZARC` (2163 files)

---

## 1. Executive Summary

The ZARC repository contains **2163 tracked files** spanning the runtime kernel, engineering tooling, simulation infrastructure, virtual laboratory, documentation, and CI/CD workflows. Phase Q (GitHub Foundations) has been completed, adding LICENSE, CODEOWNERS, governance templates and REUSE compliance. The repository is well-structured with clear separation between runtime C code, Python engineering tooling, Renode/QEMU simulation models, and the virtual lab orchestration layer.

**Key findings:**

- **Runtime core** (`src/runtime/core/`): 376 files — Zephyr-based embedded runtime with C sources, CMake build, bindings (CAN FD, FlexRay, UART, mailbox, native-app), SDK, and 14 Zephyr test configurations
- **Engineering tooling** (`src/engineering/`): 399 files — Python package covering local exchange, pipeline, platform, services, simulation, and extensive tooling
- **Simulation** (`simulation/`): 494 files — peripheral models, providers, Renode, vehicle, virtual lab
- **Tests** (`tests/`): 425 files — engineering services, platform, simulation, local exchange, fixtures
- **Documentation** (`docs/`): 360 files — architecture, design, guides, requirements, standards, verification
- **CI/CD** (`.github/`): 50 files — 37+ workflow files, dependency pins, templates, scripts
- **Website** (`src/website/`, `website/`): 23 files — engineering portal generator and static assets
- **Interfaces** (`interfaces/`): 14 files — JSON Schema draft 2020-12 contracts

---

## 2. File Inventory by Area

| Area | Files | Classification |
|---|---|---|
| `.github/` | 50 | Active — CI/CD, templates, dependency pins, allowed signers |
| `docker/` | 6 | Active — virtual lab container |
| `docs/` | 360 | Active — architecture, design, guides, requirements, standards, verification |
| `interfaces/` | 14 | Active — JSON Schema contracts (draft 2020-12) |
| `simulation/` | 494 | Active — peripheral models, providers, Renode, vehicle, virtual lab |
| `src/engineering/` | 399 | Active — Python engineering tooling |
| `src/runtime/` | 376 | Active — Zephyr-based C runtime |
| `src/website/` | 12 | Active — portal generator |
| `tests/` | 425 | Active — test suites |
| `website/` | 11 | Active — static site assets |
| Root configs | 8 | Active — pyproject.toml, .gitignore, .gitattributes, REUSE.toml, CODEOWNERS |
| Root docs | 9 | Active — README, CHANGELOG, SECURITY, SUPPORT, CODE_OF_CONDUCT, AUTHORS, GOVERNANCE, CONTRIBUTING, LICENSE |

## 3. File Type Distribution

| Extension | Count | Purpose |
|---|---|---|
| `.py` | 929 | Python source, tests, tooling |
| `.md` | 422 | Documentation, architecture, design |
| `.c` | 186 | C runtime source |
| `.h` | 148 | C header files |
| `.json` | 104 | Schemas, data, configuration |
| `.txt` | 65 | Requirements, dependency pins |
| `.conf` | 51 | Other |
| `.yml` | 38 | CI workflows, configuration |
| `.csv` | 35 | Traceability, data |
| `.robot` | 29 | Other |
| `.mmd` | 24 | Other |
| `.svg` | 24 | Other |
| `.yaml` | 22 | CI workflows, configuration |
| `.sh` | 20 | Shell scripts |
| `.cpp` | 18 | Other |
| `.hpp` | 6 | Other |
| `.js` | 6 | Other |
| `(no ext)` | 4 | CMakeLists, Dockerfiles, configs |
| `.overlay` | 4 | Other |
| `.repl` | 3 | Other |

## 4. Component Classification

### 4.1 Active Components

| Component | Path | Purpose | Owner |
|---|---|---|---|
| Runtime core | `src/runtime/core/` | Zephyr-based embedded runtime with typed contracts | Platform |
| Runtime bindings | `src/runtime/core/bindings/` | CAN FD, FlexRay, UART, mailbox, native-app, commonapi | Platform |
| Runtime SDK | `src/runtime/core/sdk/` | Consumer SDK for host integration | Platform |
| Runtime CMake | `src/runtime/core/cmake/` | Build system modules for Zephyr integration | Platform |
| Zephyr tests | `src/runtime/core/zephyr-tests/` | 14 isolated Zephyr test configurations | Verification |
| Engineering tooling | `src/engineering/` | Python CLI and library for architecture, requirements, verification | Engineering |
| Local exchange | `src/engineering/local_exchange/` | H0/H1 engineering exchange (supplier ↔ recipient) | Engineering |
| Engineering pipeline | `src/engineering/pipeline/` | Pipeline execution framework | Engineering |
| Engineering services | `src/engineering/services/` | Service lifecycle management | Engineering |
| Engineering tooling/arch | `src/engineering/tooling/architecture/` | Architecture verification and tracing | Engineering |
| Engineering tooling/deps | `src/engineering/tooling/dependencies/` | Dependency monitoring and SBOM | Engineering |
| Engineering tooling/evidence | `src/engineering/tooling/evidence/` | Evidence collection and gap analysis | Engineering |
| Engineering tooling/governance | `src/engineering/tooling/governance/` | Governance record management | Engineering |
| Engineering tooling/publication | `src/engineering/tooling/publication/` | Portal and publication builder | Engineering |
| Engineering tooling/requirements | `src/engineering/tooling/requirements/` | Requirements verification and management | Engineering |
| Engineering tooling/simulation | `src/engineering/tooling/simulation/` | Simulation campaign tooling | Engineering |
| Engineering tooling/studio | `src/engineering/tooling/studio/` | Studio integration tooling | Engineering |
| Engineering tooling/verification | `src/engineering/tooling/verification/` | Verification workflow support | Engineering |
| Peripheral models | `simulation/peripheral-models/` | 13 Renode peripheral models | Simulation |
| Simulation providers | `simulation/providers/` | FlexRay, QEMU, SIL Kit, lockstep providers | Simulation |
| Renode peripherals | `simulation/renode/` | 15 Renode peripheral definitions | Simulation |
| Virtual lab | `simulation/virtual-lab/` | Orchestration, scenarios, topology, monitoring | Simulation |
| Vehicle simulation | `simulation/vehicle/` | Vehicle firmware, ROS service, models | Simulation |
| Interface schemas | `interfaces/schemas/` | JSON Schema draft 2020-12 contracts | Engineering |
| Portal website | `src/website/` | Engineering portal static site generator | Engineering |
| Static assets | `website/` | Static site assets and vendor files | Engineering |
| Docker lab | `docker/` | Ubuntu 24.04 container for virtual hardware lab | Infrastructure |
| CI workflows | `.github/workflows/` | 37+ GitHub Actions workflows | Infrastructure |

### 4.2 Shared Components

| Component | Shared Between | Notes |
|---|---|---|
| `docs/architecture/5.0.0/` | ZARC + ZARC-Studio | Architecture baseline referenced by both repos |
| `docs/requirements/5.0.0/` | ZARC + ZARC-Studio | Requirement register shared across repos |
| `interfaces/schemas/` | ZARC + ZARC-Studio | Schema contracts consumed by Studio tooling |

### 4.3 Historical/Deprecated/Duplicate/Orphaned Assessment

All tracked files serve an active purpose. The repository has been recently cleaned of legacy browser paths (migration commits in December 2026 retired duplicate browser Studio paths). No orphaned or duplicate file clusters were found. The standalone `tools/` directory and compatibility entry points have been removed; their replacements live under `src/engineering/tooling/`.

## 5. Detailed Subsystem Inventory

### 5.1 Runtime Core (376 files)

| Subdirectory | Files | Classification |
|---|---|---|
| *(root files)* | 3 | Active |
| `applications/` | 29 | Active |
| `bindings/` | 24 | Active |
| `cmake/` | 1 | Active |
| `include/` | 121 | Active |
| `sdk/` | 3 | Active |
| `src/` | 60 | Active |
| `tests/` | 80 | Active |
| `zephyr/` | 5 | Active |
| `zephyr-tests/` | 50 | Active |

### 5.2 Engineering Tooling (399 files)

| Subdirectory | Files | Classification |
|---|---|---|
| *(root files)* | 3 | Active |
| `local_exchange/` | 47 | Active |
| `pipeline/` | 6 | Active |
| `platform/` | 66 | Active |
| `services/` | 38 | Active |
| `simulation/` | 148 | Active |
| `tooling/` | 91 | Active |

### 5.3 Simulation (494 files)

| Subdirectory | Files | Classification |
|---|---|---|
| `hardware-validation/` | 4 | Active |
| `os-profiles/` | 18 | Active |
| `peripheral-models/` | 50 | Active |
| `processor-profiles/` | 10 | Active |
| `providers/` | 48 | Active |
| `renode/` | 94 | Active |
| `typed-observation-native/` | 7 | Active |
| `vehicle/` | 121 | Active |
| `virtual-lab/` | 142 | Active |

### 5.4 Test Suite (425 files)

| Subdirectory | Files | Classification |
|---|---|---|
| *(root files)* | 100 | Active |
| `engineering_services/` | 36 | Active |
| `fixtures/` | 22 | Active |
| `local_exchange/` | 45 | Active |
| `platform/` | 68 | Active |
| `simulation/` | 154 | Active |

### 5.5 Documentation (361 files)

| Subdirectory | Files | Classification |
|---|---|---|
| *(root files)* | 3 | Active |
| `architecture/` | 127 | Active |
| `design/` | 177 | Active |
| `guides/` | 6 | Active |
| `overview/` | 3 | Active |
| `requirements/` | 11 | Active |
| `research/` | 8 | Active |
| `standards/` | 4 | Active |
| `verification/` | 22 | Active |

### 5.6 CI/CD and GitHub Config (50 files)

| Subdirectory | Files | Classification |
|---|---|---|
| `ISSUE_TEMPLATE/` | 3 | Active |
| *(root files)* | 1 | Active |
| `allowed-signers/` | 1 | Active |
| `dependencies/` | 6 | Active |
| `scripts/` | 2 | Active |
| `workflows/` | 37 | Active |

## 6. Requirement Allocation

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

## 7. Test Coverage Assessment

| Area | Test Files | Coverage Notes |
|---|---|---|
| `tests/local_exchange/` | 45 | Unit tests for engineering exchange |
| `tests/simulation/` | 154 | TSN, peripheral, vehicle model tests |
| `tests/platform/` | 68 | Deployment profile and platform configuration tests |
| `tests/engineering_services/` | 36 | Service lifecycle tests |
| `tests/fixtures/` | 22 | Conformance and integration fixtures |
| `src/runtime/core/tests/` | Runtime C tests | Package consumer tests |
| `src/runtime/core/zephyr-tests/` | 14 configs | con-023, rt-002..020, svc-029 |
| `simulation/virtual-lab/tests/` | Virtual lab tests | Lab orchestration verification |
| Root `tests/` | ~86 standalone | Cross-cutting verification tests |

**Gaps:** No mutation testing framework. No coverage aggregation across C runtime and Python tooling. Zephyr tests require cross-compilation and cannot run on Windows hosts.

## 8. Dependency and License Assessment

- **Build system:** setuptools 84.1.0 (Python), CMake (C runtime)
- **Python:** requires-python >= 3.10, targets 3.12 in CI
- **Runtime:** Zephyr v4.2.0, Zephyr SDK 0.17.2, Renode 1.17.1
- **License:** MIT (LICENSE + LICENSES/MIT.txt), REUSE.toml for SPDX annotations
- **Dependency pinning:** 6 dependency files in `.github/dependencies/` with SHA-256 hash pins

## 9. Risk Register

| Risk | Severity | Mitigation |
|---|---|---|
| No runtime integration tests on Windows | Medium | CI uses ubuntu-latest; Windows developers cannot run Zephyr tests locally |
| Virtual lab requires Docker + Renode | Medium | Container-based lab reduces host dependency but requires Docker runtime |
| 28 interfaces all at "Planned" ICD status | High | Detailed design ICDs are needed before implementation can begin |
| Architecture baseline still "Draft" maturity | High | Formal baseline freeze pending independent review |
| No FMI/co-simulation integration | Medium | Architecture acknowledges this as an open item |
| Single-maintainer dependency | High | No succession or recovery transfer exercised; open risk per GOVERNANCE.md |

## 10. Prioritized Corrective Work Packages

| Priority | Work Package | Phase | Effort |
|---|---|---|---|
| P1 | Complete architecture baseline freeze | Phase D | High |
| P2 | Implement missing ICDs for critical interfaces | Phase D | High |
| P3 | Establish bidirectional requirement traceability verification | Phase C | Medium |
| P4 | Add FMI/co-simulation provider | Phase J | High |
| P5 | Physical correlation campaign for simulation models | Phase F | High |
| P6 | Standards applicability matrix (ISO 26262, 21434, AUTOSAR, ASAM) | Phase L | Medium |
| P7 | Security review of dependency chain | Phase N | Medium |
| P8 | Mutation testing framework for Python tooling | Phase O | Medium |
| P9 | Coverage aggregation across C runtime and Python | Phase O | Medium |
| P10 | Appoint independent custodian for succession | Phase Q | Low |

