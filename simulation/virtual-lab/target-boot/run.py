#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build once and execute selected native ECU boot probes in isolated emulators.
Candidate evidence only: neither production board equivalence nor full ECU software.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import time

PROFILES = {
    "body": ("ECU-BODY-001", "qemu_cortex_m3", "qemu-system-arm", "lm3s6965evb"),
    "power": ("ECU-PWR-001", "mps2/an386", "qemu-system-arm", "mps2-an386"),
    "safety": ("ECU-SAF-001", "qemu_cortex_r5", "qemu-system-xilinx-aarch64", None),
}
ZEPHYR = "413b789deb391d3a37d06b463288a5fe765ee57e"
ARTIFACTS = ("zephyr.elf", "zephyr.map", ".config", "zephyr.dts")
# Roles whose emulated clock has to be corrected before a session can be
# driven against it. The R5 board declares a 5 MHz system timer that the
# pinned emulator does not clock at that rate, and the board runner adds
# icount; both make guest time run far ahead of host time. See
# r5-host-clock.conf.
EMULATION = {"safety": ("r5-host-clock.conf", "r5-host-clock.overlay")}


def digest(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size == 0:
        raise ValueError(f"missing regular nonempty artifact: {path}")
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def capture(directory):
    result = {name: digest(directory / name) for name in ARTIFACTS}
    for name in ("zephyr.bin", "zephyr.hex"):
        if (directory / name).exists():
            result[name] = digest(directory / name)
    return result


def verify_identity(before, directory):
    if capture(directory) != before:
        raise ValueError("firmware or configuration changed during execution")


def marker(role, raw):
    lines = raw.decode("utf-8", errors="replace").splitlines()
    expected = f"ZARC-VHL BOOT PASS role={role} codec=1 runtime=1 timer=1"
    records = [line.strip() for line in lines if "ZARC-VHL BOOT " in line]
    if records != [expected]:
        return False
    return True


def output(command, cwd):
    return subprocess.check_output(command, cwd=cwd, text=True, timeout=30).strip()


class BootVerdictError(ValueError):
    """Refusal of a boot run that carries the measured evidence with it.

    The image prints ``ZARC-VHL BOOT PASS`` and only then returns the result of
    ``vhl_console_session()`` (firmware/src/main.c), so a record in the UART log
    cannot on its own establish that the session ran to a clean stop. Every
    refusal therefore records which of the two verdict conditions failed, and the
    retained ``result.json`` carries that measurement on both outcomes.
    """

    def __init__(self, message, evidence):
        super().__init__(message)
        self.boot_evidence = evidence


def boot(command, cwd, log, role, timeout=90):
    """Return boot evidence, or refuse. A pass needs BOTH conditions:

    1. exactly one expected ``ZARC-VHL BOOT PASS`` record in the retained log;
    2. no exit status that the target produced itself other than zero.

    The two conditions are independent and neither may stand in for the other.
    A target that returns from ``main()`` non-zero after printing the banner is a
    failure even though the marker is present; a target that prints nothing is a
    failure however cleanly it stops.

    Condition 2 is attributed before the harness signals the process group: the
    retained session is expected to still be running when this probe stops it, and
    a status produced by our own ``SIGTERM`` is a harness action, not a verdict
    from the target. A status read before the signal is the target's own.
    """
    # No shell, no user-provided machine arguments; terminate the process group.
    evidence = {"boot_marker_observed": False, "boot_exit_producer": "NONE",
                "boot_exit_status": None}
    with log.open("xb") as stream:
        process = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL,
                                   stdout=stream, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            until = time.monotonic() + timeout
            while time.monotonic() < until:
                if log.stat().st_size > 16 * 1024 * 1024:
                    raise ValueError("native UART log exceeds bound")
                raw = log.read_bytes()
                if marker(role, raw):
                    # Allow late duplicate/failure records to appear.
                    time.sleep(0.5)
                    break
                if b"ZARC-VHL BOOT FAIL" in raw or process.poll() is not None:
                    break
                time.sleep(0.1)
        finally:
            # Read the status before signalling: non-zero here means the target
            # stopped itself, which is the only exit status the verdict owns.
            target_exit = process.poll()
            signalled = False
            try:
                os.killpg(process.pid, signal.SIGTERM)
                signalled = True
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            if target_exit is None and not signalled:
                # Gone between the poll and the signal, so we never stopped it:
                # that status belongs to the target, not to this harness.
                target_exit = process.returncode
    raw = log.read_bytes()
    bounded = log.stat().st_size <= 16 * 1024 * 1024
    evidence["boot_marker_observed"] = bool(bounded and marker(role, raw))
    if target_exit is None:
        evidence["boot_exit_producer"] = "HARNESS"
    else:
        evidence["boot_exit_producer"] = "TARGET"
        evidence["boot_exit_status"] = process.returncode
    failures = []
    if not evidence["boot_marker_observed"]:
        failures.append("expected unique native boot record not observed"
                        if bounded else "native UART log exceeds bound")
    if evidence["boot_exit_status"] not in (None, 0):
        failures.append(f"target exited with status {evidence['boot_exit_status']} "
                        "after the boot record")
    if failures:
        raise BootVerdictError("; ".join(failures), evidence)
    return evidence


def run_role(root, workspace, sdk, destination, role, commit):
    ecu, board, executable, machine = PROFILES[role]
    result = {"ecu": ecu, "role": role, "board": board, "source_commit": commit,
              "scope": "NATIVE_BOOT_PROBE", "acceptance": "NOT RUN", "status": "FAIL"}
    destination.mkdir()
    try:
        # Refuse mutable PATH fallbacks or ambiguously resolved emulators.
        candidates = sorted({p.resolve() for p in sdk.rglob(executable)
                             if p.is_file() and os.access(p, os.X_OK)})
        if len(candidates) != 1 or not candidates[0].is_relative_to(sdk):
            raise ValueError(f"exactly one SDK-provided {executable} required")
        qemu = candidates[0]
        compiler = sdk / "arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc"
        linker = sdk / "arm-zephyr-eabi/bin/arm-zephyr-eabi-ld"
        result.update(qemu_sha256=digest(qemu), qemu_version=output([str(qemu), "--version"], root),
                      compiler_sha256=digest(compiler.resolve()),
                      compiler_version=output([str(compiler), "--version"], root),
                      linker_sha256=digest(linker.resolve()),
                      linker_version=output([str(linker), "--version"], root))
        build = destination / "build"
        firmware = root / "simulation/virtual-lab/target-boot/firmware"
        command = ["west", "build", "-p", "always", "-b", board,
                   str(firmware),
                   "-d", str(build), "--", f"-DVHL_ROLE={role}",
                   f"-DQEMU_BIN_PATH={qemu.parent}", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON"]
        if role in EMULATION:
            fragment, overlay = EMULATION[role]
            command += [f"-DEXTRA_CONF_FILE={firmware / fragment}",
                        f"-DEXTRA_DTC_OVERLAY_FILE={firmware / overlay}"]
        result["build_command"] = command
        with (destination / "build.log").open("xb") as stream:
            subprocess.run(command, cwd=workspace, stdout=stream, stderr=subprocess.STDOUT,
                           check=True, timeout=600)
        artifacts = build / "zephyr"
        before = capture(artifacts)
        result["build_artifact_sha256"] = before
        # The direct M-profile command loads precisely the retained ELF.
        # R5 must use upstream Xilinx board runner rather than a substitute CPU.
        if machine:
            command = [str(qemu), "-M", machine, "-nographic", "-monitor", "none",
                       "-nic", "none", "-kernel", str(artifacts / "zephyr.elf")]
            result["load_contract"] = "DIRECT_ELF"
        else:
            command = ["west", "build", "-d", str(build), "-t", "run"]
            result["load_contract"] = "UPSTREAM_XILINX_RUNNER"
        result["boot_command"] = command
        result.update(boot(command, workspace, destination / "uart.log", role))
        verify_identity(before, artifacts)
        result["post_execution_artifact_sha256"] = capture(artifacts)
        result["uart_sha256"] = digest(destination / "uart.log")
        result["status"] = "PASS_SCOPED"
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        result["error"] = str(error)
        # Record which verdict condition failed even when the run is refused, so a
        # banner-only failure cannot be read back as an unexplained FAIL.
        result.update(getattr(error, "boot_evidence", {}))
    (destination / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def run_roles(root, workspace, sdk, destination, roles, commit, jobs):
    """Use isolated role directories; preserve deterministic evidence ordering."""
    if not 1 <= jobs <= len(PROFILES):
        raise ValueError("invalid parallel job count")
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = [pool.submit(run_role, root, workspace, sdk, destination / role, role, commit)
                   for role in roles]
        return [future.result() for future in futures]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--role", choices=tuple(PROFILES), action="append")
    parser.add_argument("--jobs", type=int, choices=range(1, len(PROFILES) + 1), default=1,
                        help="maximum parallel role builds and isolated boot probes")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    workspace, sdk, destination = (p.resolve() for p in (args.workspace, args.sdk, args.out))
    if output(["git", "rev-parse", "HEAD"], workspace / "zephyr") != ZEPHYR:
        raise SystemExit("Incorrect Zephyr revision")
    if output(["git", "status", "--porcelain", "--untracked-files=no"], root):
        raise SystemExit("Tracked source modifications refused")
    if output(["git", "status", "--porcelain", "--untracked-files=no"], workspace / "zephyr"):
        raise SystemExit("Modified Zephyr source refused")
    commit = output(["git", "rev-parse", "HEAD"], root)
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise SystemExit("Invalid source revision")
    os.environ["ZEPHYR_SDK_INSTALL_DIR"] = str(sdk)
    os.environ["ZEPHYR_BASE"] = str(workspace / "zephyr")
    roles = args.role or list(PROFILES)
    if len(set(roles)) != len(roles):
        raise SystemExit("Duplicate roles refused")
    destination.mkdir(parents=True)
    with (destination / "workspace.yml").open("xb") as stream:
        subprocess.run(["west", "manifest", "--freeze"], cwd=workspace,
                       stdout=stream, check=True, timeout=60)
    results = run_roles(root, workspace, sdk, destination, roles, commit, args.jobs)
    summary = {"schema": "zarc.vhl-target-boot/1", "source_commit": commit,
               "results": results, "full_scope_verdict": "BLOCKED",
               "physical_acceptance": "NOT RUN",
               "workspace_sha256": digest(destination / "workspace.yml")}
    (destination / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return 0 if all(r["status"] == "PASS_SCOPED" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
