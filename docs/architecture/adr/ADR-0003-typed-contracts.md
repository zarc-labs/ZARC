# ADR-0003 - Typed contracts separated from transport bindings

Status: Accepted (draft architecture).
Decision owners: Platform Owner.

## Context

ZARC-CON requires type, unit, bounds, role, response and physical-effect semantics for operations (ZARC-CON-001), independent session state per link (002), major-version write refusal (003), explicit timeout outcomes (008), and transport providers that publish ordering, delivery and failure mapping (018). ZARC-TEC-001 requires portable domain logic independent of RTOS and vendor APIs.

## Decision

- Contracts are authored once in a vendor-neutral schema (types, units, ranges, roles, effects, version) and published through the Contract Registry (CMP-001).
- The runtime enforces typed invocation and events (CMP-002) through an internal interface; transport providers (CAN/CAN FD, Ethernet middleware, UART, host links) are adapters behind INT-003/INT-004.
- Contract versions follow semantic rules; incompatible major versions refuse writes. Transport-specific mapping is generated and versioned (ZARC-CON-022, 031).
- Domain logic depends only on contract APIs, never on transport headers, RTOS APIs or vendor SDK types.

## Consequences

- A contract can be bound to CAN, SOME/IP, DDS or MQTT without changing application logic; profile evidence covers the binding actually selected.
- Some transport semantics (e.g., exact frame packing, SOME/IP instance lifecycle) remain binding-specific and must be declared, not assumed.
- The schema toolchain must support code and mapping generation on the supported host platforms.

## Alternatives considered

- IDL derived from AUTOSAR or ROS 2 types only: rejected as vendor lock-in against ZARC-TEC-002 and the portability outcomes.
- One middleware as the contract: rejected because transport guarantees would leak into semantics and break ZARC-CON-003/018.
- Hand-written serialisation per project: rejected because compatibility and mapping evidence cannot be reproduced.

## Requirements addressed

ZARC-CON-001, ZARC-CON-003, ZARC-CON-010, ZARC-CON-018, ZARC-CON-022, ZARC-CON-031, ZARC-TEC-001, ZARC-SYS-003.
