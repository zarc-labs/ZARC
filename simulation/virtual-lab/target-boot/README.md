# Selected target boot qualification: VHL criteria 1–4

This campaign adds native ZARC core boot probes for the three target CPU
profiles not covered by the reduced five-node P01 demonstration.

| ECU | Candidate board | CPU | Execution path |
| --- | --- | --- | --- |
| ECU-BODY-001 | qemu_cortex_m3 | Cortex-M3 | QEMU lm3s6965evb |
| ECU-PWR-001 | mps2/an386 | Cortex-M4 | QEMU mps2-an386 |
| ECU-SAF-001 | qemu_cortex_r5 | Cortex-R5 | Upstream Xilinx QEMU board runner |

These are proposed reference models, not approved production board selections.
CMake refuses a role/CPU mismatch. The same compiled source includes the
existing native ZARC core and checks a literal wire vector, admission/replay,
runtime lifecycle and real target kernel sleep before emitting its role marker.
No host replacement, physical actuation or functional safety claim.

Run on a trusted Linux host with pinned Zephyr 4.2.0 workspace and checksum
verified Zephyr SDK 0.17.2, including the required QEMU executable:

    python simulation/virtual-lab/target-boot/run.py --workspace /path/to/west --sdk /path/to/sdk --out /tmp/zarc-target-boot

A missing emulator is a failure, especially the Xilinx R5 variant; generic
QEMU may not be substituted. Each target has its own new output directory,
build log, ELF, linker map, configuration, device tree, optional HEX/BIN,
raw UART and result. The runner compares artifact hashes before/after boot
and records tool identities and source revision. Direct M3/M4 ELF loading
uses the retained artifact. R5 uses the upstream board run target; full
loaded-memory equivalence is not proven. The CI retains failed outputs too.

The P01 Renode workflow already builds and executes the M7 zones and
ARM64 Linux HPC candidate. Those results are separate and do not yet
constitute an admitted six-ECU campaign. These three new probes are not
complete body, power or safety application deployments. Physical identity,
board selection/model admission, target-specific drivers, full deployable
software, repeatable exact-revision integrated boot evidence, RISC-V
portfolio admission and independent review remain open. No frozen SRS,
inventory acceptance status or full-scope gate is altered.

## Selected runtime and evidence integration

The role service is compiled into the native boot probes. It models bounded
bench request eligibility, invalid or stale input refusal, maintenance hold,
low supply refusal and explicit fresh zero rearm. The R5 role is a read-only
observer and never grants output eligibility. These are candidate logical
services, not complete role-specific driver bindings or safety functions.

For retained P01 artifacts and independent target evidence from exactly one
commit, run:

    python simulation/virtual-lab/target-boot/aggregate.py --root . --targets /path/to/retained/targets --commit <sha> --out build/vhl-six-role-evidence.json

The target directory contains body, power and safety subdirectories with
result.json, UART and original build artifacts. Reconciliation re-executes
the existing P01 evidence gate and checks actual retained bytes and unique
role/CPU markers. It deliberately does not claim simultaneous six-node
execution or physical readback. The recovered auxiliary model and its
shared-battery adapter remain model-level simulations with no native wiring.
