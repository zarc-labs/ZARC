"""Generate per-ECU candidate images from a bounded editable topology.

External service readiness is deliberately unavailable until an actual transport
binding has been qualified. Building or staging an image is not deployment.
"""
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from . import portable_topology_build as portable
from .p01_live import publish
from .lockstep_native_campaign import canonical, check_source, hash_file, require, robot_pass, stop_group

BOARD = "nucleo_h743zi"
ZEPHYR = "413b789deb391d3a37d06b463288a5fe765ee57e"
SCOPE = "PER_ECU_CANDIDATE_COMPOSITION_WITHOUT_REMOTE_SERVICE_TRANSPORT"
ROBOT = "simulation/renode/distributed-composition.robot"
MODEL = "simulation/renode/nucleo_h743zi.repl"
CASE = "Generated ECU composition matches local expected result"


def plan(value, revision):
    # Existing independent graph admission checks identities, cycles and links.
    full = portable.plan(value, revision, service_limit=256)
    by_id = {s["id"]: s for s in value["services"]}
    nodes = []
    for index, node in enumerate(sorted(value["nodes"], key=lambda n: n["id"])):
        hosted = sorted((s for s in by_id.values() if s["ecu"] == node["id"]),
                        key=lambda s: s["id"])
        require(len(hosted) <= 8, "An individual ECU exceeds the portable runtime service limit")
        local = {s["id"]: i for i, s in enumerate(hosted)}
        entries, external = [], []
        for i, service in enumerate(hosted):
            remote = sorted(dep for dep in service["requires"] if dep not in local)
            for dep in remote:
                external.append({"consumer": service["id"], "provider": dep,
                                 "provider_ecu": by_id[dep]["ecu"], "state": "UNBOUND"})
            entries.append({"id": service["id"], "ecu": node["id"], "index": i,
                            "dependency_mask": sum(1 << local[dep] for dep in service["requires"] if dep in local),
                            "resource_mask": 1 << i, "mandatory": True,
                            "hardware_ready": node["enabled"] and not remote})
        nodes.append({"id": node["id"], "directory": "ecu-%03d" % index,
                      "enabled": node["enabled"], "services": entries, "external_dependencies": external,
                      "expected_start": ("EMPTY" if not entries else
                                         "READY" if all(s["hardware_ready"] for s in entries) else "UNAVAILABLE")})
    return {"schema": "zarc.distributed-topology-plan/1", "source_commit": revision,
            "architecture": full["architecture"], "kind": full["kind"], "nodes": nodes,
            "scope": SCOPE, "network_execution": "NOT RUN", "deployment": "NOT RUN",
            "physical_hardware": "NOT RUN", "acceptance": "NOT RUN"}


def generate(node, zephyr=False):
    if node["services"]:
        source = portable.generate(node).decode("ascii")
    else:
        source = '#include <stdio.h>\nint main(void) { puts("{\\"start\\":\\"EMPTY\\",\\"ready\\":false,\\"states\\":[],\\"stopped\\":[]}"); return 0; }\n'
    if zephyr:
        source = source.replace("#include <stdio.h>", "#include <zephyr/sys/printk.h>")
        source = source.replace("printf(", "printk(")
        source = source.replace('puts("]}");', 'printk("]}\\n");')
        source = source.replace('puts("{\\"start\\":\\"EMPTY\\",\\"ready\\":false,\\"states\\":[],\\"stopped\\":[]}");',
                                'printk("{\\"start\\":\\"EMPTY\\",\\"ready\\":false,\\"states\\":[],\\"stopped\\":[]}\\n");')
    return source.encode("ascii")


def validate_observation(node, actual):
    n = len(node["services"])
    ready = node["expected_start"] == "READY"
    require(actual == {"start": node["expected_start"], "ready": ready,
                       "states": [int(ready)] * n, "stopped": [0] * n},
            "ECU composition observation differs from plan")


def execute_renode(source, directory, actual, runner):
    """Observe generated target composition in the fixed board emulator."""
    expected = json.dumps({key: actual[key] for key in ("start", "ready", "states", "stopped")},
                          separators=(",", ":"), allow_nan=False)
    results = directory / "renode-results"
    results.mkdir()
    args = [str(runner), "--results-dir", str(results),
            "--variable", "ELF:" + str(directory / "target/zephyr/zephyr.elf"),
            "--variable", "BOARD:" + str(source / MODEL),
            "--variable", "EXPECTED:" + expected, str(source / ROBOT)]
    with (directory / "renode.log").open("xb") as log:
        process = subprocess.Popen(args, cwd=directory, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            require(process.wait(timeout=180) == 0, "Generated ECU emulator failed")
        finally:
            stop_group(process)
    report = directory / "robot_output.xml"
    require(report.is_file(), "Missing ECU Robot result")
    robot_pass(report, CASE)
    return ["renode.log", "robot_output.xml"]


def execute(source, revision, project, pin, output, *, zephyr_workspace=None, renode=False):
    source, output = Path(source).resolve(strict=True), Path(output).resolve()
    require(source != output and source not in output.parents and output not in source.parents
            and not output.exists() and output.parent.is_dir(), "New output outside source required")
    check_source(source, revision)
    raw, value = portable.read_pinned(Path(project), pin)
    selected = plan(value, revision)
    compiler = shutil.which("cc")
    require(compiler is not None, "Local C compiler unavailable")
    compiler = Path(compiler).resolve()
    compiler_pin = hash_file(compiler)
    inputs = {name: hash_file(source / name) for name in (portable.SOURCE, portable.HEADER)}
    require(type(renode) is bool and (not renode or zephyr_workspace is not None),
            "Renode execution requires a provisioned Zephyr build")
    runner = None
    tool_pins = {"host_cc": (compiler, compiler_pin)}
    if renode:
        command = shutil.which("renode-test")
        require(command is not None, "Provisioned renode-test required")
        runner = Path(command).resolve()
        emulator = shutil.which("renode")
        require(emulator is not None, "Provisioned Renode required")
        emulator = Path(emulator).resolve()
        tool_pins.update({"renode-test": (runner, hash_file(runner)), "renode": (emulator, hash_file(emulator))})
        inputs.update({name: hash_file(source / name) for name in (ROBOT, MODEL)})
    workspace = None
    if zephyr_workspace is not None:
        workspace = Path(zephyr_workspace).resolve(strict=True)
        check_source(workspace / "zephyr", ZEPHYR)
        west = shutil.which("west")
        require(west is not None, "Provisioned west required")
        west = Path(west).resolve()
        tool_pins["west"] = (west, hash_file(west))
    output.mkdir(mode=0o700)
    (output / "topology.json").write_bytes(raw)
    (output / "plan.json").write_bytes(canonical(selected) + b"\n")
    began = time.monotonic()
    evidence = []
    progress_path = output / "build-progress.json"
    sequence = 0

    def progress(phase, node=None):
        nonlocal sequence
        sequence += 1
        publish(progress_path, {
            "schema": "zarc.distributed-build-progress/1", "source_commit": revision,
            "topology_sha256": pin, "sequence": sequence,
            "mode": "PER_ECU_RENODE" if renode else "ZEPHYR_BUILD" if workspace is not None else "HOST_COMPOSITION",
            "total_nodes": len(selected["nodes"]), "phase": phase,
            "current_node": node["id"] if node is not None else None,
            "completed": [{"id": row["id"], "firmware": row["firmware"],
                           "start": row["observed"]["start"]} for row in evidence],
            "acceptance": "NOT RUN"})

    progress("PREPARING")
    for node in selected["nodes"]:
        require(time.monotonic() - began < 7200, "Campaign deadline exceeded")
        directory = output / node["directory"]
        directory.mkdir(mode=0o700)
        progress("GENERATING", node)
        generated = directory / "composition.c"
        generated.write_bytes(generate(node))
        binary = directory / "composition"
        subprocess.run([str(compiler), "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
                        "-I", str(source / "src/runtime/core/include"), str(source / portable.SOURCE),
                        str(generated), "-o", str(binary)], cwd=directory, stdin=subprocess.DEVNULL,
                       check=True, timeout=60)
        observed = subprocess.check_output([str(binary)], cwd=directory, stdin=subprocess.DEVNULL, timeout=10)
        require(len(observed) <= 4096, "ECU output exceeds bound")
        actual = json.loads(observed)
        validate_observation(node, actual)
        (directory / "observed.json").write_bytes(observed)
        progress("HOST_VALIDATED", node)
        paths = ["composition.c", "composition", "observed.json"]
        app = directory / "zephyr-app"
        app.mkdir()
        (app / "main.c").write_bytes(generate(node, zephyr=True))
        (app / "prj.conf").write_text("CONFIG_PRINTK=y\nCONFIG_MAIN_STACK_SIZE=4096\n", encoding="ascii")
        (app / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.20)\n"
            "find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})\n"
            "project(zarc_topology_ecu)\n"
            "if(NOT DEFINED ZARC_SOURCE)\n  message(FATAL_ERROR \"ZARC_SOURCE required\")\nendif()\n"
            'target_include_directories(app PRIVATE "$' + '{ZARC_SOURCE}/src/runtime/core/include")\n'
            'target_sources(app PRIVATE main.c "$' + '{ZARC_SOURCE}/src/runtime/core/src/core.c")\n',
            encoding="ascii")
        paths += ["zephyr-app/main.c", "zephyr-app/prj.conf", "zephyr-app/CMakeLists.txt"]
        firmware = "GENERATED_NOT_BUILT"
        if workspace is not None:
            # Keep compiler output separate from the machine-readable CLI result.
            # A failed compile also leaves the diagnostic log for inspection.
            with (directory / "target-build.log").open("xb") as log:
                subprocess.run([str(west), "build", "-p", "always", "-b", BOARD, str(app),
                                "-d", str(directory / "target"), "--", "-DZARC_SOURCE=" + str(source)],
                               cwd=workspace, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                               check=True, timeout=600)
            paths += ["target/zephyr/zephyr.elf", "target/zephyr/zephyr.hex", "target/zephyr/zephyr.bin", "target-build.log"]
            firmware = "BUILT_NOT_EXECUTED"
            progress("FIRMWARE_BUILT", node)
            if runner is not None:
                paths += execute_renode(source, directory, actual, runner)
                firmware = "EMULATED_PASS_SCOPED"
                progress("TARGET_EMULATED", node)
        evidence.append({"id": node["id"], "directory": node["directory"], "observed": actual,
                         "external_dependencies": node["external_dependencies"], "firmware": firmware,
                         "artifacts": {path: hash_file(directory / path) for path in paths}})
        progress("NODE_COMPLETED")
    progress("VERIFYING")
    check_source(source, revision)
    if workspace is not None:
        check_source(workspace / "zephyr", ZEPHYR)
    require(hash_file(output / "topology.json") == pin
            and all(hash_file(path) == digest for path, digest in tool_pins.values())
            and inputs == {name: hash_file(source / name) for name in inputs}, "Build identity changed")
    for node in evidence:
        require(all(hash_file(output / node["directory"] / path) == digest
                    for path, digest in node["artifacts"].items()), "Retained ECU artifact changed")
    report = {"schema": "zarc.distributed-topology-build/1", "source_commit": revision,
              "topology_sha256": pin, "plan_sha256": hash_file(output / "plan.json"),
              "progress_sha256": hash_file(progress_path),
              "source_sha256": inputs, "compiler_sha256": compiler_pin,
              "tool_sha256": {name: digest for name, (_, digest) in tool_pins.items()}, "nodes": evidence,
              "host_elapsed_s": time.monotonic() - began, "board": BOARD,
              "zephyr_commit": ZEPHYR if workspace is not None else None,
              "native_host_execution": "PASS_SCOPED", "target_emulation": "PASS_SCOPED" if renode else "NOT RUN",
              "scope": SCOPE, "network_execution": "NOT RUN",
              "deployment": "NOT RUN", "physical_hardware": "NOT RUN", "acceptance": "NOT RUN"}
    (output / "report.json").write_bytes(canonical(report) + b"\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--project-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--zephyr-workspace", type=Path)
    parser.add_argument("--renode", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(execute(args.source, args.commit, args.project, args.project_sha256,
                                 args.output, zephyr_workspace=args.zephyr_workspace, renode=args.renode), sort_keys=True))
    except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError) as error:
        print("Distributed candidate build refused or failed: " + str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
