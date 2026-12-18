# Native OS profile reference candidates

WP05/21/22, IDC07/14. Reuse real upstream firmware/kernel sources, pinned
revisions, isolated QEMU machines, guest oracles and artifact digests.
No source downloads by the runner itself; Buildroot may download its own
pinned dependencies. Provision trusted upstream checkouts, recursive
FreeRTOS submodules, Python 3.11+, CMake, Ninja, GNU Arm Embedded and
Buildroot prerequisites and trusted QEMU binaries first. Use a disposable
Linux workspace, no physical targets, no credentials or private data,
no QEMU networking. Paths must not contain spaces or commas. Output
directory must not exist and must be outside upstream source.

    python run.py freertos-m3 /path/FreeRTOS /tmp/zarc-freertos /usr/bin/qemu-system-arm
    python run.py linux-a53 /path/buildroot /tmp/zarc-linux-a53 /usr/bin/qemu-system-aarch64
    python run.py linux-rv64 /path/buildroot /tmp/zarc-linux-rv64 /usr/bin/qemu-system-riscv64

The freertos-mps2 profile (registered in profiles.json) is self-contained in
its own directory, pinned to FreeRTOS-Kernel commit
0adc196d4bd52a2d91102b525b0aafc1e14a2386 on the QEMU mps2-an385 machine, and
runs from simulation/os-profiles/freertos-mps2 via its own build.sh and run.py;
see simulation/os-profiles/freertos-mps2/README.md.

FreeRTOS commit 881f542f23a85141254a73b3326a66e24dfbcd31 uses its
CORTEX_LM3S6965_GCC_QEMU CMake demo and native UART health records.
Buildroot release 2025.02.1 commit 3815d578c5759fa824322ea3d95ad51b55ab888e
uses upstream virt defconfigs and a ZARC init overlay. Linux must observe
the correct architecture and read the ext filesystem signature through
its real virtio block driver; ARM64 additionally checks PCI enumeration.
Guest capture is bounded; retain raw logs, exact artifact digests and
report. The host runner stops at the scoped success oracle; it does not
test long-duration operation. The Buildroot baseline configuration,
toolchain binaries and dependency licenses need admission before release.

Host parser/subprocess test: python -m unittest -v test_os_profiles_run.
Native builds and target execution NOT RUN at authoring. No product
application, networked topology, USB, GPU, camera, physical PCIe or storage
qualification, deterministic system timing or formal acceptance is asserted.
FreeRTOS RISC-V, Linux application deployment and independent correlation
remain separate gaps. Actual runtime driver and ECU coverage requires
coordinator review, executable evidence and integration.
