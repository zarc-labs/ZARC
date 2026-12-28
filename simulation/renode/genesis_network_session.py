"""Operate the Genesis virtual GPIO bench using real Renode and QEMU processes.

Only trusted pinned tools on an operator-provisioned isolated Linux network are
admitted. Commands are fixed, virtual-only monitor dispatches, not a proof of
device actuation. Central guest and Renode time are not synchronized here.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import signal
import subprocess
import sys
import time

from genesis_network_launch import ROLES, digest, generate, monitor_path, need


def pinned_executable(path, sha):
    need(path.is_absolute() and re.fullmatch(r"[a-f0-9]{64}", sha),
         "absolute executable and separate SHA-256 required")
    need(digest(path) == sha and os.access(path, os.X_OK), "executable pin mismatch")
    return str(path)


def network_preflight(bridge, renode_tap, qemu_tap):
    """Refuse an ordinary host network. This does not provision interfaces."""
    need(sys.platform == "linux", "isolated Linux runner required")
    need(len({bridge, renode_tap, qemu_tap}) == 3 and
         all(re.fullmatch(r"[a-zA-Z0-9_-]{1,15}", item)
             for item in (bridge, renode_tap, qemu_tap)), "invalid isolated interface names")
    need(os.stat("/proc/self/ns/net").st_ino != os.stat("/proc/1/ns/net").st_ino,
         "separate network namespace required")
    def ip(*args):
        return json.loads(subprocess.check_output(["ip", "-j", *args], timeout=5))
    links = {item["ifname"]: item for item in ip("link", "show")}
    need(set(links) == {"lo", bridge, renode_tap, qemu_tap},
         "unexpected interface in virtual namespace")
    need(all(links[name].get("master") == bridge for name in (renode_tap, qemu_tap)),
         "both TAPs must be attached to the designated bridge")
    need(not ip("route", "show", "default") and not ip("-6", "route", "show", "default"),
         "default route forbidden in virtual namespace")


def stop(process):
    if process is None or process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=5)
    except ProcessLookupError:
        process.wait(timeout=5)


def emit(record):
    print(json.dumps(record, sort_keys=True, allow_nan=False), flush=True)


def run(args):
    renode = pinned_executable(args.renode, args.renode_sha256)
    qemu = pinned_executable(args.qemu, args.qemu_sha256)
    network_preflight(args.bridge, args.renode_tap, args.qemu_tap)
    generate(args.source, args.artifacts, args.output, args.renode_tap, args.qemu_tap)
    launch = args.output.resolve()
    script = monitor_path(launch / "genesis.resc")
    qemu_argv = json.loads((launch / "qemu-argv.json").read_text())
    qemu_argv[0] = qemu
    proc_hpc = proc_renode = None
    with (launch / "hpc-uart.log").open("xb") as hpc_log, (launch / "renode-monitor.log").open("xb") as renode_log:
        try:
            proc_hpc = subprocess.Popen(qemu_argv, cwd=launch, stdin=subprocess.DEVNULL,
                                        stdout=hpc_log, stderr=subprocess.STDOUT, start_new_session=True)
            proc_renode = subprocess.Popen([renode, "--disable-xwt", "--plain", "--console"],
                                           cwd=launch, stdin=subprocess.PIPE, stdout=renode_log,
                                           stderr=subprocess.STDOUT, start_new_session=True)
            def dispatch(command):
                need(proc_renode.poll() is None and proc_renode.stdin is not None,
                     "Renode monitor unavailable")
                proc_renode.stdin.write((command+"\n").encode("ascii"))
                proc_renode.stdin.flush()
            dispatch("include " + script)
            emit({"state":"PROCESSES_STARTED","scope":"HOST_PROCESS_LIVENESS_ONLY",
                  "commands":["run-renode","pause-renode","set-button","status","stop"],
                  "acceptance":"NOT RUN"})
            deadline=time.monotonic()+args.duration
            with selectors.DefaultSelector() as selector:
                selector.register(sys.stdin.fileno(), selectors.EVENT_READ)
                pending = b""
                eof = False
                while time.monotonic()<deadline:
                    if proc_hpc.poll() is not None or proc_renode.poll() is not None:
                        raise ValueError("virtual process exited unexpectedly")
                    if b"\n" not in pending and not eof:
                        if not selector.select(timeout=min(1,max(.01,deadline-time.monotonic()))):
                            continue
                        chunk = os.read(sys.stdin.fileno(), 4096)
                        eof = not chunk
                        pending += chunk
                    if b"\n" in pending:
                        raw, pending = pending.split(b"\n", 1)
                        raw += b"\n"
                    elif len(pending) > 4096 or (eof and pending):
                        raise ValueError("unterminated or oversized command")
                    elif eof:
                        break
                    else:
                        continue
                    try:
                        need(len(raw)<=4096 and raw.endswith(b"\n"), "bounded JSON line required")
                        def unique(pairs):
                            result={}
                            for key,value in pairs:
                                need(key not in result, "duplicate command key")
                                result[key]=value
                            return result
                        command=json.loads(raw,object_pairs_hook=unique)
                        need(type(command) is dict and type(command.get("action")) is str,
                             "invalid command")
                        action=command["action"]
                        if action=="set-button":
                            need(set(command)=={"action","zone","pressed"} and command["zone"] in ROLES
                                 and type(command["pressed"]) is bool, "invalid virtual button request")
                            dispatch('mach set "'+command["zone"]+'"')
                            dispatch("sysbus.gpioPortC.button "+("Press" if command["pressed"] else "Release"))
                        else:
                            need(set(command)=={"action"}, "unexpected command fields")
                            if action=="stop": break
                            if action=="run-renode": dispatch("start")
                            elif action=="pause-renode": dispatch("pause")
                            elif action=="status":
                                emit({"state":"PROCESS_STATUS","renode_alive":proc_renode.poll() is None,
                                      "hpc_alive":proc_hpc.poll() is None,"health":"NOT_OBSERVED"})
                                continue
                            else: raise ValueError("unsupported operation")
                        emit({"action":action,"state":"DISPATCHED_NOT_OBSERVED",
                              "scope":"RENODE_MONITOR","acceptance":"NOT RUN"})
                    except (ValueError,TypeError,KeyError,UnicodeError) as error:
                        emit({"state":"REFUSED","reason":str(error)[:200]})
        finally:
            stop(proc_renode)
            stop(proc_hpc)
    record={"state":"STOPPED","acceptance":"NOT RUN",
            "hpc_capture_sha256":digest(launch/"hpc-uart.log"),
            "renode_monitor_sha256":digest(launch/"renode-monitor.log"),
            "zone_uart_sha256":{role: digest(launch/(role+".uart"))
                                 if (launch/(role+".uart")).is_file() else None for role in ROLES},
            "renode_sha256":args.renode_sha256,"qemu_sha256":args.qemu_sha256}
    (launch/"session-result.json").write_text(json.dumps(record,sort_keys=True,indent=2)+"\n")
    emit(record)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("source","artifacts","output","renode","qemu"):
        parser.add_argument("--"+name,type=Path,required=True)
    for name in ("renode-sha256","qemu-sha256","bridge","renode-tap","qemu-tap"):
        parser.add_argument("--"+name,required=True)
    parser.add_argument("--duration",type=int,default=300)
    args=parser.parse_args()
    def interrupted(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, interrupted)
    try:
        need(1<=args.duration<=3600,"session duration outside bound")
        run(args)
    except KeyboardInterrupt:
        return 130
    except (ValueError,OSError,subprocess.SubprocessError) as error:
        print("Genesis session refused or failed: "+str(error),file=sys.stderr)
        return 2
    return 0


if __name__=="__main__":
    raise SystemExit(main())
