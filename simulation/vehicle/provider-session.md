# Common provider session facade

The candidate ProviderSession API selects one existing provider with explicit
capability information. Configure accepts a provider-specific exact configuration.
Functional mode uses the existing virtual lab, accepts scheduled peripheral
values and advances by logical tick. Recorded mode validates pinned captures
using the existing replay session and advances by recorded logical sequence.
Renode native mode validates the existing topology and invokes the native
provider batch; step, reset, stop and stimulus are deliberately unavailable.
A failed native run, malformed report, report retention failure or interruption
is FAILED, not COMPLETED; exceptions propagate and repeating requires new
configuration. A native report must be a dictionary with acceptance NOT RUN.

Capability snapshots describe execution fidelity, device coverage, observation
origin and limitations in addition to the existing clock and operation flags.
The origin labels distinguish functional model, recorded replay and native
batch output; they do not declare live telemetry or measured capability.

The native batch configuration requires topology, coverage, variant, source_root,
zephyr_workspace and output_dir. The existing native provider checks host tools
and workspace conditions at execution. The facade never translates logical ticks
into physical time or claims native stepping, cancellation or synchronization.
QEMU native mode requires source_root, source_commit, zephyr_workspace, sdk,
binary and output, with optional board qemu_cortex_m3 (default) or qemu_riscv32.
It executes both variants of the selected logical fixture as a batch; the facade
does not infer a native verdict from its capability catalog, and live stepping
is unavailable. Other providers
are refused until an implementation is admitted.

Run the host tests from the checkout with:

    PYTHONPATH=src:. python -m unittest tests.simulation.test_provider_session -v
    PYTHONPATH=src:. python -m unittest tests.simulation.test_provider_session_contract -v

These cases verify functional state, actual native preflight refusal, and
dispatch with mocks for native/replay boundaries. Actual native and recorded capture integration, exact checkout
regression, multi-provider synchronization and independent acceptance remain open.
This is a candidate contribution to IDC-06/08, not full requirement completion.
