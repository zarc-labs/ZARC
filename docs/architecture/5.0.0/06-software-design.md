# ARC-006 - High-level software design

Status: draft. This is design intent, not production code. No source module in this package is an implementation.

## 1. Module structure

| Layer | Modules | Depends on | Must not depend on |
| --- | --- | --- | --- |
| Portable domain | application services, algorithms | contract API only | Zephyr headers, vendor SDK, transports |
| Service infrastructure | lifecycle, resource registry, safety supervision, security client | contract runtime, manifest | board wiring |
| Contract runtime | typed invoke/event, schema validation, version checks | time API, resource registry | transport drivers |
| Binding adapters | CAN/CAN FD, Ethernet middleware, UART, host link | transport abstraction, Zephyr drivers | services |
| Platform integration | board init, pinmux, clocks, power, MPU/MMU | Zephyr, devicetree | product policy |
| Evidence and observability | evidence recorder, timing monitor, diagnostics | contract runtime, time API | control path (record-only) |
| Offline tooling | registry, manifest validator, verifier, kit, adapter | files/schemas | target runtime |

The dependency rule is testable: a header include from a portable module to Zephyr or a vendor SDK is a defect (ZARC-TEC-001, ZARC-PL-002). The table constrains the target modules above; it is not a statement about import direction between the packages under `src/engineering/`, which is measured in the [package layering model](package-layering.md).

## 2. Execution model

- Static composition: threads, stacks, queues and priorities are allocated at build time from the manifest and linked configuration. No heap allocation on critical paths; bounded pools only where required (ZARC-RT-005).
- Runnable inventory: ISRs, kernel threads, work-queue items and vendor callbacks are declared with trigger, period and budget (ZARC-RT-002). Undeclared contexts fail admission.
- ISR work is short and deferred; ISRs never block on transport or persistence (ZARC-RT-003).
- Critical partition reserves CPU and memory; bulk work runs in a separate partition with quotas (ZARC-RT-014, ZARC-RT-026). This reservation is enforced by the Zephyr kernel, not by ZARC native code: CMP-004 is recorded `EXTERNAL_DELEGATED` in `components.csv`. ZARC contributes `zarc_schedule_analyze` (a fixed-point response-time recurrence over declared budgets) and `zarc_schedule_observe` (per-epoch miss and overrun accumulation) in `src/runtime/core/include/zarc/scheduling.h`, plus the bounded reserved-versus-bulk route order in `zarc_native_run_next`; the build-time resource claim itself belongs to CMP-006 and CMP-008.
- Locking: fixed acquisition order, bounded hold time, priority inheritance where shared locks are allowed; blocking in ISR context is prohibited (ZARC-RT-007).
- Time base: monotonic counter with defined wrap, synchronisation status exposed with uncertainty (ZARC-RT-008, ZARC-ADOPT-014).

## 3. Service lifecycle state machine

States: `REGISTERED -> RESOLVING -> STARTING -> READY -> QUIESCING -> STOPPED`, with `FAULTED` reachable from any active state.

- Activation requires dependency readiness and resource claims; failure releases initialised resources in reverse order (ZARC-SVC-003/004).
- Quiescence rejects new work outside the permitted scope (ZARC-SVC-005).
- Resume revalidates dependencies and feedback; stopped services reinitialise (ZARC-SVC-006).
- Reset invalidates prior sessions and assesses retained state (ZARC-SVC-007).
- Every transition declares precondition, deadline and failure disposition (ZARC-SVC-011).
- Cancellation acknowledges request cancellation separately from observed physical effect (ZARC-SVC-012).

Fault containment: a faulting service and its declared dependents stop; independent functions continue (ZARC-SVC-013). Restart policy is per-service and bounded.

## 4. Contract runtime

- Invocation: resolve binding, validate major/minor compatibility, encode typed payload, enforce timeout, map errors to typed results. No implicit retries.
- Events: bounded queues, declared drop policy, sequence and generation fields to detect gaps (ZARC-CON-015).
- Desired-state requests: idempotency within retention scope; acknowledgement is not completion; timeout without confirmed feedback reports unknown outcome (ZARC-CON-006/007/008).
- Sessions: independent per physical link; loss invalidates remote observations and pending assumptions (ZARC-CON-002/012).
- Bounds: encoded size, collection length and nesting depth checked before allocation (ZARC-CON-023).

## 5. Evidence recorder and verifier

- Recorder writes immutable items with configuration digest, requirement/verification IDs, method, environment tag, raw observations and artefact digests (INT-008).
- Verifier runs offline, recomputes digests, checks signatures and provenance, and reports `PASS`/`FAIL`/`INCONCLUSIVE`/`MISSING` without conflating them (INT-009).
- Simulation and physical runs are tagged; mixed bundles are rejected or explicitly marked (ADR-0009).
- Result state is separate from recipient acceptance (ZARC-R3-VE-04).

## 6. Error model

| Class | Behaviour | Example |
| --- | --- | --- |
| Admission error | fail closed before start | unsupported target, double ownership, incompatible contract |
| Contract error | typed error response, no silent drop | timeout, range violation, unknown mandatory value |
| Transport error | binder-specific mapping to contract error | bus-off, stale session, malformed frame |
| Service fault | contain and apply declared policy | crash, missed deadline, dependency loss |
| Safety fault | supervision reaction toward declared safe state | heartbeat loss, plausibility failure |
| Evidence error | reject bundle, report inconclusive | digest/signature mismatch, missing provenance |

No component may convert an error into a success result. Unknown outcomes remain unknown (ZARC-CON-008).

## 7. Memory and resource design

- Flash/RAM budgets per component are manifest fields; admission rejects configurations without 20 % headroom in the LAB reference (ZARC-RT-012).
- Static stacks with high-water measurement; queue occupancy observed and reported (ZARC-RT-013).
- DMA buffers require explicit ownership, alignment, coherency and lifetime (ZARC-RT-023).
- Numerical precision and floating-point context are declared for portable algorithms (ZARC-RT-025).

## 8. Diagnostics and observability hooks

- Timing telemetry (INT-007), health indicators (ZARC-SVC-029), fault records (ZARC-SVC-008) and trace correlation (ZARC-CON-032) are record-only paths; they must not alter control timing.
- Profiling is optional and its overhead is measured (ZARC-RT-033).
- Engineering observability descriptors expose only authorised objects (ZARC-SVC-028).

## 9. Testability design

- Every contract has a generated test harness; every service declares injectable fault points.
- Fixture API (INT-010) controls time, IO and faults for SIL/HIL.
- Evidence verifier can be exercised with synthetic bundles in CI.
- Conformance kit runs the same logical tests on host, SIL and HIL (ADR-0009).

## 10. Requirements coverage

This design elaborates: ZARC-RT-001..034, ZARC-SVC-001..029, ZARC-CON-001..033, ZARC-PL-001..025, ZARC-SYS-001..018. Allocation per requirement is in `traceability/requirements-traceability.csv`. Verification methods remain planned; none is executed.
