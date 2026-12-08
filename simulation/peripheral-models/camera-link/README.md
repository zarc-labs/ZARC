# Decoded camera/display and generic sensor-link fixture

WP22/23, IDC14. Portable C implementation at an already decoded packet
boundary. Camera accepts selected CSI-2 data-type identifiers (frame
start/end, RAW8), matching virtual channel and frame number, exact row
length and four rows of eight samples. Only complete frames publish.
Display uses a PRIVATE simplified transaction sequence with DSI RGB888
data-type identifiers; start/end markers delimit the fixture transaction,
not actual DSI vertical blanking or scanout. Pixel capacity is synthetic.

Generic transport has a two-packet FIFO, explicit lock, monotonic logical
ticks, integrity-result stimulus, loss-of-lock on invalid payload/overflow
or timeout, and manual recovery. It consumes an integrity result from the
caller; it does not calculate wire CRC or ECC. Caller must propagate link
loss to camera/display frame invalidation. No standards-compliant serializer,
A-PHY, ASA-ML, GMSL or FPD-Link protocol, actual CSI/DSI wire encoding,
register/driver integration, electrical or optical qualification is claimed.
Reference identifiers: upstream Linux include/media/mipi-csi2.h and
include/video/mipi_display.h. Normative version admission remains open.

Host: cc -std=c11 -Wall -Wextra -Werror -pedantic -fsanitize=undefined main.c -o /tmp/zarc-camera-link && /tmp/zarc-camera-link
Target: west twister -T "$ZARC_ROOT/simulation/peripheral-models/camera-link" -p qemu_cortex_m3 -p qemu_riscv32
Use pinned Zephyr 4.2.0. Native build/run NOT RUN. Preserve exact ELF,
config, logs and toolchain identities; no requirement acceptance.
