# ADR-0004 - Service lifecycle manager with declared transition semantics

Status: Accepted (draft architecture).
Decision owners: Platform Owner.

## Context

ZARC-SVC-001..029 require a versioned service descriptor, dependency admission, ordered startup, ordered release on failure, quiescence, resume revalidation, reset semantics, transition preconditions and deadlines, fault containment and cancellation semantics distinct from physical effect. ZARC-SYS-005 requires distinct ownership of vehicle, resources, virtual machines and services.

## Decision

- A resident Lifecycle Manager (CMP-003) owns registration, dependency resolution, start/stop ordering, restart policy and lifecycle state reporting (INT-002).
- Descriptors are manifest entries (CMP-007); cyclic or missing dependencies reject composition before start (ZARC-SVC-002).
- Every transition declares precondition, deadline and failure disposition. Startup readiness is reported only after allocated hardware init and mandatory dependencies (ZARC-SVC-003).
- Service failure is contained to the service and its declared dependents; independent functions continue (ZARC-SVC-013). Restart policy is explicit; no implicit supervisor.
- Cancellation acknowledges request cancellation separately from observed physical effect (ZARC-SVC-012).

## Consequences

- Lifecycle correctness is testable with fault injection and is visible to verification evidence.
- Static service sets are the default; dynamic loading is optional and must carry resource budgets.
- The manager becomes a boot-critical component, so its own failure handling is part of the safety concept (ADR-0010).

## Alternatives considered

- RTOS-thread-only composition without lifecycle: rejected by ZARC-SVC-003/011/013.
- Systemd-like generic init: rejected for footprint and determinism; its model informs the descriptor instead.
- Application-managed startup ordering: rejected because evidence of ordering would be uncontrolled.

## Requirements addressed

ZARC-SVC-001, ZARC-SVC-002, ZARC-SVC-003, ZARC-SVC-011, ZARC-SVC-013, ZARC-SYS-005, ZARC-PL-003.
