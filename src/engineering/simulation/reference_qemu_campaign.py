"""Run the fixed reference vector fixture on three local QEMU machines.

Only locally built images and caller-pinned, provisioned emulator binaries
are admitted. No external devices, networks or arbitrary command strings.
"""
# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess

from .reference_target_campaign import build_targets, elf_identity
from .reference_topology import fingerprint

TARGETS = {"arm-m3": ("qemu-system-arm", "lm3s6965evb", 40),
           "arm-m4": ("qemu-system-arm", "mps2-an386", 40),
           "riscv32": ("qemu-system-riscv32", "virt", 243)}
MARKER = b"ZARC TARGET VECTOR MATCH 504\n"


def executable_digest(path):
    with Path(path).open("rb") as f:
        h = sha256()
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def command(target, executable, elf):
    if target not in TARGETS:
        raise ValueError("unsupported fixture target")
    argv = [str(executable), "-M", TARGETS[target][1], "-nodefaults",
            "-display", "none", "-monitor", "none", "-serial", "none",
            "-nic", "none", "-no-reboot", "-chardev", "stdio,id=semi",
            "-semihosting-config", "enable=on,target=native,chardev=semi"]
    if target == "riscv32":
        argv.extend(["-bios", "none", "-m", "32M"])
    return argv + ["-kernel", str(elf)]


def validate_result(returncode, stdout, stderr):
    if type(stdout) is not bytes or type(stderr) is not bytes or len(stderr) > 65536:
        raise ValueError("invalid emulator output")
    if returncode != 0 or stdout != MARKER:
        raise ValueError("target vector execution not demonstrated")
    return {"stdout_sha256": sha256(stdout).hexdigest(),
            "stderr_sha256": sha256(stderr).hexdigest(), "vectors_checked": 504}


def run_qemu_campaign(output, expected_emulator_sha256, timeout=30):
    """Compile and execute all fixed fixtures; fail if any tool or proof is missing."""
    if (type(expected_emulator_sha256) is not dict or set(expected_emulator_sha256) != set(TARGETS)
            or any(type(v) is not str or len(v) != 64 or any(c not in "0123456789abcdef" for c in v)
                   for v in expected_emulator_sha256.values())):
        raise ValueError("exact emulator digest inventory required")
    if type(timeout) is not int or not 1 <= timeout <= 120:
        raise ValueError("invalid execution timeout")
    output = Path(output).resolve()
    if output.exists():
        raise ValueError("output must be new")
    tools = {}
    for target, (name, _, _) in TARGETS.items():
        path = shutil.which(name)
        if path is None:
            raise RuntimeError(f"required emulator unavailable: {name}")
        path = Path(path).resolve()
        if executable_digest(path) != expected_emulator_sha256[target]:
            raise ValueError("emulator identity mismatch")
        tools[target] = path
    build = build_targets(output, qemu=True)
    executions = {}
    for target, (_, _, machine) in TARGETS.items():
        path = tools[target]
        elf = output / (target + ".elf")
        def check():
            if executable_digest(path) != expected_emulator_sha256[target]:
                raise ValueError("emulator changed during campaign")
            if elf_identity(elf.read_bytes(), machine) != build["record"]["targets"][target]:
                raise ValueError("target image changed during campaign")
        check()
        version = subprocess.check_output([str(path), "--version"], timeout=10).decode().splitlines()[0]
        check()
        proc = subprocess.run(command(target, path, elf), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        check()
        (output / (target + ".stdout")).write_bytes(proc.stdout)
        (output / (target + ".stderr")).write_bytes(proc.stderr)
        observed = validate_result(proc.returncode, proc.stdout, proc.stderr)
        executions[target] = {**observed, "emulator_version": version,
                              "emulator_sha256": expected_emulator_sha256[target],
                              "elf_sha256": build["record"]["targets"][target]["sha256"],
                              "result": "PASS"}
    record = {"schema": "zarc.reference-qemu-campaign/1", "build": build,
              "executions": executions, "target_execution": "COMPLETED",
              "scope": "FIXED_VECTOR_VERIFIER", "wire_execution": "NOT RUN",
              "physical_correlation": "NOT RUN", "acceptance": "NOT RUN", "conformance": "C0"}
    return {"record": record, "record_sha256": fingerprint(record)}


if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--arm-sha256", required=True)
    parser.add_argument("--riscv-sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(run_qemu_campaign(args.output, {"arm-m3": args.arm_sha256,
                                                    "arm-m4": args.arm_sha256,
                                                    "riscv32": args.riscv_sha256}), indent=2, sort_keys=True))
