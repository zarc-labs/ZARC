#!/usr/bin/env python3
"""Exercise ZARC Linux ELF targets natively or through QEMU user emulation."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from topology_communication import CORE, HEADER, SHIM, WIRE, digest, read_json, require, service_header, topology


def run(source, topology_file, pin, output, compiler, emulator=None):
    source = Path(source).resolve(strict=True)
    output = Path(output).resolve()
    require(not output.exists() and output.parent.is_dir() and source != output
            and source not in output.parents, "New output outside source required")
    commit = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    require(not subprocess.check_output(["git", "-C", str(source), "status", "--porcelain",
                                         "--", CORE, HEADER], text=True), "Clean core required")
    raw, plan = read_json(topology_file)
    require(hashlib.sha256(raw).hexdigest() == pin, "Topology digest mismatch")
    enabled, local, routes = topology(plan, commit)
    cc = shutil.which(compiler)
    emulator_path = shutil.which(emulator) if emulator else None
    require(cc and (not emulator or emulator_path), "Compiler or emulator unavailable")
    output.mkdir()
    images, executables = [], {}
    for index, name in enumerate(enabled):
        directory = output / ("ecu-%02d" % index)
        directory.mkdir()
        (directory / "topology_services.h").write_text(service_header(local[name]), encoding="ascii")
        exe = directory / "zarc-linux"
        with (directory / "compile.log").open("wb") as log:
            subprocess.run([cc, "-static", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-I", str(directory), "-I", str(source / "src/runtime/core/include"),
                            str(source / CORE), str(SHIM), str(SHIM.with_name("linux_target.c")),
                            "-o", str(exe)], stdout=log, stderr=subprocess.STDOUT,
                           check=True, timeout=120)
        executables[name] = exe
        images.append({"ecu": name, "image": str(exe.relative_to(output)), "sha256": digest(exe)})
    def invoke(name, operation, value):
        command = ([emulator_path] if emulator_path else []) + [str(executables[name]), operation, value]
        return subprocess.check_output(command, text=True, timeout=15).strip()
    records = []
    for sequence, ((src, dst), path) in enumerate(sorted(routes.items()), 1):
        wire = invoke(src, "encode", str(sequence))
        require(len(wire) == WIRE * 2 and all(c in "0123456789abcdef" for c in wire), "Invalid wire")
        for hop in path:
            require(invoke(hop, "admit", wire) == "ACCEPTED", "ZARC admission failed")
        records.append({"sequence": sequence, "source": src, "destination": dst,
                        "path": path, "wire_hex": wire})
    require(subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"],
                                    text=True).strip() == commit, "Revision changed")
    report = {"schema": "zarc.linux-target/1", "source_commit": commit,
              "topology_sha256": pin, "scope": "QEMU_USER_LINUX_ELF" if emulator else "LINUX_HOST_ELF",
              "compiler": compiler, "emulator": emulator, "images": images, "records": records,
              "result": "PASS_SCOPED", "transport": "PROCESS_ARGUMENTS",
              "runtime_state": "FRESH_PER_OPERATION", "physical_hardware": "NOT RUN",
              "acceptance": "NOT RUN"}
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--topology", required=True, type=Path)
    parser.add_argument("--topology-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--compiler", default="cc")
    parser.add_argument("--emulator", help="QEMU user executable, e.g. qemu-aarch64")
    args = parser.parse_args()
    try:
        report = run(args.source, args.topology, args.topology_sha256, args.output, args.compiler, args.emulator)
        print(json.dumps({"result": report["result"], "routes": len(report["records"]), "scope": report["scope"]}))
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, "Linux target verification failed: " + str(error) + "\n")


if __name__ == "__main__":
    main()
