# Component detailed design candidates — 30 components

Reviewed architecture and source inventory: 696997ad408edf0b5526e9eec87763c66a78bbf0.

Proposed detailed behavior for virtual development; existing source references are candidate inputs, not evidence that the whole design exists. Bounds not fixed by the selected profile remain open. No independent approval or acceptance. Exact test evidence remains separate.

## CMP-001 — Contract Registry and Schema Tooling

Architecture: SYS-CON; ADR-0003. Profiles: D;LAB;P. Interfaces: INT-001, INT-023.

Responsibility: Author, version, validate and publish vendor-neutral contract schemas; detect incompatible changes.

Allocated entries (3): ZARC-PL-011, ZARC-PL-018, ZARC-OUT-012.

**Behavior and module boundary:** Load pinned schema → validate identifier, fields and version → publish immutable digest → consume exact edition. Keep semantic registry distinct from generated runtime encoders.

**Invariants, refusal and recovery:** No guessed units or unknown required types; incompatible editions refused before generation. Registry cache keyed by exact schema identity.

**Resource, time and concurrency:** Offline bounded document size and schema depth must be selected; existing H0 registry supports exact versions only.

**Authority:** Schema author publishes; consumer verifies trusted digest; registry cannot authorize runtime operations.

**Source inputs:** `src/engineering/local_exchange/registry.py`; `src/engineering/local_exchange/json_schema.py`

**Verification oracle:** Golden valid/invalid/unsupported edition and deterministic generation vectors.

**Candidate test inputs:** `tests/local_exchange/test_registry.py`; `tests/local_exchange/test_json_schema.py`

**Open closure obligations:** General operation schema dialect, generated encoders and compatibility matrix remain open.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-002 — Contract Runtime

Architecture: SYS-CON; ADR-0003. Profiles: LAB;P. Interfaces: INT-001, INT-002, INT-003, INT-004, INT-028.

Responsibility: Enforce typed invocation and events at run time; bind contracts to selected transports without leaking transport types.

Allocated entries (24): ZARC-PL-002, ZARC-TEC-001, ZARC-SYS-003, ZARC-SYS-017, ZARC-CON-001, ZARC-CON-003, ZARC-CON-004, ZARC-CON-005, ZARC-CON-006, ZARC-CON-007, ZARC-CON-008, ZARC-CON-015, ZARC-CON-016, ZARC-CON-017, ZARC-CON-023, ZARC-CON-032, ZARC-CON-011, ZARC-CON-027, ZARC-CON-029, ZARC-ADOPT-002, ZARC-ADOPT-003, ZARC-TEC-001.1, ZARC-SYS-003.1, ZARC-SYS-017.1.

**Behavior and module boundary:** Decode → validate contract/role/expiry → admit or refuse → invoke selected binding → observe actual effect separately. Track independent link sessions; identical retry returns retained admission.

**Invariants, refusal and recovery:** Invalid decode leaves output unchanged; same ID different intent refused; old ID unknown; generation gaps invalidate observations.

**Resource, time and concurrency:** Current 20-byte request and eight-event FIFO, single caller serialization. General payload, timeout and retention bounds selected per profile.

**Authority:** Authenticated caller and external authorization decision required; no hardware authority from wire identity.

**Source inputs:** `src/runtime/core/include/zarc/core.h`; `src/runtime/core/src/core.c`

**Verification oracle:** Valid boundary values, malformed size, conflicting retry, independent sessions, loss and epoch vectors.

**Candidate test inputs:** `src/runtime/core/tests/test_core.c`

**Open closure obligations:** General typed codec, callback dispatch, external transport correlation, schema generation and timeout policy.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-003 — Service Lifecycle Manager

Architecture: SYS-SVC; ADR-0004. Profiles: LAB;P. Interfaces: INT-002, INT-005, INT-007.

Responsibility: Register services and dependencies; order start/stop; execute declared fault and restart policy; expose lifecycle state.

Allocated entries (16): ZARC-SVC-001, ZARC-SVC-002, ZARC-SVC-003, ZARC-SVC-004, ZARC-SVC-005, ZARC-SVC-006, ZARC-SVC-007, ZARC-SVC-011, ZARC-SVC-012, ZARC-SVC-013, ZARC-SVC-021, ZARC-SVC-009, ZARC-SVC-028, ZARC-SVC-029, ZARC-SVC-010, ZARC-SVC-018.

**Behavior and module boundary:** Resolve dependency DAG → reserve logical claims → start providers before dependents → publish readiness → quiesce/stop dependents first. Fault propagates only along dependency edges.

**Invariants, refusal and recovery:** Reject cycles/missing dependencies and double claims; failed transition must restore defined state or expose recovery blocked.

**Resource, time and concurrency:** Current core eight services; actual callback deadlines, restart count and backoff per selected configuration.

**Authority:** Lifecycle manager orchestrates only; resource authority stays with resource owner; callers serialize prototype access.

**Source inputs:** `src/runtime/core/src/core.c`; `src/engineering/services/composition.py`

**Verification oracle:** Cycle, failed startup, independent service preservation, stop order and future real callback rollback tests.

**Candidate test inputs:** `src/runtime/core/tests/test_core.c`; `tests/engineering_services/test_services.py`

**Open closure obligations:** Actual hardware init/stop, bounded callbacks and restart/recovery budget not implemented.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-004 — Real-Time Scheduler and Partition Manager

Architecture: SYS-RT; ADR-0002. Profiles: LAB;P. Interfaces: INT-028.

Responsibility: Partition CPU and memory; implement deadline classes; isolate critical from non-critical work. That defining scope is delegated to the Zephyr kernel subsystem; ZARC native code provides response-time analysis and scheduling observation only.

Allocated entries (20): ZARC-RT-001, ZARC-SYS-001, ZARC-RT-004, ZARC-RT-005, ZARC-RT-006, ZARC-RT-007, ZARC-RT-010, ZARC-RT-014, ZARC-RT-017, ZARC-RT-019, ZARC-RT-020, ZARC-RT-021, ZARC-RT-023, ZARC-RT-024, ZARC-RT-025, ZARC-RT-002, ZARC-RT-003, ZARC-RT-029, ZARC-RT-018, ZARC-ADOPT-014.

**Implementation delegation:** `components.csv` records CMP-004 as `EXTERNAL_DELEGATED`. Run-time CPU partitioning, memory partitioning, deadline-class enforcement and criticality isolation belong to the Zephyr kernel and are not provided by the ZARC native library. ZARC itself implements `zarc_schedule_analyze` and `zarc_schedule_observe` in `src/runtime/core/include/zarc/scheduling.h` and the bounded reserved-versus-bulk route order in `zarc_native_run_next` in `src/runtime/core/src/native_queue.c`. No delegated behaviour is demonstrated on hardware or in a Zephyr build from this revision.

**Behavior and module boundary:** Resolve runnable inventory and partition budgets → allocate native priorities/stacks → release jobs → record scheduling observations → compare approved response-time model.

**Invariants, refusal and recovery:** No generic service dependence on private scheduler headers; distinguish virtual timestamps from physical timing; refuse over-budget profile.

**Resource, time and concurrency:** Profile-defined CPU/RAM, ISR interference and deadline classes; existing physical 24h criterion is not met by emulator runs.

**Authority:** Dispatch and partition authority belong to the Zephyr kernel (DELEGATED TO ZEPHYR); the ZARC native library owns no dispatch or partition authority and the application can request but not change partition authority.

**Source inputs:** `src/runtime/core/zephyr/src/main.c`; `src/engineering/simulation/ecu_resources.py`; `src/runtime/core/include/zarc/scheduling.h`; `src/runtime/core/src/native_queue.c`

**Verification oracle:** Build-time overflow, queue and interference fixtures; independent physical deadline and uncertainty assessment.

**Candidate test inputs:** `src/runtime/core/tests/test_core.c`; `tests/simulation/test_ecu_resources.py`

**Open closure obligations:** Partition/isolation and approved workload schedulability are delegated behaviour and are not demonstrated on hardware or in a Zephyr build from this revision; the ZARC-side analysis and observation helpers remain the only closable items here.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-005 — Timing Budget Monitor

Architecture: SYS-RT; ADR-0002. Profiles: LAB;P. Interfaces: INT-007.

Responsibility: Measure deadline misses, headroom and queue occupancy; emit evidence-grade timing records.

Allocated entries (11): ZARC-RT-008, ZARC-RT-009, ZARC-RT-011, ZARC-RT-012, ZARC-RT-013, ZARC-RT-015, ZARC-RT-016, ZARC-RT-026, ZARC-RT-033, ZARC-RT-034, ZARC-RT-022.

**Behavior and module boundary:** Capture task release/completion and queue high-water → associate clock domain and configuration → record misses/loss → export observation.

**Invariants, refusal and recovery:** Observer never alters source verdict or invents missing sample. Reject mismatched epoch; preserve overflow accounting.

**Resource, time and concurrency:** Current eight-event FIFO and saturating drop count; sample period, recorder overhead and uncertainty profile-selected.

**Authority:** Read-only observation; no scheduler or control authority.

**Source inputs:** `src/runtime/core/src/core.c`; `src/engineering/simulation/ecu_resources.py`

**Verification oracle:** Nominal, missed deadline, saturation and invalid timestamp fixtures; actual instrument uncertainty separate.

**Candidate test inputs:** `src/runtime/core/tests/test_core.c`; `tests/simulation/test_resource_report_boundaries.py`

**Open closure obligations:** Full system timing, trace retention and measurement overhead qualification.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-006 — Resource Ownership Registry

Architecture: SYS-SYS; ADR-0005. Profiles: LAB;P. Interfaces: INT-027.

Responsibility: Declare exactly one owner per shared resource; reject undeclared access; record arbitration decisions.

Allocated entries (9): ZARC-SYS-002, ZARC-SYS-005, ZARC-SYS-007, ZARC-SYS-008, ZARC-SYS-004, ZARC-SYS-009, ZARC-SYS-015, ZARC-SVC-023, ZARC-SVC-027.

**Behavior and module boundary:** Resolve owner claims → reject duplicate exclusive allocation → admit owner-specific access → release/revoke on stop; dynamic arbitration only through declared policy.

**Invariants, refusal and recovery:** Exactly one exclusive owner; stale or unknown claim refused; logical claim is not actual hardware isolation.

**Resource, time and concurrency:** Current 16 resource bits; static/dynamic capacity and revocation latency selected per configuration.

**Authority:** Native owner remains authority; privilege enforcement belongs to target integration.

**Source inputs:** `src/runtime/core/src/core.c`; `src/engineering/services/composition.py`

**Verification oracle:** Overlap, release, invalid claim and future actual isolation/refusal tests.

**Candidate test inputs:** `src/runtime/core/tests/test_core.c`; `tests/engineering_services/test_services.py`

**Open closure obligations:** Enforced target access, DMA/interrupt ownership and dynamic arbitration.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-007 — Manifest Resolver

Architecture: SYS-PL; ADR-0006. Profiles: LAB;P. Interfaces: INT-005.

Responsibility: Parse and resolve the platform manifest; select components, options, budgets and providers deterministically.

Allocated entries (10): ZARC-SYS-011, ZARC-SYS-014, ZARC-PL-001, ZARC-SYS-018, ZARC-ENG-004, ZARC-ENG-025, ZARC-SYS-012, ZARC-SYS-010, ZARC-OUT-002, ZARC-PL-001.1.

**Behavior and module boundary:** Parse exact manifest → resolve declared selections/dependencies/budgets → topologically order → produce immutable resolved configuration identity.

**Invariants, refusal and recovery:** No hidden defaults or silent provider selection; unknown capabilities and conflicting dependencies refused.

**Resource, time and concurrency:** Finite service inventory and integer budget bounds in current host candidate; selected profile defines admission limits.

**Authority:** Resolver proposes configuration; validator admits; deployed identity must be observed separately.

**Source inputs:** `src/engineering/services/composition.py`; `src/engineering/local_exchange/model.py`

**Verification oracle:** Permutation determinism, missing provider, cycles, exact/one-over budget.

**Candidate test inputs:** `tests/engineering_services/test_services.py`; `tests/local_exchange/test_workspace_validation.py`

**Open closure obligations:** Native devicetree reconciliation and full profile rule coverage.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-008 — Configuration Validator

Architecture: SYS-PL; ADR-0006. Profiles: D;LAB;P. Interfaces: INT-005, INT-006.

Responsibility: Check a selected configuration against profile rules and declared dependencies before build or run.

Allocated entries (18): ZARC-ENG-002, ZARC-PL-007, ZARC-PL-012, ZARC-PL-003, ZARC-PL-004, ZARC-PL-005, ZARC-PL-009, ZARC-ENG-032, ZARC-SYS-006, ZARC-PL-013, ZARC-PL-019, ZARC-PL-008, ZARC-PL-024, ZARC-PL-025, ZARC-ADOPT-036, ZARC-SVC-014, ZARC-ADOPT-005, ZARC-PL-024.1.

**Behavior and module boundary:** Load resolved facts → check identity, applicability, authority, dependency and budget rules → emit typed findings and separate admission verdict.

**Invariants, refusal and recovery:** Unknown mandatory capability fails; optional unknown may warn only when policy permits; no warnings override blocking error.

**Resource, time and concurrency:** Build/boot time validation; rule and inventory limits declared per configuration.

**Authority:** Validator controls admission decision; no source fact rewrite.

**Source inputs:** `src/engineering/local_exchange/validate.py`; `src/engineering/services/composition.py`

**Verification oracle:** Missing/contradictory inputs and budget boundaries; exact JSON result shape.

**Candidate test inputs:** `tests/local_exchange/test_validation_contract.py`; `tests/local_exchange/test_workspace_validation.py`; `tests/engineering_services/test_services.py`

**Open closure obligations:** Complete selected-profile rule catalog and native hardware identity.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-009 — Transport Abstraction Layer

Architecture: SYS-NET; ADR-0007. Profiles: LAB;P. Interfaces: INT-003, INT-004.

Responsibility: Expose a transport-neutral send/receive and event API to contract runtime.

Allocated entries (24): ZARC-INT-001, ZARC-NET-002, ZARC-NET-003, ZARC-CON-002, ZARC-CON-009, ZARC-CON-010, ZARC-CON-012, ZARC-CON-013, ZARC-CON-014, ZARC-CON-018, ZARC-CON-022, ZARC-CON-028, ZARC-NET-010, ZARC-ENG-038, ZARC-CON-030, ZARC-CON-031, ZARC-NET-006, ZARC-ADOPT-020, ZARC-ADOPT-021, ZARC-INT-003, ZARC-STD-024, ZARC-OUT-005, ZARC-INT-001.1, ZARC-INT-003.1.

**Behavior and module boundary:** Select declared binding → validate capability match → serialize boundary record → send/receive within bounds → preserve delivery status and session identity.

**Invariants, refusal and recovery:** Do not conflate ordering, reliability, timing or delivery across providers. Unknown binding refused.

**Resource, time and concurrency:** Current local functional fixture only; real provider limits and deadlines must be selected.

**Authority:** Transport maps contract outcomes, not authorization or physical effect.

**Source inputs:** `src/engineering/simulation/communication_session.py`; `src/engineering/simulation/communication_capture.py`

**Verification oracle:** Unsupported capability, backpressure, stale and peer loss fixtures.

**Candidate test inputs:** `tests/simulation/test_communication_session.py`; `tests/simulation/test_communication_boundaries.py`

**Open closure obligations:** Unified native send/receive provider and independent selected peers.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-010 — CAN and CAN FD Binding

Architecture: SYS-NET; ADR-0007. Profiles: P-INTEROP. Interfaces: INT-025.

Responsibility: Map typed contracts to CAN/CAN FD frames with explicit signal layout, ranges and failure signalling.

Allocated entries (3): ZARC-NET-005, ZARC-ADOPT-011, ZARC-ADOPT-012.

**Behavior and module boundary:** Select approved frame mapping → check range/length → encode and submit → decode peer observation → mark timeout/unavailable.

**Invariants, refusal and recovery:** Typed semantics independent of frame layout; no inferred physical effect; selected protection must be admitted separately.

**Resource, time and concurrency:** Native CAN FD candidate and fixture-specific limits; actual frame IDs, cycle and bit rate pinned per selected network.

**Authority:** Binding owns frame conversion; policy and ownership upstream.

**Source inputs:** `src/runtime/core/bindings/canfd/src/main.c`; `src/engineering/simulation/native_networks.py`

**Verification oracle:** Independent golden encode/decode, timeout, malformed frame and saturation vectors.

**Candidate test inputs:** `src/runtime/core/tests/test_core.c`; `tests/simulation/test_native_networks.py`

**Open closure obligations:** Full selected CAN/CAN FD profile and independent physical/peer tests.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-011 — Ethernet Service Binding

Architecture: SYS-NET; ADR-0007. Profiles: P-INTEROP;P-SDV;P-BROKER. Interfaces: INT-026.

Responsibility: Map typed contracts to Ethernet middleware (SOME/IP, DDS or MQTT) with declared compatibility boundaries.

Allocated entries (9): ZARC-ENG-034, ZARC-NET-004, ZARC-NET-007, ZARC-NET-001, ZARC-SVC-019, ZARC-ADOPT-015, ZARC-CON-021, ZARC-ADOPT-013, ZARC-ADOPT-016.

**Behavior and module boundary:** Admit middleware/version/capabilities → bind endpoint → exchange bounded typed observation → map delivery/expiry/loss to contract outcome.

**Invariants, refusal and recovery:** Never equate MQTT, SOME/IP or DDS quality of service; unsupported service profile refused.

**Resource, time and concurrency:** Current bounded host/local adapters; discovery, connection, payload and deadline budgets per selected binding.

**Authority:** Peer identity and policy separate from middleware delivery.

**Source inputs:** `src/engineering/simulation/communication_mqtt.py`; `src/engineering/simulation/communication_rest.py`; `src/engineering/platform/interoperability.py`

**Verification oracle:** Version mismatch, peer disconnect, expiry and independent service vector.

**Candidate test inputs:** `tests/simulation/test_communication_mqtt.py`; `tests/simulation/test_communication_rest.py`; `tests/platform/test_interoperability.py`

**Open closure obligations:** Actual selected SOME/IP/DDS/MQTT service interoperability and network timing.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-012 — Evidence Recorder

Architecture: SYS-EVD; ADR-0008. Profiles: H0;LAB;P. Interfaces: INT-005, INT-006, INT-007, INT-008.

Responsibility: Capture attributable, timestamped evidence records for execution, timing, configuration and decisions.

Allocated entries (14): ZARC-VER-008, ZARC-ENG-007, ZARC-ENG-009, ZARC-VER-004, ZARC-VER-009, ZARC-ASR-008, ZARC-TEC-012, ZARC-TEC-013, ZARC-ADOPT-051, ZARC-EVD-003, ZARC-OUT-006, ZARC-ENG-005, ZARC-OUT-009, ZARC-EVD-003.1.

**Behavior and module boundary:** Capture source verdict, scope, configuration, commit and environment → digest exact bytes → seal with admitted signer where required → export immutable record.

**Invariants, refusal and recovery:** Source verdict never changes on integrity success; missing/partial/skip retained; scope cannot widen.

**Resource, time and concurrency:** Bounded record size and retention profile; loss reported explicitly.

**Authority:** Recorder records observations; signer and independent recipient decide separately.

**Source inputs:** `src/engineering/services/evidence.py`; `src/engineering/services/signed_evidence.py`; `src/engineering/local_exchange/report.py`

**Verification oracle:** Mutation, wrong identity, missing artifact and independent source-verdict retention.

**Candidate test inputs:** `tests/engineering_services/test_signed_evidence.py`; `tests/local_exchange/test_evidence_validity.py`

**Open closure obligations:** Full evidence schema, signer allocation and durable retention.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-013 — Evidence Verifier

Architecture: SYS-EVD; ADR-0008. Profiles: H0;H1;LAB;P. Interfaces: INT-008, INT-009.

Responsibility: Verify evidence packages independently: schema, digests, provenance, signatures, configuration binding and replay preconditions.

Allocated entries (8): ZARC-VER-003, ZARC-EVD-002, ZARC-STD-028, ZARC-STD-031, ZARC-VER-006, ZARC-R3-VE-04, ZARC-OUT-008, ZARC-VER-003.1.

**Behavior and module boundary:** Load trusted pins/schema → verify declared inventory, identity and integrity → evaluate applicability and claimed evidence → emit independent result dimensions.

**Invariants, refusal and recovery:** Missing/inconclusive distinct from failure; integrity cannot establish authenticity or acceptance.

**Resource, time and concurrency:** Offline bounded files and declared inventory; exact H0 schema currently pinned.

**Authority:** Verifier checks evidence; authorized recipient records decision.

**Source inputs:** `src/engineering/local_exchange/verify_package.py`; `src/engineering/services/signed_evidence.py`

**Verification oracle:** Missing/tampered file, wrong digest, unsupported version and scoped verdict vectors.

**Candidate test inputs:** `tests/local_exchange/test_package_integrity.py`; `tests/engineering_services/test_signed_evidence.py`

**Open closure obligations:** External trust chain, independent recipient and all selected profile evidence.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-014 — Verification Fixture Library

Architecture: SYS-EVD; ADR-0009. Profiles: LAB;P. Interfaces: INT-010.

Responsibility: Provide simulated and HIL fixtures for deadline, fault, restart and transport tests; keep simulated and physical evidence tagged.

Allocated entries (3): ZARC-VER-011, ZARC-ENG-016, ZARC-ENG-016.1.

**Behavior and module boundary:** Pin fixture/model/oracle → configure test-only environment → apply ordered stimuli → observe and compare → preserve unavailable/partial state.

**Invariants, refusal and recovery:** Fixture cannot operate production resources; oracle independent of implementation output.

**Resource, time and concurrency:** Bounded steps, events and model domain; calibration/tolerance selected for each fixture.

**Authority:** Test operator authority only; verifier evaluates results.

**Source inputs:** `src/engineering/simulation/closed_loop_scenario.py`; `src/engineering/simulation/simulation_campaign.py`

**Verification oracle:** Reset/replay, wrong configuration, failed stimulus and oracle mismatch.

**Candidate test inputs:** `tests/simulation/test_closed_loop_scenario.py`; `tests/simulation/test_simulation_campaign.py`

**Open closure obligations:** Independent calibrated HIL and full selected fixture library.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-015 — Safety Mechanism Library

Architecture: SYS-SAF; ADR-0010. Profiles: P-SAFETY. Interfaces: INT-011.

Responsibility: Provide watchdog, plausibility, degraded-mode and safe-state interfaces for selected safety profiles.

Allocated entries (14): ZARC-ASR-001, ZARC-ASR-002, ZARC-ASR-009, ZARC-ASR-010, ZARC-ASR-012, ZARC-ASR-013, ZARC-ASR-028, ZARC-ADOPT-024, ZARC-ADOPT-025, ZARC-ADOPT-033, ZARC-ENG-036, ZARC-SAF-001, ZARC-STD-048, ZARC-OUT-011.

**Behavior and module boundary:** Observe declared health → evaluate profile-specific supervision → request defined reaction → observe and record actual response.

**Invariants, refusal and recovery:** No generic safe state or ASIL claim; separate supervision request from actual reaction.

**Resource, time and concurrency:** Product-specific fault-tolerant interval and monitor independence required.

**Authority:** Safety allocation owns reaction; diagnostic record is observation only.

**Source inputs:** `src/runtime/core/src/core.c`; `src/engineering/simulation/diagnostic_events.py`

**Verification oracle:** Benign injected failure, stale observation, independent response and timing tests.

**Candidate test inputs:** `src/runtime/core/tests/test_core.c`; `tests/simulation/test_diagnostic_events.py`

**Open closure obligations:** Actual independent mechanisms, product safety analysis and physical evidence.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-016 — Security Services

Architecture: SYS-SEC; ADR-0011. Profiles: P-SECURITY. Interfaces: INT-012.

Responsibility: Provide identity, key handling, cryptographic operations and access decisions for selected security profiles.

Allocated entries (20): ZARC-ENG-018, ZARC-ASR-026, ZARC-ASR-027, ZARC-ADOPT-027, ZARC-NET-011, ZARC-ASR-003, ZARC-ASR-004, ZARC-ASR-005, ZARC-ASR-011, ZARC-ASR-014, ZARC-ADOPT-026, ZARC-ADOPT-029, ZARC-ADOPT-030, ZARC-ADOPT-031, ZARC-ASR-029, ZARC-SEC-001, ZARC-ADOPT-027.1, ZARC-ADOPT-029.1, ZARC-ADOPT-030.1, ZARC-SEC-001.1.

**Behavior and module boundary:** Resolve authorized provider and identity → evaluate scoped authorization → perform approved operation via provider → record outcome.

**Invariants, refusal and recovery:** No self-asserted wire identity or algorithm fallback; missing authority fails closed.

**Resource, time and concurrency:** Selected provider limits, credential lifetime and latency per profile; local fixture is not production trust.

**Authority:** Security service mediates; keys remain with admitted provider and authorized owner.

**Source inputs:** `src/engineering/services/trust.py`; `src/engineering/services/signed_update.py`; `src/engineering/platform/local_tls.py`

**Verification oracle:** Invalid identity, unsupported capability and revoked/expired credential fixture.

**Candidate test inputs:** `tests/engineering_services/test_signed_evidence.py`; `tests/platform/test_local_tls.py`

**Open closure obligations:** Approved provider, credential lifecycle and hardware-backed evidence.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-017 — Update and Integrity Manager

Architecture: SYS-UPD; ADR-0012. Profiles: P-UPDATE. Interfaces: INT-013.

Responsibility: Verify signed update artefacts, stage and activate updates, expose rollback status.

Allocated entries (9): ZARC-ENG-033, ZARC-ASR-006, ZARC-ASR-007, ZARC-ASR-017, ZARC-ADOPT-028, ZARC-ADOPT-038, ZARC-ASR-030, ZARC-TEC-004, ZARC-ADOPT-028.1.

**Behavior and module boundary:** Verify target/configuration and admitted evidence → stage → trial activation → health pending → commit or confirmed prior image/recovery blocked.

**Invariants, refusal and recovery:** Installed, observed and accepted state distinct; accepted counter monotonic; unverified image refused.

**Resource, time and concurrency:** Host transition model only; maintenance window, durable storage and recovery deadline profile-specific.

**Authority:** Authorized maintenance and trust provider prerequisites; separate health acceptance.

**Source inputs:** `src/engineering/services/deployment.py`; `src/engineering/platform/update_review.py`; `src/engineering/platform/coordinated_update.py`

**Verification oracle:** Wrong digest/counter, unhealthy trial, rollback identity and future interrupted durable recovery.

**Candidate test inputs:** `tests/engineering_services/test_services.py`; `tests/platform/test_update_review.py`; `tests/platform/test_coordinated_update.py`

**Open closure obligations:** Actual bootloader/storage/power-loss execution and independent acceptance.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-018 — Diagnostics and Observability Service

Architecture: SYS-UPD; ADR-0012. Profiles: P-DIAG;P-UPDATE. Interfaces: INT-007, INT-013, INT-014.

Responsibility: Expose diagnostic fault records and observable health data through declared interfaces.

Allocated entries (17): ZARC-CON-033, ZARC-SVC-008, ZARC-SVC-025, ZARC-SVC-026, ZARC-SVC-016, ZARC-CON-019, ZARC-CON-020, ZARC-ADOPT-017, ZARC-ADOPT-018, ZARC-SVC-015, ZARC-STD-023, ZARC-ADOPT-009, ZARC-ADOPT-077, ZARC-TEC-007, ZARC-TEC-008, ZARC-ENG-035, ZARC-ADOPT-077.1.

**Behavior and module boundary:** Load pinned local observations → open role-scoped session → read allowed catalog/history → expire/close → audit refusal and observations.

**Invariants, refusal and recovery:** Unknown/stale quality visible; local session grants no live device or maintenance write authority.

**Resource, time and concurrency:** Local bounded sessions/audit; selected diagnostic catalog, retention and time limits required.

**Authority:** Authorized tester reads scoped synthetic observations; no physical operation authority.

**Source inputs:** `src/engineering/simulation/diagnostic_session.py`; `src/engineering/simulation/diagnostic_events.py`; `src/engineering/simulation/diagnostic_workflow.py`

**Verification oracle:** Role, expiry, stale observation, event debounce/aging and invalid input tests.

**Candidate test inputs:** `tests/simulation/test_diagnostic_session.py`; `tests/simulation/test_diagnostic_events.py`; `tests/simulation/test_diagnostic_cli.py`

**Open closure obligations:** Native selected UDS/ISO-TP/DoIP/OBD/SOVD bindings not implemented.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-019 — Host and Hypervisor Adapter

Architecture: SYS-HOST; ADR-0013. Profiles: P-HPC;P-ZONAL. Interfaces: INT-015, INT-028.

Responsibility: Map ZARC services onto HPC/hypervisor partitions with declared isolation and timing consequences.

Allocated entries (18): ZARC-HOST-012, ZARC-TEC-010, ZARC-ENG-037, ZARC-HOST-001, ZARC-HOST-002, ZARC-HOST-003, ZARC-HOST-007, ZARC-HOST-008, ZARC-HOST-011, ZARC-HOST-013, ZARC-ADOPT-023, ZARC-HOST-004, ZARC-HOST-005, ZARC-HOST-006, ZARC-HOST-009, ZARC-HOST-015, ZARC-HOST-010, ZARC-HOST-014.

**Behavior and module boundary:** Resolve host partition descriptor → admit declared capabilities → map authorized observations → report host loss and configuration state.

**Invariants, refusal and recovery:** Host failure must not imply independent real-time state; no fabricated installed identity.

**Resource, time and concurrency:** Current selected read-only Android properties and local adapters; actual quota and shared-memory limits TBD.

**Authority:** Host adapter never owns independent native resources.

**Source inputs:** `src/engineering/platform/vhal_observation.py`; `src/engineering/platform/interoperability.py`

**Verification oracle:** Version mismatch, unmapped property and future host-loss/recovery vectors.

**Candidate test inputs:** `tests/platform/test_vhal_observation.py`; `tests/platform/test_interoperability.py`

**Open closure obligations:** Actual hypervisor isolation, device/reset assignment and Binder/native peers.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-020 — Virtual Platform Backend

Architecture: SYS-SIM; ADR-0009. Profiles: P-VIRTUAL;LAB. Interfaces: INT-010, INT-016.

Responsibility: Execute the reference configuration against a simulated environment (host build or SIL) for early evidence.

Allocated entries (12): ZARC-PL-023, ZARC-VER-005, ZARC-VER-014, ZARC-ADOPT-047, ZARC-ADOPT-052, ZARC-ENG-010, ZARC-ENG-011, ZARC-ENG-012, ZARC-ENG-013, ZARC-ENG-014, ZARC-OUT-007, ZARC-ADOPT-052.1.

**Behavior and module boundary:** Admit provider, firmware/model and topology → configure/reset → start/step or run batch per declared capability → observe → stop and seal run.

**Invariants, refusal and recovery:** One declared time authority; unsupported operation refused; record fidelity and distinguish replay from native execution.

**Resource, time and concurrency:** Provider-specific limits; bounded functional graph and fixture runs; no physical timing claim.

**Authority:** Test-only logical time and IO authority; cannot operate physical resources.

**Source inputs:** `src/engineering/simulation/provider_session.py`; `src/engineering/simulation/provider.py`; `src/engineering/simulation/cosim_master.py`; `src/engineering/simulation/fmi_execution.py`

**Verification oracle:** Reset/epoch, unsupported step, ordering, deterministic replay and matched model outputs.

**Candidate test inputs:** `tests/simulation/test_provider_session.py`; `tests/simulation/test_cosim_master.py`; `tests/simulation/test_fmi_execution.py`

**Open closure obligations:** General interchangeable native execution, selected synchronized peers and generic SSP.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-021 — Digital Twin Interface

Architecture: SYS-SIM; ADR-0009. Profiles: P-VIRTUAL. Interfaces: INT-017.

Responsibility: Publish declared observations to an external twin; inbound proposals use separate normal typed contract and authority admission.

Allocated entries (2): ZARC-ADOPT-019, ZARC-ADOPT-046.

**Behavior and module boundary:** Validate declared signal mapping → associate source identity/epoch/time/quality → publish bounded outbound observations → display disconnected/stale explicitly.

**Invariants, refusal and recovery:** Measured and commanded state distinct; no reverse authority; recorded replay labelled historical.

**Resource, time and concurrency:** Selected stream buffering, freshness, signal units and retention must be pinned; replay not live.

**Authority:** Outbound authorized observations only; any inbound proposal enters separate normal policy.

**Source inputs:** `src/engineering/simulation/telemetry.py`; `src/engineering/simulation/multi_telemetry.py`; `src/engineering/simulation/twin_viewer.py`; `src/engineering/simulation/vss.py`

**Verification oracle:** Mapping, unknown/stale quality, order, loss and replay labelling vectors.

**Candidate test inputs:** `tests/simulation/test_telemetry.py`; `tests/simulation/test_multi_telemetry.py`; `tests/simulation/test_twin_viewer.py`

**Open closure obligations:** Integrated native live twin, full selected mapping and authorized external peer.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-022 — AI Proposal and Policy Gate

Architecture: SYS-AI; ADR-0014. Profiles: P-AI. Interfaces: INT-018, INT-019.

Responsibility: Accept model proposals with confidence and lineage; apply policy limits; route accepted proposals through standard contracts.

Allocated entries (19): ZARC-VER-019, ZARC-ADOPT-054, ZARC-ADOPT-056, ZARC-ADOPT-057, ZARC-ADOPT-058, ZARC-ADOPT-059, ZARC-ADOPT-061, ZARC-ADOPT-062, ZARC-ADOPT-063, ZARC-ADOPT-064, ZARC-ADOPT-065, ZARC-ADOPT-067, ZARC-ADOPT-068, ZARC-ADOPT-069, ZARC-ADOPT-070, ZARC-ENG-023, ZARC-ENG-024, ZARC-OUT-014, ZARC-ADP-001.

**Behavior and module boundary:** Validate model identity and proposal provenance → check freshness/confidence/policy → return review candidate or refusal → normal contract path if authorized.

**Invariants, refusal and recovery:** No autonomous acceptance, resource or direct actuation; deterministic abstention on missing policy.

**Resource, time and concurrency:** Current bounded host proposal and optional CPU fixture; model runtime budget per selected profile.

**Authority:** Policy gate recommends; authorized consumer decides under normal contracts.

**Source inputs:** `src/engineering/services/policy.py`; `src/engineering/platform/inference_runtime.py`

**Verification oracle:** Invalid identity, stale, unsupported operation, confidence boundary and policy refusal.

**Candidate test inputs:** `tests/engineering_services/test_services.py`; `tests/platform/test_inference_runtime.py`

**Open closure obligations:** Full selected model evaluation, approved policy and independent resource evidence.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-023 — Model Lifecycle Registry

Architecture: SYS-AI; ADR-0014. Profiles: P-AI. Interfaces: INT-019.

Responsibility: Version, document and distribute models with intended use and limitations; no autonomous deployment authority.

Allocated entries (1): ZARC-TEC-005.

**Behavior and module boundary:** Register immutable model descriptor → verify exact model/schema/runtime compatibility → record evaluation and admitted resource budget → select or refuse.

**Invariants, refusal and recovery:** Model version independent from firmware; no automatic deployment or activation.

**Resource, time and concurrency:** Selected precision, preprocessing, artifact size and runtime resources; current fixture limited.

**Authority:** Registry owns metadata; authorized deployment and policy separate.

**Source inputs:** `src/engineering/platform/inference_runtime.py`; `src/engineering/services/policy.py`

**Verification oracle:** Wrong digest/shape/version, unsupported runtime and budget refusal.

**Candidate test inputs:** `tests/platform/test_inference_runtime.py`; `tests/engineering_services/test_services.py`

**Open closure obligations:** Dedicated complete model registry, authenticity and rollback.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-024 — Engineering Adapter Toolkit

Architecture: SYS-ENG; ADR-0015. Profiles: H0;H1;D. Interfaces: INT-001, INT-020.

Responsibility: Import/export native engineering artefacts read-only; map to ZARC exchange records; preserve authorship and units.

Allocated entries (19): ZARC-ENG-001, ZARC-ENG-008, ZARC-R3-AD-01, ZARC-INT-002, ZARC-R3-AD-04, ZARC-ADOPT-041, ZARC-VER-002, ZARC-TEC-011, ZARC-ADOPT-035, ZARC-ADOPT-037, ZARC-ADOPT-040, ZARC-DX-001, ZARC-ADOPT-044, ZARC-SUP-006, ZARC-ENG-017, ZARC-R3-AD-01.1, ZARC-INT-002.1, ZARC-R3-AD-04.1, ZARC-ADOPT-041.1.

**Behavior and module boundary:** Read authorized native inputs → validate identity and mapping → retain typed facts, units, origin and loss → report unresolved conflict → export only explicit authorized subset.

**Invariants, refusal and recovery:** No source mutation, guessed mapping or silent loss.

**Resource, time and concurrency:** Offline input size and selected tool/version mappings; ARXML inventory subset not full translation.

**Authority:** Source owner retains authoritative fact; adapter only derives observations.

**Source inputs:** `src/engineering/local_exchange/input_inspection.py`; `src/engineering/local_exchange/model.py`; `src/engineering/platform/arxml_inventory.py`

**Verification oracle:** Oracle comparison, tampered input, unknown fields, mapping loss and source unchanged.

**Candidate test inputs:** `tests/local_exchange/test_inspection_integrity.py`; `tests/platform/test_arxml_inventory.py`

**Open closure obligations:** Full selected format round trip, independent golden data and authorization.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-025 — Exchange Package Service

Architecture: SYS-ENG; ADR-0015. Profiles: H0;H1;D. Interfaces: INT-009, INT-021.

Responsibility: Assemble and verify scoped exchange packages: identity, scope, content digests, decisions and exit record.

Allocated entries (6): ZARC-ENG-006, ZARC-R3-AD-03, ZARC-ENG-015, ZARC-SUP-014, ZARC-ENG-006.1, ZARC-R3-AD-03.1.

**Behavior and module boundary:** Resolve disclosure scope → assemble manifest and pinned files → verify content → transfer → separate recipient decision/exit record.

**Invariants, refusal and recovery:** No undeclared files or acceptance inferred from package; source unchanged.

**Resource, time and concurrency:** H0 package exact 1.0.0; local synthetic version 1 delivery; bounded files.

**Authority:** Producer assembles; independent verifier/recipient retains decision.

**Source inputs:** `src/engineering/local_exchange/package.py`; `src/engineering/local_exchange/verify_package.py`; `src/engineering/local_exchange/recipient_review.py`

**Verification oracle:** Tamper, missing files, unsupported versions, independent tool removal/exit.

**Candidate test inputs:** `tests/local_exchange/test_package.py`; `tests/local_exchange/test_recipient_review.py`

**Open closure obligations:** Actual authorized H1 exchange and version-pair compatibility.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-026 — Specification and Profile Catalog Tooling

Architecture: SYS-SPEC; ADR-0001. Profiles: D;R. Interfaces: INT-001, INT-006, INT-023.

Responsibility: Publish requirement/profile catalog views, schema artefacts and interpretation notes with stable identifiers.

Allocated entries (16): ZARC-PRF-003, ZARC-R3-CO-01, ZARC-R3-CO-02, ZARC-R3-CO-05, ZARC-PRF-001, ZARC-GOV-002, ZARC-STD-012, ZARC-PL-010, ZARC-VER-024, ZARC-R3-AD-02, ZARC-PRF-002, ZARC-PRF-003.1, ZARC-R3-CO-02.1, ZARC-R3-CO-05.1, ZARC-PRF-001.1, ZARC-GOV-002.1.

**Behavior and module boundary:** Read controlled requirements/profile/version → validate stable IDs → produce catalog views and linked schemas → publish exact edition and approval state.

**Invariants, refusal and recovery:** No new authority or edited normative text in rendered view; draft state remains explicit.

**Resource, time and concurrency:** Offline build; selected catalog editions and translations require review.

**Authority:** Publication tooling renders; governance owns changes and approval.

**Source inputs:** `src/engineering/local_exchange/registry.py`; `src/engineering/local_exchange/trace.py`; `src/engineering/tooling/publication/build_requirements_site.py`

**Verification oracle:** Stable IDs, broken links, reproducible publication and claim-boundary checks.

**Candidate test inputs:** `tests/local_exchange/test_registry.py`; `tests/test_publication_consistency.py`; `tests/test_portal_claims.py`

**Open closure obligations:** Complete selected profile catalog, translation and immutable signed publication.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-027 — Conformance Test Kit

Architecture: SYS-VER; ADR-0009. Profiles: D;LAB;R. Interfaces: INT-001, INT-009, INT-022.

Responsibility: Execute profile conformance tests against an implementation and emit signed, reproducible results.

Allocated entries (6): ZARC-EVD-001, ZARC-STD-038, ZARC-ENG-019, ZARC-ENG-020, ZARC-STD-039, ZARC-EVD-001.1.

**Behavior and module boundary:** Select pinned profile and fixtures → execute against declared implementation → preserve observed result and environment → emit scope-linked evidence.

**Invariants, refusal and recovery:** Unavailable/partial/skip not pass; test kit cannot grant independent acceptance.

**Resource, time and concurrency:** Fixture-specific duration/resource limits and selected version; offline where supported.

**Authority:** Test harness executes; independent implementer and reviewer decide acceptance.

**Source inputs:** `src/engineering/simulation/simulation_campaign.py`; `src/engineering/pipeline/record_unit_execution.py`

**Verification oracle:** Negative/unsupported fixtures, exact-revision joins, source outcome retention.

**Candidate test inputs:** `tests/simulation/test_simulation_campaign.py`; `tests/test_unit_execution_record.py`

**Open closure obligations:** Complete portable redistribution kit and independent execution.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-028 — Governance and Traceability Records

Architecture: SYS-GOV; ADR-0016. Profiles: ALL. Interfaces: None (controlled records).

Responsibility: Maintain approved baseline bindings, change decisions, review records and deviation logs.

Allocated entries (42): ZARC-VER-001, ZARC-VER-021, ZARC-R3-GV-05, ZARC-R3-GV-06, ZARC-R3-GV-07, ZARC-VER-022, ZARC-R3-CH-03, ZARC-R3-GV-04, ZARC-VER-012, ZARC-ADOPT-039, ZARC-ADOPT-043, ZARC-ENG-029, ZARC-ENG-030, ZARC-GOV-001, ZARC-STD-002, ZARC-STD-003, ZARC-STD-004, ZARC-STD-005, ZARC-STD-036, ZARC-STD-059, ZARC-VER-010, ZARC-VER-016, ZARC-VER-023, ZARC-OUT-016, ZARC-ADOPT-032, ZARC-GOV-003, ZARC-STD-008, ZARC-STD-062, ZARC-STD-063, ZARC-STD-064, ZARC-VER-021.1, ZARC-R3-GV-05.1, ZARC-R3-GV-06.1, ZARC-R3-GV-07.1, ZARC-VER-022.1, ZARC-VER-012.1, ZARC-ADOPT-039.1, ZARC-ADOPT-043.1, ZARC-ENG-029.1, ZARC-ENG-030.1, ZARC-GOV-001.1, ZARC-GOV-003.1.

**Behavior and module boundary:** Record controlled baseline → resolve impact and review identity → invalidate stale evidence → record authorized disposition → publish immutable decision.

**Invariants, refusal and recovery:** No implied approval from commit or tests; preserve independent review and external gates.

**Resource, time and concurrency:** Offline record inventory; all 428 technical dispositions required, 15 recorded.

**Authority:** Accountable governance owner controls normative changes; independent reviewer separate.

**Source inputs:** `src/engineering/local_exchange/change_impact.py`; `src/engineering/local_exchange/trace_integrity.py`; `src/engineering/tooling/pipeline/assess_implementation.py`

**Verification oracle:** Missing/orphan references, stale allocation, changed scope and unauthorized disposition checks.

**Candidate test inputs:** `tests/local_exchange/test_trace_integrity.py`; `tests/test_implementation_assessment.py`

**Open closure obligations:** 411 technical reviews, full impact closure and formal signature/independent gate.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-029 — Provenance and Licence Register

Architecture: SYS-GOV; ADR-0017. Profiles: H0;P. Interfaces: INT-024.

Responsibility: Record component inventory, licences, obligations and supply-chain evidence references.

Allocated entries (14): ZARC-R3-SU-02, ZARC-SUP-004, ZARC-SUP-011, ZARC-SUP-016, ZARC-SUP-018, ZARC-SUP-015, ZARC-ENG-021, ZARC-ENG-022, ZARC-ASR-019, ZARC-ADOPT-034, ZARC-SUP-001, ZARC-SUP-003, ZARC-SUP-017, ZARC-SUP-004.1.

**Behavior and module boundary:** Resolve component and artifact identity → record source/version/digest/license obligations → compare declared inventory → report missing or unresolved obligations.

**Invariants, refusal and recovery:** Missing inventory/license blocks affected release claim; local digest not authenticity.

**Resource, time and concurrency:** Selected dependency inventory and update cadence; actual supplier records external.

**Authority:** Quality owner records disposition; license and supplier rights external.

**Source inputs:** `src/engineering/platform/supply_chain_statement.py`; `src/engineering/local_exchange/provenance.py`

**Verification oracle:** Wrong digest, missing provenance, substituted component and unresolved obligation fixtures.

**Candidate test inputs:** `tests/platform/test_supply_chain_statement.py`; `tests/local_exchange/test_provenance.py`

**Open closure obligations:** Complete SBOM, qualified licensing/distribution review and independent supplier substitution.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## CMP-030 — Reference Platform Kit

Architecture: SYS-PLATFORM; ADR-0020. Profiles: P-PLATFORM;P-ZONAL;P-INDUSTRIAL. Interfaces: INT-005, INT-025, INT-026, INT-028.

Responsibility: Provide board, electrical, peripheral, timing and resource-budget reference integration for the selected platform profiles.

Allocated entries (16): ZARC-DX-002, ZARC-ADOPT-001, ZARC-ADOPT-022, ZARC-ADOPT-074, ZARC-PL-014, ZARC-ADOPT-004, ZARC-ADOPT-007, ZARC-ADOPT-008, ZARC-ADOPT-048, ZARC-ADOPT-049, ZARC-ADOPT-050, ZARC-ADOPT-053, ZARC-ADOPT-006, ZARC-ADOPT-045, ZARC-ADOPT-010, ZARC-PL-006.

**Behavior and module boundary:** Pin target and wiring/model revision → resolve peripheral/resource assignment → build native reference → execute matched scenarios → retain observed limits.

**Invariants, refusal and recovery:** Virtual topology is not electrical equivalence; unsupported peripheral recorded; no physical acceptance from emulation.

**Resource, time and concurrency:** Target-specific CPU/RAM/flash/stack and peripheral limits; physical instrumentation/correlation separate.

**Authority:** Reference kit provides configuration; target owners control actual hardware.

**Source inputs:** `src/runtime/core/zephyr/src/main.c`; `src/engineering/simulation/topology.py`; `src/engineering/simulation/native_models.py`

**Verification oracle:** Native build, mapping, unsupported device and future physical correlation.

**Candidate test inputs:** `tests/simulation/test_topology.py`; `tests/simulation/test_native_models.py`; `src/runtime/core/tests/test_core.c`

**Open closure obligations:** Complete board/peripheral selection, physical verification and approved correlation.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.
