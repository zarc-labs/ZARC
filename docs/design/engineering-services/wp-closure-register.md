# Work-package closure register

**Generated file.** `python -m engineering.tooling.governance.wp_closure` rewrites it;
`--check` fails when the committed copy no longer matches the register.

- Baseline: **ZARC 3.0.0**
- Assessed against revision: `8dc466cf90c6ce3d0683b2635b0021dd4450b69b` (resolved against this checkout; commit date 2026-12-10T06:40:40-05:00)
- Work packages: **18**; recorded closure activities: **323**
- Status vocabulary: `NOT STARTED`, `IN PROGRESS`, `PARTIALLY IMPLEMENTED`,
  `IMPLEMENTED — NOT VERIFIED`, `VERIFIED — SCOPED`, `BLOCKED`, `COMPLETE`.

A package status is the weakest status of its started activities. It is computed,
never authored, so a package cannot outrun the activities beneath it. Unstarted
activities are listed in the tally below and prevent `COMPLETE`. A package that
records a blocker can never be `COMPLETE`: an external dependency is not closable
by editing this repository.

## Closure by work package

| WP | Work package | Status | Activities | Not started | Unverified | Blocked |
| --- | --- | --- | --- | --- | --- | --- |
| WP-01 | Final integration | PARTIALLY IMPLEMENTED | 15 | 0 | 6 | 1 |
| WP-02 | Requirement implementation assessment | PARTIALLY IMPLEMENTED | 15 | 1 | 3 | 0 |
| WP-03 | Detailed design | PARTIALLY IMPLEMENTED | 15 | 0 | 1 | 1 |
| WP-04 | Native contract | PARTIALLY IMPLEMENTED | 15 | 0 | 0 | 0 |
| WP-05 | Lifecycle and resources | PARTIALLY IMPLEMENTED | 18 | 0 | 0 | 0 |
| WP-06 | Engineering orchestration | PARTIALLY IMPLEMENTED | 16 | 0 | 0 | 0 |
| WP-07 | Configuration | PARTIALLY IMPLEMENTED | 15 | 0 | 2 | 0 |
| WP-08 | Provider control | PARTIALLY IMPLEMENTED | 16 | 0 | 0 | 0 |
| WP-09 | Evidence | PARTIALLY IMPLEMENTED | 18 | 0 | 0 | 1 |
| WP-10 | Distributed simulation | PARTIALLY IMPLEMENTED | 16 | 0 | 0 | 0 |
| WP-11 | Communication and diagnostics | PARTIALLY IMPLEMENTED | 24 | 0 | 1 | 0 |
| WP-12 | Twin | PARTIALLY IMPLEMENTED | 16 | 0 | 0 | 0 |
| WP-13 | AI | PARTIALLY IMPLEMENTED | 20 | 0 | 0 | 0 |
| WP-14 | Safety/security | PARTIALLY IMPLEMENTED | 22 | 0 | 0 | 1 |
| WP-15 | Deployment/recovery | PARTIALLY IMPLEMENTED | 18 | 0 | 0 | 0 |
| WP-16 | Measurement | PARTIALLY IMPLEMENTED | 20 | 1 | 0 | 0 |
| WP-17 | Physical reference | PARTIALLY IMPLEMENTED | 20 | 15 | 0 | 1 |
| WP-18 | Independent interoperability | PARTIALLY IMPLEMENTED | 24 | 15 | 0 | 1 |

## Layer separation

Completion is reported per layer. Only the first two are addressed by this
register; the rest stay explicitly unclaimed.

| Layer | State |
| --- | --- |
| Development completeness | the register below |
| Scoped verification | per-activity status and its named evidence |
| Physical qualification | NOT RUN: needs authorized hardware (WP-17) |
| Formal approval | NOT RECORDED: an accountable signer is required |
| Independent acceptance | NOT RUN: needs an independent organization (WP-18) |
| Production readiness | NOT CLAIMED |
| Standardization recognition | NOT CLAIMED |

## WP-01 — Final integration

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Establish a reproducible, continuously verified main branch.

**Exit evidence required:** Required CI passes at the exact main revision, controlled artifacts remain intact, and every failure or deferred gate has an explicit disposition.

**Repository evidence for this package:**

- `.github/workflows/verify.yml`
- `src/engineering/tooling/verification/aggregate_verification.py`
- `docs/verification/integration-status.md`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-01.01 | Correct the RT-010 Zephyr compilation failure. | PARTIALLY IMPLEMENTED |
| WP-01.02 | Execute all 12 native simulator configurations successfully. | PARTIALLY IMPLEMENTED |
| WP-01.03 | Restore automatic verification on main. | IMPLEMENTED — NOT VERIFIED |
| WP-01.04 | Restore or formally reconcile all 27 aggregate verification gates. | IMPLEMENTED — NOT VERIFIED |
| WP-01.05 | Verify requirements, clauses, manifest and publications. | IMPLEMENTED — NOT VERIFIED |
| WP-01.06 | Execute architecture and terminology validation. | IMPLEMENTED — NOT VERIFIED |
| WP-01.07 | Execute full Python and native C/C++ regressions. | PARTIALLY IMPLEMENTED |
| WP-01.08 | Execute static analysis, sanitizer and structural coverage checks. | PARTIALLY IMPLEMENTED |
| WP-01.09 | Establish reproducible builds and dependency locking. | PARTIALLY IMPLEMENTED |
| WP-01.10 | Enforce applicable PR verification and merge protection. | BLOCKED |
| WP-01.11 | Verify public portal generation and deployed content. | IMPLEMENTED — NOT VERIFIED |
| WP-01.12 | Review active-tree hygiene, obsolete references and documentation. | PARTIALLY IMPLEMENTED |
| WP-01.13 | Preserve existing approved artifacts, tags and historical evidence. | IMPLEMENTED — NOT VERIFIED |
| WP-01.14 | Generate exact-revision consolidated verification results. | PARTIALLY IMPLEMENTED |
| WP-01.15 | Complete controlled signing and release procedures where applicable. | PARTIALLY IMPLEMENTED |

**External blockers:**

- `WP-01.10` — missing: Branch protection and required-check enforcement on main.
  - Why: main reported no protection rule, so a merge could bypass the aggregate gate.
  - Authority: Repository administrator.
  - Preparation: The 27 aggregate gates and their workflow files are present and reviewed; the rule text is ready to apply.
  - Closing evidence: A recorded protection rule on main requiring the aggregate verification check.

Activity statuses: PARTIALLY IMPLEMENTED 8, IMPLEMENTED — NOT VERIFIED 6, BLOCKED 1.


## WP-02 — Requirement implementation assessment

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Establish actual implementation and verification completeness for every controlled obligation.

**Exit evidence required:** Every obligation has a current assessment, reviewed allocation, appropriate implementation or justified disposition, and a traceable verification plan.

**Repository evidence for this package:**

- `docs/design/engineering-services/candidate-implementation-links.json`
- `docs/design/engineering-services/implementation-assessments.json`
- `docs/verification/requirements-gap-analysis.md`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-02.01 | Review all 380 requirements individually. | PARTIALLY IMPLEMENTED |
| WP-02.02 | Review all 46 scoped clauses independently. | PARTIALLY IMPLEMENTED |
| WP-02.03 | Reconcile all 426 technical assessment records. | PARTIALLY IMPLEMENTED |
| WP-02.04 | Map stakeholder needs to requirements and acceptance criteria. | IMPLEMENTED — NOT VERIFIED |
| WP-02.05 | Verify architecture, component and interface allocations. | PARTIALLY IMPLEMENTED |
| WP-02.06 | Establish function-level source traceability. | PARTIALLY IMPLEMENTED |
| WP-02.07 | Identify missing, partial and redundant implementations. | PARTIALLY IMPLEMENTED |
| WP-02.08 | Map positive, negative and boundary test cases. | PARTIALLY IMPLEMENTED |
| WP-02.09 | Resolve the 70 unassigned verification workflows. | NOT STARTED |
| WP-02.10 | Map the six recently integrated native modules. | PARTIALLY IMPLEMENTED |
| WP-02.11 | Validate native source and test selectors. | IMPLEMENTED — NOT VERIFIED |
| WP-02.12 | Reconcile exact-revision execution evidence. | PARTIALLY IMPLEMENTED |
| WP-02.13 | Identify applicable physical and external verification gates. | PARTIALLY IMPLEMENTED |
| WP-02.14 | Implement bidirectional change-impact analysis. | IMPLEMENTED — NOT VERIFIED |
| WP-02.15 | Maintain an accountable obligation closure register. | PARTIALLY IMPLEMENTED |

Activity statuses: NOT STARTED 1, PARTIALLY IMPLEMENTED 11, IMPLEMENTED — NOT VERIFIED 3.


## WP-03 — Detailed design

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Translate architecture decisions into complete implementation contracts.

**Exit evidence required:** Reviewed component designs and ICDs, dispositioned decisions, consistent architecture views and an independently reviewed candidate baseline.

**Repository evidence for this package:**

- `docs/design/engineering-services/component-detailed-design.md`
- `docs/design/engineering-services/interface-control-documents.md`
- `docs/architecture/28-architecture-finalization.md`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-03.01 | Complete all 30 component detailed designs. | PARTIALLY IMPLEMENTED |
| WP-03.02 | Complete all 28 interface control documents. | PARTIALLY IMPLEMENTED |
| WP-03.03 | Define component responsibilities and boundaries. | PARTIALLY IMPLEMENTED |
| WP-03.04 | Specify module structure and public APIs. | PARTIALLY IMPLEMENTED |
| WP-03.05 | Specify state machines and lifecycle transitions. | PARTIALLY IMPLEMENTED |
| WP-03.06 | Define data models, schemas and serialization. | PARTIALLY IMPLEMENTED |
| WP-03.07 | Define ownership, authority and concurrency rules. | PARTIALLY IMPLEMENTED |
| WP-03.08 | Define timing, memory and capacity contracts. | PARTIALLY IMPLEMENTED |
| WP-03.09 | Define error handling and recovery behavior. | PARTIALLY IMPLEMENTED |
| WP-03.10 | Review all 20 architecture decision records. | IMPLEMENTED — NOT VERIFIED |
| WP-03.11 | Disposition the 17 recorded change requests through authorized owners. | PARTIALLY IMPLEMENTED |
| WP-03.12 | Review all 23 architecture risks. | PARTIALLY IMPLEMENTED |
| WP-03.13 | Complete AF-01 through AF-15 architecture finalization. | PARTIALLY IMPLEMENTED |
| WP-03.14 | Regenerate and review architecture views. | PARTIALLY IMPLEMENTED |
| WP-03.15 | Obtain independent architecture review and formal freeze. | BLOCKED |

**External blockers:**

- `WP-03.15` — missing: An independent architecture review and a formal baseline freeze.
  - Why: An AI reviewer cannot record an independent review or a freeze on behalf of an accountable person.
  - Authority: The accountable architecture owner and an independent reviewer.
  - Preparation: The 30 component designs, 28 ICDs, 20 ADRs, 23 risks, 17 change requests and 15 finalization activities are recorded and open for review.
  - Closing evidence: A signed review record naming reviewer, scope, revision and disposition, plus the freeze decision.

Activity statuses: PARTIALLY IMPLEMENTED 13, IMPLEMENTED — NOT VERIFIED 1, BLOCKED 1.


## WP-04 — Native contract

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Complete the portable, bounded and transport-independent native programming contract.

**Exit evidence required:** Reviewed native API, bounded resource behavior, interoperability fixtures and reproducible host and selected target verification.

**Repository evidence for this package:**

- `docs/design/engineering-services/native-core.md`
- `src/runtime/core/include/zarc/core.h`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-04.01 | Finalize the supported C/C++ API. | PARTIALLY IMPLEMENTED |
| WP-04.02 | Define supported POSIX compatibility boundaries. | PARTIALLY IMPLEMENTED |
| WP-04.03 | Finalize the versioned schema and type system. | PARTIALLY IMPLEMENTED |
| WP-04.04 | Implement bounded serialization and deserialization. | PARTIALLY IMPLEMENTED |
| WP-04.05 | Complete selected CBOR schema validation. | PARTIALLY IMPLEMENTED |
| WP-04.06 | Complete synchronous and asynchronous invocation. | PARTIALLY IMPLEMENTED |
| WP-04.07 | Complete request-response correlation. | PARTIALLY IMPLEMENTED |
| WP-04.08 | Complete event publication and subscription semantics. | PARTIALLY IMPLEMENTED |
| WP-04.09 | Implement bounded queues and backpressure. | PARTIALLY IMPLEMENTED |
| WP-04.10 | Enforce deadlines, sequence and epoch handling. | PARTIALLY IMPLEMENTED |
| WP-04.11 | Complete observation freshness and quality semantics. | PARTIALLY IMPLEMENTED |
| WP-04.12 | Maintain admission versus physical feedback separation. | PARTIALLY IMPLEMENTED |
| WP-04.13 | Complete session and compatibility handling. | PARTIALLY IMPLEMENTED |
| WP-04.14 | Establish native API and ABI compatibility tests. | PARTIALLY IMPLEMENTED |
| WP-04.15 | Verify SDK installation and independent consumption. | PARTIALLY IMPLEMENTED |

Activity statuses: PARTIALLY IMPLEMENTED 15.


## WP-05 — Lifecycle and resources

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Establish deterministic lifecycle and resource ownership across supported controllers.

**Exit evidence required:** Tested runtime lifecycle, resource ownership, bounded failure behavior and actual platform integration.

**Repository evidence for this package:**

- `src/runtime/core/include/zarc/scheduling.h`
- `src/engineering/services/lifecycle_supervision.py`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-05.01 | Complete dependency-ordered service initialization. | PARTIALLY IMPLEMENTED |
| WP-05.02 | Implement actual hardware readiness callbacks. | PARTIALLY IMPLEMENTED |
| WP-05.03 | Complete startup, operation, quiescence and shutdown. | PARTIALLY IMPLEMENTED |
| WP-05.04 | Complete vehicle operating-mode transitions. | PARTIALLY IMPLEMENTED |
| WP-05.05 | Complete power-domain sequencing and fallback. | PARTIALLY IMPLEMENTED |
| WP-05.06 | Complete sleep, wake and power management. | PARTIALLY IMPLEMENTED |
| WP-05.07 | Complete peripheral ownership and arbitration. | PARTIALLY IMPLEMENTED |
| WP-05.08 | Establish bounded memory and execution allocation. | PARTIALLY IMPLEMENTED |
| WP-05.09 | Complete thread and runnable scheduling. | PARTIALLY IMPLEMENTED |
| WP-05.10 | Complete SMP and processor affinity handling. | PARTIALLY IMPLEMENTED |
| WP-05.11 | Complete locking and synchronization contracts. | PARTIALLY IMPLEMENTED |
| WP-05.12 | Integrate Zephyr zbus communication. | PARTIALLY IMPLEMENTED |
| WP-05.13 | Complete DMA ownership and buffer lifecycle. | PARTIALLY IMPLEMENTED |
| WP-05.14 | Complete watchdog supervision. | PARTIALLY IMPLEMENTED |
| WP-05.15 | Establish fault propagation and containment. | PARTIALLY IMPLEMENTED |
| WP-05.16 | Complete redundant ownership and failover. | PARTIALLY IMPLEMENTED |
| WP-05.17 | Verify autonomous operation during host or network loss. | PARTIALLY IMPLEMENTED |
| WP-05.18 | Complete broker-mediated host and guest resource access. | PARTIALLY IMPLEMENTED |

Activity statuses: PARTIALLY IMPLEMENTED 18.


## WP-06 — Engineering orchestration

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Complete the engineering workflow from supplier input to verified output and controlled change.

**Exit evidence required:** Reproducible H0-01 through H0-04 results, unchanged input artifacts, validated evidence packages and correct permission decisions.

**Repository evidence for this package:**

- `docs/design/local-engineering/DD-006-requirement-allocation.csv`
- `src/engineering/local_exchange/engineering_studio.py`
- `docs/design/local-engineering/studio-source-gap-register.md`
- `src/engineering/local_exchange/studio_desktop.py`
- `src/engineering/local_exchange/studio_project.py`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-06.01 | Complete the H0 read-only input adapter. | PARTIALLY IMPLEMENTED |
| WP-06.02 | Complete the versioned schema registry. | PARTIALLY IMPLEMENTED |
| WP-06.03 | Complete configuration validation. | PARTIALLY IMPLEMENTED |
| WP-06.04 | Complete the traceability engine. | PARTIALLY IMPLEMENTED |
| WP-06.05 | Complete change-impact analysis. | PARTIALLY IMPLEMENTED |
| WP-06.06 | Complete permission processing. | PARTIALLY IMPLEMENTED |
| WP-06.07 | Complete package generation. | PARTIALLY IMPLEMENTED |
| WP-06.08 | Complete the offline verifier. | PARTIALLY IMPLEMENTED |
| WP-06.09 | Complete engineering report generation. | PARTIALLY IMPLEMENTED |
| WP-06.10 | Complete the test framework. | PARTIALLY IMPLEMENTED |
| WP-06.11 | Integrate selected build, test and analysis tools. | PARTIALLY IMPLEMENTED |
| WP-06.12 | Enforce mandatory verification before evidence admission. | PARTIALLY IMPLEMENTED |
| WP-06.13 | Implement incremental re-verification following changes. | PARTIALLY IMPLEMENTED |
| WP-06.14 | Verify offline operation and confidentiality boundaries. | PARTIALLY IMPLEMENTED |
| WP-06.15 | Verify developer onboarding and the first verified build. | PARTIALLY IMPLEMENTED |
| WP-06.16 | Prepare real supplier input integration without altering source artifacts. | PARTIALLY IMPLEMENTED |

Activity statuses: PARTIALLY IMPLEMENTED 16.


## WP-07 — Configuration

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Make all supported software, hardware and tool configurations explicit and reproducible.

**Exit evidence required:** Reproducible admitted configurations, reviewed dependencies and successful configuration-matrix verification.

**Repository evidence for this package:**

- `src/engineering/services/configuration_applicability.py`
- `docs/design/configuration-snapshot.md`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-07.01 | Define the canonical product configuration manifest. | PARTIALLY IMPLEMENTED |
| WP-07.02 | Finalize deployment profile selections. | PARTIALLY IMPLEMENTED |
| WP-07.03 | Define hardware and board capability descriptions. | PARTIALLY IMPLEMENTED |
| WP-07.04 | Pin compilers, RTOS versions and SDKs. | IMPLEMENTED — NOT VERIFIED |
| WP-07.05 | Pin provider and protocol versions. | PARTIALLY IMPLEMENTED |
| WP-07.06 | Establish software dependency identity. | PARTIALLY IMPLEMENTED |
| WP-07.07 | Establish memory, peripheral and processor descriptions. | PARTIALLY IMPLEMENTED |
| WP-07.08 | Implement capability admission. | PARTIALLY IMPLEMENTED |
| WP-07.09 | Implement resource-budget admission. | PARTIALLY IMPLEMENTED |
| WP-07.10 | Validate incompatible feature combinations. | PARTIALLY IMPLEMENTED |
| WP-07.11 | Establish intended/configured/built/deployed/observed identity. | PARTIALLY IMPLEMENTED |
| WP-07.12 | Produce a supported configuration matrix. | PARTIALLY IMPLEMENTED |
| WP-07.13 | Review licences, redistribution rights and notices. | IMPLEMENTED — NOT VERIFIED |
| WP-07.14 | Verify configuration replacement and migration. | PARTIALLY IMPLEMENTED |
| WP-07.15 | Reject unadmitted target or provider configurations. | PARTIALLY IMPLEMENTED |

Activity statuses: PARTIALLY IMPLEMENTED 13, IMPLEMENTED — NOT VERIFIED 2.


## WP-08 — Provider control

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Establish interchangeable virtual and physical execution providers behind stable interfaces.

**Exit evidence required:** A common scenario executed through admitted alternative providers, with explicit differences in supported behavior, fidelity and timing.

**Repository evidence for this package:**

- `src/engineering/simulation/provider.py`
- `src/engineering/simulation/qemu_provider.py`
- `docs/design/local-engineering/studio-source-gap-register.md`
- `src/engineering/simulation/provider_coordinator.py`
- `src/engineering/simulation/combined_native_campaign.py`
- `src/engineering/simulation/native_ecu_fleet.py`
- `src/engineering/simulation/coordinated_ecu.py`
- `src/engineering/simulation/native_ecu_scenario.py`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-08.01 | Finalize INT-010 fixture-control contracts. | PARTIALLY IMPLEMENTED |
| WP-08.02 | Finalize INT-016 provider interfaces. | PARTIALLY IMPLEMENTED |
| WP-08.03 | Define provider capabilities and fidelity declarations. | PARTIALLY IMPLEMENTED |
| WP-08.04 | Complete Renode provider integration. | PARTIALLY IMPLEMENTED |
| WP-08.05 | Complete QEMU provider integration. | PARTIALLY IMPLEMENTED |
| WP-08.06 | Complete SIL Kit integration. | PARTIALLY IMPLEMENTED |
| WP-08.07 | Define interfaces for additional simulation providers. | PARTIALLY IMPLEMENTED |
| WP-08.08 | Complete controlled initialization and reset. | PARTIALLY IMPLEMENTED |
| WP-08.09 | Complete scenario execution and stimulus injection. | PARTIALLY IMPLEMENTED |
| WP-08.10 | Complete controlled fault simulation. | PARTIALLY IMPLEMENTED |
| WP-08.11 | Implement pause, resume and bounded stepping. | PARTIALLY IMPLEMENTED |
| WP-08.12 | Establish provider availability and failure reporting. | PARTIALLY IMPLEMENTED |
| WP-08.13 | Verify unsupported-operation refusal. | PARTIALLY IMPLEMENTED |
| WP-08.14 | Verify equivalent logical scenarios across providers. | PARTIALLY IMPLEMENTED |
| WP-08.15 | Establish reproducible scenario identity and replay. | PARTIALLY IMPLEMENTED |
| WP-08.16 | Verify provider substitution without rewriting application contracts. | PARTIALLY IMPLEMENTED |

Activity statuses: PARTIALLY IMPLEMENTED 16.


## WP-09 — Evidence

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Establish a trustworthy, independently verifiable engineering evidence lifecycle.

**Exit evidence required:** Independently verifiable packages containing complete provenance, configuration identity, observations, limitations and separately controlled acceptance records.

**Repository evidence for this package:**

- `src/engineering/services/signed_evidence.py`
- `src/engineering/simulation/verification_package.py`
- `docs/design/local-engineering/studio-source-gap-register.md`
- `src/engineering/local_exchange/studio_project.py`
- `tests/simulation/test_studio_headless.py`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-09.01 | Finalize the versioned evidence schema. | PARTIALLY IMPLEMENTED |
| WP-09.02 | Establish canonical serialization. | PARTIALLY IMPLEMENTED |
| WP-09.03 | Bind evidence to requirements and clauses. | PARTIALLY IMPLEMENTED |
| WP-09.04 | Bind evidence to exact source revisions. | PARTIALLY IMPLEMENTED |
| WP-09.05 | Bind evidence to configurations and artifact identities. | PARTIALLY IMPLEMENTED |
| WP-09.06 | Preserve raw observations and execution results. | PARTIALLY IMPLEMENTED |
| WP-09.07 | Implement immutable evidence packages. | PARTIALLY IMPLEMENTED |
| WP-09.08 | Complete detached signature verification. | PARTIALLY IMPLEMENTED |
| WP-09.09 | Establish signer identity and trust management. | BLOCKED |
| WP-09.10 | Establish evidence expiry and invalidation. | PARTIALLY IMPLEMENTED |
| WP-09.11 | Preserve failed, incomplete and unavailable results. | PARTIALLY IMPLEMENTED |
| WP-09.12 | Implement disclosure and redaction controls. | PARTIALLY IMPLEMENTED |
| WP-09.13 | Complete provenance and SBOM integration. | PARTIALLY IMPLEMENTED |
| WP-09.14 | Verify offline evidence portability. | PARTIALLY IMPLEMENTED |
| WP-09.15 | Complete independent verification interfaces. | PARTIALLY IMPLEMENTED |
| WP-09.16 | Separate producer evidence from recipient acceptance. | PARTIALLY IMPLEMENTED |
| WP-09.17 | Verify cross-version evidence compatibility. | PARTIALLY IMPLEMENTED |
| WP-09.18 | Establish long-term evidence retention. | PARTIALLY IMPLEMENTED |

**External blockers:**

- `WP-09.09` — missing: A trust anchor and signer identity for the current revision.
  - Why: Signer trust is a human authorization; the previous revision used a one-time delegated signer that does not sign this one.
  - Authority: The designated release signer and the owner of the allowed-signers trust file.
  - Preparation: Detached signature verification, the allowed-signers mechanism and the approval record schema are implemented and tested.
  - Closing evidence: An armored signature over the exact decision bytes and a trusted public entry for that key.

Activity statuses: PARTIALLY IMPLEMENTED 17, BLOCKED 1.


## WP-10 — Distributed simulation

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Establish deterministic, synchronized execution of a distributed virtual vehicle.

**Exit evidence required:** Reproducible multi-node execution with coordinated time, actual synchronized data exchange and explicit failure handling.

**Repository evidence for this package:**

- `simulation/renode/p01-network.robot`
- `src/engineering/simulation/synchronized_campaign.py`
- `docs/design/local-engineering/studio-source-gap-register.md`
- `src/engineering/simulation/combined_native_campaign.py`
- `src/engineering/tooling/simulation/vhl_orchestrator.py`
- `simulation/renode/run-p01-hpc.sh`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-10.01 | Establish one logical time authority per execution. | PARTIALLY IMPLEMENTED |
| WP-10.02 | Complete Renode and SIL Kit coordinated time. | PARTIALLY IMPLEMENTED |
| WP-10.03 | Implement synchronized boundary data exchange. | PARTIALLY IMPLEMENTED |
| WP-10.04 | Define participant registration and lifecycle. | PARTIALLY IMPLEMENTED |
| WP-10.05 | Complete bounded time-grant handling. | PARTIALLY IMPLEMENTED |
| WP-10.06 | Define event ordering and timestamp semantics. | PARTIALLY IMPLEMENTED |
| WP-10.07 | Define clock drift and uncertainty handling. | PARTIALLY IMPLEMENTED |
| WP-10.08 | Verify reset and epoch transitions. | PARTIALLY IMPLEMENTED |
| WP-10.09 | Verify participant interruption and recovery. | PARTIALLY IMPLEMENTED |
| WP-10.10 | Integrate multiple virtual ECU nodes. | PARTIALLY IMPLEMENTED |
| WP-10.11 | Integrate simulated vehicle networks. | PARTIALLY IMPLEMENTED |
| WP-10.12 | Implement scenario recording and replay. | PARTIALLY IMPLEMENTED |
| WP-10.13 | Verify deterministic execution where claimed. | PARTIALLY IMPLEMENTED |
| WP-10.14 | Establish virtual-to-physical correlation methodology. | PARTIALLY IMPLEMENTED |
| WP-10.15 | Complete the integrated virtual vehicle demonstrator. | PARTIALLY IMPLEMENTED |
| WP-10.16 | Record participant-specific fidelity and limitations. | PARTIALLY IMPLEMENTED |

Activity statuses: PARTIALLY IMPLEMENTED 16.


## WP-11 — Communication and diagnostics

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Complete the selected automotive communication bindings and diagnostic services.

**Exit evidence required:** Selected transport and diagnostic bindings verified against compatible peers, including negative and recovery cases.

**Repository evidence for this package:**

- `src/engineering/simulation/transport_contracts.py`
- `src/engineering/simulation/diagnostic_uds.py`
- `docs/design/local-engineering/studio-source-gap-register.md`
- `src/engineering/simulation/studio_communication.py`
- `src/engineering/simulation/studio_virtual_graph.py`
- `tests/simulation/test_studio_integrated_communication_campaign.py`
- `src/engineering/simulation/studio_transport_recording.py`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-11.01 | Complete CAN and CAN FD contract bindings. | PARTIALLY IMPLEMENTED |
| WP-11.02 | Complete selected CAN XL support. | PARTIALLY IMPLEMENTED |
| WP-11.03 | Complete ISO-TP. | PARTIALLY IMPLEMENTED |
| WP-11.04 | Complete selected CANopen support. | PARTIALLY IMPLEMENTED |
| WP-11.05 | Complete selected J1939 support. | PARTIALLY IMPLEMENTED |
| WP-11.06 | Complete selected ISOBUS support. | PARTIALLY IMPLEMENTED |
| WP-11.07 | Complete selected FlexRay integration. | PARTIALLY IMPLEMENTED |
| WP-11.08 | Complete Ethernet transport profiles. | PARTIALLY IMPLEMENTED |
| WP-11.09 | Complete SOME/IP service and subscription lifecycle. | PARTIALLY IMPLEMENTED |
| WP-11.10 | Complete DoIP diagnostic transport. | PARTIALLY IMPLEMENTED |
| WP-11.11 | Define selected DDS and MQTT binding profiles. | PARTIALLY IMPLEMENTED |
| WP-11.12 | Complete TSN/TAPRIO traffic allocation where selected. | PARTIALLY IMPLEMENTED |
| WP-11.13 | Complete UART companion contracts. | PARTIALLY IMPLEMENTED |
| WP-11.14 | Complete cyclic communication and freshness supervision. | PARTIALLY IMPLEMENTED |
| WP-11.15 | Complete packed-signal encoding and conversion. | PARTIALLY IMPLEMENTED |
| WP-11.16 | Complete redundant communication paths. | PARTIALLY IMPLEMENTED |
| WP-11.17 | Complete diagnostic session and access policy. | PARTIALLY IMPLEMENTED |
| WP-11.18 | Complete diagnostic event management and debounce. | PARTIALLY IMPLEMENTED |
| WP-11.19 | Complete fault history, freeze-frame and persistence behavior. | PARTIALLY IMPLEMENTED |
| WP-11.20 | Complete selected end-to-end communication protection. | PARTIALLY IMPLEMENTED |
| WP-11.21 | Verify transport interruption, recovery and compatibility. | PARTIALLY IMPLEMENTED |
| WP-11.22 | Verify independent peer interoperability. | PARTIALLY IMPLEMENTED |
| WP-11.23 | Establish transport-specific resource and timing evidence. | PARTIALLY IMPLEMENTED |
| WP-11.24 | Restore withdrawn protocol verification workflows or record their authorized disposition. | IMPLEMENTED — NOT VERIFIED |

Activity statuses: PARTIALLY IMPLEMENTED 23, IMPLEMENTED — NOT VERIFIED 1.


## WP-12 — Twin

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Establish an approved read-only twin exchange and visualization boundary.

**Exit evidence required:** Typed signal identity, units, epochs, quality, provenance and freshness verified end to end.

**Repository evidence for this package:**

- `src/engineering/simulation/twin_viewer.py`
- `src/engineering/simulation/vss.py`
- `docs/design/local-engineering/studio-source-gap-register.md`
- `src/engineering/simulation/p01_vehicle_view.py`
- `src/engineering/simulation/reference_native_view.py`
- `tests/simulation/test_p01_vehicle_view.py`
- `src/engineering/local_exchange/studio_capture_view.py`
- `src/engineering/simulation/reference_view_context.py`
- `tests/local_exchange/test_studio_capture_projection.py`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-12.01 | Finalize INT-017 twin exchange contracts. | PARTIALLY IMPLEMENTED |
| WP-12.02 | Establish versioned VSS signal mappings. | PARTIALLY IMPLEMENTED |
| WP-12.03 | Complete typed sensor observation contracts. | PARTIALLY IMPLEMENTED |
| WP-12.04 | Define calibration identity and units. | PARTIALLY IMPLEMENTED |
| WP-12.05 | Preserve measured versus commanded state. | PARTIALLY IMPLEMENTED |
| WP-12.06 | Complete signal conversion and scaling. | PARTIALLY IMPLEMENTED |
| WP-12.07 | Preserve source timestamps and clock uncertainty. | PARTIALLY IMPLEMENTED |
| WP-12.08 | Complete sequence and epoch tracking. | PARTIALLY IMPLEMENTED |
| WP-12.09 | Complete quality and validity propagation. | PARTIALLY IMPLEMENTED |
| WP-12.10 | Detect stale and disconnected observations. | PARTIALLY IMPLEMENTED |
| WP-12.11 | Implement bounded telemetry buffering. | PARTIALLY IMPLEMENTED |
| WP-12.12 | Establish telemetry provenance. | PARTIALLY IMPLEMENTED |
| WP-12.13 | Complete multi-ECU live visualization. | PARTIALLY IMPLEMENTED |
| WP-12.14 | Distinguish simulated and physical data. | PARTIALLY IMPLEMENTED |
| WP-12.15 | Establish disclosure and retention policies. | PARTIALLY IMPLEMENTED |
| WP-12.16 | Prevent visualization interfaces from acquiring physical control authority. | PARTIALLY IMPLEMENTED |

Activity statuses: PARTIALLY IMPLEMENTED 16.


## WP-13 — AI

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Establish model admission, deterministic advisory policy and evaluation.

**Exit evidence required:** An admitted model whose advisory output is bounded, refusable and evaluated, with no self-approval.

**Repository evidence for this package:**

- `docs/design/advisory-inference-admission.md`
- `src/engineering/platform/model_admission.py`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-13.01 | Complete model registry and immutable model identity. | PARTIALLY IMPLEMENTED |
| WP-13.02 | Define supported model input/output schemas. | PARTIALLY IMPLEMENTED |
| WP-13.03 | Complete model authenticity and admission. | PARTIALLY IMPLEMENTED |
| WP-13.04 | Complete model-runtime compatibility checks. | PARTIALLY IMPLEMENTED |
| WP-13.05 | Complete selected CPU/GPU/NPU/DSP provider integration. | PARTIALLY IMPLEMENTED |
| WP-13.06 | Implement model resource-budget admission. | PARTIALLY IMPLEMENTED |
| WP-13.07 | Complete typed advisory proposals. | PARTIALLY IMPLEMENTED |
| WP-13.08 | Implement deterministic policy decisions. | PARTIALLY IMPLEMENTED |
| WP-13.09 | Verify stale, invalid and low-confidence proposal refusal. | PARTIALLY IMPLEMENTED |
| WP-13.10 | Verify continued deterministic operation without inference. | PARTIALLY IMPLEMENTED |
| WP-13.11 | Establish dataset provenance and usage rights. | PARTIALLY IMPLEMENTED |
| WP-13.12 | Establish evaluation datasets and acceptance metrics. | PARTIALLY IMPLEMENTED |
| WP-13.13 | Evaluate degraded-input and operating-domain boundaries. | PARTIALLY IMPLEMENTED |
| WP-13.14 | Verify model conversion and quantization equivalence. | PARTIALLY IMPLEMENTED |
| WP-13.15 | Measure inference latency, accuracy, memory and energy. | PARTIALLY IMPLEMENTED |
| WP-13.16 | Complete model rollback and disabled-state recovery. | PARTIALLY IMPLEMENTED |
| WP-13.17 | Establish bounded model-quality and drift reporting. | PARTIALLY IMPLEMENTED |
| WP-13.18 | Prevent unapproved production learning. | PARTIALLY IMPLEMENTED |
| WP-13.19 | Establish AI-assisted engineering review and provenance. | PARTIALLY IMPLEMENTED |
| WP-13.20 | Establish product-specific AI safety evidence where applicable. | PARTIALLY IMPLEMENTED |

Activity statuses: PARTIALLY IMPLEMENTED 20.


## WP-14 — Safety/security

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Complete product-specific safety and cybersecurity mechanisms and their authority.

**Exit evidence required:** Profile-specific mechanisms, authority and verified failure paths; accepted safety/security analysis.

**Repository evidence for this package:**

- `docs/architecture/12-safety.md`
- `docs/architecture/13-security.md`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-14.01 | Complete product-specific safety assumptions. | PARTIALLY IMPLEMENTED |
| WP-14.02 | Establish hazard and threat analysis allocations. | PARTIALLY IMPLEMENTED |
| WP-14.03 | Establish functional ownership and isolation boundaries. | PARTIALLY IMPLEMENTED |
| WP-14.04 | Verify freedom-from-interference assumptions. | PARTIALLY IMPLEMENTED |
| WP-14.05 | Complete safe-state and degraded-state contracts. | PARTIALLY IMPLEMENTED |
| WP-14.06 | Complete fault supervision. | PARTIALLY IMPLEMENTED |
| WP-14.07 | Verify allocated fault detection and reaction timing. | PARTIALLY IMPLEMENTED |
| WP-14.08 | Complete selected watchdog mechanisms. | PARTIALLY IMPLEMENTED |
| WP-14.09 | Complete selected memory and resource protection. | PARTIALLY IMPLEMENTED |
| WP-14.10 | Complete identity and access-control mechanisms. | PARTIALLY IMPLEMENTED |
| WP-14.11 | Complete diagnostic authorization. | PARTIALLY IMPLEMENTED |
| WP-14.12 | Complete cryptographic provider abstraction. | PARTIALLY IMPLEMENTED |
| WP-14.13 | Establish key lifecycle and trust policies. | PARTIALLY IMPLEMENTED |
| WP-14.14 | Complete selected secure boot integration. | PARTIALLY IMPLEMENTED |
| WP-14.15 | Complete selected network protection. | PARTIALLY IMPLEMENTED |
| WP-14.16 | Define debug and service-access policies. | PARTIALLY IMPLEMENTED |
| WP-14.17 | Resolve selected attestation requirements. | PARTIALLY IMPLEMENTED |
| WP-14.18 | Resolve security monitoring scope and retention. | PARTIALLY IMPLEMENTED |
| WP-14.19 | Verify supply-chain and dependency integrity. | PARTIALLY IMPLEMENTED |
| WP-14.20 | Establish security maintenance and vulnerability response. | PARTIALLY IMPLEMENTED |
| WP-14.21 | Complete applicable safety and cybersecurity work products. | PARTIALLY IMPLEMENTED |
| WP-14.22 | Obtain accountable independent assurance review. | BLOCKED |

**External blockers:**

- `WP-14.22` — missing: An accountable independent assurance review of the safety and security work products.
  - Why: Assurance review requires a named independent assessor; producing it here would manufacture the identity and the result.
  - Authority: The accountable safety and security owners together with an independent assessor.
  - Preparation: Product-specific assumptions, fault supervision, access control and the security work products are recorded for review.
  - Closing evidence: An independent assessor's report with findings, dispositions and the accepted residual risk.

Activity statuses: PARTIALLY IMPLEMENTED 21, BLOCKED 1.


## WP-15 — Deployment/recovery

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Complete signed deployment, health acceptance and recovery on the target.

**Exit evidence required:** Signed artifacts, compatibility, staged identity, confirmed health, rollback and power-loss tests.

**Repository evidence for this package:**

- `docs/architecture/11-deployment-runtime.md`
- `docs/verification/release-plan.md`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-15.01 | Define deployable artifact manifests. | PARTIALLY IMPLEMENTED |
| WP-15.02 | Bind source, build, configuration and artifact identities. | PARTIALLY IMPLEMENTED |
| WP-15.03 | Complete signed artifact verification. | PARTIALLY IMPLEMENTED |
| WP-15.04 | Complete target compatibility checks. | PARTIALLY IMPLEMENTED |
| WP-15.05 | Complete dependency compatibility checks. | PARTIALLY IMPLEMENTED |
| WP-15.06 | Define staged installation and activation. | PARTIALLY IMPLEMENTED |
| WP-15.07 | Separate installation from health acceptance. | PARTIALLY IMPLEMENTED |
| WP-15.08 | Complete post-activation health checks. | PARTIALLY IMPLEMENTED |
| WP-15.09 | Complete rollback and recovery state machines. | PARTIALLY IMPLEMENTED |
| WP-15.10 | Complete anti-rollback policy where selected. | PARTIALLY IMPLEMENTED |
| WP-15.11 | Complete persistent-state compatibility and migration. | PARTIALLY IMPLEMENTED |
| WP-15.12 | Complete power-loss recovery verification. | PARTIALLY IMPLEMENTED |
| WP-15.13 | Complete multi-controller update coordination. | PARTIALLY IMPLEMENTED |
| WP-15.14 | Complete firmware/model compatibility checks. | PARTIALLY IMPLEMENTED |
| WP-15.15 | Complete deployment observation and reporting. | PARTIALLY IMPLEMENTED |
| WP-15.16 | Establish fleet campaign handoff boundaries. | PARTIALLY IMPLEMENTED |
| WP-15.17 | Establish manufacturing and end-of-line configuration binding. | PARTIALLY IMPLEMENTED |
| WP-15.18 | Establish component replacement and decommissioning. | PARTIALLY IMPLEMENTED |

Activity statuses: PARTIALLY IMPLEMENTED 18.


## WP-16 — Measurement

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Measure the pinned workloads and report uncertainty separately from physical criteria.

**Exit evidence required:** RAM/flash/stack/queue/timing evidence against the stated thresholds, with uncertainty and physical criteria kept separate.

**Repository evidence for this package:**

- `docs/verification/measurement-plan.md`
- `src/engineering/platform/response_time_analysis.py`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-16.01 | Define exact representative workloads. | PARTIALLY IMPLEMENTED |
| WP-16.02 | Establish monotonic timing sources. | PARTIALLY IMPLEMENTED |
| WP-16.03 | Correct and verify RT-010 timing fixtures. | PARTIALLY IMPLEMENTED |
| WP-16.04 | Measure task release-to-completion latency. | PARTIALLY IMPLEMENTED |
| WP-16.05 | Measure deadline misses and jitter. | PARTIALLY IMPLEMENTED |
| WP-16.06 | Measure UART admission/refusal timing. | PARTIALLY IMPLEMENTED |
| WP-16.07 | Measure interrupt and critical-section duration. | PARTIALLY IMPLEMENTED |
| WP-16.08 | Measure scheduling and communication interference. | PARTIALLY IMPLEMENTED |
| WP-16.09 | Measure CPU utilization. | PARTIALLY IMPLEMENTED |
| WP-16.10 | Measure RAM and flash consumption. | PARTIALLY IMPLEMENTED |
| WP-16.11 | Measure stack and heap limits. | PARTIALLY IMPLEMENTED |
| WP-16.12 | Measure queue occupancy. | PARTIALLY IMPLEMENTED |
| WP-16.13 | Measure startup and recovery timing. | PARTIALLY IMPLEMENTED |
| WP-16.14 | Measure end-to-end communication latency. | PARTIALLY IMPLEMENTED |
| WP-16.15 | Measure serialization and transport overhead. | PARTIALLY IMPLEMENTED |
| WP-16.16 | Measure energy and accelerator consumption where selected. | PARTIALLY IMPLEMENTED |
| WP-16.17 | Quantify measurement uncertainty. | PARTIALLY IMPLEMENTED |
| WP-16.18 | Quantify profiling overhead. | PARTIALLY IMPLEMENTED |
| WP-16.19 | Execute the required long-duration workload campaign. | NOT STARTED |
| WP-16.20 | Retain reproducible raw measurement evidence. | PARTIALLY IMPLEMENTED |

Activity statuses: NOT STARTED 1, PARTIALLY IMPLEMENTED 19.


## WP-17 — Physical reference

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Execute the authorized physical reference laboratory campaign.

**Exit evidence required:** DD-009 authorization, board revision, instruments, approved electrical design and tolerances.

**Repository evidence for this package:**

- `docs/design/engineering-services/g1-physical-campaign.md`
- `docs/verification/physical-hil-conformance-campaign.md`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-17.01 | Complete DD-009 laboratory entry conditions. | NOT STARTED |
| WP-17.02 | Obtain authorized hardware admission. | BLOCKED |
| WP-17.03 | Finalize the prototype architecture and scope. | PARTIALLY IMPLEMENTED |
| WP-17.04 | Select supported reference boards. | PARTIALLY IMPLEMENTED |
| WP-17.05 | Review silicon revisions and errata. | NOT STARTED |
| WP-17.06 | Complete the bill of materials. | NOT STARTED |
| WP-17.07 | Review electrical design and tolerances. | NOT STARTED |
| WP-17.08 | Establish power supply and protection. | NOT STARTED |
| WP-17.09 | Select low-voltage sensors and indicators. | NOT STARTED |
| WP-17.10 | Select measurement and debugging equipment. | PARTIALLY IMPLEMENTED |
| WP-17.11 | Complete board support and device configuration. | PARTIALLY IMPLEMENTED |
| WP-17.12 | Complete controlled flashing and boot verification. | NOT STARTED |
| WP-17.13 | Execute FE-004 native boot and deadline experiment. | NOT STARTED |
| WP-17.14 | Execute FE-005 typed-contract performance experiment. | NOT STARTED |
| WP-17.15 | Execute FE-006 target evidence generation experiment. | NOT STARTED |
| WP-17.16 | Establish independent timing measurements. | NOT STARTED |
| WP-17.17 | Establish physical communication integration. | NOT STARTED |
| WP-17.18 | Establish second-silicon portability evidence. | NOT STARTED |
| WP-17.19 | Compare selected physical and virtual behavior. | NOT STARTED |
| WP-17.20 | Complete the physical laboratory demonstration. | NOT STARTED |

**External blockers:**

- `WP-17.02` — missing: Authorized hardware admission and physical flash permission.
  - Why: No board is authorized for flashing in this environment, and the directive excludes unrecorded physical execution.
  - Authority: The laboratory custodian and the accountable hardware owner.
  - Preparation: Reference board candidates, the instrument list and the DD-009 entry conditions are recorded in the physical campaign plan.
  - Closing evidence: A signed admission record naming board revision, instruments, tolerances and the authorized operator.

Activity statuses: NOT STARTED 15, PARTIALLY IMPLEMENTED 4, BLOCKED 1.


## WP-18 — Independent interoperability

**Status:** PARTIALLY IMPLEMENTED

**Objective:** Execute the independent H1 supplier and recipient interoperability programme.

**Exit evidence required:** H1 independent organizations, permission, actual recipient verifier and decisions, cost and exit measurements.

**Repository evidence for this package:**

- `docs/design/engineering-services/eng-006-signed-supplier-recipient-review.md`
- `docs/design/engineering-services/sup-004-supplier-responsibility-gate.md`

| Activity | Closure activity | Status |
| --- | --- | --- |
| WP-18.01 | Identify independent supplier and recipient organizations. | BLOCKED |
| WP-18.02 | Establish an authorized H1 pilot scope. | NOT STARTED |
| WP-18.03 | Agree data access and disclosure permissions. | NOT STARTED |
| WP-18.04 | Establish supported native engineering tools. | PARTIALLY IMPLEMENTED |
| WP-18.05 | Establish a matched incumbent workflow. | NOT STARTED |
| WP-18.06 | Complete read-only legacy description adapters where selected. | PARTIALLY IMPLEMENTED |
| WP-18.07 | Validate DBC, LDF, ARXML and diagnostic description mappings. | PARTIALLY IMPLEMENTED |
| WP-18.08 | Report unsupported constructs without silent conversion. | PARTIALLY IMPLEMENTED |
| WP-18.09 | Execute real supplier evidence generation. | NOT STARTED |
| WP-18.10 | Execute controlled evidence exchange. | NOT STARTED |
| WP-18.11 | Execute independent recipient verification. | NOT STARTED |
| WP-18.12 | Record recipient acceptance, rejection or deferral. | NOT STARTED |
| WP-18.13 | Execute a controlled engineering change. | NOT STARTED |
| WP-18.14 | Verify evidence invalidation and scoped reuse. | NOT STARTED |
| WP-18.15 | Demonstrate tool substitution. | PARTIALLY IMPLEMENTED |
| WP-18.16 | Demonstrate exit without proprietary lock-in. | PARTIALLY IMPLEMENTED |
| WP-18.17 | Measure first-use and recurring engineering costs. | NOT STARTED |
| WP-18.18 | Measure verification and integration effort. | NOT STARTED |
| WP-18.19 | Establish support, migration and adoption documentation. | PARTIALLY IMPLEMENTED |
| WP-18.20 | Establish applicable conformance-kit evidence. | PARTIALLY IMPLEMENTED |
| WP-18.21 | Execute the specified vehicle, industrial and zonal/HPC pilots before corresponding adoption claims. | NOT STARTED |
| WP-18.22 | Publish measured results, including unsuccessful outcomes. | NOT STARTED |
| WP-18.23 | Complete adoption-readiness review. | NOT STARTED |
| WP-18.24 | Prepare governance, accessibility and standards participation evidence. | NOT STARTED |

**External blockers:**

- `WP-18.01` — missing: At least one independent supplier and one independent recipient organization.
  - Why: Interoperability evidence is only independent if a separate organization produces and verifies it.
  - Authority: The programme owner together with the participating organizations.
  - Preparation: The H1 pilot scope, permission model, exchange package format and recipient verifier are implemented and reproducible offline.
  - Closing evidence: A signed recipient decision over an exchanged package produced by a separate organization.

Activity statuses: NOT STARTED 15, PARTIALLY IMPLEMENTED 8, BLOCKED 1.

## Limitations

- A status is an engineering assessment of the named repository evidence at the assessed revision, not an independent review.
- No activity is COMPLETE: the controlled register still records DRAFT requirements, NOT RUN evidence and no recorded verdicts.
- External blockers are recorded with the authority that owns them; they are not closable by editing this repository.
- Product acceptance, physical qualification, formal approval and standardization recognition are NOT RUN and are not claimed.
- Scoped Studio source reconciliation against a0fddf0e082c669a10c6ee2c2323bcb42cab1938 is recorded in docs/design/local-engineering/studio-source-gap-register.md; named merged candidate increments do not close broader activities. The original full-register assessment revision is retained.
- Follow-up source reconciliation through 3b21d9989fadb64d93ecd97aeda5c893f012c910 adds native live lifecycle, bounded native peripheral stimuli, retained transport replay, P01 mapped geometry and bounded capture signal projection; broader activity statuses remain unchanged.

A status here is an engineering assessment against the named evidence.
It is not independent review, formal approval, physical qualification or
product acceptance, and it does not carry any of those.
