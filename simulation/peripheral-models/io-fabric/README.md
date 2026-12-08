# Bounded functional I/O fabric fixture

WP20/21/22/23/24; IDC14. Synthetic single-threaded model, not a simulator
register model, native driver, production ECU or standards implementation.
The caller owns model state and supplies valid buffers; the public fixture
struct is not an isolation boundary. The five tests exercise actual C code,
also compiled as candidate Zephyr firmware for QEMU Cortex-M3 and RV32.

| Case marker | Functional model and negative behavior | Explicitly NOT covered |
| --- | --- | --- |
| analog-power | 12-bit DAC command, range rejection, sleep retention and power-down reset | actual DAC output, voltage, transitions |
| storage-reset | bounded page NOR 1-to-0 programming, erase, block write and injected failure, retained arrays | QSPI/OSPI commands, SD/eMMC/UFS protocol, real atomicity/wear |
| dma-interrupt | staged snapshot transfer, tick completion, error, masked pending IRQ, acknowledgement and reset abort | DMA register access, hardware IRQ routing, cache, timing |
| addressed-sensor | two dynamic logical addresses, conflict, missing endpoint, observed sample | I3C enumeration/CCC, I2C/SPI/UART signaling, SENT/PSI5 frames |
| framed-stream | two-frame FIFO, ordering, overflow, dropout, reset and recovery | PCIe/USB/I2S/TDM, camera/display, CSI/DSI, A-PHY/ASA/GMSL/FPD-Link wire semantics |

The small capacities are test fixture constants, not vehicle allocations.
Power transitions and storage operations are logical; persistent data survive
model reset only, not process restart. No physical or electrical qualification.
Do not mark unimplemented specific protocols as supported from this fixture.
Requirement context: ZARC-RT-009, ZARC-SYS-002, ZARC-SVC-010,
ZARC-ADOPT-006 and ZARC-ADOPT-047; no requirement acceptance.

Host from this directory:
    cc -std=c11 -Wall -Wextra -Werror -pedantic -fsanitize=undefined src/main.c -o /tmp/zarc-io-fabric
    /tmp/zarc-io-fabric

Target from provisioned pinned Zephyr 4.2.0 workspace:
    west twister -T "$ZARC_ROOT/simulation/peripheral-models/io-fabric" -p qemu_cortex_m3 -p qemu_riscv32

Require all five markers, final success and actual runner results. Retain
firmware ELF, source revision, exact configuration, tool versions and raw logs.
Native target runs NOT RUN at authoring. Full topology, driver bindings and
specific protocol models remain open.
