"""Studio-owned lifecycle adapter for the six-node native Genesis bench.

This adapter controls an isolated virtual session. Monitor dispatch, process
liveness and captured central reports are distinct from verified GPIO actuation,
OAIF wire interoperability, common virtual time, or release acceptance.
"""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

from ._utilities import require, integer
from .lockstep_native_campaign import check_source, hash_file
from .genesis_capture import ROLES, MAX_CAPTURE, inspect

MODE = "genesis-network-live"
SCHEMA = "zarc.genesis-live-provider/1"
RUNNER = "simulation/renode/genesis_network_session.py"
MAX_RESPONSE = 16384
MAX_COMMANDS = 2048
HEX = re.compile(r"[0-9a-f]{64}")
PATH = re.compile(r"/[A-Za-z0-9_./-]+")
INTERFACE = re.compile(r"[A-Za-z0-9_-]{1,15}")
OPERATIONS = ("native_stimulus", "pause", "resume", "stop")


def capabilities():
    return {
        "clock": "INDEPENDENT_PROVIDER_CLOCKS", "step": False,
        "stimulus": True, "batch": False, "observation_origin": "NATIVE_LIVE",
        "fidelity": "five Zephyr zones and Linux central virtual GPIO bench",
        "device_coverage": ["GPIO monitor dispatch", "virtual Ethernet", "central UART"],
        "limitations": ["UDP bench is not OAIF typed transport",
                        "monitor dispatch is not device readback",
                        "Renode pause does not pause QEMU",
                        "no common virtual clock or physical timing"],
        "progress_scope": "HOST_PROCESS_LIVENESS_ONLY",
        "native_stimulus_scope": "RENODE_GPIO_BUTTON_DISPATCH",
        "pause_resume_scope": "RENODE_ONLY_DISPATCH",
        "reset_scope": "FRESH_OUTPUT_AND_CONFIGURATION",
        "native_firmware": "PINNED_GENESIS_IMAGE_INVENTORY",
    }


def command(operation, arguments):
    require(type(operation) is str and operation in OPERATIONS
            and type(arguments) is dict, "unsupported Genesis live operation")
    if operation == "native_stimulus":
        require(set(arguments) == {"node_id", "port", "value"}
                and type(arguments["node_id"]) is str and arguments["node_id"] in ROLES
                and arguments["port"] == "button" and type(arguments["value"]) is bool,
                "Genesis stimulus requires a reference zone and boolean button")
        return {"action": "set-button", "zone": arguments["node_id"],
                "pressed": arguments["value"]}
    require(not arguments, "unexpected Genesis operation arguments")
    return {"action": {"pause": "pause-renode", "resume": "run-renode",
                       "stop": "stop"}[operation]}


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate native response key")
        result[key] = value
    return result


class GenesisLiveSession:
    """Bounded single native session; only the trusted runner owns emulators."""

    def __init__(self, value):
        fields = {"source_root", "source_commit", "artifacts", "manifest_sha256",
                  "output", "renode", "renode_sha256", "qemu", "qemu_sha256",
                  "bridge", "renode_tap", "qemu_tap", "lifetime_seconds"}
        require(type(value) is dict and set(value) == fields,
                "invalid Genesis live configuration")
        for key in ("source_root", "artifacts", "output", "renode", "qemu"):
            require(type(value[key]) is str and PATH.fullmatch(value[key]),
                    "simple absolute path required: " + key)
        self.source, self.artifacts, self.output, self.renode, self.qemu = [
            Path(value[key]).resolve() for key in
            ("source_root", "artifacts", "output", "renode", "qemu")]
        require(all(PATH.fullmatch(str(p)) for p in (self.source, self.artifacts,
                    self.output, self.renode, self.qemu)), "unsafe resolved path")
        require(not self.output.exists() and self.output.parent.is_dir()
                and all(self.output != p and p not in self.output.parents
                        and self.output not in p.parents
                        for p in (self.source, self.artifacts, self.renode, self.qemu)),
                "fresh independent Genesis output required")
        self.commit = value["source_commit"]
        require(type(self.commit) is str and re.fullmatch(r"[a-f0-9]{40}", self.commit),
                "exact source revision required")
        for key in ("manifest_sha256", "renode_sha256", "qemu_sha256"):
            require(type(value[key]) is str and HEX.fullmatch(value[key]),
                    "independent SHA-256 required: " + key)
        interfaces = [value[key] for key in ("bridge", "renode_tap", "qemu_tap")]
        require(all(type(v) is str and INTERFACE.fullmatch(v) for v in interfaces)
                and len(set(interfaces)) == 3, "invalid isolated interface identities")
        require(integer(value["lifetime_seconds"], 60, 1800), "invalid Genesis lifetime")
        self.config = deepcopy(value)
        self.run_id = uuid4().hex
        self.state = "CONFIGURED"
        self.process = None
        self.stderr = None
        self.buffer = b""
        self.deadline = None
        self.sequence = 0
        self.latest = None
        self.retained = None
        self.capture = None
        self.capture_error = None
        self.failure = None

    def observe(self):
        return {"schema": "zarc.provider-session/1", "provider_mode": MODE,
                "state": self.state, "provider_observation": {
                    "schema": SCHEMA, "run_id": self.run_id, "sequence": self.sequence,
                    "node_ids": ["hpc", *ROLES], "source_commit": self.commit,
                    "output": str(self.output), "native": deepcopy(self.latest),
                    "retained": deepcopy(self.retained), "capture": deepcopy(self.capture),
                    "capture_error": self.capture_error,
                    "observation_quality": "DISPATCH_OR_LIVENESS_ONLY" if self.state == "RUNNING"
                    else "RETAINED_CAPTURE" if self.capture is not None
                    else "HISTORICAL_INCOMPLETE" if self.state == "FAILED" else "NOT RUN",
                    "oaif_wire_interoperability": "NOT ESTABLISHED",
                    "cross_provider_sync": "NOT ASSERTED"},
                "batch_report": None, "failure": deepcopy(self.failure), "acceptance": "NOT RUN"}

    def _identity(self):
        check_source(self.source, self.commit)
        manifest = self.artifacts / "images.sha256"
        require(manifest.is_file() and not manifest.is_symlink()
                and manifest.stat().st_size <= 4096
                and hash_file(manifest) == self.config["manifest_sha256"],
                "native image manifest pin mismatch")
        for key, path in (("renode", self.renode), ("qemu", self.qemu)):
            require(path.is_file() and os.access(path, os.X_OK)
                    and hash_file(path) == self.config[key + "_sha256"],
                    "native executable pin mismatch: " + key)

    def _read(self, timeout):
        until = time.monotonic() + timeout
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            while b"\n" not in self.buffer:
                remaining = until - time.monotonic()
                require(remaining > 0 and selector.select(remaining),
                        "native response deadline exceeded")
                chunk = os.read(self.process.stdout.fileno(), 4096)
                require(chunk, "native runner closed before replying")
                self.buffer += chunk
                require(len(self.buffer) <= MAX_RESPONSE + 4096,
                        "native response exceeded bound")
        raw, self.buffer = self.buffer.split(b"\n", 1)
        require(0 < len(raw) <= MAX_RESPONSE, "native response size")
        result = json.loads(raw, object_pairs_hook=unique)
        require(type(result) is dict and type(result.get("state")) is str,
                "invalid native response")
        return result

    def _send(self, request):
        require(self.process.poll() is None, "native runner is not alive")
        raw = json.dumps(request, separators=(",", ":"), allow_nan=False).encode("ascii") + b"\n"
        self.process.stdin.write(raw)
        self.process.stdin.flush()
        result = self._read(15)
        require(result.get("state") != "REFUSED", "native operation refused: " + str(result.get("reason"))[:200])
        return result

    def _cleanup(self):
        if self.process is not None:
            if self.process.poll() is None:
                # The runner handles SIGTERM and owns cleanup of both emulator groups.
                self.process.terminate()
                try:
                    self.process.wait(timeout=20)
                except subprocess.TimeoutExpired as error:
                    raise RuntimeError("native runner cleanup unconfirmed") from error
            for stream in (self.process.stdin, self.process.stdout):
                if stream is not None:
                    stream.close()
        if self.stderr is not None:
            self.stderr.close()
            self.stderr = None

    def _fail(self, operation, error):
        self.state = "FAILED"
        self.failure = {"operation": operation, "type": type(error).__name__,
                        "message": str(error)[:300], "recovery": "FRESH_CONFIGURATION"}
        if self.stderr is not None:
            try:
                self.stderr.seek(0, os.SEEK_END)
                self.stderr.seek(max(0, self.stderr.tell() - 2048))
                self.failure["runner_stderr_tail"] = self.stderr.read(2048).decode("utf-8", errors="replace")
            except OSError:
                pass
        try:
            self._cleanup()
        except Exception as cleanup:
            self.failure["cleanup_error"] = str(cleanup)[:300]

    def _finish(self, record):
        require(record.get("state") == "STOPPED" and record.get("acceptance") == "NOT RUN",
                "native runner did not report a stopped session")
        require(self.process.wait(timeout=20) == 0, "native runner exited unsuccessfully")
        self._identity()
        self.retained = deepcopy(record)
        try:
            pin = record.get("hpc_capture_sha256")
            require(type(pin) is str and HEX.fullmatch(pin), "missing central capture identity")
            path = self.output / "hpc-uart.log"
            require(path.is_file() and not path.is_symlink(), "regular central capture required")
            with path.open("rb") as stream:
                raw = stream.read(MAX_CAPTURE + 1)
            report = inspect(raw, pin)
            payload = (json.dumps(report, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
            with (self.output / "capture-report.json").open("xb") as stream:
                stream.write(payload)
            self.capture = {key: value for key, value in report.items() if key != "rounds"}
            self.capture.update(report_sha256=hashlib.sha256(payload).hexdigest(),
                                latest_completed_round=report["rounds"][-1] if report["rounds"] else None)
        except (ValueError, OSError) as exc:
            self.capture = None
            self.capture_error = str(exc)[:300]
        self._cleanup()
        self.state = "STOPPED"

    def start(self):
        require(self.state == "CONFIGURED", "fresh Genesis configuration required")
        try:
            self._identity()
            args = [sys.executable, "-u", str(self.source / RUNNER)]
            for flag, value in (("source", self.source), ("artifacts", self.artifacts),
                                ("output", self.output), ("renode", self.renode), ("qemu", self.qemu)):
                args.extend(["--" + flag, str(value)])
            for key in ("renode_sha256", "qemu_sha256", "bridge", "renode_tap", "qemu_tap"):
                args.extend(["--" + key.replace("_", "-"), self.config[key]])
            args.extend(["--duration", str(self.config["lifetime_seconds"])])
            self.stderr = tempfile.TemporaryFile()
            self.process = subprocess.Popen(args, cwd=self.source, stdin=subprocess.PIPE,
                                            stdout=subprocess.PIPE, stderr=self.stderr,
                                            start_new_session=True)
            started = self._read(45)
            self.deadline = time.monotonic() + self.config["lifetime_seconds"]
            require(started.get("state") == "PROCESSES_STARTED"
                    and started.get("scope") == "HOST_PROCESS_LIVENESS_ONLY",
                    "native process startup not reported")
            self.latest = self._send({"action": "run-renode"})
            require(self.latest.get("state") == "DISPATCHED_NOT_OBSERVED"
                    and self.latest.get("action") == "run-renode", "run dispatch not reported")
            self.state = "RUNNING"
        except BaseException as error:
            self._fail("start", error)
            raise
        return self.observe()

    def operate(self, operation, arguments):
        request = command(operation, arguments)
        require(self.state == "RUNNING", "Genesis session is not running")
        require(self.sequence < MAX_COMMANDS - (0 if operation == "stop" else 1),
                "native command limit reached")
        try:
            self.sequence += 1
            reply = self._send(request)
            if operation == "stop":
                self._finish(reply)
            else:
                require(reply.get("state") == "DISPATCHED_NOT_OBSERVED"
                        and reply.get("action") == request["action"], "native dispatch not reported")
                self.latest = reply
        except BaseException as error:
            self._fail(operation, error)
            raise
        return self.observe()

    def refresh(self):
        if self.state == "RUNNING":
            try:
                if self.process.poll() is not None or time.monotonic() >= self.deadline:
                    self._finish(self._read(20))
                else:
                    reply = self._send({"action": "status"})
                    if reply.get("state") == "STOPPED":
                        self._finish(reply)
                    else:
                        require(reply.get("state") == "PROCESS_STATUS"
                                and reply.get("renode_alive") is True
                                and reply.get("hpc_alive") is True, "native process liveness not observed")
                        self.latest = reply
            except BaseException as error:
                self._fail("progress", error)
                raise
        return self.observe()

    def close(self):
        if self.state == "RUNNING":
            self.refresh()
            if self.state == "RUNNING":
                self.operate("stop", {})
        else:
            self._cleanup()
        return self.observe()
