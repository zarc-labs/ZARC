# SPDX-License-Identifier: Apache-2.0
"""Execute a Linux guest with only a newly created virtual scratch disk."""
import argparse
import hashlib
import json
import platform
from pathlib import Path
import subprocess

SIZE = 4 * 1024 * 1024
def pattern(mask):
    return bytes(i ^ mask for i in range(256)) * 2


MARKERS = [b"ZARC-LINUX SMP TWO CPU AFFINITY", b"ZARC-LINUX PCI VIRTIO-BLK", b"ZARC-LINUX USB MASS-STORAGE",
           b"ZARC-LINUX DRM VIRTIO-GPU", b"ZARC-LINUX PASS"]


def command(qemu, kernel, initramfs, disk, usb, acceleration="tcg"):
    if acceleration not in ("tcg", "kvm"):
        raise ValueError("unsupported explicit acceleration profile")
    cpu = "host" if acceleration == "kvm" else "cortex-a53"
    return [str(qemu), "-machine", "virt-9.2", "-accel", acceleration, "-cpu", cpu, "-m", "512",
            "-smp", "2", "-nodefaults", "-display", "none", "-monitor", "none",
            "-serial", "stdio", "-nic", "none", "-no-reboot",
            "-kernel", str(kernel), "-initrd", str(initramfs),
            "-append", "console=ttyAMA0 rdinit=/init panic=1",
            "-blockdev", json.dumps({"driver": "raw", "node-name": "scratch",
                                      "file": {"driver": "file", "filename": str(disk)}}),
            "-device", "virtio-blk-pci,drive=scratch",
            "-device", "qemu-xhci,id=xhci",
            "-blockdev", json.dumps({"driver": "raw", "node-name": "usb-scratch",
                                      "file": {"driver": "file", "filename": str(usb)}}),
            "-device", "usb-storage,bus=xhci.0,drive=usb-scratch",
            "-device", "virtio-gpu-pci"]


def initial_disk(seed):
    return pattern(seed) + bytes(SIZE - 512)


def verify(log, disk, usb):
    markers = [line.strip() for line in log.splitlines() if line.strip().startswith(b"ZARC-LINUX ")]
    def expected_disk(seed, output):
        return initial_disk(seed)[:4096] + pattern(output) + initial_disk(seed)[4608:]
    if markers != MARKERS or disk != expected_disk(0x5a, 0xa5) or usb != expected_disk(0x33, 0xcc):
        raise ValueError("guest marker or persisted scratch disk mismatch")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(qemu, kernel, initramfs, out, acceleration='tcg'):
    if acceleration == 'kvm' and (platform.machine() not in ('aarch64','arm64') or not Path('/dev/kvm').is_char_device()):
        raise ValueError('ARM64 KVM host required; no TCG fallback')
    qemu, kernel, initramfs = (Path(p).resolve(strict=True) for p in (qemu, kernel, initramfs))
    out = Path(out).resolve()
    out.mkdir()
    disk, usb, log = out / "scratch.raw", out / "usb.raw", out / "uart.log"
    disk.write_bytes(initial_disk(0x5a))
    usb.write_bytes(initial_disk(0x33))
    inputs = {str(p): digest(p) for p in (qemu, kernel, initramfs)}
    version = subprocess.check_output([str(qemu), "--version"], timeout=10, text=True)
    argv = command(qemu, kernel, initramfs, disk, usb, acceleration)
    with log.open("wb") as stream:
        subprocess.run(argv, stdout=stream, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                       timeout=120, check=True)
    if log.stat().st_size > 16 * 1024 * 1024 or any(p.stat().st_size != SIZE for p in (disk, usb)):
        raise ValueError("unexpected artifact size")
    verify(log.read_bytes(), disk.read_bytes(), usb.read_bytes())
    if any(digest(Path(p)) != pin for p, pin in inputs.items()):
        raise ValueError("input changed during execution")
    result = {"scope": "virtual Linux PCI/virtio block, USB storage and DRM device enumeration", "status": "PASS",
              "argv": argv, "qemu_version": version, "inputs": inputs,
              "acceleration": acceleration, "guest_cpus": 2, "guest_memory_mib": 512,
              "hardware_isolation": "NOT VERIFIED",
              "uart_sha256": digest(log), "disk_sha256": digest(disk), "usb_sha256": digest(usb), "acceptance": "NOT RUN"}
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "kernel", "initramfs", "out"):
        p.add_argument(name, type=Path)
    p.add_argument('--acceleration', choices=('tcg','kvm'), default='tcg')
    args = p.parse_args()
    run(args.qemu, args.kernel, args.initramfs, args.out, args.acceleration)
