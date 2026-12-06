# Selected sensor link functional decoders

WP20 / IDC14. Original portable C fixtures; selected benign synthetic sensor
data only. SENT uses a 56-tick calibration interval, 12–27 tick nibbles,
six data nibbles and data-only CRC-4 (seed 5, polynomial 0x1d, zero-nibble
augmentation). Accepts normalized integer intervals, not a sampled waveform.
PSI5 uses pre-aligned logical half-bit pairs, rising=0, falling=1,
two zero start bits, 10 LSB-first data bits and even parity. The fixture
does not emulate current modulation, clock recovery, sync pulses or slots.

SENT status is returned but not CRC-protected. Unsupported lengths, invalid
intervals/levels, start and checksum failures leave the output unchanged.
Tests include CRC vector 4AC4AC -> A, parity golden vector, malformed frame,
truncation, recovery and exhaustive 1024 PSI5 payloads. Scope excludes SENT
slow channels/pause, PSI5 CRC-3/other frame formats, multi-sensor scheduling,
electrical levels, tolerances, physical compliance, native timer/capture
driver, register model, and production sensor status interpretation.

Host: cc -std=c11 -Wall -Wextra -Werror -pedantic -fsanitize=undefined main.c -o /tmp/zarc-links && /tmp/zarc-links
Target: west twister -T "$ZARC_ROOT/simulation/peripheral-models/sensor-links" -p qemu_cortex_m3 -p qemu_riscv32
Use pinned Zephyr 4.2.0; require actual firmware execution and retain ELF,
configuration, raw console, tool versions and source identity. Target NOT RUN.

Public technical references (not normative admission):
- https://onlinedocs.microchip.com/oxy/GUID-75463A18-DA5E-4393-A5ED-AA7A595CAE6E-en-US-1/GUID-F8F03587-EEE9-48D1-90CA-F8874FC888FA.html
- https://www.speedgoat.com/help/slrt/page/io_main/refentry_sent_usage_notes
- https://crc.ijinorin.com/sent/
- https://www.teledynelecroy.com/doc/decoding-psl5-with-the-manchester-configurable-protocol-decoder

Partial trace context ZARC-ADOPT-006 and ZARC-ADOPT-047. No requirement
acceptance, no physical evidence, no complete standard conformance.
