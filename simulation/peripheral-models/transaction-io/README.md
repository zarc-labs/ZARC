# Transaction-level peripheral fixtures

WP21/22 / IDC14. Original bounded C reference models, not register-level
drivers or electrical simulators. SPI NOR uses a reduced 8 KiB memory with
4 KiB sectors and 256-byte pages. Selected opcodes: 06/04 write latch,
05 status, 03 single-lane read, 02 program, 32 quad program, 6B quad read,
20 erase. The quad-enable flag is fixture configuration, not an implemented
status-register write. Address/command phase abstracted; data width and
dummy count checked. Page-crossing refuses rather than wraps. Program and
erase are staged until a logical tick; reset aborts uncommitted operations.
This is a chosen atomic model, not actual interruption or persistence behavior.

I2S accepts exactly two 16-bit words and the one-clock word-select delay.
TDM is a selected four-slot 16-bit frame with one marker at first sample.
Both accept pre-aligned logical sampled bits, not actual clocks.
RGB565 is a private synthetic 4x4 pixel transfer: rejects incomplete,
wrong-shaped and out-of-order frames, updates atomically. No CSI-2, DSI,
camera capture, physical display, USB, OSPI chip protocol or SerDes claim.

Tests exercise status, busy, range, quad mode, reset, readback, audio word
values/format and pixel transfer/sequence/recovery. Run:
    cc -std=c11 -Wall -Wextra -Werror -pedantic -fsanitize=undefined main.c -o /tmp/zarc-io && /tmp/zarc-io
    west twister -T "$ZARC_ROOT/simulation/peripheral-models/transaction-io" -p qemu_cortex_m3 -p qemu_riscv32
Use pinned Zephyr 4.2.0. Native target execution NOT RUN. Preserve exact
firmware, config and test results. No physical qualification or requirement
acceptance. Public technical references: Winbond W25Q128JV command summary
https://spiflash.readthedocs.io/en/latest/chips/ef7018.html and NXP UM11732
https://www.nxp.com/docs/en/user-manual/UM11732.pdf . Formal version and
license admission, actual HAL/driver integration and full coverage remain open.
