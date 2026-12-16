# SPDX-License-Identifier: Apache-2.0
"""Drive actual isolated native role sessions through the emulator UART.

The common grant is a logical observation boundary, not synchronized CPU clocks.
No physical device or network socket is opened. Do not use on a vehicle.
"""
import argparse
from contextlib import ExitStack
import importlib.util
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import time


def _load_local(name):
    """Import a module that sits next to this file, resolved by absolute path.

    A bare ``from run import ...`` resolves through sys.path and sys.modules,
    so under a repository-wide pytest collection it can pick up a different
    simulation directory's module with the same basename (for example
    simulation/hardware-validation/run.py, which defines no PROFILES).
    Deriving the path from __file__ keeps the import deterministic whether
    this file is run as a script, imported by a test, or collected from the
    repository root. See issue #1368.
    """
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_target_boot_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load_local("run")
aggregate = _load_local("aggregate")
PROFILES, ZEPHYR, capture, digest, verify_identity = (
    run.PROFILES, run.ZEPHYR, run.capture, run.digest, run.verify_identity)
probe = aggregate.probe

LIMIT = 16 * 1024 * 1024
STATUS = re.compile(r"ZARC-VHL STATUS role=(body|power|safety) seq=(\d+) mode=([012]) request=([01]) eligible=([01]) accepted=([01])")
METRIC = re.compile(r"ZARC-VHL METRIC role=(body|power|safety) seq=(\d+) uptime_ms=(\d+) elapsed_cycles=(\d+) stack_free=(\d+)")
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
    (10, 12000, 1, 0, 0, 1, 0, 1),
    (11, 12000, 1, 1, 0, 1, 1, 1),
    (12, 12000, 1, 1, 0, 0, 0, 1),
    (13, 12000, 1, 0, 0, 1, 0, 1),
    (14, 12000, 1, 1, 0, 1, 1, 1),
)


def expected(role, row):
    seq, _, _, request, _, mode, eligible, accepted = row
    if role == "safety":
        eligible = 0
        # The safety observer never publishes HOLD (mode 0) and never
        # publishes eligibility: it reports DEGRADED (mode 2) whenever it has
        # no usable observation, including the stale sample it latched.
        if not mode:
            mode = 2
    if not accepted:
        # A refused sample is still an observation: role_service.c publishes
        # the request it carried and withholds eligibility rather than
        # defaulting the field to zero.
        eligible = 0
    return (role, seq, mode, request, eligible, accepted)


def parse_status(line):
    match = STATUS.fullmatch(line)
    if not match:
        raise ValueError("invalid native status record")
    return (match[1], *(int(x) for x in match.groups()[1:]))


def parse_metric(line,role,sequence,previous_uptime):
    match=METRIC.fullmatch(line)
    if not match or match[1]!=role or int(match[2])!=sequence:
        raise ValueError("invalid native resource observation")
    uptime,cycles,stack=map(int,match.groups()[2:])
    if not 0<=uptime<=2**32-1 or not 0<=cycles<=2**32-1 or not 0<stack<=2**32-1:
        raise ValueError("resource observation outside retained range")
    if previous_uptime is not None and uptime<previous_uptime:
        raise ValueError("guest uptime regressed")
    return {"role":role,"sequence":sequence,"uptime_ms":uptime,
            "elapsed_cycles":cycles,"stack_free_bytes":stack,
            "scope":"GUEST_OBSERVATION_ONLY"}


class NativeSession:
    def __init__(self, command, cwd, log):
        self.log = log
        self.buffer = b""
        self.total = 0
        self.last_uptime = None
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

    def read_metric(self, role, sequence):
        record = parse_metric(self.read_record(),role,sequence,self.last_uptime)
        self.last_uptime = record["uptime_ms"]
        return record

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
            metrics = {}
            for role, session in sessions.items():
                actual = parse_status(session.read_record())
                if actual != expected(role, row):
                    raise ValueError(f"{role}: unexpected observation at logical grant {tick}: {actual}")
                observations[role] = list(actual)
                metrics[role] = session.read_metric(role,actual[1])
            record={"logical_grant":tick,"stimulus":line,"observations":observations,"metrics":metrics}
            if row[0]==11:
                # Do not supply an invalid synthetic sample: await actual
                # expiry in each running target's own kernel clock.
                timeouts={}
                for role,session in sessions.items():
                    event=session.read_record(timeout=30)
                    if event!=f"ZARC-VHL TIMEOUT role={role} seq=11":
                        raise ValueError(f"{role}: native timeout not observed")
                    timeouts[role]=event
                record["native_timeouts"]=timeouts
            records.append(record)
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
    if subprocess.check_output(["git","-C",str(workspace/"zephyr"),"rev-parse","HEAD"],text=True).strip()!=ZEPHYR:
        raise SystemExit("incorrect Zephyr revision")
    os.environ["ZEPHYR_SDK_INSTALL_DIR"] = str(sdk)
    os.environ["ZEPHYR_BASE"] = str(workspace / "zephyr")
    try:
        report = campaign(targets, workspace, sdk, out, args.commit)
        code = 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        report = {"result":"FAIL","source_commit":args.commit,"error":str(error),"full_virtual_acceptance":"BLOCKED"}
        # The retained report carries the reason; the console has to carry it
        # too, or a failing gate leaves no trace in a CI or container log.
        print(f"native session failed: {error}", file=sys.stderr)
        code = 1
    out.mkdir(parents=True,exist_ok=True)
    with (out / "session.json").open("x",encoding="utf-8") as stream:
        json.dump(report,stream,indent=2)
        stream.write("\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
