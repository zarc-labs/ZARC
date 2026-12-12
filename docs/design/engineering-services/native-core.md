# Candidate detailed design — portable native core (PR #326)

Scope CMP-002, CMP-003, CMP-005, CMP-006, CMP-012 and a limited CMP-015/018
logical fault/health precursor. Interface candidates INT-003/004/007/027.
No replacement of the active requirement or approved protocol.

## Contract admission and observations

The fixed request wire layout is 20 bytes: major, method, value, reserved
(1 byte each), session, identity, validity deadline, principal (four 32-bit
little-endian fields). Major=1; method=1; percent 0..100; reserved=0. Session,
request ID and principal are nonzero. The caller supplies an already
authenticated principal and an external authorization decision. Wire identity
cannot authenticate itself. Exact-size and value validation precede admission;
invalid input leaves the decoded destination unchanged. Link state is separate
per link. Retain one latest request: identical retry returns the prior
admission with a repeat indicator, changed intent for the same ID is refused,
older IDs are unknown. Nonwrapping local time is a candidate assumption;
reopen before rollover. Admission never proves physical effect. Feedback
includes epoch, generation, timestamp, measured value and validity; reject
unknown epoch and generation gap. No generated schema, signature, distributed
clock uncertainty or transport correlation implementation yet.

## Lifecycle and resource claims

Static graph of at most eight services, 16 exclusive resource bits.
Composition rejects missing/cyclic dependencies and overlapping claims before
admission. Start providers before dependents, publish readiness only after
mandatory services ready; failure rolls back logical readiness. Quiesce
requires no ready dependent; resume rechecks readiness and dependencies.
Fault propagates to dependent ready services but not independent services.
Stop dependents before providers. Actual hardware start/stop callbacks,
deadline enforcement and scheduler isolation remain open; the prototype only
changes logical state. Single owner thread required; no dynamic allocation
or locks in the library. It is not a resource security boundary.

## Bounded observation

Eight-event FIFO, reject-new saturation, drop count saturates at UINT32_MAX,
high-water recorded. Timing observer counts releases/completions, maximum
elapsed and deadline misses; externally supplied fixture timestamps are not
a physical measurement. Native test reports static section sizes and main
thread stack unused bytes; no 20% full-system or 24h deadline assertion.
Host C test and exact H743ZI Renode fixture use the same test source. Review
actual run artifacts and record remaining acceptance obligations separately.


## Versioned accelerator admission (ZARC-PL-018 candidate)

The optional fixed-storage `zarc/accelerator_contract.h` wrapper admits an explicit version-1 provider identifier and bounded per-operation precision masks, power-of-two relative buffer alignment, maximum request bytes and timeouts. Its submit/take/complete/reset/collect path reuses the established serialized noncritical queue without altering the existing legacy API or structures. Requests retain exact operation, precision, offset and provider metadata through completion or failed collection; unsupported operations and precisions are refused without submission. The owner must use the versioned API and the native provider remains responsible for actual buffer extent, base alignment, mapping, execution, quiescence, approved numerical tolerances and independently observed CPU/accelerator comparison. This is not a native accelerator driver or physical capability qualification. Portable regression definitions are included in the existing `rt_native_gaps_test` selector; actual target execution and product acceptance remain open.
