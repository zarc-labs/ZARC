# QEMU I3C native Linux reference fixture

WP19 / IDC14. Selected I3C SDR private read/write fixture using the QEMU
11.0.0 AST2600 evaluation machine, DesignWare controller model, mock I3C
target and actual Linux I3C userspace/driver stack. This is a separate
reference platform, not an admitted automotive ECU.

Upstream references (read, not copied):
- https://github.com/qemu/qemu/blob/v11.0.0/tests/functional/arm/test_aspeed_ast2600_sdk.py
- https://github.com/qemu/qemu/blob/v11.0.0/tests/functional/aspeed.py

Provision QEMU 11.0.0 qemu-system-arm and trusted upstream Aspeed SDK v11.01
archive (digest enforced by runner):
https://github.com/AspeedTech-BMC/openbmc/releases/download/v11.01/ast2600-default-image.tar.gz

Run in a disposable, offline Linux workspace with Python 3.11+:

    python -m unittest -v test_i3c_qemu_run
    python run.py /absolute/path/to/qemu-system-arm /absolute/path/to/ast2600-default-image.tar.gz /tmp/zarc-i3c-run

No network backends or physical devices, QEMU snapshot mode, exact archive
digest and bounded UART observations. Guest executes actual i3ctransfer
writes and reads two eight-byte vectors; checks missing device refusal
(userspace open failure only, not a bus NACK). All markers must match.
The public upstream SDK fixture login is for this disposable image only.
Retain resolved QEMU commit/build flags, ELF/image provenance, result.json
and raw UART. The SDK license and target admission require review.

Host parser/command tests do not establish native execution. Actual guest
boot and transfers NOT RUN at authoring. No claim of CCC/DAA transaction
coverage, IBI, HDR, multi-controller, protocol conformance, electrical
timing or physical qualification. No requirement acceptance.
