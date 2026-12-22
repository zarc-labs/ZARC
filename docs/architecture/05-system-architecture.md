# ARC-005 - System architecture

Status: draft. Views: VIEW-005 (functional), VIEW-006 (logical), VIEW-008 (deployment), VIEW-009 (hardware).

## 1. Architecture style

ZARC is a **layered, contract-centric embedded platform** with optional profile services:

```
+--------------------------------------------------------------+
| Engineering exchange tools (H0/H1)   | Profile services (P)   |
| adapters, packages, evidence tools   | update, diag, AI, host |
+--------------------------------------------------------------+
| Services: lifecycle-managed components behind typed contracts |
+--------------------------------------------------------------+
| Contract runtime + transport abstraction + evidence recorder  |
+--------------------------------------------------------------+
| Zephyr kernel, drivers, MPU/MMU, time base (native reference) |
+--------------------------------------------------------------+
| MCU / SoC + board support (reference platform kit)            |
+--------------------------------------------------------------+
```

The layering above is the intended direction for the target runtime, not a measured property of
the Python packages in this repository. For the target: portable domain logic depends on
contracts; contracts depend on the runtime; the runtime depends on Zephyr and board support.
Profile services depend on the same contracts and never bypass the runtime. Tool-side components
are offline and have no runtime dependency. That rule is design intent for include direction in
`src/runtime/` (ZARC-TEC-001, ZARC-PL-002); it is **not** mechanically verified there. This
sentence previously asserted the rule "is checked where it is mechanically visible", which
contradicted [package-layering](package-layering.md) §3.1, "Claim boundary for the runtime include
direction", which states that no gate in this checkout parses `#include` directives in
`src/runtime/` or scores their direction. §3.1 is the accurate statement and is the one that stands.

For `src/engineering/`, import direction is generated from the tree and gated rather than asserted
here. Measured on the current baseline, several package pairs import each other (`services` and
`local_exchange`, `platform` and `services`, `platform` and `simulation`, among others), so no
downward layer order holds at package level; the packages are collaborative. Module-level imports
are acyclic. See the [package layering model](package-layering.md) for the exhaustive declared
edge list and the CI gate that keeps this view honest.

## 2. Functional decomposition

| Function | Description | Components | Capability |
| --- | --- | --- | --- |
| F-01 Contract authoring and governance | version, validate, publish schemas | CMP-001 | CAP-04 |
| F-02 Contract execution | typed invoke/event, version checks | CMP-002 | CAP-04 |
| F-03 Composition and admission | manifest resolution, rule validation, identity reconciliation | CMP-007, CMP-008 | CAP-08 |
| F-04 Lifecycle | registration, ordered start/stop, fault policy | CMP-003 | CAP-05 |
| F-05 Real-time execution | scheduling, partitioning, deadline classes — run-time enforcement DELEGATED TO ZEPHYR; ZARC supplies analysis and observation | CMP-004 | CAP-06 |
| F-06 Timing observation | misses, headroom, queue occupancy | CMP-005 | CAP-06 |
| F-07 Resource ownership | single owner, arbitration, authority phases | CMP-006 | CAP-07 |
| F-08 Transport | binding-neutral send/event plus CAN/Ethernet adapters | CMP-009..011 | CAP-09 |
| F-09 Evidence capture | immutable records and bundles | CMP-012 | CAP-10 |
| F-10 Evidence verification | offline digest/signature/replay checks | CMP-013 | CAP-10 |
| F-11 Test fixtures and conformance | SIL/HIL fixtures, conformance kit | CMP-014, CMP-027 | CAP-22 |
| F-12 Safety supervision | heartbeat, plausibility, safe state | CMP-015 | CAP-11 |
| F-13 Security services | identity, keys, crypto, access | CMP-016 | CAP-12 |
| F-14 Update and integrity | staged verify/activate/rollback | CMP-017 | CAP-13 |
| F-15 Diagnostics | fault records, sessions, health | CMP-018 | CAP-13 |
| F-16 Host integration | broker/partition/VHAL mappings | CMP-019 | CAP-14 |
| F-17 Simulation and twin | virtual backend, twin exchange | CMP-020, CMP-021 | CAP-15 |
| F-18 AI boundary | proposals, policy gate, model registry | CMP-022, CMP-023 | CAP-16 |
| F-19 Engineering exchange | read-only adapters, signed packages | CMP-024, CMP-025 | CAP-02 |
| F-20 Specification publication | catalog, docs, support matrix | CMP-026 | CAP-03 |
| F-21 Reference platform | board/electrical/peripheral integration | CMP-030 | CAP-23 |
| F-22 Governance records | baseline, change, review, provenance | CMP-028, CMP-029 | CAP-01/18/21 |

## 3. Logical component view

Components and their requirement load (rows in `traceability.csv`):

| Component | Requirements | Component | Requirements |
| --- | --- | --- | --- |
| CMP-001 Contract Registry | 3 | CMP-016 Security Services | 16 |
| CMP-002 Contract Runtime | 21 | CMP-017 Update Manager | 8 |
| CMP-003 Lifecycle Manager | 16 | CMP-018 Diagnostics | 16 |
| CMP-004 Scheduler/Partitions | 20 | CMP-019 Host Adapter | 18 |
| CMP-005 Timing Monitor | 11 | CMP-020 Virtual Backend | 11 |
| CMP-006 Resource Ownership | 9 | CMP-021 Digital Twin | 2 |
| CMP-007 Manifest Resolver | 9 | CMP-022 AI Gate | 19 |
| CMP-008 Configuration Validator | 17 | CMP-023 Model Registry | 1 |
| CMP-009 Transport Abstraction | 22 | CMP-024 Engineering Adapter | 15 |
| CMP-010 CAN Binding | 3 | CMP-025 Exchange Package | 4 |
| CMP-011 Ethernet Binding | 9 | CMP-026 Spec/Profile Tooling | 11 |
| CMP-012 Evidence Recorder | 13 | CMP-027 Conformance Kit | 5 |
| CMP-013 Evidence Verifier | 7 | CMP-028 Governance Records | 30 |
| CMP-014 Fixture Library | 2 | CMP-029 Provenance Register | 13 |
| CMP-015 Safety Mechanisms | 14 | CMP-030 Reference Platform Kit | 16 |

Requirements with no component (19) are process, document or portfolio obligations allocated through CMP-028/- or the programme; see `traceability.csv`.

**CMP-004 delegation of scope.** CMP-004 carries `Implementation_Status = EXTERNAL_DELEGATED`
in `components.csv`. CPU and memory partitioning, deadline-class enforcement and the
isolation of critical from non-critical work are performed by the Zephyr kernel scheduler
and memory partition subsystem at run time; they are not provided by the ZARC native
library. What ZARC itself implements is limited to the static analysis and observation
helpers in `src/runtime/core/include/zarc/scheduling.h` (`zarc_schedule_analyze` is a
fixed-point response-time recurrence for one preemptive fixed-priority core and
`zarc_schedule_observe` accumulates per-epoch deadline-miss and overrun samples) plus the
reserved-versus-bulk route selection with a bounded core burst in
`zarc_native_run_next` (`src/runtime/core/src/native_queue.c`), which orders dispatch among
already-admitted local routes and reserves no processor or memory for the target. The 20
requirement allocations to CMP-004 state this in their `Review_Note`. No part of the
delegated behaviour has been demonstrated on hardware or in a Zephyr build from this
revision; `HARDWARE_DEMONSTRATION` is recorded as `NOT RUN`. The
`verify_component_delegation` gate keeps the component record and those allocations
consistent.

Dependency rules:

- CMP-002/009/010/011 never depend upward on services; bindings are leaves.
- CMP-003 depends on CMP-007 for descriptors and CMP-006 for resource claims.
- CMP-012 depends on CMP-005 and CMP-003 for observations; it never controls them.
- CMP-015 may stop safety-relevant services through declared interfaces, not by direct hardware access.
- CMP-022 cannot call CMP-010/011/015 directly; accepted proposals travel through contracts and consumer policy.

## 4. Physical view

| Deployment class | Composition | Profiles | Notes |
| --- | --- | --- | --- |
| Single automotive MCU | Zephyr image + board support + reference kit | Core, LAB, P-PLATFORM | Mandatory baseline; 10 ms class, 20 % headroom, <80 % queues. |
| Resource-constrained MCU | Reduced core with minimal services | P-PLATFORM | Budget admission rejects configurations without headroom (ZARC-ADOPT-053). |
| Heterogeneous SoC | Real-time domain plus accelerators/DSP/NPU | P-PLATFORM/P-ACCEL | Accelerator contracts and admission (ZARC-RT-029, ZARC-PL-018). |
| Zonal/hybrid | Multiple controllers and gateway bindings | P-ZONAL | End-to-end budgets (ZARC-ENG-038), zonal traffic classes (ZARC-NET-007). |
| HPC + hypervisor | ZARC services in guest partitions | P-HPC, P-AAOS | Broker-mediated host link, substantiated isolation (ZARC-HOST-011); AAOS has no real-time authority (ZARC-HOST-012). |
| Service-oriented vehicle | Broker, contracted services and Ethernet bindings | P-SDV, P-BROKER | Binding edition remains open under CR-004 (ZARC-CON-018). |
| SIL/virtual | Host build plus simulated environment | P-VIRTUAL, LAB | Simulated evidence tagged; no physical correlation claim. |
| HIL | Target plus fixtures | LAB, P | Physical evidence; fixture control interface. |
| Offline engineering host | Adapters, packages, spec tooling, verifier | H0, H1, D | No network or hosted account required. |

Profile names map to concrete component and interface selections in ARC-030. VIEW-023 shows central, zonal and HPC compute placement. A profile is an architecture selection, not a pre-validated product configuration; evidence remains configuration-specific.

## 5. End-to-end flows

**H0 local input check:** native export → CMP-024 read-only import → contract/fact mapping → CMP-025 package assembly → CMP-013 verification → CMP-012 evidence. Runs offline; no kernel or board required (ZARC-ENG-017, ZARC-R3-AD-01).

**LAB execution:** manifest → CMP-008 admission → CMP-007 resolution → CMP-003 service start → CMP-004 scheduling (run-time dispatch DELEGATED TO ZEPHYR; ZARC contributes the response-time analysis and observation helpers only); CMP-005 records timing; CMP-012 records configuration/evidence; CMP-013 verifies the bundle.

**Exchange handoff (H1):** supplier package → recipient CMP-013 verification → matched comparison → decision record. Source evidence and recipient acceptance remain separate (ZARC-ENG-009).

**Update (P-UPDATE):** signed package → CMP-017 authenticity/compatibility admission → staged activation → CMP-018 health reporting → rollback on failure (ZARC-ASR-006/007).

**AI (P-AI):** model registry → CMP-022 authentication and policy gate → typed proposal → consumer/safety policy. Inference failure leaves independent functions running (ZARC-ADOPT-054).

**Diagnostics (P-DIAG):** CMP-018 fault records → declared diagnostic binding → tester; retention and availability policy enforced (ZARC-SVC-009/025/026).

**Fleet handoff (P-FLEET):** CMP-012 selected telemetry → disclosure control → external backend; update campaign state is exchanged through INT-013/INT-014. No mandatory embedded fleet cloud is assumed (ZARC-HOST-014/015).

**Manufacturing (P-MANUFACTURING):** unit identity and configuration → CMP-016 provisioning → CMP-008 binding validation → CMP-030 end-of-line checks → provisioning record. Line equipment and MES remain external (ZARC-ADOPT-009/077).

## 6. Physical and logical consistency

- Every logical component has a deployment class or is explicitly offline-only (CMP-001/013/014/023-027/029/030).
- Every interface has a provider and consumer and appears in `interfaces.csv`; physical transports appear only in binding components.
- Every requirement allocated to a component appears in at least one capability; unallocated capabilities and components are zero (traceability report).

## 7. Failure and degradation principles

Fail closed for admission, security decisions and evidence verification. Fail contained for services (independent functions continue). Fail safe only where a product-defined safe state exists and is allocated; ZARC does not invent safe states. Degrade explicitly for optional profiles (update, diagnostics, AI, host, twin) by reporting unavailable states rather than silently continuing.
