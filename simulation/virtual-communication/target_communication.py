#!/usr/bin/env python3
"""Build and exchange ZARC frames between selected Zephyr/Renode ECU images."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from topology_communication import (
    CORE, HEADER, defined_functions, digest, read_json, require, service_header, topology,
)

HERE = Path(__file__).resolve().parent
MODEL = "simulation/renode/nucleo_h743zi.repl"
ZEPHYR = "413b789deb391d3a37d06b463288a5fe765ee57e"
CASE = "Selected ZARC firmware exchanges every directed route"
NO_HOP = 255


def configuration(index, names, routes):
    n = len(names)
    next_hop = [[NO_HOP] * n for _ in names]
    previous = [[NO_HOP] * n for _ in names]
    expected = [[] for _ in names]
    for (source, destination), path in routes.items():
        src, dst = names.index(source), names.index(destination)
        route = [names.index(name) for name in path]
        for pos, current in enumerate(route):
            if pos + 1 < len(route):
                next_hop[current][dst] = route[pos + 1]
            if current == index:
                if pos:
                    previous[src][dst] = route[pos - 1]
                action = "SEND" if pos == 0 else "RECEIVE" if pos == len(route) - 1 else "FORWARD"
                expected[index].append((action, src, dst, (src * 17 + dst * 7) % 101))
    def matrix(rows):
        return "{\n" + ",\n".join("{" + ",".join(map(str, row)) + "}" for row in rows) + "\n}"
    header = ("#define NODES %du\n#define SELF %du\n#define NO_HOP 255u\n"
              "#define EXPECTED_OBSERVATIONS %du\n" % (n, index, len(expected[index])))
    header += "static const uint8_t next_hop[NODES][NODES] = " + matrix(next_hop) + ";\n"
    header += "static const uint8_t previous_hop[NODES][NODES] = " + matrix(previous) + ";\n"
    return header, set(expected[index])


def parse_uart(text, index, expected):
    require("ZARC-TOPOLOGY FAILED" not in text and
            re.findall(r"ZARC-TOPOLOGY READY (\d+)", text) == [str(index)] and
            re.findall(r"ZARC-TOPOLOGY COMPLETE (\d+)", text) == [str(index)],
            "Missing target readiness or completion")
    rows = [(action, int(src), int(dst), int(value)) for action, src, dst, value in
            re.findall(r"ZARC-TOPOLOGY (SEND|FORWARD|RECEIVE) (\d+) (\d+) (\d+)", text)]
    require(len(rows) == len(expected) and set(rows) == expected, "Target route evidence mismatch")
    return rows


def robot_text(source, output, count):
    lines = ["# SPDX-License-Identifier: Apache-2.0", "*** Test Cases ***", CASE,
             "    Execute Command    emulation CreateSwitch \"zarc-topology\"",
             '    Execute Command    emulation SetGlobalQuantum "0.000025"',
             "    Execute Command    emulation SetGlobalSerialExecution True"]
    for index in range(count):
        name = "ecu-%02d" % index
        elf = output / name / "build/zephyr/zephyr.elf"
        lines += [
            '    Execute Command    mach create "' + name + '"',
            "    Execute Command    machine LoadPlatformDescription @" + str(source / MODEL),
            "    Execute Command    sysbus LoadELF @" + str(elf),
            "    Execute Command    connector Connect sysbus.ethernet zarc-topology",
            "    Execute Command    sysbus.usart3 CreateFileBackend @" + str(output / (name + ".uart")) + " true",
            "    ${u%d}=    Create Terminal Tester    sysbus.usart3    machine=%s    defaultPauseEmulation=true" % (index, name),
        ]
    for index in range(count):
        lines.append("    Wait For Line On Uart    ZARC-TOPOLOGY COMPLETE %d    testerId=${u%d}    timeout=180" %
                     (index, index))
    for index in range(count):
        name = "ecu-%02d" % index
        lines += ['    Execute Command    mach set "' + name + '"',
                  '    Execute Command    sysbus.usart3 CloseFileBackend @' + str(output / (name + ".uart"))]
    return "\n".join(lines) + "\n"


def app_files(directory, source, index, names, local, routes):
    directory.mkdir()
    header, expected = configuration(index, names, routes)
    (directory / "target_config.h").write_text(header, encoding="ascii")
    (directory / "topology_services.h").write_text(service_header(local[names[index]]), encoding="ascii")
    shutil.copyfile(HERE / "target_app.c", directory / "main.c")
    (directory / "CMakeLists.txt").write_text(
        'cmake_minimum_required(VERSION 3.20)\n'
        'find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})\n'
        'project(zarc_topology_target)\n'
        'if(NOT DEFINED ZARC_SOURCE)\n  message(FATAL_ERROR "ZARC_SOURCE required")\nendif()\n'
        'target_include_directories(app PRIVATE . "${ZARC_SOURCE}/src/runtime/core/include")\n'
        'target_sources(app PRIVATE main.c "${ZARC_SOURCE}/src/runtime/core/src/core.c")\n', encoding="ascii")
    ip = "192.0.2.%d" % (10 + index)
    (directory / "prj.conf").write_text(
        "CONFIG_PRINTK=y\nCONFIG_MAIN_STACK_SIZE=8192\nCONFIG_NETWORKING=y\n"
        "CONFIG_NET_L2_ETHERNET=y\nCONFIG_NET_IPV4=y\nCONFIG_NET_IPV6=n\n"
        "CONFIG_NET_UDP=y\nCONFIG_NET_SOCKETS=y\nCONFIG_NET_CONFIG_SETTINGS=y\n"
        "CONFIG_NET_CONFIG_NEED_IPV4=y\nCONFIG_NET_CONFIG_MY_IPV4_ADDR=\"" + ip + "\"\n"
        "CONFIG_NET_CONFIG_MY_IPV4_NETMASK=\"255.255.255.0\"\nCONFIG_NET_CONFIG_INIT_TIMEOUT=1\n",
        encoding="ascii")
    (directory / "app.overlay").write_text(
        "/* SPDX-License-Identifier: Apache-2.0 */\n"
        "&mac { local-mac-address = [02 00 00 00 00 %02x]; };\n" % (index + 16), encoding="ascii")
    return expected


def execute(source, topology_file, pin, workspace, output):
    source, workspace = Path(source).resolve(strict=True), Path(workspace).resolve(strict=True)
    output = Path(output).resolve()
    require(not output.exists() and output.parent.is_dir() and source != output and
            source not in output.parents and output not in source.parents, "New output outside source required")
    require(all(re.fullmatch(r"/[A-Za-z0-9/._-]+", str(p)) for p in (source, output, workspace)),
            "Simple absolute Linux paths required by Renode")
    def git(path, *args):
        return subprocess.check_output(["git", "-C", str(path), *args], text=True).strip()
    commit = git(source, "rev-parse", "HEAD")
    require(not git(source, "status", "--porcelain", "--untracked-files=no"), "Clean source checkout required")
    require(git(workspace / "zephyr", "rev-parse", "HEAD") == ZEPHYR and
            not git(workspace / "zephyr", "status", "--porcelain", "--untracked-files=no"), "Pinned clean Zephyr required")
    raw, selected = read_json(topology_file)
    require(hashlib.sha256(raw).hexdigest() == pin, "Topology digest mismatch")
    names, local, routes = topology(selected, commit)
    tools = {name: shutil.which(name) for name in ("west", "renode", "renode-test", "readelf")}
    require(all(tools.values()), "Provision west, Renode and readelf")
    output.mkdir()
    (output / "topology.json").write_bytes(raw)
    expected, images = [], []
    for index, name in enumerate(names):
        directory = output / ("ecu-%02d" % index)
        directory.mkdir()
        app = directory / "app"
        expected.append(app_files(app, source, index, names, local, routes))
        build = directory / "build"
        with (directory / "build.log").open("xb") as log:
            subprocess.run([tools["west"], "build", "-p", "always", "-b", "nucleo_h743zi",
                            str(app), "-d", str(build), "--", "-DZARC_SOURCE=" + str(source),
                            "-DDTC_OVERLAY_FILE=" + str(app / "app.overlay")],
                           cwd=workspace, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=600)
        elf = build / "zephyr/zephyr.elf"
        symbols = defined_functions(subprocess.check_output([tools["readelf"], "-Ws", str(elf)], text=True, timeout=30))
        require({"zarc_compose", "zarc_start", "zarc_encode", "zarc_decode", "zarc_admit"} <= symbols,
                "Target ELF missing ZARC functions")
        images.append({"ecu": name, "elf": str(elf.relative_to(output)), "sha256": digest(elf),
                       "composition_sha256": digest(app / "topology_services.h")})
    robot = output / "topology.robot"
    robot.write_text(robot_text(source, output, len(names)), encoding="utf-8")
    with (output / "renode.log").open("xb") as log:
        subprocess.run([tools["renode-test"], "--results-dir", str(output / "results"), str(robot)],
                       cwd=output, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=600)
    from engineering.simulation.lockstep_native_campaign import robot_pass
    robot_pass(output / "robot_output.xml", CASE)
    observations = []
    for index, image in enumerate(images):
        uart = output / ("ecu-%02d.uart" % index)
        rows = parse_uart(uart.read_text(encoding="utf-8", errors="replace"), index, expected[index])
        image["uart_sha256"] = digest(uart)
        require(digest(output / image["elf"]) == image["sha256"], "Firmware changed during execution")
        observations.append({"ecu": names[index], "events": sorted(rows)})
    require(git(source, "rev-parse", "HEAD") == commit and
            not git(source, "status", "--porcelain", "--untracked-files=no"), "Source changed during execution")
    report = {"schema": "zarc.target-topology-communication/1", "source_commit": commit,
              "topology_sha256": pin, "architecture": selected["architecture"], "zephyr_commit": ZEPHYR,
              "scope": "ZEPHYR_RENODE_UDP_VIRTUAL_ETHERNET", "images": images,
              "observations": observations, "result": "PASS_SCOPED", "physical_hardware": "NOT RUN",
              "acceptance": "NOT RUN", "signal_semantics": "SYNTHETIC_ZARC_VALUE"}
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "topology", "zephyr-workspace", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--topology-sha256", required=True)
    args = parser.parse_args()
    try:
        report = execute(args.source, args.topology, args.topology_sha256, args.zephyr_workspace, args.output)
        print(json.dumps({"result": report["result"], "images": len(report["images"]), "scope": report["scope"]}))
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, "Target campaign refused or failed: " + str(error) + "\n")


if __name__ == "__main__":
    main()
