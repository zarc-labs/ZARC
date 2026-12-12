"""Run the virtual hardware lab with existing native board fixtures."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PERIPHERALS = (
    "gpio", "pwm", "watchdog", "can", "adc", "ethernet", "can-network",
    "canfd", "flash", "i2c", "spi", "adc-voltage", "pwm-duty", "canfd-peer",
    "integrated", "dac",
)
CASES = ("smoke", *PERIPHERALS, "vehicle-baseline", "vehicle-revised")


def case_plan(case):
    """Return build commands, Robot suite, and expected native images."""
    if case == "smoke":
        return ([["west", "build", "-p", "always", "-b", "nucleo_h743zi",
                  "simulation/renode/firmware", "-d", "build/renode"]],
                "simulation/renode/smoke.robot", [],
                ["build/renode/zephyr/zephyr.elf"], "renode-evidence")
    if case in PERIPHERALS:
        targets = ("ethernet-server", "ethernet-client") if case == "ethernet" else (case,)
        return ([["bash", "simulation/renode/peripherals/build.sh", target]
                 for target in targets],
                f"simulation/renode/peripherals/{case}.robot", [],
                [f"build/renode-matrix/{target}/zephyr/zephyr.elf" for target in targets],
                "matrix-evidence")
    if case in ("vehicle-baseline", "vehicle-revised"):
        variant = case.removeprefix("vehicle-")
        duty = "50" if variant == "baseline" else "25"
        return ([["bash", "simulation/vehicle/build.sh", variant]],
                "simulation/vehicle/vehicle.robot",
                ["--variable", f"VARIANT:{variant}", "--variable", f"DUTY:{duty}"],
                [f"build/vehicle/{role}/zephyr/zephyr.elf"
                 for role in ("sensor", "gateway", "body", "observer")], "vehicle-evidence")
    raise ValueError(f"Unknown or separately provisioned lab case: {case}")


def native_test_command(case, suite, variables, renode):
    """Use the CI native vehicle capture path for both vehicle variants."""
    if case.startswith("vehicle-"):
        return ["bash", "simulation/vehicle/run-native.sh",
                case.removeprefix("vehicle-"), str(renode), sys.executable]
    return ["renode-test", "--results-dir", "build/lab-results", *variables, suite]


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Required regular file is missing: {path}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else _digest_stream(stream)


def _digest_stream(stream):
    result = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        result.update(chunk)
    return result.hexdigest()


def robot_case_names(path):
    """Read the explicit test names in a local Robot fixture."""
    section = False
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("***"):
            section = line.strip() == "*** Test Cases ***"
        elif section and line and not line[0].isspace() and not line.startswith("#"):
            names.append(line.strip())
    if not names or len(set(names)) != len(names):
        raise ValueError("Missing or duplicate declared Robot tests")
    return names


def robot_result(path, expected=None):
    """Require a nonempty native report with all tests and suite passing."""
    if path.is_symlink() or not path.is_file():
        raise ValueError("Native Robot report missing")
    raw = path.read_bytes()
    # ElementTree expands internal DTD entities while parsing, so a report from a
    # compromised run could exhaust memory before any check runs; defusedxml is not
    # a dependency, therefore refuse DTD or entity declarations in the raw bytes.
    if re.search(rb"<!DOCTYPE|<!ENTITY", raw, re.IGNORECASE):
        raise ValueError("Native Robot report declares a DTD or entity definition")
    root = ET.fromstring(raw.decode("utf-8"))
    suites = root.findall("./suite")
    tests = root.findall(".//test")
    if root.tag != "robot" or len(suites) != 1 or not tests:
        raise ValueError("Unexpected or empty Robot report")
    states = [node.find("./status") for node in [suites[0], *tests]]
    if any(state is None or state.get("status") != "PASS" for state in states):
        raise ValueError("Native Robot report contains a non-passing test or suite")
    # Robot records a failure raised outside a test body, such as a teardown
    # error, only in <errors>, where no test or suite status contradicts it.
    for message in root.iter("msg"):
        if (message.get("level") or "").upper() in ("FAIL", "ERROR"):
            raise ValueError("Native Robot report records a setup or teardown failure")
    if expected is not None and [test.get("name") for test in tests] != expected:
        raise ValueError("Native Robot report does not match the declared test inventory")
    return len(tests)


def run_command(command, cwd, env, log, timeout):
    with log.open("ab") as stream:
        stream.write(("\n$ " + repr(command) + "\n").encode())
        stream.flush()
        process = subprocess.Popen(command, cwd=cwd, env=env, stdout=stream,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        try:
            code = process.wait(timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            raise
        if code:
            raise RuntimeError(f"Command exited {code}: {command[0]}; see {log}")


def write_report(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def run_case(case, checkout, workspace, renode, sdk, commit, timeout):
    result = {"case": case, "source_commit": commit, "status": "FAIL",
              "scope": "SIL development only", "acceptance": "NOT RUN"}
    log = checkout.parent / "console.log"
    report = checkout.parent / "result.json"
    env = dict(os.environ, GITHUB_WORKSPACE=str(checkout),
               ZEPHYR_BASE=str(workspace / "zephyr"), ZEPHYR_SDK_INSTALL_DIR=str(sdk),
               PYTHONPATH=os.pathsep.join((str(checkout / "src"), str(checkout))))
    env["PATH"] = str(renode) + os.pathsep + env["PATH"]
    try:
        commands, suite, variables, images, evidence_dir = case_plan(case)
        evidence = checkout / "build" / evidence_dir
        evidence.mkdir(parents=True)
        run_command(["bash", str(checkout / "simulation/renode/record-workspace.sh"),
                     str(evidence)], workspace, env, log, timeout)
        for command in commands:
            actual = [str(checkout / arg) if arg.startswith(("simulation/", "build/")) else arg
                      for arg in command]
            run_command(actual, workspace, env, log, timeout)
        result["elf_sha256"] = {name: digest(checkout / name) for name in images}
        models = [checkout / "simulation/renode/nucleo_h743zi.repl",
                  renode / "platforms/cpus/stm32h743.repl",
                  renode / "platforms/cpus/stm32h7.repl"]
        if case in ("spi", "dac"):
            models.append(checkout / f"simulation/renode/peripherals/{case}-extension.repl")
        result["model_sha256"] = {path.name: digest(path) for path in models}
        result["suite_sha256"] = digest(checkout / suite)
        result["compiler_version"] = subprocess.check_output(
            [str(sdk / "arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc"), "--version"],
            env=env, text=True, timeout=timeout).splitlines()[0]
        result["section_report_sha256"] = {}
        for name in images:
            section_report = (checkout / name).with_suffix(".sections.txt")
            with section_report.open("wb") as stream:
                subprocess.run([str(sdk / "arm-zephyr-eabi/bin/arm-zephyr-eabi-size"),
                                "-A", str(checkout / name)], stdout=stream, stderr=subprocess.PIPE,
                               env=env, check=True, timeout=timeout)
            result["section_report_sha256"][name] = digest(section_report)
        result["workspace_sha256"] = digest(evidence / "west-checkouts.tsv")
        run_command(native_test_command(case, suite, variables, renode),
                    checkout, env, log, timeout)
        native_report = checkout / "robot_output.xml"
        result["declared_tests"] = robot_case_names(checkout / suite)
        result["tests"] = robot_result(native_report, result["declared_tests"])
        result["robot_sha256"] = digest(native_report)
        if case == "gpio":
            run_command([sys.executable, "simulation/renode/replay.py",
                         str(evidence / "gpio-observed.tsv"), str(evidence)],
                        checkout, env, log, timeout)
        elif case == "integrated":
            run_command([sys.executable, "simulation/renode/twin.py",
                         str(evidence / "integrated-a.uart"), str(evidence / "integrated-b.uart"),
                         str(evidence)], checkout, env, log, timeout)
        elif case.startswith("vehicle-"):
            run_command([sys.executable, "-m", "simulation.vehicle.lab_replay",
                         str(evidence), case.removeprefix("vehicle-")],
                        checkout, env, log, timeout)
            result["replay_sha256"] = digest(evidence / "lab-replay.json")
            result["live_evidence_sha256"] = {
                name: digest(evidence / name) for name in (
                    "live.sse", "multi-live.sse", "multi-stream-verification.json",
                    "provenance.json", "interface-observations.json",
                    "diagnostic-native-correlation.json",
                )
            }
        result["status"] = "PASS"
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, ET.ParseError) as error:
        result["error"] = str(error)
    finally:
        write_report(report, result)
    return result


VEHICLE_CASES = ("vehicle-baseline", "vehicle-revised")


def exchange_state(cases, results, commit):
    """Only attempt a complete exchange for a passing, same-revision pair."""
    if not set(VEHICLE_CASES).issubset(cases):
        return "NOT RUN"
    by_case = {item["case"]: item for item in results}
    if any(by_case.get(case, {}).get("status") != "PASS" or
           by_case[case].get("source_commit") != commit for case in VEHICLE_CASES):
        return "BLOCKED"
    return "READY"


def run_exchange(output, commit, timeout):
    """Run the same exchange as CI; local execution has no OS isolation claim."""
    checkout = output / "vehicle-baseline" / "checkout"
    build = checkout / "build"
    result = {"status": "FAIL", "source_commit": commit,
              "scope": "SIL development only", "acceptance": "NOT RUN",
              "recipient_network_isolation": "NOT RUN"}
    try:
        captures = build / "captures"
        captures.mkdir()
        for case in VEHICLE_CASES:
            source = output / case / "checkout" / "build" / "vehicle-evidence"
            shutil.copytree(source, captures / case.removeprefix("vehicle-"), symlinks=True)
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(
            (str(checkout / "src"), str(checkout))))
        run_command(["bash", "simulation/vehicle/run-exchange.sh", "local", sys.executable],
                    checkout, env, output / "exchange-console.log", timeout)
        manifest = build / "vehicle-exchange" / "manifest.json"
        expected = (build / "vehicle-exchange.sha256").read_text(encoding="utf-8").strip()
        verified = json.loads((build / "vehicle-verify.json").read_text(encoding="utf-8"))
        if digest(manifest) != expected or verified.get("manifest_sha256") != expected or verified.get("verdict") != "PASS":
            raise ValueError("Exchange verification did not match the manifest")
        result["manifest_sha256"] = expected
        result["artifact_sha256"] = {
            name: digest(build / name) for name in (
                "vehicle-verify.json", "vehicle-presentation.html",
                "native-recipient-review.json", "ecu-coverage.json", "ecu-resources.json",
                "one-to-many-campaign/campaign.json", "one-to-many-campaign/benchmark.json",
                *(f"vehicle-{variant}-{run}.gltf" for variant in ("baseline", "revised")
                  for run in ("first", "second")),
            )
        }
        result["status"] = "PASS"
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        result["error"] = str(error)
    finally:
        write_report(output / "exchange-result.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="List locally supported cases")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--case", action="append", choices=CASES)
    selection.add_argument("--all", action="store_true")
    parser.add_argument("--zephyr-workspace", type=Path)
    parser.add_argument("--renode", type=Path, help="Pinned portable distribution directory")
    parser.add_argument("--sdk", type=Path, help="Pinned Zephyr SDK directory")
    parser.add_argument("--output", type=Path, help="New directory outside the source checkout")
    parser.add_argument("--timeout", type=int, default=1800, help="Seconds per build or test command")
    args = parser.parse_args()
    if args.list:
        for case in CASES:
            print(case)
        return 0
    if sys.platform != "linux":
        parser.error("Use a Linux host or Linux virtual machine")
    if not all((args.zephyr_workspace, args.renode, args.sdk, args.output)):
        parser.error("Workspace, Renode, SDK and output paths are required")
    if args.timeout <= 0:
        parser.error("Timeout must be positive")
    workspace, renode, sdk, output = (path.resolve() for path in
        (args.zephyr_workspace, args.renode, args.sdk, args.output))
    if output == ROOT or ROOT in output.parents or output.exists():
        parser.error("Output must be a new directory outside the source checkout")
    if any(any(character.isspace() for character in str(path)) for path in
           (workspace, renode, sdk, output)):
        parser.error("Use paths without whitespace for Robot and Renode fixtures")
    if not (workspace / "zephyr").is_dir() or not (renode / "renode-test").is_file():
        parser.error("Pinned Zephyr workspace or Renode test launcher missing")
    compiler = sdk / "arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc"
    if not compiler.is_file() or not shutil.which("west"):
        parser.error("Zephyr SDK compiler or west missing")
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"],
                               cwd=ROOT, text=True).strip():
        parser.error("Commit or remove tracked edits before running a revision-bound lab")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    version = subprocess.check_output([str(renode / "renode"), "--version"], text=True).strip()
    if not re.search(r"(?<![0-9])1\.17\.1(?![0-9])", version):
        parser.error("Renode 1.17.1 is required")
    sdk_version = (sdk / "sdk_version").read_text(encoding="utf-8").strip()
    if sdk_version != "0.17.2":
        parser.error("Zephyr SDK 0.17.2 is required")
    cases = CASES if args.all else tuple(dict.fromkeys(args.case or ["smoke"]))
    output.mkdir(parents=True)
    summary = {"source_commit": commit, "status": "INCOMPLETE", "acceptance": "NOT RUN",
               "scope": "SIL development only", "renode_version": version,
               "sdk_version": sdk_version, "selected_cases": list(cases), "results": [],
               "exchange": {"status": "INCOMPLETE" if set(VEHICLE_CASES).issubset(cases) else "NOT RUN"}}
    write_report(output / "summary.json", summary)
    for case in cases:
        folder = output / case
        folder.mkdir()
        checkout = folder / "checkout"
        try:
            subprocess.run(["git", "worktree", "add", "--detach", str(checkout), commit],
                           cwd=ROOT, check=True)
            result = run_case(case, checkout, workspace, renode, sdk, commit, args.timeout)
        except (OSError, subprocess.SubprocessError) as error:
            result = {"case": case, "source_commit": commit, "status": "FAIL",
                      "acceptance": "NOT RUN", "error": str(error)}
            write_report(folder / "result.json", result)
        summary["results"].append(result)
        write_report(output / "summary.json", summary)
        print(f"{case}: {result['status']}", flush=True)
    state = exchange_state(cases, summary["results"], commit)
    if state == "READY":
        summary["exchange"] = run_exchange(output, commit, args.timeout)
    else:
        summary["exchange"] = {"status": state, "acceptance": "NOT RUN"}
    summary["status"] = "PASS" if (
        all(item["status"] == "PASS" for item in summary["results"]) and
        summary["exchange"]["status"] in ("PASS", "NOT RUN")
    ) else "FAIL"
    write_report(output / "summary.json", summary)
    return int(summary["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
