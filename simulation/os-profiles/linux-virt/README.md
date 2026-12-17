# Embedded Linux virtual central-compute candidate

WP05/21/22, IDC14; proposed standalone Cortex-A53 central-compute fixture.
Not an admitted product target or integrated topology. The guest is configured to exercise Linux PCI virtio-blk and xHCI USB mass-storage drivers, with independently seeded scratch disks, write/flush/read-back and sysfs driver checks. It also checks virtio GPU DRM device enumeration and opening the character device, not display rendering. The host checks ordered UART markers AND the entirety of both scratch disks, including unchanged guard regions. No network or host device passthrough.

Use a trusted QEMU release supporting the versioned virt-9.2 machine,
an AArch64 GNU cross compiler with static libc, cpio, and a reviewed Linux
arm64 Image built with the included configuration fragment merged into
arm64 defconfig. Record kernel source commit, final .config and compiler
version; dependencies are not vendored or automatically admitted.
Upstream references: https://www.qemu.org/docs/master/system/arm/virt.html and https://www.qemu.org/docs/master/system/devices/usb.html

From this directory:

    sh build.sh /tmp/zarc-linux-initramfs
    python run.py /absolute/path/to/qemu-system-aarch64 /absolute/path/to/Image /tmp/zarc-linux-initramfs/initramfs.cpio /tmp/zarc-linux-run
    python -m unittest -v test_linux_virt_run

Choose fresh output directories. Never deploy this init to a physical target.
Only the two disposable guest disks are intended to be writable.
Do not use untrusted kernel/initramfs/QEMU binaries.
Record repository revision, kernel build inputs, and result.json together.
QEMU timeout, missing markers, wrong data, extra disk changes or nonzero
exit are failures, not passes. Failed runs retain partial evidence.
Host oracle tests use synthetic outputs and do not prove guest execution.
Host C compilation is not AArch64 compilation.
Native guest build/boot NOT RUN at authoring.
No claim of PCIe physical/link conformance, DMA timing, storage endurance,
USB electrical conformance, camera, display scanout, IOMMU isolation, or requirement acceptance.
