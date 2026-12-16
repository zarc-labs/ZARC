"""Run the portable native logical fixture on an explicitly selected QEMU target."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import re
from queue import Empty, Queue
import subprocess
import sys
from threading import Thread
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


def run(binary, elf, out, board=BOARDS[0], *, qmp_socket=None):
    argv = command(binary, elf, board)
    if qmp_socket is not None:
        import os
        import stat
        endpoint = Path(qmp_socket)
        if (os.name != 'posix' or not endpoint.is_absolute() or endpoint.exists()
                or endpoint.is_symlink() or ',' in str(endpoint)
                or endpoint.parent.stat().st_uid != os.getuid()
                or stat.S_IMODE(endpoint.parent.stat().st_mode) != 0o700
                or Path(binary).suffix.lower() == '.py'):
            raise ValueError('private native QMP endpoint required')
        # A controlled run starts stopped so an explicit resume can be observed.
        argv.extend(('-S', '-qmp', f'unix:{endpoint},server=on,wait=off'))
    # Allow a Python fixture executable for portable host-side subprocess tests.
    # Real QEMU binaries continue to receive the native argument vector unchanged.
    if Path(binary).suffix.lower() == ".py":
        argv.insert(0, sys.executable)
    expected = [f"ZARC-QEMU {v} {i} {b} {d if b else 0}"
                for v, d in enumerate((50, 25)) for i, b in enumerate((0, 1, 0))]
    observed = []
    stack = False
    total = 0
    deadline = time.monotonic() + 30
    with out.open("wb") as log, subprocess.Popen(argv, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL) as proc:
        chunks = Queue(maxsize=2)

        def pump_stdout():
            try:
                while True:
                    chunk = proc.stdout.read1(4096)
                    if not chunk:
                        break
                    chunks.put(chunk)
            except Exception as error:
                chunks.put(error)
            finally:
                chunks.put(None)

        reader = Thread(target=pump_stdout, daemon=True)
        reader.start()
        try:
            pending = b""
            while time.monotonic() < deadline:
                try:
                    data = chunks.get(timeout=min(.25, max(0, deadline - time.monotonic())))
                except Empty:
                    if proc.poll() is not None and not reader.is_alive():
                        break
                    continue
                if data is None:
                    break
                if isinstance(data, BaseException):
                    raise data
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
            # Drain bounded queued output while the reader observes EOF. This
            # also prevents a full queue from stranding the reader on failures.
            while reader.is_alive():
                try:
                    chunks.get(timeout=.05)
                except Empty:
                    pass
            reader.join()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("elf", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--board", choices=BOARDS, default=BOARDS[0])
    p.add_argument("--qmp-socket", type=Path)
    a = p.parse_args()
    run(a.binary, a.elf, a.out, a.board, qmp_socket=a.qmp_socket)
