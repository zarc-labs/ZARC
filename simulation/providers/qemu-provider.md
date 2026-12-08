# Native QEMU logical provider

The local QEMU provider reuses the established portable Zephyr logical fixture,
runner and independent logical capture checks. Call
engineering.simulation.qemu_provider.execute with the source checkout, exact
current source commit, west workspace, Zephyr SDK 0.17.2 directory, trusted QEMU
executable and a new output directory outside source and toolchain.
Use a provisioned Linux host with Zephyr v4.2.0, west and the selected QEMU
executable and SDK compiler. The default board is qemu_cortex_m3; the explicit
board argument qemu_riscv32 uses the upstream Zephyr v4.2.0 RISC-V virt board
settings (CPU model rv32, BIOS none, 256 MB). The Zephyr board CPU label
riscv32 is not the QEMU CPU model; QEMU v10.0.2 defines the base RV32 model
as rv32. Supply qemu-system-riscv32 and the RISC-V SDK compiler for that mode.
See upstream boards/qemu/riscv32/board.cmake and QEMU target/riscv/cpu-qom.h.

A detached checkout is created for the selected revision, the fixed fixture is
built and executed, and the original ELF and UART capture are retained. The
temporary checkout is removed. Only successful parsing and unchanged firmware
produce the JSON report; failures leave diagnostic logs where available.
The report records source and Zephyr commits, SDK version, QEMU version and
digest, ELF and capture digests and logical observations for both variants.
The local version tag and executable are supplied by the caller; this is not
authentication or a complete dependency provenance record.

Host tests cover command selection and real subprocess capture handling using
synthetic fixture output, plus mocked provider dispatch. Actual native execution
of the new provider, including RISC-V, requires the toolchain and remains NOT RUN.
The existing Cortex-M3 CI case is separate evidence. Synchronized multi-provider
execution, real peripheral equivalence and product acceptance are not provided.
