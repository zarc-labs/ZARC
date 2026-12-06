# Native-sim multi-bit SPI flash candidate

WP21 / IDC14. Reuses Zephyr v4.2.0 commit
413b789deb391d3a37d06b463288a5fe765ee57e and its exact upstream
tests/drivers/mspi/flash/boards/native_sim.overlay. That overlay
configures independent quad single-rate and octal dual-rate emulated
flash devices on the software MSPI bus. No upstream files are copied
or changed. The ZARC fixture calls the actual Zephyr flash driver API,
crosses a 256-byte programming page, checks both devices independently,
tests unaligned erase refusal, and verifies sector/target isolation.

From a provisioned West workspace at the pinned revision:
    export ZEPHYR_BASE="$PWD/zephyr"
    west twister -T "$ZARC_ROOT/simulation/peripheral-models/mspi-native" -p native_sim

Requires the native_sim host compiler and its 32-bit dependencies.
Do not run the erase fixture on a physical target. Retain the Twister
JSON, resolved devicetree, configuration, executable and raw log. Confirm
both configured I/O modes in the resolved devicetree. Native execution
NOT RUN at authoring; no result claimed. The emulator does not establish
actual Octo-SPI controller registers, DDR edge timing, chip-specific
command sequences, DMA, signal integrity, or physical qualification.
This is a software device/bus emulation fixture, not MCU hardware emulation.
