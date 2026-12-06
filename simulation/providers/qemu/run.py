"""Run the portable native logical fixture on an explicitly selected QEMU target."""
# SPDX-License-Identifier: MIT
import argparse
import os
import re
import selectors
import subprocess
import time
from pathlib import Path

BOARDS = ("qemu_cortex_m3", "qemu_riscv32")
MAX_CAPTURE = 1024 * 1024
MAX_LINE = 65536
STACK = re.compile(r"ZARC-QEMU STACK (?:UNUSED [0-9]+|UNAVAILABLE -?[0-9]+)")


def command(binary, elf, board=BOARDS[0]):
    if board == "qemu_cortex_m3":
        target = ["-cpu", "cortex-m3", "-machine", "lm3s6965evb", "-vga", "none"]
    elif board == "qemu_riscv32":
        # Zephyr v4.2.0 uses the virt board; its riscv32 CPU label is not a QEMU CPU model.
        # QEMU v10.0.2 TYPE_RISCV_CPU_BASE32 is rv32.
        target = ["-cpu", "rv32", "-machine", "virt", "-bios", "none", "-m", "256"]
    else:
        raise ValueError("unsupported QEMU board")
    return [str(binary), *target, "-nographic", "-monitor", "none", "-serial", "stdio", "-kernel", str(elf)]


def run(binary, elf, out, board=BOARDS[0]):
    argv = command(binary, elf, board)
    expected = [f"ZARC-QEMU {v} {i} {b} {d if b else 0}"
                for v, d in enumerate((50, 25)) for i, b in enumerate((0, 1, 0))]
    observed = []
    stack = False
    total = 0
    deadline = time.monotonic() + 30
    with out.open("wb") as log, subprocess.Popen(argv, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                pending = b""
                while time.monotonic() < deadline:
                    if not selector.select(timeout=.25):
                        if proc.poll() is not None:
                            break
                        continue
                    data = os.read(proc.stdout.fileno(), 4096)
                    if not data:
                        break
                    total += len(data)
                    if total > MAX_CAPTURE:
                        raise ValueError("QEMU capture limit exceeded")
                    log.write(data)
                    pending += data
                    while b"\n" in pending:
                        raw, pending = pending.split(b"\n", 1)
                        if len(raw) > MAX_LINE:
                            raise ValueError("unbounded UART line")
                        line = raw.decode("utf-8", "replace").strip()
                        if line.startswith("ZARC-QEMU FAIL"):
                            raise ValueError("native QEMU fixture reported failure")
                        if line.startswith("ZARC-QEMU STACK"):
                            if stack or observed != expected or not STACK.fullmatch(line):
                                raise ValueError("invalid QEMU stack marker")
                            stack = True
                        elif line == "ZARC-QEMU DONE":
                            if observed != expected or not stack:
                                raise ValueError("logical oracle or stack marker mismatch")
                            return
                        elif line.startswith("ZARC-QEMU "):
                            if stack or len(observed) >= len(expected) or line != expected[len(observed)]:
                                raise ValueError("logical oracle mismatch")
                            observed.append(line)
                    if len(pending) > MAX_LINE:
                        raise ValueError("unbounded UART line")
            raise ValueError("native QEMU completion marker missing")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("elf", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--board", choices=BOARDS, default=BOARDS[0])
    a = p.parse_args()
    run(a.binary, a.elf, a.out, a.board)
