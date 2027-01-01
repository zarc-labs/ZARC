"""Candidate Genesis whole-lab software replacement and rollback supervisor.

Runs actual, separately pinned virtual image sets. This is not an OTA protocol,
in-place flash update, independent safety decision or physical deployment.
Requires the Genesis native session and capture reader implementation PRs.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

from .genesis_capture import MAX_CAPTURE, inspect


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def manifest_pin(directory, expected):
    path = directory / "images.sha256"
    need(path.is_file() and not path.is_symlink() and path.stat().st_size <= 4096,
         "bounded image manifest required")
    need(re.fullmatch(r"[a-f0-9]{64}", expected)
         and hashlib.sha256(path.read_bytes()).hexdigest() == expected,
         "image inventory identity mismatch")
    pins = {}
    for line in path.read_text(encoding="ascii").splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  ([a-z0-9./_-]+)", line)
        need(match is not None, "invalid image inventory entry")
        sha, name = match.groups()
        need(name not in pins, f"images.sha256 name {name}: duplicate inventory entry; expected each image name once in the manifest")
        pins[name] = sha
    need(bool(pins), "images.sha256 manifest: empty image inventory; expected at least one 64-hex sha256 and name pair")
    return pins


def read_observation(path):
    if not path.is_file() or path.is_symlink():
        return None
    with path.open("rb") as stream:
        raw = stream.read(MAX_CAPTURE+1)
    need(len(raw) <= MAX_CAPTURE, f"observation file read {len(raw)} bytes: capture exceeded bound; expected at most {MAX_CAPTURE} bytes")
    # Ignore the last concurrently incomplete write; never invent a round.
    if not raw.endswith(b"\n"):
        raw = raw[:raw.rfind(b"\n")+1]
    if b"ZARC-GENESIS-HPC READY zones=5" not in raw:
        return None
    return inspect(raw, hashlib.sha256(raw).hexdigest())


def healthy(report):
    if not report or len(report["rounds"]) < 2:
        return False
    return all(round_["all_zones_observed"] and all(
        zone["quality"] == "valid" and zone["led"] and zone["led"]["acknowledged"]
        for zone in round_["zones"]) for round_ in report["rounds"][-2:])


def run_slot(args, name, source, artifacts, output):
    target = output / name
    # The supervisor itself is the current implementation; source identities are
    # independently checked by the launcher against the selected image inventory.
    session = args.session_script
    command = [sys.executable, str(session), "--source", str(source),
               "--artifacts", str(artifacts), "--output", str(target),
               "--renode", str(args.renode), "--renode-sha256", args.renode_sha256,
               "--qemu", str(args.qemu), "--qemu-sha256", args.qemu_sha256,
               "--bridge", args.bridge, "--renode-tap", args.renode_tap,
               "--qemu-tap", args.qemu_tap, "--duration", str(args.timeout)]
    process = None
    observed = None
    failure = None
    with (output / (name+"-supervisor.log")).open("xb") as log:
        try:
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=log,
                                       stderr=subprocess.STDOUT, start_new_session=True)
            process.stdin.write(b'{"action":"run-renode"}\n')
            process.stdin.flush()
            until = time.monotonic() + args.timeout
            while time.monotonic() < until and process.poll() is None:
                try:
                    observed = read_observation(target/"hpc-uart.log")
                except ValueError as error:
                    failure = "capture refused: " + str(error)
                    break
                if healthy(observed):
                    break
                time.sleep(.25)
            if not healthy(observed) and failure is None:
                failure = "two consecutive fully acknowledged rounds not observed"
        except (OSError, ValueError) as error:
            failure = str(error)
        finally:
            if process is not None:
                if process.poll() is None:
                    try:
                        process.stdin.write(b'{"action":"stop"}\n')
                        process.stdin.flush()
                    except OSError:
                        pass
                    try:
                        process.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        # The session's SIGTERM handler cleans up both simulator groups.
                        process.terminate()
                        process.wait(timeout=20)
                process.stdin.close()
                if process.returncode != 0:
                    failure = failure or f"session exit {process.returncode}"
    capture = target/"hpc-uart.log"
    return {
        "slot": name, "source": str(source), "artifacts": str(artifacts),
        "status": "HEALTH_OBSERVED" if failure is None else "FAILED_OR_INCOMPLETE",
        "failure": failure, "health_observation": observed,
        "final_capture_sha256": hashlib.sha256(capture.read_bytes()).hexdigest()
        if capture.is_file() and capture.stat().st_size <= MAX_CAPTURE else None,
    }


def main():
    parser = argparse.ArgumentParser(prog=__name__, description=__doc__)
    for name in ("baseline-source","baseline-artifacts","candidate-source","candidate-artifacts",
                 "output","session-script","renode","qemu"):
        parser.add_argument("--"+name, type=Path, required=True)
    for name in ("baseline-manifest-sha256","candidate-manifest-sha256","session-script-sha256",
                 "renode-sha256","qemu-sha256","bridge","renode-tap","qemu-tap"):
        parser.add_argument("--"+name,required=True)
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()
    try:
        need(15 <= args.timeout <= 3600, f"--timeout {args.timeout}: invalid session timeout; expected an int in 15..3600 seconds")
        need(args.output.is_absolute() and not args.output.exists() and args.output.parent.is_dir(),
             "new absolute output required")
        need(args.session_script.is_absolute() and args.session_script.is_file()
             and not args.session_script.is_symlink()
             and args.session_script.stat().st_size <= 128*1024
             and hashlib.sha256(args.session_script.read_bytes()).hexdigest()==args.session_script_sha256,
             "operator-pinned session implementation required")
        baseline = manifest_pin(args.baseline_artifacts,args.baseline_manifest_sha256)
        candidate = manifest_pin(args.candidate_artifacts,args.candidate_manifest_sha256)
        need(set(baseline) == set(candidate) and any(baseline[name] != candidate[name] for name in baseline),
             "candidate must change at least one actual image digest")
        args.output.mkdir(mode=0o700)
        slots=[run_slot(args,"baseline",args.baseline_source,args.baseline_artifacts,args.output)]
        if slots[-1]["status"] != "HEALTH_OBSERVED":
            state="BASELINE_NOT_HEALTHY"
        else:
            slots.append(run_slot(args,"candidate",args.candidate_source,args.candidate_artifacts,args.output))
            if slots[-1]["status"]=="HEALTH_OBSERVED":
                state="CANDIDATE_HEALTH_OBSERVED"
            else:
                slots.append(run_slot(args,"rollback",args.baseline_source,args.baseline_artifacts,args.output))
                state="BASELINE_HEALTH_RESTORED" if slots[-1]["status"]=="HEALTH_OBSERVED" else "ROLLBACK_NOT_ESTABLISHED"
        result={"schema":"zarc.genesis-virtual-replacement/1","state":state,"slots":slots,
                "baseline_manifest_sha256":args.baseline_manifest_sha256,
                "candidate_manifest_sha256":args.candidate_manifest_sha256,
                "scope":"STOP_AND_RESTART_WHOLE_VIRTUAL_LAB_IMAGE_SET",
                "acceptance":"NOT RUN"}
        (args.output/"replacement-result.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
        print(json.dumps(result,sort_keys=True))
        return 0 if state in ("CANDIDATE_HEALTH_OBSERVED","BASELINE_HEALTH_RESTORED") else 2
    except (ValueError,OSError,subprocess.SubprocessError) as error:
        print("Genesis virtual replacement refused or incomplete: "+str(error),file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
