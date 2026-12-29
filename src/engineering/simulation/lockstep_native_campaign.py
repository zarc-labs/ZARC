"""Run the selected native Renode/SIL Kit grant-barrier fixture repeatedly."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import xml.etree.ElementTree as ET

from .synchronized_campaign import digest, identity, read, require, verify

SUITE = "simulation/providers/lockstep/data-exchange.robot"
CASE = "Coordinated SIL Kit Peer Exchanges Actual Native CAN Request And Response"
IMAGE = "build/lockstep-data-firmware/zephyr/zephyr.elf"
BRIDGE = "build/lockstep/zarc-data-exchange"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def command(argv, cwd):
    return subprocess.check_output(argv, cwd=cwd, text=True, timeout=15).strip()


def require_loopback(root):
    """Use the already provisioned isolated network namespace; do not create one."""
    links = json.loads(command(["ip", "-j", "link", "show"], root))
    require(len(links) == 1 and links[0].get("ifname") == "lo"
            and {"LOOPBACK", "UP"} <= set(links[0].get("flags", [])),
            "isolated namespace with only active loopback required")
    for family in ("-4", "-6"):
        require(not command(["ip", family, "route", "show"], root), "nonempty network route table")


def check_source(source, commit):
    require(command(["git", "rev-parse", "HEAD"], source) == commit,
            "source revision mismatch")
    require(not command(["git", "status", "--porcelain", "--untracked-files=no"], source),
            "tracked source is not clean")


def hash_file(path):
    # Refusals name the rejected path (and the symlink case explicitly) so a
    # fail-closed preflight can be diagnosed from the retained summary alone.
    symlink = path.is_symlink()
    require(path.is_file() and not symlink,
            "required regular artifact missing: " + str(path)
            + (" [symlink]" if symlink else ""))
    count = 0
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            count += len(chunk)
            require(count <= 512 * 1024**2, "selected artifact exceeds size bound")
            sha.update(chunk)
    require(count > 0, "empty selected artifact")
    return sha.hexdigest()


def identities(source, renode, registry):
    selected = {"firmware": source / IMAGE, "bridge": source / BRIDGE,
                "robot_suite": source / SUITE,
                "board_model": source / "simulation/renode/nucleo_h743zi.repl",
                "cpu_model": renode / "platforms/cpus/stm32h743.repl",
                "common_model": renode / "platforms/cpus/stm32h7.repl",
                "renode_test": renode / "renode-test", "renode": renode / "renode",
                "silkit_registry": registry}
    for name in ("bridge", "renode_test", "renode", "silkit_registry"):
        require(os.access(selected[name], os.X_OK), "required native executable unavailable")
    return {key: hash_file(path) for key, path in selected.items()}


def stop_group(process):
    # A provisioned simulator may have spawned child processes. Clean up the
    # process group even when the original group leader has already exited.
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=5)


def robot_pass(path, expected_case=CASE):
    raw = read(path, 16 * 1024**2)
    # Local native output, with no external document or entity resolution.
    require(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw, "unexpected XML declaration")
    root = ET.fromstring(raw)
    suites = root.findall("./suite")
    tests = root.findall(".//test")
    require(root.tag == "robot" and len(suites) == 1 and len(tests) == 1
            and tests[0].get("name") == expected_case, "unexpected native test inventory")
    for node in (*suites, *tests):
        status = node.find("./status")
        require(status is not None and status.get("status") == "PASS", "native Robot test did not pass")
    # Every suite and test status can read PASS while the run still failed: Robot
    # records a failure raised outside a test body, such as a teardown error, only as
    # a <msg level="FAIL"> or <msg level="ERROR"> element. The statuses above cannot
    # see it, so this refused to report failure. The report verdict belongs to the lab
    # parser, which is the single implementation of that scan, so ask it rather than
    # restating the scan a second time here. Imported at call time because the lab
    # package lives at the checkout root, not under src; same idiom as
    # engineering.simulation.native_ecu_renode.
    from simulation.renode.lab import robot_result
    robot_result(path, [expected_case])
    # robot_result adjudicated its own read of the report, so confirm the retained
    # bytes were the bytes it passed before digesting the verdict into evidence.
    require(read(path, 16 * 1024**2) == raw, "native Robot report changed during verification")
    return digest(raw)


def execute(source, renode, registry, logs, capture, timeout, *, qemu=None):
    """Actual provisioned native processes, with no alternate simulated fallback."""
    env = dict(os.environ, PATH=str(renode) + os.pathsep + os.environ.get("PATH", ""))
    suite, case = SUITE, CASE
    if qemu is not None:
        suite = "simulation/providers/runtime-lockstep/combined.robot"
        case = "SIL Kit Relays Native Renode CAN Request To QEMU Guest Through Common Runtime"
        env["QEMU_BINARY"] = str(qemu)
    with (logs / "registry.log").open("xb") as registry_log, (logs / "console.log").open("xb") as console:
        service = subprocess.Popen([str(registry), "--listen-uri", "silkit://127.0.0.1:8501"],
                                   cwd=logs, env=env, stdout=registry_log,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        worker = None
        try:
            time.sleep(2)  # Existing fixture startup interval; not a timing oracle.
            require(service.poll() is None, "SIL Kit registry exited before native run")
            worker = subprocess.Popen([str(renode / "renode-test"), "--results-dir", str(logs / "results"),
                                       "--variable", f"OUT:{capture}", str(source / suite)],
                                      cwd=logs, env=env, stdout=console,
                                      stderr=subprocess.STDOUT, start_new_session=True)
            require(worker.wait(timeout=timeout) == 0, "native Robot process failed")
            require(service.poll() is None, "SIL Kit registry exited during native run")
            return robot_pass(logs / "robot_output.xml") if qemu is None else robot_pass(logs / "robot_output.xml", case)
        finally:
            try:
                if worker is not None:
                    stop_group(worker)
            finally:
                stop_group(service)


def write_new(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)


def run(source, commit, renode, registry, output, repeats=2, timeout=180):
    # Shebang executables, process groups and the isolated namespace are POSIX
    # facilities. Name the host requirement instead of letting subprocess fail
    # later with an opaque loader error.
    require(os.name == "posix", "native campaign requires a POSIX host")
    require(identity(commit, 40), "invalid source revision")
    require(type(repeats) is int and 2 <= repeats <= 4, "require two to four native runs")
    require(type(timeout) is int and 30 <= timeout <= 600, "invalid run timeout")
    source, renode, registry, output = (Path(p).resolve() for p in (source, renode, registry, output))
    require(not output.exists() and all(output != p and p not in output.parents for p in (source, renode, registry.parent)),
            "output must be new and outside source and toolchain")
    require(source.is_dir() and renode.is_dir(), "missing source or Renode distribution")
    require_loopback(source)
    check_source(source, commit)
    selected = identities(source, renode, registry)
    firmware = read(source / IMAGE, 32 * 1024**2)
    require(digest(firmware) == selected["firmware"], "firmware changed during preflight")
    tool_digest = digest(canonical(selected))
    output.mkdir(parents=True, exist_ok=False)
    evidence = output / "evidence"
    evidence.mkdir()
    write_new(output / "selected-identities.json", canonical(selected) + b"\n")
    manifest = {"schema": "zarc.synchronized-replay-campaign/1", "source_commit": commit,
                "toolchain_sha256": tool_digest, "runs": []}
    robot_records = []
    for index in range(1, repeats + 1):
        name = f"run-{index:02d}"
        logs = output / name
        capture = logs / "capture"
        capture.mkdir(parents=True)
        check_source(source, commit)
        require_loopback(source)
        require(identities(source, renode, registry) == selected, "selected tool or source artifact changed")
        xml_digest = execute(source, renode, registry, logs, capture, timeout)
        require(identities(source, renode, registry) == selected, "selected tool or source artifact changed")
        check_source(source, commit)
        trace = read(capture / "data-grants.txt", 2 * 1024**2)
        uart = read(capture / "data-native.uart", 2 * 1024**2)
        folder = evidence / name
        folder.mkdir()
        for filename, raw in (("trace.txt", trace), ("uart.txt", uart), ("firmware.elf", firmware)):
            write_new(folder / filename, raw)
        manifest["runs"].append({"id": name, "trace_sha256": digest(trace), "uart_sha256": digest(uart),
                                 "elf_sha256": selected["firmware"]})
        robot_records.append({"id": name, "robot_sha256": xml_digest})
    raw = canonical(manifest) + b"\n"
    write_new(evidence / "manifest.json", raw)
    result = verify(evidence, commit, digest(raw))
    report = {"schema": "zarc.lockstep-native-campaign/1", "source_commit": commit,
              "selected_identity_sha256": tool_digest, "robot_results": robot_records,
              "replay": result, "selected_artifacts_only": True,
              "execution_authenticity": "NOT INDEPENDENTLY VERIFIED", "acceptance": "NOT RUN"}
    write_new(output / "campaign.json", canonical(report) + b"\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("source", "renode", "registry", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    try:
        run(args.source, args.commit, args.renode, args.registry, args.output, args.repeats, args.timeout)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, ET.ParseError) as exc:
        parser.exit(1, f"native campaign refused: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
