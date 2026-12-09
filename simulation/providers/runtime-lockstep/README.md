# Common runtime clock provider boundary (candidate)

Reuse the actual pinned Renode external-control client (v1.17.1 commit
`e91f8232b77f0b73d8f0804da6d2b231be4af046`) and SIL Kit 5.0.8 API from the
existing `verify-synchronized-simulation.yml` campaign. Unlike the standalone
clock fixture, this executable registers a Renode clock provider in
`zarc::Execution`, seals its input window, and advances the common scheduler
only in response to a coordinated SIL Kit grant. Exact pre/post emulator
clock and the independent peer's predecessor-grant condition are checked.
Logical time unit is nanoseconds. The native firmware UART oracle is retained.

This is a clock-only profile. Reset and receive explicitly refuse; do not
admit it as a full C ABI provider or a typed data exchange adapter. The
existing separate native CAN fixture remains unchanged. QEMU's current
run-to-completion capture provider has no absolute-time step capability and
is not admitted to this lockstep profile. No unsupported capability is
reported as successful. A fresh emulator instance is required for a rerun.

Provision the exact firmware, SDK, Renode client, SIL Kit package and registry  
by hand; the former `.github/workflows/verify-synchronized-simulation.yml` gate  
was withdrawn from the tree. Build Debug:

    cmake -S simulation/providers/runtime-lockstep -B build/runtime-lockstep -DCMAKE_BUILD_TYPE=Debug -DRENODE_CLIENT="$RENODE_CLIENT" -DCMAKE_PREFIX_PATH="$SILKIT_PREFIX"
    cmake --build build/runtime-lockstep --parallel 2

Run only within a disposable network namespace with loopback as its sole
interface and no IPv4/IPv6 routes, after starting the pinned local registry
at `silkit://127.0.0.1:8501` (see existing lockstep/run-isolated.sh). Create
`build/runtime-lockstep-evidence`, then run:

    renode-test --results-dir build/runtime-lockstep-results simulation/providers/runtime-lockstep/lockstep.robot

Retain source and binary identities, exact dependencies, grants, stderr,
UART and Robot output. Require ten verified grants and final 500 ms logical
clock, zero failure, peer predecessor check and all firmware oracles.
Status at authoring: native SDK compilation and execution NOT RUN; missing
local simulator dependencies. No physical timing, full data transport,
QEMU synchronization, independent approval or product acceptance claim.

## Selected three-provider data campaign

`zarc-runtime-combined` uses the existing native CAN echo firmware, the same
pinned SIL Kit coordinated time service and an actual QEMU guest built from
`runtime-qemu/firmware`. The Renode callback records the native CAN request;
SIL Kit forwards its versioned scalar envelope at prior-grant boundaries;
the common runtime dispatches it to the QEMU guest, which computes the
one-byte left shift and returns the typed observation. The runtime injects
the transformed CAN bytes back into Renode at a later grant. Both source
seals, explicit routes, exact Renode time, message identity and native UART
oracle must pass. QEMU acknowledges logical guest time, NOT emulator clock
or peripheral equivalence. The selected Renode data adapter lacks reset;
capability admission explicitly prevents a reset in this composition.

Build both guest images and the host executable in the pinned workspace
as above and in `../runtime-qemu/README.md`. In the isolated registry
namespace, export `QEMU_BINARY` to the absolute trusted QEMU path, create
`build/runtime-combined-evidence`, then run:

    renode-test --results-dir build/runtime-combined-results simulation/providers/runtime-lockstep/combined.robot

Retain both ELF hashes, provider versions and binary digests, exact source,
all logs and Robot output. Native SDK compilation and combined execution
are NOT RUN at authoring. A host test of the guest transform is not evidence
of three-provider execution. No physical or product acceptance is inferred.
