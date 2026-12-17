# ARC-009 - Communication and network architecture

Status: draft. View: VIEW-010.

## 1. Principles

- The network is a binding, not the architecture. Contracts are transport-neutral (ADR-0003); each selected network has an explicit binding declaration.
- Every binding publishes ordering, delivery, sizing, backpressure and failure mapping (ZARC-CON-018).
- Loss of a link invalidates remote observations and pending assumptions for that link only (ZARC-CON-012).
- Capacity, latency and queue budgets are allocated per transport; they cannot be borrowed silently from the real-time partition (ZARC-CON-013, ZARC-RT-013).
- Network protection is a profile option with explicit key lifecycle and latency cost (ZARC-NET-011).

## 2. Binding profiles

| Binding | Interface | Semantics | Selection conditions | Requirements |
| --- | --- | --- | --- | --- |
| CAN / CAN FD | INT-025 | frame/signal mapping, cyclic and event frames, timeout and range rules | P-INTEROP, zonal, classical ECUs | ZARC-NET-001/002/005, ZARC-CON-030/031, ZARC-ADOPT-011 |
| CAN XL / FlexRay | INT-025 (declared variant) | semantic preservation under physical constraints | selected networks only | ZARC-NET-005 |
| Ethernet service middleware | INT-026 | SOME/IP RPC or DDS/MQTT pub-sub | P-SDV, P-BROKER, HPC, zonal | ZARC-CON-021, ZARC-NET-001, ZARC-ADOPT-013 |
| 10BASE-T1S | INT-026 variant | multi-drop Ethernet segment rules | selected segments | ZARC-ADOPT-016 |
| PCIe / mailbox | INT-003 | bounded IPC, restart invalidation | integrated SoC targets | ZARC-NET-006, ZARC-NET-002 |
| UART companion | INT-003 | semantic contract on a serial link | P-COMPANION | ZARC-CON-017, ZARC-CON-011 |
| Host link | INT-015 | broker-mediated, quota-controlled | P-HPC | ZARC-HOST-001..003 |
| LIN | INT-025 variant | controller/responder roles and schedule | body/actuator zones | ZARC-ADOPT-012 |

Transport selection is recorded in the manifest; an unsupported combination fails admission. SOME/IP, DDS and MQTT are candidate Ethernet bindings; their editions, feature sets and service-ID authority are not yet pinned (CR-004). The schema language and encoding are likewise unpinned (CR-003); CR-003/CR-004 were dispositioned for the 5.1.0 lane on 2026-12-17 (docs/governance/delegated-decisions-2026-12-17.md §3). No binding may claim interoperability closure until the selections are recorded.

## 3. Time-sensitive networking

Where TSN is selected, bandwidth, latency, queue mapping, switch/offload and time-aware scheduling rules are allocated and measured under the declared workload (ZARC-ADOPT-015). Time synchronisation status, uncertainty and loss-of-sync are exposed to consumers (ZARC-ADOPT-014); a consumer may not assume synchronised time.

## 4. Zonal architecture

- Loss of a zonal endpoint is contained to its domain (ZARC-NET-004).
- Traffic classes are admitted per interface, application and direction with congestion disposition (ZARC-NET-007).
- Distributed function chains receive end-to-end response and freshness budgets across execution and communication (ZARC-ENG-038).
- Redundant paths define duplicate handling, path quality, recovery and delivery guarantees independently (ZARC-NET-010).
- An AAOS guest reaches the network only through the host adapter and broker; it does not own a bus controller or a real-time traffic class (ZARC-HOST-012).

## 5. Network management and power

Network-management providers coordinate communication availability and sleep/wake under per-profile policy (ZARC-SVC-019). Communication loss must not gate local autonomous function (ZARC-RT-004, ZARC-SYS-001).

## 6. Security

Selected in-vehicle protection allocates key lifecycle, latency, availability and diagnostic impact (ZARC-NET-011). The security concept (ARC-013) owns provider selection; the network architecture only accounts for the timing and availability consequences. Safety-related communication paths use the allocated end-to-end protection (ZARC-CON-029).

## 7. Interoperability evidence

Each binding is tested against an independent peer under its admitted profile (ZARC-NET-001), with pinned upstream editions where a standard is reused (ZARC-STD-023/024). Interoperability claims are recorded per selected protocol profile and independently verified capability, not as a blanket statement (ZARC-ENG-034).

## 8. Explicit gaps

- Exact frame layouts and signal tables are ICD work (ICD-025/026).
- No bus timing measurement has been executed; timing budgets are allocations, not results.
- Middleware edition pinning is a profile decision and remains open (CR-004); the schema language and encoding remain open (CR-003).
- AAOS and other guest network access is broker-mediated; guest network isolation evidence is host-specific and not measured.

## 9. CR-004 owner direction

The [service mapping direction](../../governance/cr-004-service-mapping-direction.json) records the approved OEM-configurable service mapping policy. Existing loopback and optional CommonAPI fixtures are retained as bounded candidates; their identifiers and library versions do not select a production specification edition or confer allocation authority. Per-deployment allocation and independent discovery/method/event evidence remain required.

## 10. CR-012 owner direction

The [independent interoperability direction](../../governance/cr-012-independent-interoperability-direction.json) records the approved progressive peer evidence approach. Its L0–L4 labels apply only to peer evidence maturity, not the existing realization layers or conformance classifications. Implementation independence, organizational independence and physical evidence are separately assessed. Existing requirements for independently governed implementations, exact profile interoperability and independent recipient or assessor decisions remain unchanged. CR-012 remains open pending actual allocations and verified evidence.
