# QEMU logical grant provider (candidate)

Linux host adapter `QemuGuest` launches an explicitly supplied trusted local
QEMU executable and Zephyr Cortex-M3 firmware without a shell or network.
The native guest processes fixed 41-byte protocol packets over UART: one
opcode plus 40 bytes. Configure sets the destination identity; grant advances
only the guest's logical application time; message decodes the runtime v1
scalar envelope; observation returns the retained message; shutdown stops the
guest protocol and the host reaps the process. Reset restarts the process.
Malformed, stale, wrong-destination, partial, timed-out or refused exchanges
cannot produce a successful runtime callback. Host I/O has a bounded timeout;
process cleanup has bounded TERM/KILL and reap attempts. The source binding
and authorization remain with the trusted runtime, not the UART payload.

This is not a QEMU emulator-clock, interrupt or peripheral-time guarantee.
Guest kernel ticks can advance independently of the logical application clock.
Do not combine with the exact Renode/SIL Kit clock profile until Agent 05/10
review the time-domain mapping and an integrated scenario verifies it. The
existing QEMU run-to-completion provider remains unchanged. This fixture
supports only the scalar envelope, not general schema or physical authority.

Build and test the identical guest protocol in real host subprocesses,
including a two-guest sealed-grant and bidirectional typed-message scenario:

    cmake -S simulation/providers/runtime-qemu -B build/runtime-qemu
    cmake --build build/runtime-qemu
    ctest --test-dir build/runtime-qemu --output-on-failure

Build the real native firmware in the pinned Zephyr v4.2.0 workspace and
Zephyr SDK 0.17.2, then use an absolute QEMU binary and ELF path:

    west build -p always -b qemu_cortex_m3 /absolute/ZARC/simulation/providers/runtime-qemu/firmware -d /absolute/ZARC/build/runtime-qemu-firmware
    build/runtime-qemu/test_provider --qemu /absolute/qemu-system-arm /absolute/ZARC/build/runtime-qemu-firmware/zephyr/zephyr.elf

Retain source, toolchain, QEMU version/digest, ELF and test log; apply a
campaign timeout. Native QEMU compilation and execution are NOT RUN at
authoring; host subprocess tests are not native emulator evidence. No product
acceptance or physical qualification claim.

## Selected host process budget

An optional all-fields Linux process profile admits a child only after the parent
sets hard and soft RLIMIT_AS, STACK, CPU, NOFILE and FSIZE before exec. Core dumps
are disabled even without the optional profile. Invalid or unapplied limits refuse
startup. After reap, the owner can inspect max RSS, user/system CPU microseconds
and wait status. The host regression verifies actual limits in a child, an
over-budget allocation refusal and kernel CPU-limit termination. This is a
per-process profile, not cgroup aggregate, device, syscall, DMA, or malicious-code
isolation; inherited file descriptors and descendants are outside its claims.
Choose actual QEMU budgets only after measuring the pinned binary and workload.
