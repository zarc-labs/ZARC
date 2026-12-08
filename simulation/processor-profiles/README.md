# Virtual processor profile fixtures

Candidate standalone CPU/Zephyr kernel tests for WP04/05/18 and IDC07/14.
The five role labels in profiles.json are proposed fixture allocations, not
selected production ECUs, connected networks or an admitted vehicle topology.
All results are IMPLEMENTED NOT RUN at authoring; a passing run only covers
the tested board and fixture.

Use a provisioned, trusted Zephyr v4.2.0 west workspace, Zephyr SDK 0.17.2
and applicable QEMU binaries. Run from the workspace with the repository
path set explicitly:

    west twister -T "$ZARC_ROOT/simulation/processor-profiles" -p qemu_cortex_m3 -p qemu_cortex_r5 -p qemu_cortex_a53 -p qemu_riscv32 -p qemu_riscv64 --outdir /tmp/zarc-processor-profile-results

Do not use --build-only as execution evidence. Retain the exact source SHA,
resolved Zephyr manifest, tool executable versions/digests, build configs,
ELFs, Twister JSON and raw handler logs per platform. A failed, filtered,
skipped or missing platform is not a pass. Inspect each of the four test
cases in each selected platform result. Use upstream board runner settings;
in particular Cortex-R5 requires the Xilinx QEMU implementation supporting
arm-generic-fdt, not an ordinary Cortex-A or Cortex-M machine substitution.

The tests exercise the real Zephyr timer callback, its ISR context, semaphore
notification, periodic stop, cancellation/no-notification and bounded C memory
copy with two guard bytes. Timer timeouts are test liveness bounds, not WCET,
precision, jitter or deadline qualification. The memory test is not a DMA,
MPU, cache coherence or hardware bus test. Cancellation is a logical stimulus,
not a simulated power fault. Kernel console output is not UART protocol
conformance. No other peripherals, Linux or FreeRTOS images are claimed.
There is no physical/electrical qualification or independent acceptance.

Pinned board references:
- https://github.com/zephyrproject-rtos/zephyr/tree/v4.2.0/boards/qemu/cortex_m3
- https://github.com/zephyrproject-rtos/zephyr/tree/v4.2.0/boards/qemu/cortex_r5
- https://github.com/zephyrproject-rtos/zephyr/tree/v4.2.0/boards/qemu/cortex_a53
- https://github.com/zephyrproject-rtos/zephyr/tree/v4.2.0/boards/qemu/riscv32
- https://github.com/zephyrproject-rtos/zephyr/tree/v4.2.0/boards/qemu/riscv64

Trace context (partial only): ZARC-RT-003, ZARC-RT-009, ZARC-RT-019,
ZARC-ADOPT-047. No acceptance criterion is closed by this fixture.
