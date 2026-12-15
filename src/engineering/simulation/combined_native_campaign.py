"""Studio entry point to the existing native Renode/SIL Kit/QEMU fixture.

The source checkout must already contain the selected provisioned native
builds. Only the exact combined Robot scenario is executed. QEMU acknowledges
guest logical grants, not an absolute emulator clock.
"""
# SPDX-License-Identifier: Apache-2.0
import os
from pathlib import Path
import runpy

from .lockstep_native_campaign import (
    canonical, check_source, digest, execute, hash_file, identity, read,
    require, require_loopback, write_new)
from .native_progress import stage

SCHEMA = "zarc.studio-combined-native-config/1"
INPUTS = {
    "renode_firmware": "build/lockstep-data-firmware/zephyr/zephyr.elf",
    "qemu_firmware": "build/runtime-qemu-firmware/zephyr/zephyr.elf",
    "combined_bridge": "build/runtime-lockstep/zarc-runtime-combined",
    "robot_suite": "simulation/providers/runtime-lockstep/combined.robot",
    "board_model": "simulation/renode/nucleo_h743zi.repl",
    "verifier": "simulation/providers/runtime-lockstep/verify_native_runtime.py",
}


def configuration(value):
    require(type(value) is dict and set(value) == {
        "schema", "source_root", "source_commit", "renode", "registry", "qemu_binary",
        "output", "repeats", "timeout"}
        and value["schema"] == SCHEMA, "invalid combined campaign configuration")
    require(identity(value["source_commit"], 40), "invalid source revision")
    require(type(value["repeats"]) is int and 2 <= value["repeats"] <= 4,
            "require two to four independent native executions")
    require(type(value["timeout"]) is int and 30 <= value["timeout"] <= 600,
            "invalid native run timeout")
    paths = {}
    for key in ("source_root", "renode", "registry", "qemu_binary", "output"):
        path = value[key]
        require(isinstance(path, (str, Path)) and bool(str(path)), "invalid native path")
        paths[key] = Path(path).resolve()
    return {**value, **paths}


def selected(config):
    source, renode = config["source_root"], config["renode"]
    files = {key: source / path for key, path in INPUTS.items()}
    files.update(renode_test=renode / "renode-test", renode=renode / "renode",
                 cpu_model=renode / "platforms/cpus/stm32h743.repl",
                 common_model=renode / "platforms/cpus/stm32h7.repl",
                 registry=config["registry"], qemu=config["qemu_binary"])
    for key in ("combined_bridge", "renode_test", "renode", "registry", "qemu"):
        require(os.access(files[key], os.X_OK), "selected executable unavailable: " + key)
        require(files[key].suffix.lower() != ".py", "native executable required")
    return {key: hash_file(path) for key, path in files.items()}


def run(value):
    stage("PREFLIGHT")
    require(os.name == "posix", "combined native campaign requires a POSIX host")
    config = configuration(value)
    source, renode, registry, qemu, output = (config[key] for key in
        ("source_root", "renode", "registry", "qemu_binary", "output"))
    commit = config["source_commit"]
    require(not output.exists() and all(output != root and root not in output.parents
            for root in (source, renode, registry.parent, qemu.parent)),
            "output must be new and outside source and toolchain")
    require_loopback(source)
    check_source(source, commit)
    hashes = selected(config)
    # Reuse the repository's exact native grant and UART oracle, rather than
    # declaring success from Robot exit or a single marker.
    parser = runpy.run_path(str(source / INPUTS["verifier"]), run_name="zarc_studio_native_verifier")
    output.mkdir(parents=True, exist_ok=False)
    write_new(output / "selected-identities.json", canonical(hashes) + b"\n")
    results = []
    reference = None
    for index in range(config["repeats"]):
        stage("NATIVE_RUN_" + str(index + 1))
        require_loopback(source)
        check_source(source, commit)
        require(selected(config) == hashes, "selected native inputs changed")
        logs = output / f"run-{index + 1:02d}"
        capture = logs / "capture"
        capture.mkdir(parents=True)
        robot_sha = execute(source, renode, registry, logs, capture, config["timeout"], qemu=qemu)
        stage("VALIDATE_RUN_" + str(index + 1))
        require(selected(config) == hashes, "selected native inputs changed during execution")
        check_source(source, commit)
        grants = read(capture / "grants.txt", 2 * 1024**2)
        uart = read(capture / "native.uart", 2 * 1024**2)
        findings = parser["combined_grants"](grants.decode("utf-8"))
        parser["uart_markers"](uart.decode("utf-8"), ("ZARC-SILKIT ECHO MATCHED",), "ZARC-SILKIT FAIL")
        logical = {key: value for key, value in findings.items() if key != "captured_ns"}
        if reference is None:
            reference = logical
        require(logical == reference, "combined logical replay mismatch")
        results.append({"id": logs.name, "grants": findings, "robot_sha256": robot_sha,
                        "grants_sha256": digest(grants), "uart_sha256": digest(uart)})
    stage("RETAIN_REPORT")
    record = {"schema": "zarc.studio-combined-native-run/1", "source_commit": commit,
              "input_sha256": hashes, "runs": results, "logical_replay": "MATCH",
              "providers": {"renode": "EMULATOR_VIRTUAL_NS", "silkit": "COORDINATED_GRANT_NS",
                            "qemu": "GUEST_APPLICATION_GRANT_NS"},
              "synchronization": "SELECTED_NATIVE_SCALAR_EXCHANGE",
              "native_stimulus": "FIXED_CAN_RESPONSE_FROM_QEMU_TRANSFORM",
              "exact_native_capture_time": "NOT ASSERTED",
              "physical_timing": "NOT ASSERTED", "independent_authentication": "NOT VERIFIED",
              "acceptance": "NOT RUN"}
    write_new(output / "campaign.json", canonical(record) + b"\n")
    return record


class CombinedSession:
    """One bounded selected synchronization campaign in the common coordinator."""

    def __init__(self, value):
        self._configuration = configuration(value)
        self._state = "CONFIGURED"
        self._report = None

    def observe(self):
        from copy import deepcopy
        return {"schema": "zarc.provider-session/1", "provider_mode": "combined-native",
                "state": self._state, "provider_observation": None,
                "batch_report": deepcopy(self._report), "acceptance": "NOT RUN"}

    def run_batch(self):
        require(self._state == "CONFIGURED", "fresh combined configuration required")
        self._state = "RUNNING"
        try:
            report = run(self._configuration)
            require(type(report) is dict and report.get("acceptance") == "NOT RUN"
                    and report.get("logical_replay") == "MATCH", "invalid combined campaign report")
            self._report = report
            self._state = "COMPLETED"
            return self.observe()
        except BaseException:
            self._report = None
            self._state = "FAILED"
            raise
