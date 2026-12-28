"""Typed, step-driven P01 native Renode session owned by a trusted local host."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from threading import RLock
import time
from uuid import uuid4

from ._utilities import require, integer
from .lockstep_native_campaign import check_source, require_loopback, hash_file, stop_group, robot_pass
from .p01_build_inventory import ROLES, verify_build_inventory

MODE = "p01-renode-live"
SCHEMA = "zarc.p01-interactive/1"
SUITE = "simulation/renode/p01-interactive.robot"
DRIVER = "simulation/renode/p01_interactive_driver.py"
CASE = "Operate Native P01 Session"
GENESIS_NODES = ("hpc", "front-left", "front-right", "rear-left", "rear-right", "cabin")
ZONE_BUS = {"front": "frontbus", "rear": "rearbus"}
MAX_MESSAGE = 65536
MAX_COMMANDS = 2048
MAX_GRANTS = 256
OPERATIONS = ("step", "native_stimulus", "inject_fault", "restore_fault", "stop")
_SAFE_PATH = re.compile(r"[A-Za-z0-9/._-]+")


def validate_operation(operation, arguments):
    require(type(operation) is str and operation in OPERATIONS and type(arguments) is dict,
            f"operation {operation!r} with arguments of type {type(arguments).__name__}: unsupported P01 operation; expected one of {OPERATIONS} and a dict of arguments")
    if operation in ("step", "stop"):
        require(not arguments, "unexpected operation arguments")
    elif operation == "native_stimulus":
        require(set(arguments) == {"node_id", "port", "value"}
                and type(arguments["node_id"]) is str and arguments["node_id"] in ROLES
                and arguments["port"] == "button" and type(arguments["value"]) is bool,
                "P01 stimulus requires an actual P01 node and boolean button")
    else:
        require(set(arguments) == {"node_id", "fault"}
                and type(arguments["node_id"]) is str and arguments["node_id"] in ZONE_BUS
                and arguments["fault"] == "can-disconnect",
                "P01 fault requires front/rear CAN endpoint")
    return deepcopy(arguments)


def write_message(path, value):
    """Atomic and bounded mailbox publication in a private host-owned directory."""
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    require(len(raw) <= MAX_MESSAGE, "P01 mailbox message too large")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_message(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"mailbox member {key!r}: duplicate mailbox field; expected each key once per message")
            result[key] = value
        return result
    require(path.is_file() and not path.is_symlink(), f"mailbox path {path}: invalid mailbox file; expected an existing regular file that is not a symlink")
    with path.open("rb") as stream:
        raw = stream.read(MAX_MESSAGE + 1)
    require(0 < len(raw) <= MAX_MESSAGE, f"mailbox read {len(raw)} bytes: invalid mailbox size; expected 1..{MAX_MESSAGE} bytes")
    return json.loads(raw, object_pairs_hook=unique)


def capabilities():
    return {"clock": "P01_REQUESTED_GRANT_MS", "step": True, "stimulus": True,
            "batch": False, "observation_origin": "NATIVE_LIVE",
            "fidelity": "P01 selected firmware and peripheral commands",
            "device_coverage": ["GPIO button", "CAN endpoint disconnect", "UART", "ADC", "Ethernet virtual switch"],
            "limitations": ["four P01 embedded nodes only; no HPC in this profile",
                            "no mapping to Genesis zone IDs", "no continuous or shared clock",
                            "thermal plant is a bounded model, not vehicle dynamics",
                            "no physical timing, OTA or ECU reset"],
            "progress_scope": "NATIVE_RUNNER_STATUS",
            "native_stimulus_scope": "P01_GPIO_BUTTON",
            "pause_resume_scope": "UNSUPPORTED",
            "reset_scope": "FRESH_OUTPUT_AND_CONFIGURATION",
            "native_firmware": "PINNED_P01_ELF"}


class P01InteractiveSession:
    """One bounded private Renode process; grants and captures are not acceptance."""

    def __init__(self, value):
        require(type(value) is dict and set(value) == {
            "source_root", "source_commit", "renode", "output", "lifetime_seconds"},
            "invalid P01 interactive configuration")
        for key in ("source_root", "renode", "output"):
            require(type(value[key]) is str and _SAFE_PATH.fullmatch(value[key])
                    and Path(value[key]).is_absolute(), "simple absolute native path required: " + key)
        self.source, self.renode, self.output = [
            Path(value[key]).resolve() for key in ("source_root", "renode", "output")]
        require(all(_SAFE_PATH.fullmatch(str(p)) for p in (self.source, self.renode, self.output)),
                "resolved native paths must be simple ASCII paths")
        self.commit = value["source_commit"]
        require(type(self.commit) is str and re.fullmatch(r"[a-f0-9]{40}", self.commit),
                "exact source revision required")
        self.lifetime = value["lifetime_seconds"]
        require(integer(self.lifetime, 60, 1800), "invalid P01 interactive lifetime")
        require(not self.output.exists() and self.output.parent.is_dir()
                and all(self.output != p and p not in self.output.parents
                        and self.output not in p.parents for p in (self.source, self.renode)),
                "fresh independent native output required")
        self.lock = RLock()
        self.process = None
        self.sequence = 0
        self.run_id = uuid4().hex
        self.state = "CONFIGURED"
        self.failure = None
        self.latest = None
        self.selected = None
        self.retained = None
        self.deadline = None

    def _identity(self):
        check_source(self.source, self.commit)
        require_loopback(self.source)
        identities = verify_build_inventory(self.source, self.commit, include_hpc=False)
        files = {path: self.source / path for path in (SUITE, DRIVER, "simulation/renode/nucleo_h743zi.repl",
                 "simulation/virtual-lab/models/vehicle-plant/p01_thermal.py")}
        for path in ("renode", "renode-test", "platforms/cpus/stm32h743.repl", "platforms/cpus/stm32h7.repl"):
            files["renode/" + path] = self.renode / path
        require(all(os.access(self.renode / name, os.X_OK) for name in ("renode", "renode-test")),
                "native Renode executables unavailable")
        identities.update({name: hash_file(path) for name, path in files.items()})
        return identities

    def observe(self):
        with self.lock:
            return {"schema": "zarc.provider-session/1", "provider_mode": MODE,
                    "state": self.state, "provider_observation": {
                        "schema": SCHEMA, "run_id": self.run_id, "sequence": self.sequence,
                        "profile": "P01_EMBEDDED", "node_ids": list(ROLES),
                        "genesis_node_ids": list(GENESIS_NODES), "genesis_execution": "NOT SUPPORTED",
                        "source_commit": self.commit, "artifact_sha256": deepcopy(self.selected),
                        "output": str(self.output), "native": deepcopy(self.latest),
                        "retained_sha256": deepcopy(self.retained),
                        "observation_quality": "PROVISIONAL_NATIVE" if self.state == "PAUSED"
                            else "HISTORICAL_INCOMPLETE" if self.state == "FAILED"
                            else "RETAINED_CAPTURE" if self.state == "STOPPED" else "NOT RUN"},
                    "batch_report": None, "failure": deepcopy(self.failure), "acceptance": "NOT RUN"}

    def _cleanup(self):
        if self.process is not None:
            stop_group(self.process)
        require_loopback(self.source)

    def _fail(self, operation, error):
        self.state = "FAILED"
        self.failure = {"operation": operation, "type": type(error).__name__,
                        "message": str(error)[:300], "recovery": "FRESH_CONFIGURATION"}
        if self.process is not None:
            try:
                self._cleanup()
            except Exception as cleanup:
                self.failure["cleanup_error"] = str(cleanup)[:300]

    def _reply(self, seq, operation, timeout):
        until = min(self.deadline, time.monotonic() + timeout)
        path = self.output / "response.json"
        while time.monotonic() < until:
            if path.exists():
                result = read_message(path)
                require(type(result) is dict and set(result) == {"schema", "sequence", "operation", "ok", "observation", "error"}
                        and result["schema"] == SCHEMA and type(result["sequence"]) is int
                        and result["sequence"] <= seq, "invalid P01 native response")
                if result["sequence"] == seq:
                    require(result["operation"] == operation and result["ok"] is True
                            and type(result["observation"]) is dict and result["error"] is None,
                            "native command refused or failed: " + str(result["error"])[:200])
                    return result["observation"]
            require(self.process.poll() is None, "native runner exited before replying")
            time.sleep(.05)
        raise TimeoutError("native response deadline exceeded")

    def start(self):
        with self.lock:
            require(self.state == "CONFIGURED", "fresh P01 configuration required")
            try:
                self.selected = self._identity()
                self.output.mkdir(mode=0o700, exist_ok=False)
                write_message(self.output / "identity.json", self.selected)
                env = dict(os.environ, PATH=str(self.renode) + os.pathsep + os.environ.get("PATH", ""),
                           PYTHONPATH=os.pathsep.join((str(self.source / "src"), str(self.source))))
                args = [str(self.renode / "renode-test"), "--results-dir", str(self.output / "robot-results"),
                        "--variable", "CONTROL:" + str(self.output),
                        "--variable", "ROOT:" + str(self.source),
                        "--variable", "LIFETIME:" + str(self.lifetime), str(self.source / SUITE)]
                self.deadline = time.monotonic() + self.lifetime
                with (self.output / "runner.log").open("xb") as log:
                    self.process = subprocess.Popen(args, cwd=self.output, env=env, stdin=subprocess.DEVNULL,
                                                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                self.latest = self._reply(0, "start", 120)
                self.state = "PAUSED"
            except BaseException as error:
                self._fail("start", error)
                raise
            return self.observe()

    def operate(self, operation, arguments=None):
        with self.lock:
            arguments = validate_operation(operation, {} if arguments is None else arguments)
            require(self.state == "PAUSED", "P01 session is not ready for a native command")
            require(self.sequence < MAX_COMMANDS - (0 if operation == "stop" else 1), "native command limit reached")
            if operation == "step":
                require(self.latest["requested_grants"] < MAX_GRANTS, "native grant limit reached")
            if operation in ("inject_fault", "restore_fault"):
                require(self.latest["confirmed_can_commands"][arguments["node_id"]]
                        != (operation == "restore_fault"), "fault already in requested state")
            try:
                self.sequence += 1
                write_message(self.output / "request.json", {"schema": SCHEMA, "sequence": self.sequence,
                              "operation": operation, "arguments": arguments})
                self.latest = self._reply(self.sequence, operation, 60)
                if operation == "stop":
                    require(self.process.wait(timeout=30) == 0, "native runner did not close normally")
                    self._cleanup()
                    # Robot completion is the runtime harness verdict, not qualification.
                    candidates = [self.output / "robot_output.xml", self.output / "robot-results" / "robot_output.xml"]
                    path = next((p for p in candidates if p.is_file()), None)
                    require(path is not None, "native harness report missing")
                    report_sha = robot_pass(path, CASE)
                    require(self._identity() == self.selected, "source or native artifact changed")
                    self.retained = {str(path.relative_to(self.output)): report_sha}
                    for name in ("operations.jsonl", "runner.log", *(role + ".uart" for role in ROLES)):
                        self.retained[name] = hash_file(self.output / name)
                    self.state = "STOPPED"
                    write_message(self.output / "session.json", self.observe())
            except BaseException as error:
                self._fail(operation, error)
                raise
            return self.observe()

    def refresh(self):
        with self.lock:
            if self.state == "PAUSED" and (self.process.poll() is not None or time.monotonic() >= self.deadline):
                self._fail("progress", RuntimeError("native session expired or exited"))
            return self.observe()

    def close(self):
        with self.lock:
            if self.state == "PAUSED":
                return self.operate("stop")
            if self.state == "FAILED" and self.process is not None:
                self._cleanup()
            return self.observe()
