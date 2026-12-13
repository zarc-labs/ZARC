# Candidate cross-provider time authority

WP-08/10. In a separate Linux network namespace with only loopback, a
coordinated SIL Kit 5.0.8 participant owns the ten 50 ms grants. Each grant
calls the pinned Renode external-control client API to check the emulator
clock, advance only that interval, and verify exact post-step clock. The
independent peer must never see a subsequent grant until the prior Renode
advance completes. The exact H743ZI stock-target smoke ELF must boot,
round-trip its codec, reject truncated data and finish three scheduled wakeups
during the resulting 500 ms virtual interval. Native UART and both clock
streams are retained. The API server is never exposed outside this namespace.

This is a time-only co-simulation feasibility increment: it does not exchange
SIL Kit CAN frames at the synchronization barrier, synchronize physical
clocks, implement FMI, or prove repeatability of all peripherals or physical
timing. It does not supersede the separate SocketCAN message bridge.
Dependency source Renode v1.17.1 commit e91f8232b77f0b73d8f0804da6d2b231be4af046 is fetched, not vendored.
See [upstream client](https://github.com/renode/renode/tree/v1.17.1/tools/external_control_client)
and [SIL Kit time API](https://github.com/vectorgrp/sil-kit/blob/v5.0.8/SilKit/include/silkit/services/orchestration/ITimeSyncService.hpp).
No acceptance or actual result is asserted until execution.

Initial CI 47456464669 failed compiling the pinned upstream C client in Release
with GCC maybe-uninitialized diagnostics promoted to errors by upstream flags.
Use Debug for this isolated feasibility build and preserve all upstream -Werror
flags. This is not a disposition of possible upstream defects or optimized
production admission; execution and dependency review remain required.
That run number is a GitHub Actions reference only: its log and inputs are not
retained in this repository and the revision it ran from was not recorded here, so
it is a historical failure note rather than evidence of any current state.

## Candidate synchronized data increment

The separate data-exchange executable retains the time-only experiment and
reuses the existing native classic-CAN echo firmware. The pinned external
CAN endpoint receives the actual native request while Renode advances by a
SIL Kit grant. It publishes the identifier and bytes through a SIL Kit data
topic inside that grant. The peer consumes the prior-grant data and computes
the reply. The bridge consumes the prior-grant response, injects it through
the external CAN API, and advances the native ECU. The firmware must verify
the transformed bytes and emit the existing native success marker.

The two topics transport one fixture's classic-CAN payload, not a general
SIL Kit CAN network adapter, arbitration, CAN FD, or physical timing model.
Both clocks, native request timestamp, peer grant, response timestamp,
injection grant, raw UART and firmware digest are retained. Exactly one
request and reply are required in ten 50 ms steps. No same-grant receipt is
assumed. Missing, additional, wrong or late messages fail the experiment;
the external API remains inside the isolated network namespace.

Pinned sources: Renode v1.17.1 external control include/renode_api.h and
tests/external-control/external-control.robot; SIL Kit v5.0.8 PubSubDatatypes
and the synchronized simulation time semantics described at
https://vectorgrp.github.io/sil-kit-docs/simulation/simulation.html.
Native execution NOT RUN at authoring. Full synchronized provider support,
distributed CAN FD, independent acceptance and physical correlation remain open.
