# Common provider session facade

The candidate ProviderSession API selects one existing provider with explicit
capability information. Configure accepts a provider-specific exact configuration.
Functional mode uses the existing virtual lab, accepts scheduled peripheral
values and advances by logical tick. Recorded mode validates pinned captures
using the existing replay session and advances by recorded logical sequence.
Renode native mode validates the existing topology and invokes the native
provider batch; step, reset, stop and stimulus are deliberately unavailable.
A failed native run is FAILED, not COMPLETED; repeating requires new configuration.

The native batch configuration requires topology, coverage, variant, source_root,
zephyr_workspace and output_dir. The existing native provider checks host tools
and workspace conditions at execution. The facade never translates logical ticks
into physical time or claims native stepping, cancellation or synchronization.
QEMU native mode requires source_root, source_commit, zephyr_workspace, sdk,
binary and output. It executes both variants of the existing Cortex-M3 logical
fixture as a batch; it does not support live stepping or RISC-V. Other providers
are refused until an implementation is admitted.

Run the host tests from the checkout with:

    PYTHONPATH=src:. python -m unittest tests.simulation.test_provider_session -v

These cases verify functional state and dispatch with mocks for native/replay
boundaries. Actual native and recorded capture integration, exact checkout
regression, multi-provider synchronization and independent acceptance remain open.
This is a candidate contribution to IDC-06/08, not full requirement completion.
