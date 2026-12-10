# ADR-0002 - Native Zephyr real-time core with explicit timing budgets

Status: Accepted (draft architecture).
Decision owners: Platform Owner, Verification Owner.

## Context

ZARC-RT-001 requires native kernel and driver facilities for the embedded reference and forbids host-managed real-time execution. ZARC-RT-010 fixes an initial 10 ms deadline for the G1-C-LAB profile; ZARC-RT-012 requires at least 20 % flash/RAM headroom; ZARC-RT-013 keeps nominal queue occupancy below 80 %. ZARC-SYS-001 requires autonomous controller behaviour without a host.

## Decision

- The LAB core is a Zephyr application image, statically composed, with Zephyr scheduler, drivers, memory protection and time base used natively.
- Execution contexts are inventory-controlled (ZARC-RT-002): ISRs, work queues, threads, vendor contexts. ISR work is bounded and may not block on remote I/O (ZARC-RT-003).
- Timing is treated as an allocation: each critical context receives a deadline class, stack/heap budget and queue budget in the manifest; the Timing Budget Monitor measures releases, completions, misses and occupancy (INT-007).
- Deadline-miss response is declared per context (ZARC-RT-034); supervision distinguishes liveness, deadline and logical health (ZARC-RT-015).
- Host and network transport may add latency but may not gate local control loops (ZARC-RT-004).

## Consequences

- Real-time evidence is measurable in the reference configuration and comparable across targets.
- Static allocation limits dynamic feature loading; optional features must declare resource budgets at build time.
- Any non-Zephyr runtime is an admitted profile with independent admission evidence (ADR-0013), never a silent substitution. Under the [owner decision on OS independence](../owner-decisions.json), this ADR selects the embedded reference, not a mandatory OS for every deployment. Retain the portable core and stable abstraction interfaces; Linux is the initial host reference. Alternate embedded OS adapters require their own applicable native timing and safety evidence.

## Alternatives considered

- Linux-first runtime: rejected for the core by ZARC-RT-001 and by timing determinism risk; remains available as a host profile.
- Host-dependent scheduling: rejected by ZARC-SYS-001 and ZARC-RT-004.
- Purely simulation-based timing claims: rejected as physical evidence substitute (ADR-0009).

## Requirements addressed

ZARC-RT-001, ZARC-RT-004, ZARC-RT-005, ZARC-RT-008, ZARC-RT-010, ZARC-RT-012, ZARC-RT-013, ZARC-RT-034, ZARC-SYS-001, ZARC-TEC-011.
