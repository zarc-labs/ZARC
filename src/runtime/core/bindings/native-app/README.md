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
32-bit millisecond test domain; restart before rollover. Candidate containment
stops the dependent closure of a failed optional service; mandatory impact,
shared-clock failure or unconfirmed cleanup latches the existing fail-stop
policy. Reverse cleanup is retryable and does not stop prerequisites while
dependents may still use them. Recovery requires explicit full stop/start.
Unknown or invalid observation quality is refused before value dispatch;
this is not snapshot reconciliation. This policy is a development candidate,
not an approved product fault or recovery allocation.

The restricted native Protobuf codec implements the exact seven scalar field
candidate from Agent03's typed-observation commit `9fe947e93b3a13991dd803b46c991d0048b33dbc`.
It is not a general-purpose Protobuf implementation or approved schema. Host
peer tests compare 5,000 canonical byte sequences with real Protobuf. The
fixture also rejects stale generation and unauthorized resource access.

Provision Zephyr v4.2.0, SDK 0.17.2 and actual QEMU binaries. Run:

    west twister -T /absolute/ZARC/src/runtime/core/bindings/native-app -p qemu_cortex_m3 -p qemu_riscv32

Retain source and dependency revisions, ELF/map, exact kernel configuration,
UART/handler log and Twister result. Static runtime bytes, nominal queue
capacity, observed elapsed time and unused stack are scoped measurements only.
Native target build/run NOT RUN at authoring (tools absent). Host C tests do
not replace native target evidence, physical deadlines or full application
resource isolation. The 1000 ms fixture budget is not an approved product
threshold. No requirement acceptance is inferred.
