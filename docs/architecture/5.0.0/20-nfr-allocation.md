# ARC-020 - Non-functional requirement allocation and budgets

Status: draft.

## 1. Rule for values

A quantitative value appears in this document only when a active requirement states it or a derivation is exact. Everything else is a **product-allocated parameter**: the architecture defines where the budget lives, who owns it and how it is verified, and fixes no number. No threshold has been invented to make a table look complete.

Two statuses are used:

- **Fixed:** the value comes from the active requirements (cited).
- **Parameter:** the value is allocated by the product/profile; SRS requires the budget to exist and be verifiable.

## 2. Allocated NFRs

| NFR_ID | Attribute | Source | Allocation | Measurement | Status |
| --- | --- | --- | --- | --- | --- |
| NFR-001 | G1 local task deadline | ZARC-RT-010 | 10 ms for G1-C-LAB, re-approved on workload change | Monotonic release-to-completion measurement with evidence record | Fixed |
| NFR-002 | UART companion admission/refusal | ZARC-RT-011 | Acknowledge or refuse within 100 ms for the lab reference | Request-to-response timestamp per workload | Fixed |
| NFR-003 | Flash and RAM headroom | ZARC-RT-012 | At least 20 percent headroom in the laboratory reference | Build-size and linker report per configuration | Fixed |
| NFR-004 | Queue occupancy | ZARC-RT-013 | Nominal occupancy below 80 percent | Runtime high-water marks per queue | Fixed |
| NFR-005 | Startup time | ZARC-PL-025, ZARC-ADOPT-053 | Product-allocated per deployment unit | Boot phase timestamps | Parameter |
| NFR-006 | End-to-end path latency | ZARC-CON-013, ZARC-CON-014, ZARC-NET-007 | Product-allocated per selected path, carried in manifest | Timestamped producer/consumer records | Parameter |
| NFR-007 | Jitter | ZARC-RT-008, ZARC-RT-009 | Product-allocated per periodic context | Release/deadline delta statistics | Parameter |
| NFR-008 | Detection-to-response time | ZARC-ASR-028 | Derived from the product FTTI; allocated per fault reaction | Fault injection timing on target | Parameter |
| NFR-009 | CPU budget | ZARC-RT-026 | Product-allocated per consolidated application | Runtime utilization counters, profiling | Parameter |
| NFR-010 | Stack and heap budget | ZARC-RT-026, ZARC-RT-005 | Product-allocated; static allocation or finite bound required | Linker map, high-water marks | Parameter |
| NFR-011 | Energy per inference | ZARC-ADOPT-057, ZARC-ADOPT-070 | Product-allocated per model; benchmark under pinned workload | Energy measurement per inference | Parameter |
| NFR-012 | Model execution deadline | ZARC-ADOPT-057 | Product-allocated per model and target | Inference timing | Parameter |
| NFR-013 | Model working memory | ZARC-ADOPT-057 | Product-allocated peak limit per model | Allocation tracing | Parameter |
| NFR-014 | Link capacity and queues | ZARC-CON-013, ZARC-CON-016 | Product-allocated per transport | Overflow/drop counters and bounded queue evidence | Parameter |
| NFR-015 | Decoder resource bounds | ZARC-CON-023 | Schema maximum encoded size, collection length and nesting depth | Fuzz and boundary tests | Parameter |
| NFR-016 | Broker quotas | ZARC-HOST-003 | Product-allocated quotas with reserved capacity | Broker quota accounting | Parameter |
| NFR-017 | Telemetry buffering | ZARC-HOST-014 | Product-allocated bounded buffer | Buffer occupancy and drop accounting | Parameter |
| NFR-018 | Watchdog service interval | ZARC-RT-016 | Product-allocated per watchdog | Progress-rule trace per watchdog | Parameter |
| NFR-019 | Profiling overhead | ZARC-RT-033 | Quantified per reference configuration before enablement | A/B measurement with profiling on/off | Parameter |
| NFR-020 | Interrupt and critical section bounds | ZARC-RT-003, ZARC-RT-007 | Product-allocated maximum hold time | Instrumented measurement | Parameter |
| NFR-021 | Restart and recovery time | ZARC-HOST-013, ZARC-TEC-004 | Product-allocated per configuration | Recovery timing on target | Parameter |
| NFR-022 | Evidence verification time | ZARC-EVD-001, ZARC-VER-004 | Must complete within the recipient's acceptance window | Verifier timing record | Parameter |
| NFR-023 | Developer time-to-first-verified-build | ZARC-DX-001 | 30 minutes on a supported host | Timed onboarding run, published | Fixed |
| NFR-024 | Interoperability conformance coverage | ZARC-PRF-001, ZARC-INT-001 | All admitted bindings exercised by the conformance kit | Kit result matrix | Parameter (scope) |
| NFR-025 | Data freshness validity | ZARC-CON-014, ZARC-CON-030 | Product-allocated receive deadline per cyclic exchange | Deadline monitoring records | Parameter |
| NFR-026 | Time uncertainty | ZARC-CON-014, ZARC-CON-032 | Product-allocated per path; correlation never implies synchronisation | Uncertainty fields in records | Parameter |
| NFR-027 | Profile evidence coverage | ZARC-VER-021, ZARC-PRF-003 | Every published profile claim names configuration, binding edition and evidence set | Claim audit against ARC-030 and the conformance kit result | Fixed |

## 3. Where each budget lives

- **Manifest (INT-005):** resource claims, timing budgets, configuration identity, profile selection.
- **Contract (INT-001):** timing semantics, capacity, retention and failure mapping per interface.
- **Timing telemetry (INT-007):** observed releases, deadlines, jitter, overruns.
- **Evidence (INT-008):** the record that a budget was met or missed, with configuration identity.
- **Admission (INT-006):** rejection when declared budgets exceed the admitted allocation (ZARC-PL-003).

## 4. Conflict resolution

Budgets interact. A decision that satisfies a deadline by raising energy, or a memory budget by extending a deadline, must be recorded against both NFRs. There is no implicit priority between NFRs; the product allocates priority per configuration, and the manifest records the chosen trade-off.

## 5. Verification

Every NFR row names a measurement. A row whose measurement cannot be executed in the current environment is verified in simulation only and labelled simulated (ARC-021). No NFR is marked verified in this phase: the architecture is a draft and no acceptance run has occurred.

## 6. CR-002 owner direction

The [configuration-specific budget worklist](../../governance/cr-002-performance-budget-direction.json) records the approved performance strategy, all 27 NFR allocations, and the unchanged laboratory reference obligations. Existing budget and campaign tools remain the implementation routes; no configuration, workload, physical measurement or performance verdict is inferred from this direction. CR-002 remains open pending applicable approvals and evidence.
