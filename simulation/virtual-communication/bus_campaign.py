#!/usr/bin/env python3
"""Build and verify two ZARC Zephyr ECUs on UART, CAN FD and Ethernet/SOME/IP."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess

from target_communication import app_files, digest, defined_functions, require, ZEPHYR, MODEL, HERE

CASE = "ZARC virtual ECU communication on four transports"
BUS = ("UART", "CAN", "ETHERNET", "SOMEIP")


def expected(index):
    peer = 1 - index
    result = {(bus, "SEND", index, peer, 17 + index) for bus in BUS}
    result.update((bus, "RECEIVE", peer, index, 17 + peer) for bus in BUS)
    result.add(("SOMEIP", "REPLY_SEND", index, peer, 17 + peer))
    result.add(("SOMEIP", "REPLY_RECEIVE", peer, index, 17 + index))
    return result


def parse_uart(text, index):
    require("ZARC-BUS FAILED" not in text and
            re.findall(r"ZARC-BUS READY (\d+)", text) == [str(index)] and
            re.findall(r"ZARC-BUS COMPLETE (\d+)", text) == [str(index)], "Incomplete ECU")
    rows = [(b, a, int(s), int(d), int(v)) for b, a, s, d, v in
            re.findall(r"ZARC-BUS EVENT (UART|CAN|ETHERNET|SOMEIP) "
                       r"(SEND|RECEIVE|REPLY_SEND|REPLY_RECEIVE) (\d+) (\d+) (\d+)", text)]
    require(len(rows) == 10 and set(rows) == expected(index), "Protocol evidence mismatch")
    return sorted(rows)


def robot(source, output):
    lines = ["*** Test Cases ***", CASE,
             '    Execute Command    emulation CreateUARTHub "zarc-uart"',
             '    Execute Command    emulation CreateCANHub "zarc-can"',
             '    Execute Command    emulation CreateSwitch "zarc-ethernet"',
             '    Execute Command    emulation SetGlobalQuantum "0.000025"',
             '    Execute Command    emulation SetGlobalSerialExecution True']
    for i in range(2):
        name = f"ecu-{i}"
        lines += [f'    Execute Command    mach create "{name}"',
                  f'    Execute Command    machine LoadPlatformDescription @{source / MODEL}',
                  f'    Execute Command    sysbus LoadELF @{output / name / "build/zephyr/zephyr.elf"}',
                  '    Execute Command    connector Connect sysbus.usart3 zarc-uart',
                  '    Execute Command    connector Connect sysbus.fdcan1 zarc-can',
                  '    Execute Command    connector Connect sysbus.ethernet zarc-ethernet',
                  f'    Execute Command    sysbus.usart3 CreateFileBackend @{output / (name + ".uart")} true',
                  f'    ${{u{i}}}=    Create Terminal Tester    sysbus.usart3    machine={name}    defaultPauseEmulation=true']
    for i in range(2):
        lines.append(f'    Wait For Line On Uart    ZARC-BUS COMPLETE {i}    testerId=${{u{i}}}    timeout=180')
    for i in range(2):
        lines += [f'    Execute Command    mach set "ecu-{i}"',
                  f'    Execute Command    sysbus.usart3 CloseFileBackend @{output / ("ecu-" + str(i) + ".uart")}']
    return "\n".join(lines) + "\n"


def execute(source, workspace, output):
    source, workspace = Path(source).resolve(strict=True), Path(workspace).resolve(strict=True)
    output = Path(output).resolve()
    require(not output.exists() and output.parent.is_dir() and source != output and
            source not in output.parents and output not in source.parents, "New output outside source required")
    require(all(re.fullmatch(r"/[A-Za-z0-9/._-]+", str(p)) for p in (source, workspace, output)),
            "Simple absolute Linux paths required")
    def git(path, *args):
        return subprocess.check_output(["git", "-C", str(path), *args], text=True).strip()
    commit = git(source, "rev-parse", "HEAD")
    require(not git(source, "status", "--porcelain", "--untracked-files=no"), "Clean source required")
    require(git(workspace / "zephyr", "rev-parse", "HEAD") == ZEPHYR and
            not git(workspace / "zephyr", "status", "--porcelain", "--untracked-files=no"), "Pinned Zephyr required")
    tools = {n: shutil.which(n) for n in ("west", "renode-test", "readelf")}
    require(all(tools.values()), "Missing build tools")
    output.mkdir()
    images = []
    for i in range(2):
        directory = output / f"ecu-{i}"
        directory.mkdir()
        app = directory / "app"
        names = ["a", "b"]
        local = {n: [{"id": n, "requires": []}] for n in names}
        app_files(app, source, i, names, local, {("a","b"): ["a","b"], ("b","a"): ["b","a"]})
        shutil.copyfile(HERE / "bus_app.c", app / "main.c")
        with (app / "prj.conf").open("a", encoding="ascii") as f:
            f.write("CONFIG_CAN=y\nCONFIG_CAN_FD_MODE=y\nCONFIG_SERIAL=y\n")
        with (app / "CMakeLists.txt").open("a", encoding="ascii") as f:
            f.write('target_sources(app PRIVATE "${ZARC_SOURCE}/src/runtime/core/src/someip_service.c")\n')
        build = directory / "build"
        with (directory / "build.log").open("xb") as log:
            subprocess.run([tools["west"], "build", "-p", "always", "-b", "nucleo_h743zi",
                            str(app), "-d", str(build), "--", "-DZARC_SOURCE=" + str(source),
                            "-DDTC_OVERLAY_FILE=" + str(app / "app.overlay")],
                           cwd=workspace, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=600)
        elf = build / "zephyr/zephyr.elf"
        symbols = defined_functions(subprocess.check_output([tools["readelf"], "-Ws", str(elf)], text=True))
        require({"zarc_compose", "zarc_encode", "zarc_decode", "zarc_admit", "zarc_someip_offer"} <= symbols,
                "Missing ZARC runtime symbols")
        images.append({"ecu": i, "elf_sha256": digest(elf)})
    test = output / "bus.robot"
    test.write_text(robot(source, output), encoding="utf-8")
    with (output / "renode.log").open("xb") as log:
        subprocess.run([tools["renode-test"], "--results-dir", str(output / "results"), str(test)],
                       cwd=output, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=600)
    from engineering.simulation.lockstep_native_campaign import robot_pass
    robot_pass(output / "robot_output.xml", CASE)
    observations = []
    for i in range(2):
        uart = output / f"ecu-{i}.uart"
        observations.append({"ecu": i, "events": parse_uart(uart.read_text(errors="replace"), i),
                             "uart_sha256": digest(uart)})
        require(digest(output / f"ecu-{i}/build/zephyr/zephyr.elf") == images[i]["elf_sha256"], "Image changed")
    require(git(source, "rev-parse", "HEAD") == commit and
            not git(source, "status", "--porcelain", "--untracked-files=no"), "Source changed")
    report = {"schema": "zarc.virtual-bus-campaign/1", "source_commit": commit, "zephyr_commit": ZEPHYR,
              "scope": "ZEPHYR_RENODE_TWO_ECU", "result": "PASS_SCOPED", "images": images,
              "observations": observations, "someip_profile": "REQUEST_RESPONSE_UDP",
              "physical_hardware": "NOT RUN", "acceptance": "NOT RUN"}
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "workspace", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps({"result": execute(args.source, args.workspace, args.output)["result"]}))
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, "Bus campaign failed: " + str(error) + "\n")
