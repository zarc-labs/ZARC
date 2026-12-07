# ZARC-RT-026 — candidate bounded per-domain resource admission and accounting

Adds cooperative per-domain admission for CPU, stack, heap, static memory, queue and I/O allocations. Refuses unsupported declared enforcement and total over-allocation. Live heap/queue leases are owned and released once; CPU/I/O charges persist until an explicit next window. Atomic refusal preserves independent domain capacity. Native scheduler, memory protection, stack guards, actual I/O interposition and physical deadline evidence remain required; provider capability declarations are not independent proof.
