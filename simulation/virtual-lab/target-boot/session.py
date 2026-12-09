# SPDX-License-Identifier: MIT
"""Drive actual isolated native role sessions through the emulator UART.

The common grant is a logical observation boundary, not synchronized CPU clocks.
No physical device or network socket is opened. Do not use on a vehicle.
"""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import time

from run import PROFILES, capture, digest, verify_identity
from aggregate import probe

LIMIT = 16 * 1024 * 1024
STATUS = re.compile(r"ZARC-VHL STATUS role=(body|power|safety) seq=(\d+) mode=([012]) request=([01]) eligible=([01]) accepted=([01])")
# Explicit independent expected outcomes, not calculated by the target service.
SCENARIO = (
    (1, 12000, 1, 1, 0, 0, 0, 1),
    (2, 12000, 1, 0, 0, 1, 0, 1),
    (3, 12000, 1, 1, 0, 1, 1, 1),
    (4, 9000, 1, 1, 0, 0, 0, 1),
    (5, 12000, 1, 1, 0, 0, 0, 1),
    (6, 12000, 1, 0, 0, 1, 0, 1),
    (7, 12000, 1, 1, 0, 1, 1, 1),
    (8, 12000, 1, 1, 1, 0, 0, 1),
    (8, 12000, 1, 1, 0, 0, 0, 0),
    (9, 12000, 1, 1, 0, 0, 0, 1),
)


def expected(role, row):
    seq, _, _, request, _, mode, eligible, accepted = row
    if role == "safety":
        eligible = 0
        # The stale input branch returns HOLD for every role.
        if not mode and accepted:
            mode = 2
    if not accepted:
        request = 0
    return (role, seq, mode, request, eligible, accepted)


def parse_status(line):
    match = STATUS.fullmatch(line)
    if not match:
        raise ValueError("invalid native status record")
    return (match[1], *(int(x) for x in match.groups()[1:]))


class NativeSession:
    def __init__(self, command, cwd, log):
        self.log = log
        self.buffer = b""
        self.total = 0
        self.process = subprocess.Popen(command, cwd=cwd, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        start_new_session=True, bufsize=0)

    def close(self):
        try:
            os.killpg(self.process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(self.process.pid, signal.SIGKILL)
            self.process.wait()
        self.process.stdin.close()
        self.process.stdout.close()

    def send(self, line):
        self.process.stdin.write(line.encode("ascii") + b"\n")
        self.process.stdin.flush()

    def read_record(self, timeout=20):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            if b"\n" in self.buffer:
                raw, self.buffer = self.buffer.split(b"\n", 1)
                line = raw.decode("ascii", errors="replace").strip()
                if line.startswith("ZARC-VHL "):
                    if "FAIL" in line or "REJECT" in line:
                        raise ValueError(line)
                    return line
                continue
            if len(self.buffer) > 65536:
                raise ValueError("oversized UART line")
            readable, _, _ = select.select([self.process.stdout], [], [], max(0, until-time.monotonic()))
            if not readable:
                break
            block = os.read(self.process.stdout.fileno(), 4096)
            if not block:
                raise ValueError("native session terminated before record")
            self.total += len(block)
            if self.total > LIMIT:
                raise ValueError("UART evidence exceeds bound")
            self.log.write(block)
            self.log.flush()
            self.buffer += block
        raise TimeoutError("native UART record timeout")


def command_for(role, root, sdk):
    _, _, executable, machine = PROFILES[role]
    build = root / "build"
    candidates = sorted({p.resolve() for p in sdk.rglob(executable)
                         if p.is_file() and os.access(p, os.X_OK)})
    if len(candidates) != 1 or not candidates[0].is_relative_to(sdk):
        raise ValueError("exact SDK emulator unavailable")
    qemu = candidates[0]
    retained = json.loads((root / "result.json").read_text())
    if digest(qemu) != retained["qemu_sha256"]:
        raise ValueError("emulator identity differs from retained boot")
    if machine:
        return [str(qemu), "-M", machine, "-nographic", "-monitor", "none",
                "-nic", "none", "-kernel", str(build / "zephyr/zephyr.elf")]
    # Use the pinned upstream Xilinx run target, not a generic CPU substitute.
    return ["west", "build", "-d", str(build), "-t", "run"]


def campaign(targets, workspace, sdk, out, commit):
    out.mkdir(parents=True)
    records = []
    hashes = {}
    sessions = {}
    with ExitStack() as stack:
        for role in PROFILES:
            root = targets / role
            probe(root, role, commit)
            hashes[role] = capture(root / "build/zephyr")
            log = stack.enter_context((out / (role + ".uart")).open("xb"))
            session = NativeSession(command_for(role, root, sdk), workspace, log)
            stack.callback(session.close)
            sessions[role] = session
        for role, session in sessions.items():
            if session.read_record() != f"ZARC-VHL BOOT PASS role={role} codec=1 runtime=1 timer=1":
                raise ValueError("unexpected boot record")
            if session.read_record() != f"ZARC-VHL SESSION READY role={role}":
                raise ValueError("native session not ready")
        for tick, row in enumerate(SCENARIO, 1):
            line = "VHL SAMPLE " + " ".join(str(x) for x in row[:5])
            for session in sessions.values():
                session.send(line)
            observations = {}
            for role, session in sessions.items():
                actual = parse_status(session.read_record())
                if actual != expected(role, row):
                    raise ValueError(f"{role}: unexpected observation at logical grant {tick}: {actual}")
                observations[role] = list(actual)
            records.append({"logical_grant":tick, "stimulus":line, "observations":observations})
        for session in sessions.values():
            session.send("VHL STOP")
        for role, session in sessions.items():
            if session.read_record() != f"ZARC-VHL SESSION STOP role={role}":
                raise ValueError("native stop not observed")
    for role, before in hashes.items():
        verify_identity(before, targets / role / "build/zephyr")
    return {"schema":"zarc.vhl-native-role-session/1", "source_commit":commit,
            "result":"PASS_SCOPED", "grants":records, "artifacts":hashes,
            "uart_sha256":{role:digest(out / (role + ".uart")) for role in PROFILES},
            "clock":"LOGICAL_GRANT_ONLY", "full_virtual_acceptance":"BLOCKED",
            "physical_acceptance":"NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("targets", "workspace", "sdk", "out"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", args.commit):
        raise SystemExit("invalid commit")
    root = Path(__file__).resolve().parents[3]
    if subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip() != args.commit:
        raise SystemExit("checkout mismatch")
    if subprocess.check_output(["git","-C",str(root),"status","--porcelain","--untracked-files=no"],text=True).strip():
        raise SystemExit("tracked source modifications refused")
    targets, workspace, sdk, out = (p.resolve() for p in (args.targets,args.workspace,args.sdk,args.out))
    if out.exists():
        raise SystemExit("new evidence directory required")
    os.environ["ZEPHYR_SDK_INSTALL_DIR"] = str(sdk)
    os.environ["ZEPHYR_BASE"] = str(workspace / "zephyr")
    try:
        report = campaign(targets, workspace, sdk, out, args.commit)
        code = 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        report = {"result":"FAIL","source_commit":args.commit,"error":str(error),"full_virtual_acceptance":"BLOCKED"}
        code = 1
    out.mkdir(parents=True,exist_ok=True)
    with (out / "session.json").open("x",encoding="utf-8") as stream:
        json.dump(report,stream,indent=2)
        stream.write("\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
