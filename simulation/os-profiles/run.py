#!/usr/bin/env python3
"""Build and execute trusted, pinned virtual OS reference fixtures on Linux."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess as sp
import threading
import time

PINS = {"freertos-m3": "881f542f23a85141254a73b3326a66e24dfbcd31",
        "linux-a53": "3815d578c5759fa824322ea3d95ad51b55ab888e",
        "linux-rv64": "3815d578c5759fa824322ea3d95ad51b55ab888e"}


def build_jobs():
    """Jobs for a Buildroot build: the runner's cores, bounded by RAM.

    Buildroot propagates -j into every package sub-make, so a fixed cap leaves
    the extra hosted-runner cores idle, while a cap taken only from the core
    count can exhaust RAM inside the internal toolchain build. Roughly 3 GiB per
    job is the observed peak for Buildroot's own gcc and glibc packages.
    """
    cores = os.cpu_count() or 1
    available = re.search(r"MemAvailable:\s+(\d+) kB",
                          Path("/proc/meminfo").read_text()).group(1)
    return max(1, min(cores, int(available) // (3 * 1048576)))


class Oracle:
    def __init__(self, profile):
        if profile not in PINS:
            raise ValueError("unsupported profile")
        self.profile = profile
        self.ticks = []
        self.done = False

    def line(self, line):
        if "ERROR IN" in line or line.startswith("ZARC_LINUX_FAIL") or "Unexpected message" in line:
            raise RuntimeError("guest failure: " + line)
        if self.profile == "freertos-m3":
            m = re.fullmatch(r"PASS ([0-9]{1,10})", line)
            if m:
                tick = int(m[1])
                if tick <= 0 or tick > 0xffffffff or (self.ticks and tick <= self.ticks[-1]):
                    raise RuntimeError("non-increasing or invalid health tick")
                self.ticks.append(tick)
                self.done = len(self.ticks) >= 3
        elif line == "ZARC_LINUX_PASS " + self.profile:
            self.done = True


def capture(command, log, profile, timeout=120):
    oracle = Oracle(profile)
    deadline = time.monotonic() + timeout
    pending = b""
    total = 0
    with log.open("xb") as raw:
        proc = sp.Popen(command, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.STDOUT)
        # select() only accepts sockets on Windows (an OS pipe raises WinError
        # 10093 there), so a pump thread delivers chunks — and a None sentinel
        # at EOF — through a queue instead. The main loop keeps the identical
        # deadline semantics: no delivery before the deadline is a timeout.
        chunks = queue.Queue()

        def pump():
            try:
                while True:
                    chunk = os.read(proc.stdout.fileno(), 4096)
                    if not chunk:
                        break
                    chunks.put(chunk)
            except OSError:
                pass
            finally:
                chunks.put(None)

        pump_thread = threading.Thread(target=pump, daemon=True)
        pump_thread.start()
        try:
            while not oracle.done:
                wait = deadline - time.monotonic()
                if wait <= 0:
                    raise TimeoutError("guest oracle timeout")
                try:
                    chunk = chunks.get(timeout=wait)
                except queue.Empty:
                    raise TimeoutError("guest oracle timeout")
                if chunk is None:
                    raise RuntimeError("guest ended before complete oracle")
                raw.write(chunk)
                total += len(chunk)
                if total > 4 * 1024 * 1024:
                    raise RuntimeError("capture limit exceeded")
                pending += chunk
                while b"\n" in pending:
                    line, pending = pending.split(b"\n", 1)
                    oracle.line(line.rstrip(b"\r").decode("utf-8", errors="replace"))
                if len(pending) > 16384:
                    raise RuntimeError("guest line limit exceeded")
            return oracle.ticks
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            # The child is gone, so the pump reaches EOF and drains before the
            # pipe handle is closed underneath it; bounded join keeps a wedged
            # host from hanging the gate.
            pump_thread.join(timeout=5)
            proc.stdout.close()


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def checked(cmd, log):
    with log.open("ab") as f:
        sp.run(cmd, check=True, stdout=f, stderr=sp.STDOUT, stdin=sp.DEVNULL)


def git(source, *args):
    return sp.check_output(["git", "-C", str(source), *args], text=True).strip()


def execute(profile, source, out, qemu):
    if git(source, "rev-parse", "HEAD") != PINS[profile] or git(source, "status", "--porcelain", "--untracked-files=no"):
        raise ValueError("upstream source must match the pinned clean tracked revision")
    if source == out or source in out.parents:
        raise ValueError("output must be outside upstream source")
    out.mkdir(parents=False, exist_ok=False)
    build = out / "build"
    log = out / "build.log"
    qemu = str(qemu)
    version = sp.check_output([qemu, "--version"], text=True).splitlines()[0]
    if profile == "freertos-m3":
        submodules = git(source, "submodule", "status", "--recursive")
        if any(line.startswith(("-", "+", "U")) for line in submodules.splitlines()):
            raise ValueError("FreeRTOS submodules not at recorded revisions")
        demo = source / "FreeRTOS/Demo/CORTEX_LM3S6965_GCC_QEMU"
        checked(["cmake", "-S", str(demo), "-B", str(build), "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Debug", "-DCMAKE_TOOLCHAIN_FILE=" + str(demo / "gcc-arm-embedded.cmake")], log)
        checked(["cmake", "--build", str(build)], log)
        elf = build / "RTOSDemo.elf"
        artifacts = [elf]
        cmd = [qemu, "-machine", "lm3s6965evb", "-nographic", "-monitor", "none", "-nic", "none", "-kernel", str(elf)]
        configuration = {"submodules": submodules, "compiler": sp.check_output(["arm-none-eabi-gcc", "--version"], text=True).splitlines()[0]}
    else:
        arm = profile == "linux-a53"
        overlay = out / "overlay"
        overlay.mkdir()
        guest = overlay / "zarc-check"
        shutil.copyfile(Path(__file__).with_name("guest-check.sh"), guest)
        guest.chmod(0o755)
        target = "qemu_aarch64_virt_defconfig" if arm else "qemu_riscv64_virt_defconfig"
        make = ["make", "-C", str(source), "O=" + str(build)]
        checked(make + [target], log)
        checked(make + ["BR2_ROOTFS_OVERLAY=" + str(overlay), f"-j{build_jobs()}"], log)
        images = build / "images"
        kernel = images / "Image"
        disk = images / ("rootfs.ext4" if arm else "rootfs.ext2")
        artifacts = [kernel, disk, build / ".config", guest]
        cmd = [qemu, "-M", "virt", "-m", "512", "-smp", "1", "-nographic", "-monitor", "none", "-nic", "none"]
        if arm:
            cmd += ["-cpu", "cortex-a53"]
        else:
            bios = images / "fw_jump.bin"
            artifacts.append(bios)
            cmd += ["-bios", str(bios)]
        cmd += ["-kernel", str(kernel), "-append", "rootwait root=/dev/vda ro init=/zarc-check console=" + ("ttyAMA0" if arm else "ttyS0") + " zarc_profile=" + profile,
                "-drive", "file=" + str(disk) + ",if=none,format=raw,id=root,readonly=on",
                "-device", ("virtio-blk-pci" if arm else "virtio-blk-device") + ",drive=root"]
        configuration = {"defconfig": target, "overlay": str(guest)}
    identities = {str(p.relative_to(out)): digest(p) for p in artifacts}
    ticks = capture(cmd, out / "uart.log", profile)
    if identities != {str(p.relative_to(out)): digest(p) for p in artifacts}:
        raise RuntimeError("artifact changed during execution")
    report = {"profile": profile, "scope": "native virtual reference fixture only", "upstream_commit": PINS[profile], "configuration": configuration, "command": cmd, "qemu_version": version, "qemu_sha256": digest(Path(qemu)), "artifacts": identities, "uart_sha256": digest(out / "uart.log"), "health_ticks": ticks, "result": "PASS scoped"}
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=PINS)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("qemu", type=Path)
    args = parser.parse_args()
    execute(args.profile, args.source.resolve(strict=True), args.output.resolve(), args.qemu.resolve(strict=True))
