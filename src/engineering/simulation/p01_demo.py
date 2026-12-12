"""Studio-owned selected five-node P01 native campaign; no physical authority."""
# SPDX-License-Identifier: MIT
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import runpy
import signal
import subprocess
import sys
import threading
import time
from uuid import uuid4

from .lockstep_native_campaign import (
    canonical, check_source, digest, hash_file, require, require_loopback, robot_pass, write_new)
from .p01_vehicle_view import P01NativeView

SCHEMA = "zarc.studio-p01-demo/1"
RUNNER = "simulation/renode/run-p01-hpc.sh"
NETWORK_CASE = "Four Native ECUs And Linux HPC Exchange Actual Ethernet Telemetry"
PLANT_CASE = "Five Node Thermal Plant With Native HPC Logical Grant Barrier"
TOOLS = ("bash", "git", "ip", "sudo", "sha256sum", "renode-test", "qemu-system-aarch64", "python3")
ROLES = ("front", "rear", "body", "power")
TERMINAL = ("COMPLETED", "FAILED", "CANCELLED")


def configuration(source, commit, output, timeout=900, *, extended=False):
    source, output = Path(source).resolve(), Path(output).resolve()
    require(isinstance(commit, str) and len(commit) == 40
            and all(c in "0123456789abcdef" for c in commit), "expected exact source revision")
    require(type(extended) is bool and type(timeout) is int and 30 <= timeout <= (14400 if extended else 3600),
            "invalid campaign timeout")
    require(output != source and source not in output.parents and output not in source.parents
            and not output.exists() and output.parent.is_dir(), "new output outside checkout required")
    require(all(c.isascii() and (c.isalnum() or c in "/._-") for c in str(output)),
            "selected Renode fixture requires a simple ASCII output path")
    return source, commit, output, timeout


def preflight(source, commit):
    require(sys.platform.startswith("linux"), "P01 native demo requires a provisioned Linux runner")
    check_source(source, commit)
    require_loopback(source)
    tools = {name: shutil.which(name) for name in TOOLS}
    require(all(tools.values()), "selected native tools unavailable: "
            + ", ".join(name for name, path in tools.items() if not path))
    identities = verify_build_inventory(source, commit)
    identities[RUNNER] = hash_file(source / RUNNER)
    for name in ("simulation/renode/p01-network.robot", "simulation/renode/p01_plant.py",
                 "simulation/virtual-lab/models/vehicle-plant/p01_thermal.py"):
        identities[name] = hash_file(source / name)
    return {"inputs": identities, "tools": {name: {"path": str(Path(path).resolve()),
                    "sha256": hash_file(Path(path).resolve())} for name, path in tools.items()}}


def build_inventory():
    """Exact fixture build inventory, including required role variants."""
    return {
        "p01-network-evidence": {f"build/p01-network/{role}/zephyr/zephyr.{ext}"
                                 for role in (*ROLES, "front-variant", "front-supply", "front-position")
                                 for ext in ("elf", "bin", "hex")},
        "p01-hpc-evidence": {"build/p01-hpc/overlay/p01-hpc",
                             "build/p01-hpc/buildroot/images/Image",
                             "build/p01-hpc/buildroot/images/rootfs.ext4"},
    }


def verify_build_inventory(source, commit):
    """Check provisioned build bytes; no compiler or simulator execution."""
    identities = {}
    for folder, expected in build_inventory().items():
        directory = source / "build" / folder
        identity = directory / "source-commit.txt"
        manifest = directory / "images.sha256"
        require(identity.is_file() and identity.stat().st_size <= 128
                and identity.read_text().strip() == commit, "build source identity mismatch")
        require(manifest.is_file() and 0 < manifest.stat().st_size <= 65536,
                "missing build manifest")
        seen = set()
        for line in manifest.read_text().splitlines():
            parts = line.split(maxsplit=1)
            require(len(parts) == 2, "invalid image manifest row")
            sha, relative = parts[0], parts[1].lstrip("*")
            require(relative in expected and relative not in seen, "unexpected image identity")
            require(hash_file(source / relative) == sha, "native image digest mismatch")
            identities[relative] = sha
            seen.add(relative)
        require(seen == expected, "incomplete native image inventory")
        identities[str(manifest.relative_to(source))] = hash_file(manifest)
    return identities


def stop_process(process):
    # TERM reaches the existing runner's EXIT trap and all owned children.
    # A forced stop is not proof of network cleanup; the caller checks isolation.
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=5)


def read_grant_host_timing(path, expected_steps):
    """Validate producer timing separately from logical and physical clocks."""
    path = Path(path)
    require(type(expected_steps) is int and 1 <= expected_steps <= 3600,
            "invalid expected timing count")
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 131072,
            "missing or oversized grant host timing")
    with path.open("rb") as stream:
        raw = stream.read(131073)
    require(len(raw) <= 131072, "grant host timing exceeds bound")
    value = json.loads(raw)
    require(type(value) is dict and set(value) == {"schema", "clock", "grant_elapsed_ns"}
            and value["schema"] == "zarc.p01-grant-host-timing/1"
            and value["clock"] == "HOST_MONOTONIC_NS", "invalid grant timing schema")
    elapsed = value["grant_elapsed_ns"]
    require(type(elapsed) is list and len(elapsed) == expected_steps
            and all(type(t) is int and 0 < t <= 14400 * 10**9 for t in elapsed)
            and all(a < b for a, b in zip(elapsed, elapsed[1:])),
            "invalid grant timing sequence")
    gaps = [b-a for a,b in zip([0]+elapsed, elapsed)]
    return {"scope": "AFTER_ECU_READY_TO_FINAL_COMMITTED_GRANT",
            "clock": "HOST_MONOTONIC_NS", "grants": len(elapsed),
            "elapsed_ns": elapsed[-1], "max_grant_interval_ns": max(gaps),
            "sha256": digest(raw), "physical_timing": "NOT ASSERTED"}


def verify_output(native, expected_steps=7):
    captures = native / "plant-evidence/hpc"
    guest = native / "hpc-evidence/plant-hpc-uart.log"
    network = robot_pass(native / "hpc-results/robot_output.xml", NETWORK_CASE)
    plant = robot_pass(native / "plant-results/robot_output.xml", PLANT_CASE)
    snapshot = P01NativeView(captures, guest).snapshot()
    require(snapshot["quality"] == "NATIVE_CAPTURE_MATCHED" and len(snapshot["frames"]) == expected_steps,
            "incomplete native P01 visualization observations")
    require(all(node["boot_marker_observed"] for node in snapshot["delivery"]["capture_nodes"].values()),
            "incomplete five-node readiness inventory")
    require(snapshot["communication"] is not None and
            len(snapshot["communication"]["report"]["observations"]) == expected_steps * 2,
            "incomplete selected native CAN endpoint evidence")
    # The runner has independently executed the original guest and plant
    # oracles. Retain the complete selected raw capture inventory as well.
    paths = [native / "hpc-evidence/hpc-uart.log", guest,
             native / "hpc-evidence/renode-console.log", native / "hpc-evidence/plant-console.log",
             captures / "grants.jsonl", *(captures / (role + ".uart") for role in ROLES)]
    timing_path = captures / "grant-host-timing.json"
    timing = read_grant_host_timing(timing_path, expected_steps)
    paths.append(timing_path)
    hashes = {str(path.relative_to(native)): hash_file(path) for path in paths}
    require(hashes[str(timing_path.relative_to(native))] == timing["sha256"], "grant timing changed")
    return {"robot": {"network": network, "plant": plant}, "captures": hashes, "grant_host_timing": timing,
            "frame_count": len(snapshot["frames"]), "nodes": snapshot["delivery"]["capture_nodes"],
            "projection": snapshot,
            "logical_observations": [
                {"sequence": frame["sequence"], "end_ms": frame["end_ms"],
                 "inputs": frame["inputs"], "hpc_bits": frame["outputs"]["hpc"]["bits"],
                 "outputs": {role: {k: v for k, v in frame["outputs"][role].items() if k != "seq"}
                             for role in ("front", "rear")},
                 "edge_demands": {role: frame["outputs"][role]["demand"]
                                  for role in ("body", "power")}}
                for frame in snapshot["frames"]]}


class P01Demo:
    """One native run, optional local observer and cooperative cancellation."""

    def __init__(self, source, commit, output, timeout=900, *, scenario=None, project=None):
        self.source, self.commit, self.output, self.timeout = configuration(
            source, commit, output, timeout, extended=scenario is not None or project is not None)
        require(scenario is None or project is None, "select a project or a separate scenario, not both")
        self.scenario = None
        self.project = None
        if project is not None:
            from .p01_project import read
            check_source(self.source, self.commit)
            self.project = read(project, self.source, self.commit)
            self.scenario = deepcopy(self.project["scenario"])
        elif scenario is not None:
            check_source(self.source, self.commit)
            model = runpy.run_path(str(self.source / "simulation/virtual-lab/models/vehicle-plant/p01_thermal.py"))
            self.scenario = model["read_scenario"](scenario)
        if self.timeout > 3600:
            require((self.scenario or {}).get("schema") == "zarc.p01-sustained-demand/1",
                    "extended timeout requires the sustained demand profile")
        self.native = self.output / "native"
        self.run_id = uuid4().hex
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._state = "CONFIGURED"
        self._report = None
        self._server = None
        self._thread = None
        self._view = P01NativeView(self.native / "plant-evidence/hpc",
                                   self.native / "hpc-evidence/plant-hpc-uart.log")

    def snapshot(self):
        with self._lock:
            state, report = self._state, deepcopy(self._report)
        projection = (report or {}).get("observations", {}).get("projection")
        value = projection if state == "COMPLETED" and projection is not None else self._view.snapshot()
        if state == "COMPLETED" and projection is not None:
            value["evidence_sha256"] = digest(canonical(report) + b"\n")
        value["demo_run_id"] = self.run_id
        value["state"] = state
        value["time_basis"] = "application grant ms (not shared emulator clock)"
        value["delivery"]["demo_state"] = state
        if state in ("FAILED", "CANCELLED"):
            value["quality"] = "HISTORICAL_INCOMPLETE"
        if report is not None:
            value["delivery"]["native_result"] = report["native_execution"]
        return value

    def open_viewer(self):
        from .reference_studio import StudioRun, make_server
        with self._lock:
            require(self._server is None, "viewer already open")
            self._server = make_server(StudioRun(), p01_provider=self)
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
            return f"http://127.0.0.1:{self._server.server_port}/p01/"

    def viewer_url(self):
        with self._lock:
            server = self._server
        if server is not None:
            return f"http://127.0.0.1:{server.server_port}/p01/"
        return self.open_viewer()

    def report(self):
        with self._lock:
            return deepcopy(self._report)

    def close_viewer(self):
        with self._lock:
            server, thread = self._server, self._thread
            self._server = self._thread = None
        if server is not None:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def cancel(self):
        """Cancel an unfinished attempt; a committed terminal result is immutable."""
        with self._lock:
            if self._state in TERMINAL:
                return False
            self._cancel.set()
            return True

    def _finish(self, report, state, created):
        # Linearize completion and cancellation under the same lock. In
        # particular, a cancel received during oracle evaluation or cleanup
        # must not publish a completed native campaign.
        with self._lock:
            if state == "COMPLETED" and self._cancel.is_set():
                state = "CANCELLED"
                report["native_execution"] = "CANCELLED"
                report["error"] = "native run cancelled before publication"
            report["state"] = state
            if created:
                try:
                    write_new(self.output / "campaign.json", canonical(report) + b"\n")
                except Exception as error:
                    state = report["state"] = "FAILED"
                    report["native_execution"] = "FAILED"
                    report["publication_error"] = str(error)
            self._state, self._report = state, deepcopy(report)

    def run(self):
        with self._lock:
            require(self._state == "CONFIGURED", "fresh run required")
            self._state = "RUNNING"
        process = None
        state = "FAILED"
        report = {"schema": SCHEMA, "source_commit": self.commit, "run_id": self.run_id,
                  "scenario": "P01_NETWORK_AND_THERMAL_FIXED", "native_execution": "NOT RUN",
                  "acceptance": "NOT RUN", "physical_timing": "NOT ASSERTED",
                  "source_authentication": "NOT VERIFIED"}
        created = False
        admitted = False
        try:
            require(not self._cancel.is_set(), "cancelled before preflight")
            report["selected"] = preflight(self.source, self.commit)
            admitted = True
            self.output.mkdir(mode=0o700, exist_ok=False)
            created = True
            require(not self._cancel.is_set(), "cancelled before native launch")
            argv = ["bash", str(self.source / RUNNER), "--output", str(self.native)]
            if self.project is not None:
                project_path = self.output / "project.json"
                payload = canonical(self.project) + b"\n"
                write_new(project_path, payload)
                report["project_sha256"] = digest(payload)
                report["project_name"] = self.project["name"]
            if self.scenario is not None:
                scenario_path = self.output / "scenario.json"
                payload = canonical(self.scenario) + b"\n"
                write_new(scenario_path, payload)
                report["scenario"] = "P01_NETWORK_AND_CONFIGURED_DEMAND"
                report["scenario_sha256"] = digest(payload)
                argv += ["--scenario", str(scenario_path)]
            with (self.output / "runner.log").open("xb") as log:
                process = subprocess.Popen(
                    argv,
                    cwd=self.source, stdin=subprocess.DEVNULL, stdout=log,
                    stderr=subprocess.STDOUT, start_new_session=True)
                report["native_execution"] = "STARTED"
                deadline = time.monotonic() + self.timeout
                while process.poll() is None:
                    if self._cancel.wait(0.2):
                        raise RuntimeError("native run cancelled")
                    if time.monotonic() >= deadline:
                        raise TimeoutError("native campaign timeout")
                require(process.returncode == 0, "native runner failed; inspect runner.log")
            require(not self._cancel.is_set(), "native run cancelled")
            require(preflight(self.source, self.commit) == report["selected"],
                    "native source, tool or image identity changed")
            if self.project is not None:
                require(hash_file(project_path) == report["project_sha256"], "project changed during execution")
            if self.scenario is not None:
                require(hash_file(scenario_path) == report["scenario_sha256"], "scenario changed during execution")
                report["observations"] = verify_output(self.native, len(self.scenario["demands"]))
            else:
                report["observations"] = verify_output(self.native)
            report["native_execution"] = "PASS_SCOPED"
            state = "COMPLETED"
        except (Exception, KeyboardInterrupt) as error:
            if isinstance(error, KeyboardInterrupt):
                self._cancel.set()
            report["error"] = str(error) or type(error).__name__
            state = "CANCELLED" if self._cancel.is_set() else "FAILED"
            if report["native_execution"] != "NOT RUN":
                report["native_execution"] = state
        finally:
            if process is not None:
                try:
                    stop_process(process)
                except Exception as error:
                    state, report["native_execution"] = "FAILED", "FAILED"
                    report["cleanup_error"] = str(error)
            if admitted:
                try:
                    require_loopback(self.source)
                    report["network_cleanup"] = "LOOPBACK_ONLY"
                except Exception as error:
                    state, report["native_execution"] = "FAILED", "FAILED"
                    report["cleanup_error"] = str(error)
            self._finish(report, state, created)
        return report


def compare(first, second):
    require(type(first) is dict and type(second) is dict, "two completed native reports required")
    require(all(report.get("state") == "COMPLETED"
                and report.get("native_execution") == "PASS_SCOPED"
                and report.get("network_cleanup") == "LOOPBACK_ONLY"
                and report.get("acceptance") == "NOT RUN"
                and isinstance(report.get("run_id"), str) and bool(report["run_id"])
                and isinstance(report.get("source_commit"), str)
                and len(report["source_commit"]) == 40
                and all(c in "0123456789abcdef" for c in report["source_commit"])
                and type(report.get("selected")) is dict
                and type(report.get("observations")) is dict
                and type(report["observations"].get("logical_observations")) is list
                and bool(report["observations"]["logical_observations"])
                for report in (first, second)), "completed scoped native execution required")
    require(first["run_id"] != second["run_id"]
            and first["source_commit"] == second["source_commit"]
            and first["selected"] == second["selected"]
            and first.get("scenario_sha256") == second.get("scenario_sha256")
            and first.get("project_sha256") == second.get("project_sha256"), "incompatible native runs")
    require(first["observations"]["logical_observations"] == second["observations"]["logical_observations"],
            "native logical observations differ")
    return {"schema": "zarc.studio-p01-repeat/1", "run_ids": [first["run_id"], second["run_id"]],
            "source_commit": first["source_commit"], "logical_replay": "MATCH",
            "scope": "SELECTED_NETWORK_AND_THERMAL_FIXTURE", "acceptance": "NOT RUN"}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--second-output", type=Path, help="Optional fresh repeat output")
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--scenario", type=Path, help="Optional bounded native demand schedule JSON")
    parser.add_argument("--project", type=Path, help="Optional revision-bound native vehicle project")
    args = parser.parse_args(argv)
    try:
        first = P01Demo(args.source, args.commit, args.output, args.timeout, scenario=args.scenario, project=args.project)
        second = (P01Demo(args.source, args.commit, args.second_output, args.timeout, scenario=args.scenario, project=args.project)
                  if args.second_output is not None else None)
        if second is not None:
            require(first.output != second.output and first.output not in second.output.parents
                    and second.output not in first.output.parents, "repeat outputs must be independent")
        result = first.run()
        print(json.dumps({key: result[key] for key in ("run_id", "state", "native_execution", "acceptance")}))
        if result["state"] != "COMPLETED":
            return 130 if result["state"] == "CANCELLED" else 1
        if second is not None:
            repeated = second.run()
            if repeated["state"] != "COMPLETED":
                print(json.dumps({"state": repeated["state"], "error": repeated.get("error")}))
                return 130 if repeated["state"] == "CANCELLED" else 1
            record = compare(result, repeated)
            write_new(second.output / "comparison.json", canonical(record) + b"\n")
            print(json.dumps(record))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("P01 demo refused: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
