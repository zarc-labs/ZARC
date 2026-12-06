# Native QEMU logical provider

The local QEMU provider reuses the established Cortex-M3 Zephyr logical fixture,
runner and independent logical capture checks. Call
engineering.simulation.qemu_provider.execute with the source checkout, exact
current source commit, west workspace, Zephyr SDK 0.17.2 directory, trusted QEMU
executable and a new output directory outside source and toolchain.
Use a provisioned Linux host with Zephyr v4.2.0, west and the QEMU ARM executable.

A detached checkout is created for the selected revision, the fixed fixture is
built and executed, and the original ELF and UART capture are retained. The
temporary checkout is removed. Only successful parsing and unchanged firmware
produce the JSON report; failures leave diagnostic logs where available.
The report records source and Zephyr commits, SDK version, QEMU version and
digest, ELF and capture digests and logical observations for both variants.
The local version tag and executable are supplied by the caller; this is not
authentication or a complete dependency provenance record.

The host tests mock the process runner and capture parser boundary. Actual
native execution of this provider requires the toolchain; the existing
Cortex-M3 CI case remains separate evidence. RISC-V, synchronized multi-provider
execution, real peripheral equivalence and product acceptance are not provided.
