# Native application runtime binding (candidate)

Reuses the existing tracked `core.c` for composition and resource claims, plus
`native_app.c` for actual lifecycle callbacks, dependency ordering, versioned
service identity, mediated resource access, bounded explicit routes, typed
observation admission and deadline monitoring. No additional embedded RTOS or
scheduler is introduced. The Zephyr fixture uses a real native `k_timer`,
`k_msgq` (four records, reject-new saturation) and a kernel semaphore as the
selected mediated resource. One owner thread serializes all runtime calls;
producers use the kernel queue. A trusted endpoint supplies source identity;
wire producer text alone is not authentication. This is not hardware MPU/MMU
or hostile-application isolation. The application clock is a non-wrapping
32-bit millisecond test domain; restart before rollover. Callback failure or
deadline miss latches a selected fail-stop policy, reverse cleanup is retryable.
The binding selects the checked lifecycle path with the existing fixture
limits, validates callback ordering and reports transition storage separately.
Dependent-only containment and local recovery are exercised by host tests;
routed recovery refuses until external epoch reconciliation.

The restricted native Protobuf codec implements the exact seven scalar field
candidate from Agent03's typed-observation commit `9fe947e93b3a13991dd803b46c991d0048b33dbc`.
It is not a general-purpose Protobuf implementation or approved schema. Host
peer tests compare 5,000 canonical byte sequences with real Protobuf. The
fixture also rejects stale generation and unauthorized resource access.
The operational dispatch accepts only quality=1 (available); quality=0
(unknown) and quality=2 (invalid) cannot reach an operational callback.
The owner queue invalidates the affected source on unavailable quality;
explicit valid snapshot reconciliation is required before incremental delivery.

Provision Zephyr v4.2.0, SDK 0.17.2 and actual QEMU binaries. Run:

    west twister -T /absolute/ZARC/src/runtime/core/bindings/native-app -p qemu_cortex_m3 -p qemu_riscv32

Retain source and dependency revisions, ELF/map, exact kernel configuration,
UART/handler log and Twister result. Static runtime bytes, nominal queue
capacity, observed elapsed time and unused stack are scoped measurements only.
Native target build/run NOT RUN at authoring (tools absent). Host C tests do
not replace native target evidence, physical deadlines or full application
resource isolation. The 1000 ms fixture budget is not an approved product
threshold. No requirement acceptance is inferred.

## Queue occupancy observations

ZARC-RT-013 / ZARC-SVC-029: the native owner queue provides an exact
capacity and pending count, lifetime and current-epoch high-water counts
for the whole queue and each allocated route, and cumulative refusal,
expiry, cancellation and drop counters. The read operation is non-mutating
and refuses stopped, stale-epoch or faulted queues. Legacy epoch synchronization
and explicit reserved-route reset clear only epoch peaks. The capacity and
peak numerator are retained separately; the physical nominal workload must
still demonstrate strictly less than 80 percent occupancy, separately from
saturation tests. The host test exercises both queue modes, fan-out,
saturation and restart accounting. Rebuild consumers of the native queue
structure; this additive storage change is not a binary ABI promise.
No physical timing or product acceptance is inferred.
