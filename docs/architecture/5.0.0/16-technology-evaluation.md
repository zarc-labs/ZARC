# ARC-016 - Technology evaluation

Status: draft. Evidence cut-off: 2026-12-04.

## 1. Method

Each candidate technology is evaluated against requirement-derived criteria, not popularity:

| Criterion | Requirement anchor |
| --- | --- |
| Native real-time fitness on MCU-class targets | ZARC-RT-*, ZARC-SYS-001 |
| Contract separation from transport | ZARC-CON-*, ZARC-TEC-001 |
| Deterministic evidence and replay | ZARC-ADOPT-047, ZARC-VER-004 |
| Certification and safety artefact availability | ZARC-SAF-001, ZARC-ADOPT-024 |
| Licence and commercial viability | ZARC-ADOPT-031, ZARC-TEC-002 |
| Long-term maintenance and governance | ZARC-GOV-001, ZARC-GOV-002 |
| Offline and air-gapped build support | ZARC-ADOPT-035, ZARC-TEC-011 |
| Host/SDV integration without gating the core | ZARC-HOST-001..015 |
| Justification versus alternatives before owning | ZARC-TEC-002 |

Verification vocabulary for this chapter:

- **Verified in phase:** checked against a primary source on 2026-12-04 (GitHub API, repository licence file, or official site).
- **Cited:** primary source named, content not re-fetched this phase.
- **Assumption:** plausible but unverified; must be checked before a support claim.

No support claim in this package rests on an unverified assumption.

## 2. Operating systems and kernels

| Technology | Role | Evidence | Licence | Verdict | Source | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Zephyr | Native reference RTOS for core and MCU targets | Active upstream (pushed 2026-12-04), LTS programme, west/CMake, broad silicon support | Apache-2.0 | Adopt as native reference | github.com/zephyrproject-rtos/zephyr | Verified in phase |
| FreeRTOS | Alternative kernel behind admitted execution provider | Active upstream, MIT kernel | MIT | Reference alternative only; admitted per ZARC-TEC-010 | github.com/FreeRTOS/FreeRTOS-Kernel | Verified in phase |
| QNX | POSIX RTOS for HPC/zonal nodes | Commercial, safety-certified variants offered | Proprietary | Optional host-side provider; never required by core | qnx.com | Cited |
| Linux | HPC guest, tools host | GPL-2.0 kernel; driver and isolation variability | GPL-2.0 | Guest/host only, not real-time core | kernel.org | Cited |
| Android Automotive OS (AOSP) | Guest HMI and application lifecycle | AOSP is Apache-2.0; Google Automotive Services are optional and proprietary; VHAL and automotive HAL integration | Mixed | Guest only through broker/VHAL; no real-time or safety authority (ZARC-HOST-012) | source.android.com | Cited |
| AGL | Linux-based automotive distribution | Apache-2.0 project, reference integration | Apache-2.0 | Optional guest distribution; not core | automotivelinux.org | Cited |
| AUTOSAR Classic | Peer ECU standard (RTE, BSW) | Specification, membership-based; no single implementation licence | Spec access via AUTOSAR membership | Interop target, not implementation base | autosar.org | Cited |
| AUTOSAR Adaptive | HPC service platform (ara::com) | Specification; commercial and open implementations vary | Spec access via membership | Interop target for host bindings | autosar.org | Cited |
| SOAFEE | Cloud-native SDV architecture and reference implementation | Industry-led initiative, Arm-led, open reference implementation | Mixed open source | Reference for host/SDV direction; not a runtime dependency | soafee.io | Verified in phase (official site) |

Rationale for Zephyr as native reference: it satisfies MCU real-time use, has an open permissive licence, a pinned toolchain workflow (west/CMake), and a viable long-term governance path. The alternatives are kept alive behind the execution-provider admission contract rather than rejected outright (ZARC-TEC-010).

## 3. Middleware and communication

| Technology | Role | Evidence | Licence | Verdict | Source | Status |
| --- | --- | --- | --- | --- | --- | --- |
| SOME/IP | Service-oriented vehicle Ethernet binding | COVESA specification, wide automotive adoption | Open specification | Adopt as one binding profile, not the core model | covesa.global | Cited |
| DDS | Data-centric pub/sub for HPC and test | OMG specification; implementations differ in licence | Spec free; implementations vary | Optional binding behind contracts | omg.org | Cited |
| MQTT | Telemetry and off-board messaging | OASIS standard; Eclipse Paho EPL-2.0 | Spec free | Optional off-board binding only | oasis-open.org | Cited |
| CAN / CAN FD | Legacy and body network | ISO 11898-1; MCU controllers ubiquitous | ISO document paid | Mandatory interop through binding | iso.org | Cited |
| Automotive Ethernet | Backbone and zonal links | IEEE 802.3 family; TSN profiles | IEEE access | Adopt where allocated | ieee.org | Cited |
| ROS 2 | Robotics research and test tooling | Apache-2.0; active upstream | Apache-2.0 | Test/engineering tool only; not production core | ros.org | Cited |

The architecture does not choose a single middleware. It defines contracts and maps them onto bindings (ARC-008, ARC-009). This is deliberate: ZARC-TEC-001 requires domain logic independent of RTOS/vendor APIs, and ZARC-CON-018 requires each transport provider to publish ordering, delivery and failure mapping.

## 4. Simulation and verification tooling

| Technology | Role | Evidence | Licence | Verdict | Source | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Renode | Multi-node embedded simulation | MIT licence text in repo; active upstream; GitHub metadata "NOASSERTION" due to licence layout | MIT | Adopt for virtual execution provider | github.com/antmicro/renode | Verified in phase |
| QEMU | Instruction-level emulation | GPL-2.0; broad architecture support | GPL-2.0 | Optional provider for host builds | qemu.org | Cited |
| SIL Kit | Co-simulation orchestration for distributed systems | MIT; active upstream | MIT | Adopt for SIL orchestration where allocated | github.com/vectorgrp/sil-kit | Verified in phase |
| CARLA | Scenario-level vehicle simulation | MIT simulator; Unreal Engine dependency has separate terms | MIT + UE terms | Optional environment provider for scenario tests | github.com/carla-simulator/carla | Verified in phase (repo licence) |
| FMI/FMU | Tool-independent model exchange and co-simulation | Modelica Association standard, FMI 3.0 | Spec free; tools vary | Adopt as the co-simulation interface | fmi-standard.org | Cited |
| ASAM MCD-2 MC / ODX / SOVD | Calibration, diagnostic and service descriptions | ASAM standards, membership/licence terms | Paid/member documents | Interop targets for engineering exchange | asam.net | Cited |

Renode licence note: the repository `LICENSE` states MIT, but GitHub's detector reports NOASSERTION. Any commercial use must read the licence file, not the badge. This is recorded as a due-diligence item, not a blocker.

## 5. Platforms, cloud-native and OTA

| Technology | Role | Evidence | Licence | Verdict | Source | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Cloud-native (containers, Kubernetes patterns) | Host orchestration and fleet services | CNCF ecosystem; Kubernetes Apache-2.0 | Mixed Apache-2.0 | Optional host/fleet layer; not in core image | cncf.io | Cited |
| OCI container guest | Non-real-time host workloads | OCI image and runtime specifications; Kubernetes patterns | Open specifications | Guest only; never the MCU core; isolation evidence is host-specific | opencontainers.org | Cited |
| Uptane | OTA security framework | Open framework, widely referenced in automotive OTA | Open specification | Design reference for update security | uptane.github.io | Cited |
| A/B and recovery slots | Update recovery mechanism | Implemented by RAUC (LGPL-2.1) and SWUpdate (GPL-2.0) | Mixed copyleft | Mechanism selected per product; recovery paths approved (ZARC-TEC-004) | rauc.io, swebuild.de | Cited |
| COVESA VSS | Vehicle signal naming and schema | MPL-2.0 repositories; versioned schema | MPL-2.0 | Adopt for twin/visualization mapping (ZARC-ADOPT-019) | covesa.global | Cited |
| Digital twin patterns | Telemetry mirror and simulation coupling | No single standard; ISO 23247 exists for manufacturing twins | Varies | Architecture construct only (ARC-014) | iso.org | Cited |

## 6. AI tooling

| Technology | Role | Evidence | Licence | Verdict | Source | Status |
| --- | --- | --- | --- | --- | --- | --- |
| TFLite Micro / ONNX Runtime / vendor NPU runtimes | Local inference providers | Multiple open and vendor options | Mixed | Admitted per model registry and budgets | vendor docs | Cited |
| MLPerf Tiny | Benchmark methodology | MLCommons benchmark suite | Open benchmark | Adopt for benchmark reporting (ZARC-ADOPT-070) | mlcommons.org | Cited |
| External AI engineering tools | Engineering assistance | Vendor services with data-handling terms | Commercial terms | Permitted only after data/confidentiality allocation (ZARC-ENG-023) | vendor terms | Assumption until product decision |

No inference runtime is mandated. The AI boundary (ARC-015) is runtime-agnostic by design so a model provider can be replaced without changing authority rules.

## 7. Rejected or deferred options

- **AUTOSAR Classic as the implementation base:** rejected for the core because it would impose a large BSW footprint, membership-driven specification access and a different contract model, conflicting with the single-MCU minimal core (ZARC-PRF-002) and native Zephyr SDK (ZARC-TEC-011). Retained as an interop target.
- **Single mandatory middleware (DDS everywhere):** rejected because MCU-class targets cannot carry a full DDS stack within minimal budgets; contracts plus binding profiles satisfy the same needs with less footprint.
- **ROS 2 in production paths:** rejected; its execution model and dependency set do not meet MCU real-time and certification expectations. Retained for test tooling.
- **Cloud-native runtime inside the controller:** rejected for core; host/fleet services may use it outside the real-time boundary.

## 8. Consequences and open items

- Each adopted technology needs a pinned version, licence review and support statement before a support claim (ZARC-PRF-003, ZARC-ASR-008).
- The alternatives register required by ZARC-TEC-002 must record version, licence, maintainership and exit path per candidate; this chapter is the seed, not the maintained register.
- Commercial terms for QNX, AUTOSAR documents, ASAM documents and CARLA's Unreal dependency must be validated for each target market before pricing claims.
- AAOS guest use requires a licence decision covering AOSP, optional Google services and any bundled third-party application; SOAFEE and OCI container use require the same per-market check. None of these change the core runtime or the authority boundary.
- Compatibility with an industry stack reference (ARC-029) is not a support statement; support requires a pinned version and a declared evidence set (ARC-030).

## Owner direction — reuse-first technology selection

The [approved direction](../../governance/reuse-first-technology-selection-2026-12-12.json) retains the existing ARC-016/017/025 evaluation routes and requires a reproducible work-package comparison under ZARC-TEC-002 before new capability ownership. Reuse actual source implementations and native providers where admitted. Cost and footprint tradeoffs do not waive mandatory gates. No dependency, framework, licence or qualified support claim is changed by this direction.
