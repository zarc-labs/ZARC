# Interface control document candidates — 28 interfaces

Reviewed architecture and source inventory: 696997ad408edf0b5526e9eec87763c66a78bbf0.

Each numbered ICD is a proposed design record. Architecture data content and selected binding remain authoritative at architecture level. Candidate behavior is not a frozen wire contract; unresolved schema details, numerical bounds, independent peer evidence and authority decisions remain explicit. No independent approval or acceptance.

## ICD-001 — INT-001: Contract schema publication

Provider: CMP-001. Consumer: CMP-002;CMP-024;CMP-026;CMP-027.

Purpose: Publish, version and validate vendor-neutral contract schemas.

**Architecture data fields:** Contract ID; version; types; units; ranges; ownership; compatibility rules.

**Selected binding and pattern:** Versioned schema files plus registry API (JSON); Publish, fetch, validate at build time.

**Proposed sequence/state:** Publish schema identity and version with mandatory types, units, range and ownership; validate against selected dialect; bind digest to generated artifact; consumer resolves exact supported edition before use.

**Timing and capacity:** No runtime deadline; build-time. Local H0 registry supports exact versions; general operation schema and generated codec not yet pinned.

**Negative response and recovery:** Missing/unsupported schema or incompatible semantics refuses publication or admission. No version translation without explicit tested mapping.

**Authority and security:** Signed schema artefacts and digests. No authority is created by transport or observation alone.

**Compatibility:** Semantic versioning with declared compatibility rules. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Offline tool; no runtime dependency.

**Verification method and vectors:** Schema unit tests and review. Golden schema valid/invalid units, unknown version, repeated generation digest; old/new compatibility pair.

**Candidate source/test inputs:** `src/engineering/local_exchange/registry.py`; `tests/local_exchange/test_registry.py`

**Primary allocation (3):** ZARC-PL-011, ZARC-PL-018, ZARC-OUT-012.

**Catalog anchors:** ZARC-CON-001;ZARC-PL-011;ZARC-PL-018.

**Secondary anchor dispositions:** ZARC-CON-001: Schema publication supplies the versioned operation definition consumed by the contract runtime; runtime allocation remains primary.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-002 — INT-002: Service lifecycle control

Provider: CMP-003. Consumer: CMP-002;registered services.

Purpose: Register services and control start, stop and restart.

**Architecture data fields:** Service ID; dependencies; state; fault policy; resource claims.

**Selected binding and pattern:** Internal API plus manifest declarations; Request/response with state notifications.

**Proposed sequence/state:** Registration → dependency validation → start requested → ready/failure → quiesce/stop or declared restart. State notifications must describe observed state separately from request admission.

**Timing and capacity:** Start ordered within declared startup window. Eight-service logical candidate; selected profile must pin transition deadline, restart and cancellation behavior.

**Negative response and recovery:** Refuse invalid dependencies, unauthorized request and impossible transition; roll back logical readiness; actual callback failure and recovery must be explicit.

**Authority and security:** Only authorised control clients. No authority is created by transport or observation alone.

**Compatibility:** Lifecycle API v1; additive extension only. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Lifecycle manager resident from boot.

**Verification method and vectors:** Fault injection and restart tests. Dependency order, cycle, failure propagation, independent service preservation and stop/restart vectors.

**Candidate source/test inputs:** `src/runtime/core/include/zarc/core.h`; `src/runtime/core/tests/test_core.c`

**Primary allocation (16):** ZARC-SVC-001, ZARC-SVC-002, ZARC-SVC-003, ZARC-SVC-004, ZARC-SVC-005, ZARC-SVC-006, ZARC-SVC-007, ZARC-SVC-011, ZARC-SVC-012, ZARC-SVC-013, ZARC-SVC-021, ZARC-SVC-009, ZARC-SVC-028, ZARC-SVC-029, ZARC-SVC-010, ZARC-SVC-018.

**Catalog anchors:** ZARC-SVC-001;ZARC-SVC-002;ZARC-SVC-010.

**Secondary anchor dispositions:** None outside primary allocation.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-003 — INT-003: Typed service invocation

Provider: CMP-002. Consumer: Service providers and consumers;CMP-009.

Purpose: Transport-independent request/response invocation of typed operations.

**Architecture data fields:** Operation ID; typed request/response; correlation; error code.

**Selected binding and pattern:** Binding-neutral API; transport selected by deployment; Synchronous request/response with declared timeout.

**Proposed sequence/state:** Request carries operation identity, version, typed value, session, correlation, deadline and principal; decode and validate before admission; retain scoped result; report actual effect separately.

**Timing and capacity:** Bounded by callee deadline class. Native candidate uses exact 20-byte layout and single-owner serialization; general payload, correlation and timeout rules require selected ICD edition.

**Negative response and recovery:** Malformed, expired, unknown role/version and conflicting retry refused; duplicate same intent returns previous admission; unknown result not fabricated.

**Authority and security:** Caller identity checked by policy. No authority is created by transport or observation alone.

**Compatibility:** Contract version negotiated; incompatible request rejected. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** As available as the providing service.

**Verification method and vectors:** Conformance tests per profile. Boundary values, invalid size, independent sessions, duplicate/conflict and expiry vectors.

**Candidate source/test inputs:** `src/runtime/core/include/zarc/core.h`; `src/runtime/core/tests/test_core.c`

**Primary allocation (48):** ZARC-INT-001, ZARC-PL-002, ZARC-TEC-001, ZARC-NET-002, ZARC-NET-003, ZARC-SYS-003, ZARC-SYS-017, ZARC-CON-001, ZARC-CON-002, ZARC-CON-003, ZARC-CON-004, ZARC-CON-005, ZARC-CON-006, ZARC-CON-007, ZARC-CON-008, ZARC-CON-009, ZARC-CON-010, ZARC-CON-012, ZARC-CON-013, ZARC-CON-014, ZARC-CON-015, ZARC-CON-016, ZARC-CON-017, ZARC-CON-018, ZARC-CON-022, ZARC-CON-023, ZARC-CON-028, ZARC-CON-032, ZARC-NET-010, ZARC-ENG-038, ZARC-CON-011, ZARC-CON-027, ZARC-CON-029, ZARC-CON-030, ZARC-CON-031, ZARC-NET-006, ZARC-ADOPT-002, ZARC-ADOPT-003, ZARC-ADOPT-020, ZARC-ADOPT-021, ZARC-INT-003, ZARC-STD-024, ZARC-OUT-005, ZARC-INT-001.1, ZARC-TEC-001.1, ZARC-SYS-003.1, ZARC-SYS-017.1, ZARC-INT-003.1.

**Catalog anchors:** ZARC-CON-010;ZARC-CON-022;ZARC-CON-028.

**Secondary anchor dispositions:** None outside primary allocation.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-004 — INT-004: Event and notification channel

Provider: CMP-002. Consumer: Subscribed services and tools;CMP-009.

Purpose: Publish typed events with declared queue and drop behaviour.

**Architecture data fields:** Event ID; payload; timestamp; source; sequence.

**Selected binding and pattern:** Binding-neutral; transport selected by deployment; Publish/subscribe with declared queue depth.

**Proposed sequence/state:** Publish typed event with source, epoch, sequence, timestamp and validity; bounded queue; consumer checks ordering and freshness; on gap reconcile via declared snapshot.

**Timing and capacity:** Bounded queues with occupancy evidence. Eight slots in native candidate; configured depth, drop policy, payload and snapshot encoding require profile decision.

**Negative response and recovery:** Reject-new on current FIFO saturation; record saturating drop count, high-water and unknown state on gap; no silent drop or stale-as-live.

**Authority and security:** Topic authorisation and payload classification. No authority is created by transport or observation alone.

**Compatibility:** Event schema version; consumer compatibility declared. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Best effort unless contract states otherwise.

**Verification method and vectors:** Queue occupancy and loss tests. Fill, overflow, wrap/epoch, duplicate, gap and snapshot recovery vectors.

**Candidate source/test inputs:** `src/runtime/core/src/core.c`; `src/runtime/core/tests/test_core.c`

**Primary allocation (24):** ZARC-CON-001, ZARC-CON-002, ZARC-CON-003, ZARC-CON-004, ZARC-CON-005, ZARC-CON-006, ZARC-CON-007, ZARC-CON-008, ZARC-CON-009, ZARC-CON-010, ZARC-CON-012, ZARC-CON-013, ZARC-CON-014, ZARC-CON-015, ZARC-CON-016, ZARC-CON-018, ZARC-CON-022, ZARC-CON-023, ZARC-CON-028, ZARC-CON-032, ZARC-CON-027, ZARC-CON-029, ZARC-CON-030, ZARC-CON-031.

**Catalog anchors:** ZARC-CON-011;ZARC-CON-029;ZARC-RT-013.

**Secondary anchor dispositions:** ZARC-CON-011: UART companion semantic equivalence may include events where selected; invocation is the primary allocation and event coverage is conditional. ZARC-RT-013: Event queue behavior contributes occupancy inputs to the timing observer; measurement remains primary.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-005 — INT-005: Manifest resolution

Provider: CMP-007. Consumer: CMP-003;CMP-008;CMP-012;CMP-030.

Purpose: Resolve a platform manifest into the runnable configuration.

**Architecture data fields:** Manifest document; selections; option values; provider choices; budgets.

**Selected binding and pattern:** Versioned manifest document plus resolver API; Load, validate, query.

**Proposed sequence/state:** Load versioned manifest; validate exact selections, provider capabilities, dependencies and budgets; resolve deterministic order; emit resolved identity before admission.

**Timing and capacity:** At boot before service start. Host candidate composition; actual native devicetree reconciliation and full profile schema open.

**Negative response and recovery:** Missing required provider, cycle, conflict or over-budget configuration fails closed; no guessed defaults.

**Authority and security:** Signed manifest digest recorded in evidence. No authority is created by transport or observation alone.

**Compatibility:** Manifest schema version; migration rules. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Boot-critical.

**Verification method and vectors:** Configuration matrix tests. Permutation, missing provider, exact/one-over budget, conflicting allocation and digest vectors.

**Candidate source/test inputs:** `src/engineering/services/composition.py`; `tests/engineering_services/test_services.py`

**Primary allocation (10):** ZARC-SYS-011, ZARC-SYS-014, ZARC-PL-001, ZARC-SYS-018, ZARC-ENG-004, ZARC-ENG-025, ZARC-SYS-012, ZARC-SYS-010, ZARC-OUT-002, ZARC-PL-001.1.

**Catalog anchors:** ZARC-PL-001;ZARC-PL-002;ZARC-PL-019.

**Secondary anchor dispositions:** ZARC-PL-002: Manifest-selected provider supports the portable-core dependency boundary; source/build inspection remains primary. ZARC-PL-019: Resolved protection capability declarations feed configuration validation; admission remains primary.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-006 — INT-006: Configuration validation report

Provider: CMP-008. Consumer: CMP-012;CMP-026;build tooling.

Purpose: Report profile-rule and dependency violations before build or run.

**Architecture data fields:** Rule ID; severity; violated selection; remedy.

**Selected binding and pattern:** Structured report artefact; Batch validation.

**Proposed sequence/state:** Validate selected configuration and emit verdict, error_count, warning_count, errors/warnings with code/message/location and checks with check/status/detail for H0 candidate.

**Timing and capacity:** Build-time or boot-time. H0 result shape implemented; report signature, full rule IDs and boot-time profile contract not yet established.

**Negative response and recovery:** Blocking error means FAIL; warning only permitted for optional unknown; never admit unsupported mandatory capability.

**Authority and security:** Report signed with configuration digest. No authority is created by transport or observation alone.

**Compatibility:** Report schema v1. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Offline tool.

**Verification method and vectors:** Review and negative tests. Golden JSON shape, optional warning, missing mandatory and conflict refusal.

**Candidate source/test inputs:** `src/engineering/local_exchange/validate.py`; `tests/local_exchange/test_validation_contract.py`

**Primary allocation (18):** ZARC-ENG-002, ZARC-PL-007, ZARC-PL-012, ZARC-PL-003, ZARC-PL-004, ZARC-PL-005, ZARC-PL-009, ZARC-ENG-032, ZARC-SYS-006, ZARC-PL-013, ZARC-PL-019, ZARC-PL-008, ZARC-PL-024, ZARC-PL-025, ZARC-ADOPT-036, ZARC-SVC-014, ZARC-ADOPT-005, ZARC-PL-024.1.

**Catalog anchors:** ZARC-PL-003;ZARC-PL-004.

**Secondary anchor dispositions:** None outside primary allocation.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-007 — INT-007: Timing telemetry

Provider: CMP-005. Consumer: CMP-012;CMP-018;CMP-003.

Purpose: Emit evidence-grade timing measurements.

**Architecture data fields:** Task ID; release; completion; deadline; queue depth; headroom fraction.

**Selected binding and pattern:** Internal ring buffer plus evidence record; Sampled continuous observation.

**Proposed sequence/state:** Record release/completion/deadline and queue occupancy tied to task/configuration/clock; export bounded read-only samples and missing/loss counters.

**Timing and capacity:** Sampled at deadline granularity. Current fixture timestamps are not physical measurements; sample overhead/uncertainty and approved workload bounds TBD.

**Negative response and recovery:** Do not suppress deadline misses or infer missing timing. Incomparable clock domains mark unavailable.

**Authority and security:** Read-only to other components. No authority is created by transport or observation alone.

**Compatibility:** Record schema v1. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Available while runtime is running.

**Verification method and vectors:** Measured tests with induced load. Deadline boundary, invalid timestamp, queue high-water, saturation and physical correlation separately.

**Candidate source/test inputs:** `src/runtime/core/src/core.c`; `tests/simulation/test_ecu_resources.py`

**Primary allocation (11):** ZARC-RT-008, ZARC-RT-009, ZARC-RT-011, ZARC-RT-012, ZARC-RT-013, ZARC-RT-015, ZARC-RT-016, ZARC-RT-026, ZARC-RT-033, ZARC-RT-034, ZARC-RT-022.

**Catalog anchors:** ZARC-RT-010;ZARC-RT-012;ZARC-RT-013.

**Secondary anchor dispositions:** ZARC-RT-010: Timing observer supplies release and completion records to the scheduler deadline verification; physical measurement remains required.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-008 — INT-008: Evidence record format

Provider: CMP-012. Consumer: CMP-013;external recipients.

Purpose: Immutable, attributable record of a verification observation.

**Architecture data fields:** Identity; configuration digest; requirement and verification IDs; method; result state; artefacts; environment.

**Selected binding and pattern:** Canonical bundle with digests and signature; Immutable record creation and export.

**Proposed sequence/state:** Capture exact observation, environment, configuration and source verdict; digest declared artifacts; seal with admitted signer where required; preserve original outcome during export.

**Timing and capacity:** At observation and export. Existing H0 evidence/package and signed candidate formats are scoped; unified canonical representation and retention selected separately.

**Negative response and recovery:** Missing/changed bytes, wrong identity or unauthorized disclosure block applicable evidence; no signature-as-acceptance.

**Authority and security:** Signature, digest and disclosure scope. No authority is created by transport or observation alone.

**Compatibility:** Schema v1; explicit version field. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Offline portable.

**Verification method and vectors:** Independent verification of sample. Tamper, wrong digest, missing artifact, scope mismatch and nonpass outcome preservation.

**Candidate source/test inputs:** `src/engineering/services/signed_evidence.py`; `tests/engineering_services/test_signed_evidence.py`

**Primary allocation (19):** ZARC-VER-003, ZARC-VER-008, ZARC-ENG-007, ZARC-ENG-009, ZARC-EVD-002, ZARC-STD-028, ZARC-STD-031, ZARC-VER-004, ZARC-VER-009, ZARC-ASR-008, ZARC-TEC-012, ZARC-TEC-013, ZARC-ADOPT-051, ZARC-EVD-003, ZARC-OUT-006, ZARC-ENG-005, ZARC-OUT-009, ZARC-VER-003.1, ZARC-EVD-003.1.

**Catalog anchors:** ZARC-VER-001;ZARC-VER-003;ZARC-EVD-001.

**Secondary anchor dispositions:** ZARC-VER-001: Evidence records supply trace graph nodes; governance owns full bidirectional closure. ZARC-EVD-001: Evidence record format supports the conformance kit; kit execution remains primary.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-009 — INT-009: Evidence verification

Provider: CMP-013. Consumer: CMP-025;CMP-027;recipient tooling.

Purpose: Verify a bundle without trusting the author.

**Architecture data fields:** Verdict inputs; discrepancies; missing evidence list.

**Selected binding and pattern:** CLI and library API; Request/response.

**Proposed sequence/state:** Supply trusted expected identity and schema; read declared inventory; verify integrity and scoped claims; return distinct verdict and discrepancies; recipient decision separate.

**Timing and capacity:** Offline; bounded by bundle size. H0 local verifier pins exchange-package 1.0.0; trusted recipient process and cross-version evidence open.

**Negative response and recovery:** Missing, inconclusive and failure distinct; unsupported exact version refused; no acceptance from integrity alone.

**Authority and security:** Verifies signature and digest chain. No authority is created by transport or observation alone.

**Compatibility:** Bundle schema v1. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Offline.

**Verification method and vectors:** Cross-checks against replay sample. Missing, altered, extra file, wrong schema and independent recipient comparison.

**Candidate source/test inputs:** `src/engineering/local_exchange/verify_package.py`; `tests/local_exchange/test_package_integrity.py`

**Primary allocation (7):** ZARC-VER-003, ZARC-EVD-002, ZARC-STD-028, ZARC-VER-006, ZARC-R3-VE-04, ZARC-OUT-008, ZARC-VER-003.1.

**Catalog anchors:** ZARC-VER-008;ZARC-VER-021;ZARC-EVD-003.

**Secondary anchor dispositions:** ZARC-VER-008: Verifier consumes controlled catalog and execution records; catalog integrity and record creation remain primary. ZARC-VER-021: Verification consumes impact-driven evidence dispositions; governance owns change assessment. ZARC-EVD-003: Evidence verifier checks a selected domain package; domain evidence assembly remains primary.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-010 — INT-010: Verification fixture control

Provider: CMP-014. Consumer: CMP-020;HIL fixtures.

Purpose: Drive scenarios, time control and fault injection.

**Architecture data fields:** Scenario ID; time mode; IO model; fault schedule.

**Selected binding and pattern:** Fixture API; Command/control with status.

**Proposed sequence/state:** Admit fixture and environment identity; configure/reset; apply declared logical stimuli in order; record observation; compare independent expected output; stop/seal.

**Timing and capacity:** Deterministic simulated time. Virtual scenario step/event bounds explicit in selected fixture; HIL calibration and physical limits separately approved.

**Negative response and recovery:** Invalid fixture, unsupported mode, failed stimulus or oracle mismatch aborts affected claim; preserve partial execution separately.

**Authority and security:** Test-environment authorisation. No authority is created by transport or observation alone.

**Compatibility:** Fixture API v1. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Test environments only.

**Verification method and vectors:** Fixture self-tests. Replay, reset, unsupported operation, oracle mismatch and evidence class vectors.

**Candidate source/test inputs:** `src/engineering/simulation/closed_loop_scenario.py`; `tests/simulation/test_closed_loop_scenario.py`

**Primary allocation (12):** ZARC-VER-011, ZARC-ENG-016, ZARC-ADOPT-047, ZARC-ADOPT-052, ZARC-ENG-010, ZARC-ENG-011, ZARC-ENG-012, ZARC-ENG-013, ZARC-ENG-014, ZARC-OUT-007, ZARC-ENG-016.1, ZARC-ADOPT-052.1.

**Catalog anchors:** ZARC-VER-014;ZARC-VER-022.

**Secondary anchor dispositions:** ZARC-VER-014: Fixture control supplies co-simulation stimuli and oracle; backend execution owns the interface behavior. ZARC-VER-022: Fixture execution produces evidence for reviewer disposition; independent review authority is not a fixture responsibility.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-011 — INT-011: Safety supervision

Provider: CMP-015. Consumer: Safety-relevant services.

Purpose: Heartbeat, plausibility and safe-state supervision.

**Architecture data fields:** Supervised entity; heartbeat; plausibility result; safe-state request.

**Selected binding and pattern:** Internal supervision API; Cyclic supervision with timeout.

**Proposed sequence/state:** Observe heartbeat and plausibility under declared product scope; supervisor evaluates allocated condition; requests predeclared reaction; observe actual result.

**Timing and capacity:** Within the profile's declared fault-tolerant time. Product-specific fault-tolerant interval, mechanism independence and actual reaction not established by logical fixture.

**Negative response and recovery:** Missing/stale health not nominal; no generic safe state; failure of reaction remains visible.

**Authority and security:** Privileged; only safety functions. No authority is created by transport or observation alone.

**Compatibility:** Supervision API v1. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Available whenever supervised services run.

**Verification method and vectors:** Fault-injection tests. Benign fault, stale observation, failed reaction and approved physical timing evidence.

**Candidate source/test inputs:** `src/runtime/core/src/core.c`; `src/runtime/core/tests/test_core.c`

**Primary allocation (14):** ZARC-ASR-001, ZARC-ASR-002, ZARC-ASR-009, ZARC-ASR-010, ZARC-ASR-012, ZARC-ASR-013, ZARC-ASR-028, ZARC-ADOPT-024, ZARC-ADOPT-025, ZARC-ADOPT-033, ZARC-ENG-036, ZARC-SAF-001, ZARC-STD-048, ZARC-OUT-011.

**Catalog anchors:** ZARC-SAF-001;ZARC-ASR-012.

**Secondary anchor dispositions:** None outside primary allocation.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-012 — INT-012: Security services

Provider: CMP-016. Consumer: All authorised services.

Purpose: Identity, key use, cryptographic operations and access decisions.

**Architecture data fields:** Principal; key handle; operation; access decision.

**Selected binding and pattern:** Internal API backed by declared provider; Request/response.

**Proposed sequence/state:** Resolve admitted security provider and authenticated principal; check scoped authorization; invoke allowed provider operation; return bounded result and audit decision.

**Timing and capacity:** Per-operation class; declared bounds. Existing trust/signature fixtures are scoped; credential ownership, rotation/revocation and hardware allocation selected separately.

**Negative response and recovery:** Unknown capability, unavailable provider or invalid identity fails closed; no downgrade or self-authenticated wire identity.

**Authority and security:** Hardware-backed storage where selected. No authority is created by transport or observation alone.

**Compatibility:** Provider abstraction with declared capability set. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Available before dependent services start.

**Verification method and vectors:** Crypto conformance and negative tests. Invalid identity, unsupported provider, denied operation and authorized replacement fixture.

**Candidate source/test inputs:** `src/engineering/services/trust.py`; `tests/engineering_services/test_signed_evidence.py`

**Primary allocation (20):** ZARC-ENG-018, ZARC-ASR-026, ZARC-ASR-027, ZARC-ADOPT-027, ZARC-NET-011, ZARC-ASR-003, ZARC-ASR-004, ZARC-ASR-005, ZARC-ASR-011, ZARC-ASR-014, ZARC-ADOPT-026, ZARC-ADOPT-029, ZARC-ADOPT-030, ZARC-ADOPT-031, ZARC-ASR-029, ZARC-SEC-001, ZARC-ADOPT-027.1, ZARC-ADOPT-029.1, ZARC-ADOPT-030.1, ZARC-SEC-001.1.

**Catalog anchors:** ZARC-SEC-001;ZARC-ASR-005;ZARC-ASR-003.

**Secondary anchor dispositions:** None outside primary allocation.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-013 — INT-013: Update and integrity

Provider: CMP-017. Consumer: Update source;boot loader;CMP-018.

Purpose: Verify, stage, activate and roll back update artefacts.

**Architecture data fields:** Package digest; signature; version; target; rollback record.

**Selected binding and pattern:** Signed update package; Staged verify-activate with rollback.

**Proposed sequence/state:** Validate signed target/configuration/version and maintenance admission; stage; trial activate; observe health; commit accepted identity/counter or confirm prior image.

**Timing and capacity:** Maintenance window per profile. Pure state model and signed candidate admission; persistent storage, interruption recovery and actual target timing open.

**Negative response and recovery:** Reject incompatible or unverified candidate; no accepted state until separate health decision; uncertain recovery explicitly blocked.

**Authority and security:** Signed metadata; anti-rollback policy where selected. No authority is created by transport or observation alone.

**Compatibility:** Update metadata version. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Available in maintenance mode.

**Verification method and vectors:** Fault-injected update tests. Wrong target/digest/counter, unhealthy trial, prior image identity and interrupted recovery vectors.

**Candidate source/test inputs:** `src/engineering/services/deployment.py`; `tests/platform/test_update_review.py`

**Primary allocation (9):** ZARC-ENG-033, ZARC-ASR-006, ZARC-ASR-007, ZARC-ASR-017, ZARC-ADOPT-028, ZARC-ADOPT-038, ZARC-ASR-030, ZARC-TEC-004, ZARC-ADOPT-028.1.

**Catalog anchors:** ZARC-ASR-006;ZARC-ASR-007;ZARC-ASR-017.

**Secondary anchor dispositions:** None outside primary allocation.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-014 — INT-014: Diagnostics service

Provider: CMP-018. Consumer: Tester tooling;maintenance client.

Purpose: Expose fault records, health and diagnostic history.

**Architecture data fields:** Fault code; status; freeze-frame context; health counters.

**Selected binding and pattern:** Declared diagnostic binding for the selected profile; Request/response plus event notification.

**Proposed sequence/state:** Open scoped local read-only session with admitted principal/role; resolve catalog or historical observation; return identity/time/quality; expire/close and audit.

**Timing and capacity:** On request; event-driven reporting. Local candidate only; UDS, ISO-TP, DoIP, OBD and SOVD explicitly not implemented. Selected protocol version, retention and peer remain open.

**Negative response and recovery:** Refuse unknown/expired session, unauthorized read, unknown or stale data; unsupported maintenance writes or live bindings refused.

**Authority and security:** Authorised diagnostic session. No authority is created by transport or observation alone.

**Compatibility:** Diagnostic schema version. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Available when diagnostics service runs.

**Verification method and vectors:** Diagnostic conformance tests. Role scope, expiration, closed session, stale event and unsupported operation vectors.

**Candidate source/test inputs:** `src/engineering/simulation/diagnostic_session.py`; `tests/simulation/test_diagnostic_session.py`

**Primary allocation (17):** ZARC-CON-033, ZARC-SVC-008, ZARC-SVC-025, ZARC-SVC-026, ZARC-SVC-016, ZARC-CON-019, ZARC-CON-020, ZARC-ADOPT-017, ZARC-ADOPT-018, ZARC-SVC-015, ZARC-STD-023, ZARC-ADOPT-009, ZARC-ADOPT-077, ZARC-TEC-007, ZARC-TEC-008, ZARC-ENG-035, ZARC-ADOPT-077.1.

**Catalog anchors:** ZARC-CON-019;ZARC-CON-020;ZARC-SVC-025.

**Secondary anchor dispositions:** None outside primary allocation.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-015 — INT-015: Host partition integration

Provider: CMP-019. Consumer: Hypervisor and host services.

Purpose: Run ZARC services on hosted partitions with declared isolation consequences.

**Architecture data fields:** Partition identity; shared memory; time base; device access.

**Selected binding and pattern:** Declared hypervisor integration surface; Host-mediated service calls and shared memory.

**Proposed sequence/state:** Admit host/partition descriptor and declared capabilities; map authorized observation; report host identity and loss; independent native function remains separate.

**Timing and capacity:** Host-dependent; declared per profile. Read-only local host fixtures; actual shared memory, quota, device/reset and hypervisor binding not established.

**Negative response and recovery:** Unavailable or mismatched host mapping refused; do not infer guest isolation or installed state from a host report.

**Authority and security:** Per-partition authorisation. No authority is created by transport or observation alone.

**Compatibility:** Integration surface version. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Only in P-HPC/P-ZONAL.

**Verification method and vectors:** P-HPC integration tests. Version mismatch, unmapped property and future host-loss/isolation test.

**Candidate source/test inputs:** `src/engineering/platform/vhal_observation.py`; `tests/platform/test_vhal_observation.py`

**Primary allocation (18):** ZARC-HOST-012, ZARC-TEC-010, ZARC-ENG-037, ZARC-HOST-001, ZARC-HOST-002, ZARC-HOST-003, ZARC-HOST-007, ZARC-HOST-008, ZARC-HOST-011, ZARC-HOST-013, ZARC-ADOPT-023, ZARC-HOST-004, ZARC-HOST-005, ZARC-HOST-006, ZARC-HOST-009, ZARC-HOST-015, ZARC-HOST-010, ZARC-HOST-014.

**Catalog anchors:** ZARC-HOST-001;ZARC-HOST-015.

**Secondary anchor dispositions:** None outside primary allocation.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-016 — INT-016: Simulated environment

Provider: CMP-020. Consumer: ZARC runtime.

Purpose: Provide simulated time, IO and faults to execute the reference configuration.

**Architecture data fields:** Simulation clock; IO values; fault schedule.

**Selected binding and pattern:** Backend API; Environment substitution.

**Proposed sequence/state:** Admit provider capability, firmware/model/topology identity and time authority; configure → reset → start → step or declared batch → observe → stop; seal environment/fidelity.

**Timing and capacity:** Deterministic when frozen clock is selected. Selected Renode/QEMU and functional fixture sessions; generalized synchronized data and replaceable native providers remain open.

**Negative response and recovery:** Unsupported operation refuses; failed step invalidates affected run; no extrapolated synchronization or physical timing.

**Authority and security:** Test environment only. No authority is created by transport or observation alone.

**Compatibility:** Backend API v1. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Test environments only.

**Verification method and vectors:** Simulation determinism tests. Reset/epoch, unsupported step, order and reproducibility across declared provider scopes.

**Candidate source/test inputs:** `src/engineering/simulation/provider_session.py`; `tests/simulation/test_provider_session.py`

**Primary allocation (12):** ZARC-PL-023, ZARC-VER-005, ZARC-VER-014, ZARC-ADOPT-047, ZARC-ADOPT-052, ZARC-ENG-010, ZARC-ENG-011, ZARC-ENG-012, ZARC-ENG-013, ZARC-ENG-014, ZARC-OUT-007, ZARC-ADOPT-052.1.

**Catalog anchors:** ZARC-VER-014;ZARC-ADOPT-035.

**Secondary anchor dispositions:** ZARC-ADOPT-035: Simulation backend is one part of the reproducible SDK workflow; engineering tooling owns the full workflow.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-017 — INT-017: Digital twin exchange

Provider: CMP-021. Consumer: External digital twin.

Purpose: Publish identified observations to an external twin; inbound proposals require separate normal contract admission.

**Architecture data fields:** Signal identity; units; measured or commanded state; quality; provenance; epoch; source time; validity; schema versions.

**Selected binding and pattern:** Declared twin binding; Outbound state publication.

**Proposed sequence/state:** Publish approved signal identity, unit, source clock, epoch, timestamp, quality, provenance, validity and mapping version; consumer presents bounded observation and stale/disconnected state.

**Timing and capacity:** Declared cycle or event. Existing native bench SSE and offline replay; integrated native live twin and selected complete schema/profile not yet established.

**Negative response and recovery:** Unknown mapping, stale data and unavailable stream not live. No inbound control path through outbound observation.

**Authority and security:** Authenticated and authorised twin endpoint. No authority is created by transport or observation alone.

**Compatibility:** VSS schema evolution rules. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Only P-VIRTUAL.

**Verification method and vectors:** Native observation topology and stale/unavailable tests. Unknown signal, stale/loss/order, measured/commanded distinction and replay labelling.

**Candidate source/test inputs:** `src/engineering/simulation/telemetry.py`; `tests/simulation/test_telemetry.py`

**Primary allocation (2):** ZARC-ADOPT-019, ZARC-ADOPT-046.

**Catalog anchors:** ZARC-ADOPT-019;ZARC-ADOPT-046;ZARC-HOST-014.

**Secondary anchor dispositions:** ZARC-HOST-014: Outbound observation shares fleet data provenance and freshness constraints; host-facing export remains primary.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-018 — INT-018: AI proposal and policy gate

Provider: CMP-022. Consumer: Contract clients;safety supervisor.

Purpose: Submit model proposals with confidence and lineage; enforce policy before any consumer acts.

**Architecture data fields:** Proposal; confidence; model ID; input digest; limitation note; policy decision.

**Selected binding and pattern:** Internal API plus contract for accepted proposals; Request/response with abstain option.

**Proposed sequence/state:** Validate bounded proposal/model identity, provenance, input digest, confidence, expiry and scope; evaluate deterministic policy; return review candidate/refusal/abstention.

**Timing and capacity:** Bounded by AI profile budget. Current host advisory fixture; selected model evaluation, timing and independent deterministic path required.

**Negative response and recovery:** Missing or invalid policy, stale proposal or unsupported action refused; no direct resource authority or acceptance.

**Authority and security:** Model authenticity and policy authorisation. No authority is created by transport or observation alone.

**Compatibility:** Proposal schema v1. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** When AI profile selected.

**Verification method and vectors:** Boundary and abuse tests. Confidence boundary, stale input, wrong model and policy-denied action.

**Candidate source/test inputs:** `src/engineering/services/policy.py`; `tests/engineering_services/test_services.py`

**Primary allocation (19):** ZARC-VER-019, ZARC-ADOPT-054, ZARC-ADOPT-056, ZARC-ADOPT-057, ZARC-ADOPT-058, ZARC-ADOPT-059, ZARC-ADOPT-061, ZARC-ADOPT-062, ZARC-ADOPT-063, ZARC-ADOPT-064, ZARC-ADOPT-065, ZARC-ADOPT-067, ZARC-ADOPT-068, ZARC-ADOPT-069, ZARC-ADOPT-070, ZARC-ENG-023, ZARC-ENG-024, ZARC-OUT-014, ZARC-ADP-001.

**Catalog anchors:** ZARC-ADOPT-054;ZARC-ADOPT-059;ZARC-ASR-005;ZARC-OUT-014.

**Secondary anchor dispositions:** ZARC-ASR-005: AI proposal admission consumes authorized identity where selected; credential lifecycle belongs to security services.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-019 — INT-019: Model registry

Provider: CMP-023. Consumer: MLOps tooling;CMP-022.

Purpose: Version and describe models with intended use and evaluation evidence.

**Architecture data fields:** Model ID; version; intended use; limitations; digest; evaluation results.

**Selected binding and pattern:** Registry API and signed artefacts; Publish, fetch, verify.

**Proposed sequence/state:** Register immutable model identity and intended use, schema, preprocessing, precision, runtime and evaluation; consumer verifies compatibility before separate authorized admission.

**Timing and capacity:** Offline publish; runtime fetch controlled. Current optional CPU fixture and local descriptor checks; complete versioned model registry and signature profile open.

**Negative response and recovery:** Wrong identity, shape, version, unsupported operation or unverified model refused; no automatic deployment.

**Authority and security:** Signed artefacts. No authority is created by transport or observation alone.

**Compatibility:** Registry schema v1. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** When AI profile selected.

**Verification method and vectors:** Registry and authenticity tests. Digest/shape/version mismatch, unsupported precision/runtime and budget overflow.

**Candidate source/test inputs:** `src/engineering/platform/inference_runtime.py`; `tests/platform/test_inference_runtime.py`

**Primary allocation (1):** ZARC-TEC-005.

**Catalog anchors:** ZARC-ADOPT-056;ZARC-ADOPT-061;ZARC-ADOPT-070.

**Secondary anchor dispositions:** ZARC-ADOPT-056: Model registry provides immutable model descriptors consumed by proposal admission; model registry responsibility requires detailed design. ZARC-ADOPT-061: Model registry supplies authenticity and compatibility inputs; admission and actual resource allocation remain separate. ZARC-ADOPT-070: Model identity pins benchmark workload inputs; benchmark execution and independent measurement are separate.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-020 — INT-020: Engineering adapter import

Provider: CMP-024. Consumer: Native engineering tools.

Purpose: Read native artefacts and map them into exchange records without altering the source.

**Architecture data fields:** Items; units; authorship; scope; unsupported constructs.

**Selected binding and pattern:** File formats and CLI; Read-only import; explicit export.

**Proposed sequence/state:** Read authorized native artifact without mutation; pin source version/digest; validate field/unit mapping; report normalized facts, origin and unsupported constructs; export only explicit scope.

**Timing and capacity:** Offline; no runtime dependency. H0 local JSON and selected ARXML inventory subset; full native interchange round trip and loss contract open.

**Negative response and recovery:** Unknown field or semantic loss reported, never guessed; conflicting authority unresolved until accounted disposition.

**Authority and security:** Authorised read of supplied files. No authority is created by transport or observation alone.

**Compatibility:** Adapter version tied to tool version. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Offline.

**Verification method and vectors:** H0 fixture comparison. Oracle comparison, source unchanged, unsupported field, version and conflict vectors.

**Candidate source/test inputs:** `src/engineering/local_exchange/input_inspection.py`; `tests/local_exchange/test_inspection_integrity.py`

**Primary allocation (19):** ZARC-ENG-001, ZARC-ENG-008, ZARC-R3-AD-01, ZARC-INT-002, ZARC-R3-AD-04, ZARC-ADOPT-041, ZARC-VER-002, ZARC-TEC-011, ZARC-ADOPT-035, ZARC-ADOPT-037, ZARC-ADOPT-040, ZARC-DX-001, ZARC-ADOPT-044, ZARC-SUP-006, ZARC-ENG-017, ZARC-R3-AD-01.1, ZARC-INT-002.1, ZARC-R3-AD-04.1, ZARC-ADOPT-041.1.

**Catalog anchors:** ZARC-ENG-001;ZARC-INT-002;ZARC-OUT-002.

**Secondary anchor dispositions:** ZARC-OUT-002: Native engineering adapter may preserve source provenance for portability evidence; physical target portability is not an adapter verdict.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-021 — INT-021: Exchange package

Provider: CMP-025. Consumer: Independent recipient.

Purpose: Bind identity, scope, content, digests and decisions into a verifiable package.

**Architecture data fields:** Identity; scope; content; digests; decisions; exit record.

**Selected binding and pattern:** Signed bundle (files plus manifest); Produce, transfer, verify.

**Proposed sequence/state:** Resolve package scope/identity and disclosure; assemble manifest and pinned files; verify exact content; transfer; retain separate recipient/exit record.

**Timing and capacity:** Offline. Exact H0 1.0.0 and local delivery version 1 only; actual independent H1 exchange and version pairs open.

**Negative response and recovery:** Extra, missing, changed or unsupported files/schema refuse; no product acceptance from transfer.

**Authority and security:** Signature and disclosure scope. No authority is created by transport or observation alone.

**Compatibility:** Package schema v1. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Offline.

**Verification method and vectors:** H1 matched comparison and exit test. Manifest tamper, missing/extra file, unsupported version and independent exit vectors.

**Candidate source/test inputs:** `src/engineering/local_exchange/package.py`; `tests/local_exchange/test_package.py`

**Primary allocation (6):** ZARC-ENG-006, ZARC-R3-AD-03, ZARC-ENG-015, ZARC-SUP-014, ZARC-ENG-006.1, ZARC-R3-AD-03.1.

**Catalog anchors:** ZARC-ENG-002;ZARC-ENG-015;ZARC-ENG-006.

**Secondary anchor dispositions:** ZARC-ENG-002: Exchange package admission depends on resolved input conflicts; configuration validation owns conflict refusal.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-022 — INT-022: Conformance test execution

Provider: CMP-027. Consumer: Implementation under test.

Purpose: Run profile conformance tests and emit reproducible results.

**Architecture data fields:** Test ID; inputs; observed results; environment; verdict.

**Selected binding and pattern:** Harness API and CLI; Batch execution.

**Proposed sequence/state:** Select pinned profile/implementation/fixture and independent oracle; execute; preserve test ID, environment, observed result and source verdict; export scoped evidence.

**Timing and capacity:** Profile-defined test duration. Existing unit and simulation campaign reports; portable complete profile kit and independent execution open.

**Negative response and recovery:** Skip/unavailable/partial/inconclusive not PASS; test kit cannot grant independent acceptance.

**Authority and security:** Signed results. No authority is created by transport or observation alone.

**Compatibility:** Kit version tied to specification version. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Offline.

**Verification method and vectors:** Kit self-test and cross-implementation run. Exact revision join, negative case, unsupported fixture and nonpass preservation.

**Candidate source/test inputs:** `src/engineering/pipeline/record_unit_execution.py`; `tests/test_unit_execution_record.py`

**Primary allocation (6):** ZARC-EVD-001, ZARC-STD-038, ZARC-ENG-019, ZARC-ENG-020, ZARC-STD-039, ZARC-EVD-001.1.

**Catalog anchors:** ZARC-VER-021;ZARC-R3-VE-04.

**Secondary anchor dispositions:** ZARC-VER-021: Conformance kit executes affected regression fixtures after impact assessment; governance owns impact disposition. ZARC-R3-VE-04: Conformance test execution states feed evidence round-trip verification; verifier retains source verdicts.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-023 — INT-023: Specification and profile catalog

Provider: CMP-026. Consumer: Public implementers;CMP-001.

Purpose: Read requirements, clauses, profiles and vocabulary with stable identifiers.

**Architecture data fields:** Requirement IDs; text; scope; profile; version.

**Selected binding and pattern:** Static JSON and rendered pages; Read-only.

**Proposed sequence/state:** Resolve controlled version and stable IDs; generate read-only catalog views with original scope and approval state; reject broken references before publication.

**Timing and capacity:** Build-time publication. Existing generated requirements portal; signed immutable selected profile catalog and translations remain open.

**Negative response and recovery:** No rendering change to normative text; draft not represented as approved; missing link fails publication.

**Authority and security:** Public content; approval signature verified. No authority is created by transport or observation alone.

**Compatibility:** Specification version. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Published with release.

**Verification method and vectors:** Link and schema validation. Stable identity, broken link, draft label and reproducibility.

**Candidate source/test inputs:** `src/engineering/tooling/publication/build_requirements_site.py`; `tests/test_publication_consistency.py`

**Primary allocation (16):** ZARC-PRF-003, ZARC-R3-CO-01, ZARC-R3-CO-02, ZARC-R3-CO-05, ZARC-PRF-001, ZARC-GOV-002, ZARC-STD-012, ZARC-PL-010, ZARC-VER-024, ZARC-R3-AD-02, ZARC-PRF-002, ZARC-PRF-003.1, ZARC-R3-CO-02.1, ZARC-R3-CO-05.1, ZARC-PRF-001.1, ZARC-GOV-002.1.

**Catalog anchors:** ZARC-PRF-001;ZARC-STD-008;ZARC-GOV-001.

**Secondary anchor dispositions:** ZARC-STD-008: Published specification catalog provides submission scope references; standards organization submission is a governance process. ZARC-GOV-001: Published catalog records controlled governance outputs; governance decision authority remains outside catalog.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-024 — INT-024: Provenance and licence record

Provider: CMP-029. Consumer: Build tooling;suppliers.

Purpose: Record component inventory, licence obligations and supply-chain references.

**Architecture data fields:** Component; version; licence; digest; source; obligations.

**Selected binding and pattern:** Structured artefact (SBOM-aligned); Artifact publication.

**Proposed sequence/state:** Record component/version/source/artifact digest/license and declared obligations; reconcile exact resolved inventory; publish findings and links to build identity.

**Timing and capacity:** Build-time. Selected local supply-chain statement; complete SBOM and actual supplier/qualified licensing review open.

**Negative response and recovery:** Missing digest/license or unresolved obligation blocks affected release claim; local digest alone not authenticity.

**Authority and security:** Integrity digest. No authority is created by transport or observation alone.

**Compatibility:** Record schema v1. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Offline.

**Verification method and vectors:** SBOM and licence review. Wrong digest, missing source, substitution and unresolved obligation vectors.

**Candidate source/test inputs:** `src/engineering/platform/supply_chain_statement.py`; `tests/platform/test_supply_chain_statement.py`

**Primary allocation (14):** ZARC-R3-SU-02, ZARC-SUP-004, ZARC-SUP-011, ZARC-SUP-016, ZARC-SUP-018, ZARC-SUP-015, ZARC-ENG-021, ZARC-ENG-022, ZARC-ASR-019, ZARC-ADOPT-034, ZARC-SUP-001, ZARC-SUP-003, ZARC-SUP-017, ZARC-SUP-004.1.

**Catalog anchors:** ZARC-SUP-001;ZARC-VER-003;ZARC-R3-SU-02.

**Secondary anchor dispositions:** ZARC-VER-003: Provenance and license records are evidence package inputs; package verification remains primary.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-025 — INT-025: CAN and CAN FD contract binding

Provider: CMP-010. Consumer: CAN bus peers;CMP-030.

Purpose: Map typed contracts to frames with explicit range and timeout semantics.

**Architecture data fields:** Frame ID; signals; scaling; range; cycle; timeout.

**Selected binding and pattern:** CAN or CAN FD; Cyclic and event-triggered frames.

**Proposed sequence/state:** Select declared approved frame mapping; validate length/range/scaling; encode and submit; decode peer observation; report timeout/unavailable as typed outcome.

**Timing and capacity:** Contract cycle or event. Native CAN FD candidate; general selected CAN layout and timing require pinned configuration and independent peer.

**Negative response and recovery:** Incompatible mapping, invalid encoding or expiry refused/marked unavailable; no direct proof of physical effect.

**Authority and security:** Optional link protection when the security profile requires it. No authority is created by transport or observation alone.

**Compatibility:** Frame layout version. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Bus availability per network design.

**Verification method and vectors:** Bus-level and fault tests. Independent golden encode/decode, range, length, timeout and cycle vectors.

**Candidate source/test inputs:** `src/runtime/core/bindings/canfd/src/main.c`; `src/runtime/core/tests/test_core.c`

**Primary allocation (4):** ZARC-NET-005, ZARC-ADOPT-011, ZARC-ADOPT-012, ZARC-PL-006.

**Catalog anchors:** ZARC-CON-018;ZARC-CON-030;ZARC-CON-031.

**Secondary anchor dispositions:** ZARC-CON-018: Selected CAN binding publishes transport capability mapping; transport abstraction owns shared behavior. ZARC-CON-030: Selected CAN cyclic signal timing instantiates transport-independent period and expiry policy. ZARC-CON-031: Selected CAN packed signal encoding instantiates the approved signal mapping; independent golden vectors remain required.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-026 — INT-026: Ethernet service binding

Provider: CMP-011. Consumer: Ethernet middleware peers;CMP-030.

Purpose: Map typed contracts to selected service middleware.

**Architecture data fields:** Service ID; payload; QoS; endpoint.

**Selected binding and pattern:** SOME/IP, DDS or MQTT as selected; RPC or publish/subscribe per selection.

**Proposed sequence/state:** Select admitted middleware edition and capability map; bind authorized endpoint; transfer typed request/event; preserve delivery/expiry/loss outcome separately.

**Timing and capacity:** Contract cycle or event. Current scoped host/local MQTT and functional adapters; selected SOME/IP/DDS/native peers remain open.

**Negative response and recovery:** Unsupported service or version, unavailable peer and transport error map explicitly; no silent equivalence of QoS.

**Authority and security:** Middleware security per profile. No authority is created by transport or observation alone.

**Compatibility:** Binding capability declaration. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Per network design.

**Verification method and vectors:** Interoperability tests. Version mismatch, disconnect, expiry, negative and independent middleware vectors.

**Candidate source/test inputs:** `src/engineering/simulation/communication_mqtt.py`; `tests/simulation/test_communication_mqtt.py`

**Primary allocation (11):** ZARC-ENG-034, ZARC-NET-004, ZARC-NET-007, ZARC-NET-001, ZARC-ADOPT-022, ZARC-SVC-019, ZARC-ADOPT-015, ZARC-CON-021, ZARC-ADOPT-013, ZARC-ADOPT-016, ZARC-PL-006.

**Catalog anchors:** ZARC-CON-021;ZARC-NET-001;ZARC-NET-011.

**Secondary anchor dispositions:** ZARC-NET-011: Selected Ethernet binding consumes allocated network protection policy; security services own key lifecycle.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-027 — INT-027: Resource ownership

Provider: CMP-006. Consumer: All runtime components.

Purpose: Declare one owner per shared resource and reject undeclared claims.

**Architecture data fields:** Resource ID; owner; mode; arbitration result.

**Selected binding and pattern:** Internal API plus manifest declarations; Registration and claim.

**Proposed sequence/state:** Resolve resource identity and authorized owner claims; reject overlapping exclusive claims; grant logical claim; release/revoke under declared lifecycle policy.

**Timing and capacity:** At start and on dynamic claim. Native candidate 16 exclusive resource bits; dynamic arbitration, DMA and actual target enforcement open.

**Negative response and recovery:** Unknown or duplicate exclusive owner refused; stale claim invalid; logical registration not hardware access enforcement.

**Authority and security:** Privileged registration only. No authority is created by transport or observation alone.

**Compatibility:** Registry API v1. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** Boot to shutdown.

**Verification method and vectors:** Negative ownership tests. Overlap, release, invalid claim and future authorized target isolation tests.

**Candidate source/test inputs:** `src/runtime/core/src/core.c`; `src/runtime/core/tests/test_core.c`

**Primary allocation (9):** ZARC-SYS-002, ZARC-SYS-005, ZARC-SYS-007, ZARC-SYS-008, ZARC-SYS-004, ZARC-SYS-009, ZARC-SYS-015, ZARC-SVC-023, ZARC-SVC-027.

**Catalog anchors:** ZARC-SYS-002;ZARC-SYS-018.

**Secondary anchor dispositions:** ZARC-SYS-018: Ownership registry contributes ownership facts to the resolved engineering graph; manifest resolution owns graph assembly.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.

## ICD-028 — INT-028: Time base and synchronisation

Provider: CMP-004. Consumer: CMP-002;applications;CMP-019;CMP-030.

Purpose: Provide monotonic time and declared synchronisation status.

**Architecture data fields:** Monotonic counter; epoch offset; sync state; uncertainty.

**Selected binding and pattern:** Internal API; Query and status notification.

**Proposed sequence/state:** Provide monotonic time and declared epoch/sync/uncertainty; consumer validates freshness and comparable time domain; expose loss of synchronization; reset changes epoch.

**Timing and capacity:** Precision declared per deadline class. Native candidate nonwrapping local time; selected clock precision, wrap policy and synchronization uncertainty require separate verification.

**Negative response and recovery:** Unknown epoch, wrap or unsynchronized cross-domain comparison not accepted as timing evidence.

**Authority and security:** Read-only. No authority is created by transport or observation alone.

**Compatibility:** Time API v1. Unsupported editions must be explicit; no untested compatibility claim.

**Availability:** From boot.

**Verification method and vectors:** Timing and sync tests. Epoch/reset, stale counter, clock loss and independent timing correlation.

**Candidate source/test inputs:** `src/runtime/core/include/zarc/core.h`; `src/runtime/core/tests/test_core.c`

**Primary allocation (35):** ZARC-RT-001, ZARC-SYS-001, ZARC-RT-004, ZARC-RT-005, ZARC-RT-006, ZARC-RT-007, ZARC-RT-010, ZARC-RT-014, ZARC-RT-017, ZARC-RT-019, ZARC-RT-020, ZARC-RT-021, ZARC-RT-023, ZARC-RT-024, ZARC-RT-025, ZARC-DX-002, ZARC-RT-002, ZARC-RT-003, ZARC-RT-029, ZARC-ADOPT-001, ZARC-ADOPT-022, ZARC-ADOPT-074, ZARC-RT-018, ZARC-PL-014, ZARC-ADOPT-004, ZARC-ADOPT-007, ZARC-ADOPT-008, ZARC-ADOPT-014, ZARC-ADOPT-048, ZARC-ADOPT-049, ZARC-ADOPT-050, ZARC-ADOPT-053, ZARC-ADOPT-006, ZARC-ADOPT-045, ZARC-ADOPT-010.

**Catalog anchors:** ZARC-RT-010;ZARC-SYS-001.

**Secondary anchor dispositions:** None outside primary allocation.

Status: DRAFT_CANDIDATE. Acceptance: NOT RUN.
