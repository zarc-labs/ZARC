# ADR-0007 - Transport bindings as selectable adapters

Status: Accepted (draft architecture).
Decision owners: Platform Owner, Verification Owner.

## Context

ZARC-CON-010/013/014/018 require bounded transport behaviour, capacity budgets and explicit freshness contracts. ZARC-NET-001 requires independent-peer Ethernet interoperation; 005 covers CAN XL/FlexRay; 006 covers PCIe/mailbox IPC; 011 requires approved network protection. ZARC-CON-021 requires SOME/IP service-instance reporting. ZARC-STD-023/024 require pinned upstream specifications and declared timing/loss/fault scope.

## Decision

- The Transport Abstraction Layer (CMP-009) exposes one send/receive/event API with declared ordering, delivery, sizing, backpressure and failure mapping.
- Binding libraries are selectable: CAN/CAN FD (CMP-010), Ethernet service middleware - SOME/IP, DDS or MQTT (CMP-011), UART companion (contract semantics), PCIe/mailbox for integrated targets.
- Freshness includes producer and receiver clock identities, sync epoch and transport age (ZARC-CON-014); link loss invalidates remote observations and pending assumptions (ZARC-CON-012).
- Protection (e.g., link-layer security) is a profile option with allocated key lifecycle and latency, not a default.
- Each binding publishes an interoperability declaration and is exercised against an independent peer in its profile evidence.
- Ethernet binding editions, feature sets and service-ID authority are not pinned by this decision; the open choice is recorded as CR-004, and the schema language as CR-003; both received owner dispositions for the 5.1.0 lane on 2026-12-17 (docs/governance/delegated-decisions-2026-12-17.md §3) without pinning the selection. A profile may not claim binding closure until the pins are recorded (ARC-030).

## Consequences

- The same contract can be demonstrated over different buses, which supports the interoperability and migration outcomes.
- Binding-specific semantics must be documented and tested; they are not hidden behind the neutral API.
- Adding a binding is an admitted profile activity, not a core change.
- P-SDV and P-BROKER select the binding, but a self-test is not interoperability evidence; the independent peer and pinned edition are part of the claim.

## Alternatives considered

- Single mandatory middleware: rejected by interop and migration requirements.
- Contract per transport: rejected because it duplicates semantics and breaks portability.
- Gateway-only integration: rejected because timing and failure semantics would be lost at the gateway.

## Requirements addressed

ZARC-CON-010, ZARC-CON-013, ZARC-CON-014, ZARC-CON-018, ZARC-CON-021, ZARC-NET-001, ZARC-NET-005, ZARC-NET-011, ZARC-STD-023, ZARC-STD-024.
