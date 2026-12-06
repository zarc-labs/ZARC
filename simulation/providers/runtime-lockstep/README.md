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
as in `.github/workflows/verify-synchronized-simulation.yml`. Build Debug:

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
