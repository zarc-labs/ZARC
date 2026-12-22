# ADR-0005 - Single resource ownership registry

Status: Accepted (draft architecture).
Decision owners: Platform Owner, Safety Owner.

## Context

ZARC-SYS-002 requires exactly one designated owner or an approved arbitration mechanism for every physical resource. ZARC-SYS-003 forbids remote clients writing hardware operations directly. ZARC-SYS-007 allocates authority across reset, boot, maintenance and shutdown; ZARC-RT-006 assigns device-state writer and snapshot ownership; ZARC-RT-023 covers DMA coherency and buffer lifetime.

## Decision

- A boot-time Resource Ownership Registry (CMP-006) is populated from the manifest and rejects undeclared or duplicate claims (INT-027).
- Ownership includes physical resource, access mode, lifetime phase and arbitration rule. Dynamic delegation is explicit and recorded.
- Remote clients express typed intent through contracts; only the owning service performs hardware effects.
- The engineering graph (ZARC-SYS-018) records ownership alongside descriptors, wiring and contracts.

## Consequences

- Resource conflicts fail composition instead of surfacing as field defects.
- Some vendor drivers assume implicit ownership; adapters must declare and reconcile this before admission.
- Arbitration adds a small runtime path only where multiple requesters are admitted; exclusive resources bypass it after admission.

## Alternatives considered

- OS-level locking only: rejected because it cannot express authority across reset/boot phases or between isolated partitions.
- Tool-time checking only: rejected because dynamic claims and vendor contexts escape static analysis.
- Distributed negotiation between services: rejected for determinism and auditability.

## Requirements addressed

ZARC-SYS-002, ZARC-SYS-003, ZARC-SYS-007, ZARC-SYS-018, ZARC-RT-006, ZARC-RT-023, ZARC-CON-017.
