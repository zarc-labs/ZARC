# SPDX-License-Identifier: Apache-2.0
"""Spawned-child entry that runs the SOME/IP endpoint against a clock the test drives.

The endpoint suite starts `service_someip.endpoint` in a spawned process, so an in-test patch
cannot reach the clock that process reads: `spawn` gives the child a fresh interpreter that
re-imports the target's module. This module is that target's home, and it stays import-light on
purpose -- measured on a Windows host 2026-12-25, a child whose target lives in the test module
itself needed 4.6 s before it reported its ports against 1.6 s when the target lives here, and
the suite's readiness bound is 5 s. Everything the child needs is imported at call time.
"""


def endpoint_on_virtual_clock(ready, stop, clock):
    """Run the unmodified product endpoint with its monotonic source bound to `clock`.

    `service_someip.endpoint` resolves the module-level `monotonic` on every timing decision it
    makes -- the SubAck grant, the expiry prune at the top of each loop, and the push gate that
    decides whether a request also fans out an event. Rebinding that name in the child turns a
    subscription's lifetime into a value the parent sets, so TTL expiry is caused by the test
    rather than waited out. The product is neither changed nor parameterised for this: the
    binding exists only in the child's own copy of the module and is restored afterwards.
    """
    from engineering.simulation import service_someip

    def virtual_monotonic():
        return clock.value

    original = service_someip.monotonic
    service_someip.monotonic = virtual_monotonic
    try:
        service_someip.endpoint(ready, stop)
    finally:
        service_someip.monotonic = original
