# Candidate periodic supervision

This increment implements fixed-capacity, externally serialized periodic
supervision for a single monotonic 32-bit tick source and a bounded set of
required contexts. It does not create an RTOS or schedule application work.

| Requirement | Implemented sub-behavior | Remaining obligation |
| --- | --- | --- |
| ZARC-RT-008 | Modular tick extension, nominal periodic deadlines, no catch-up or duplicate activation | Native clock binding, physical workload and clock-source validation |
| ZARC-RT-015 | Distinct latched liveness, deadline, logical and clock/counter health | Profile-specific health reporting and reactions |
| ZARC-RT-016 | All-required-context fresh-progress gate, no unconditional permission | Approved watchdog owner, hardware feed and failure reaction |
| ZARC-RT-034 | Independent caller can poll for absent release or overrun | Independent native execution allocation, complete context coverage and physical timing |

Design: src/runtime/core/include/zarc/periodic_supervision.h.
Tests: src/runtime/core/tests/test_periodic_supervision.h, invoked from
zarc_core_test in src/runtime/core/tests/test_core.c. The existing native core
workflow runs the same test entry on host and the candidate Zephyr/Renode
reference. Test vectors cover wraparound, backwards and ambiguous clock steps,
early and duplicate activation, late release, overrun, logical failure,
epoch reset, progress gating and counter exhaustion.

The API requires one serialized owner and monotonic samples separated by less
than half the counter range; watchdog evaluation assumes a common tick source.
Faults latch; recovery requires a greater nonzero epoch. Watchdog permission
consumes progress and is not proof of actual hardware feeding. No physical
or independent acceptance is claimed. Canonical requirement and assessment
records remain unchanged pending actual evidence and review.
