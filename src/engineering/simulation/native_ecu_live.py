"""Independent live QEMU ECUs; local development SIL, not physical acceptance."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
from threading import Thread, Timer
import time

from ._utilities import require
from .native_ecu import profiles, inspect_image, _windows
from .qemu_native_evidence import file_identity, hex_value
from .virtual_lab import FunctionalVehicleLab

MAX_UART = 1024 * 1024
MAX_SNAPSHOT = 65536
MAX_QMP = 65536

_LIVE = {name: {**p, "executable": "qemu-system-arm" if p["isa"] == "arm"
                else "qemu-system-riscv32", "elf_bits": 32}
         for name, p in profiles().items()}
_LIVE["riscv-rv64"] = {
    "isa": "riscv", "cpu": "rv64", "board": "qemu_riscv64", "machine": "virt",
    "elf_machine": 243, "elf_bits": 64, "executable": "qemu-system-riscv64",
    "memory": {"ram": [0x80000000, 256 * 1024**2]}}
_LIVE["arm-m4"] = {
    "isa": "arm", "cpu": "cortex-m4", "board": "mps2/an386", "machine": "mps2-an386",
    "elf_machine": 40, "elf_bits": 32, "executable": "qemu-system-arm",
    "memory": {"flash": [0, 4 * 1024**2], "ram": [0x20000000, 4 * 1024**2]}}
# These are selected launch candidates, not independently qualified boards.


def live_profiles():
    return deepcopy(_LIVE)


def configure(configuration):
    require(type(configuration) is dict and set(configuration) ==
            {"profile", "cpu", "board", "functional", "memory", "ram_mib"},
            "invalid live ECU configuration")
    name = configuration["profile"]
    require(type(name) is str and name in _LIVE, "unknown live profile")
    profile = deepcopy(_LIVE[name])
    require(configuration["cpu"] == profile["cpu"] and configuration["board"] == profile["board"],
            "CPU/board mismatch")
    ram_mib = configuration["ram_mib"]
    if profile["isa"] == "riscv":
        require(type(ram_mib) is int and ram_mib in (32, 64, 128, 256),
                "RISC-V RAM must be 32, 64, 128 or 256 MiB")
        profile["memory"]["ram"][1] = ram_mib * 1024**2
    else:
        require(ram_mib is None, "ARM board has fixed memory")
    logical = FunctionalVehicleLab()
    logical.configure([configuration["functional"]])
    windows = _windows(profile, configuration["memory"])
    require(configuration["functional"]["isa"] == profile["isa"] and
            configuration["functional"]["memory_bytes"] <= sum(size for _, size in windows.values()),
            "functional declaration incompatible with native profile")
    return profile, windows


def validate_assignment(metadata, image, binary, profile, windows):
    """Validate identities against caller-pinned build metadata, not build authenticity."""
    require(type(metadata) is dict and set(metadata) ==
            {"source_commit", "image_sha256", "emulator_sha256", "board", "cpu", "toolchain"},
            "invalid build metadata")
    require(hex_value(metadata["source_commit"], 40) and
            hex_value(metadata["image_sha256"], 64) and
            hex_value(metadata["emulator_sha256"], 64), "invalid artifact identity")
    require(metadata["board"] == profile["board"] and metadata["cpu"] == profile["cpu"],
            "firmware build target mismatch")
    require(type(metadata["toolchain"]) is str and 0 < len(metadata["toolchain"]) <= 512,
            "missing build toolchain declaration")
    image, binary = Path(image), Path(binary)
    require(not image.is_symlink() and not binary.is_symlink(), "symlink artifact refused")
    image, binary = image.resolve(), binary.resolve()
    static = inspect_image(image, profile, windows)
    require(static["sha256"] == metadata["image_sha256"], "firmware digest mismatch")
    require(os.access(binary, os.X_OK) and binary.name == profile["executable"] and
            file_identity(binary, 512 * 1024**2)[0] == metadata["emulator_sha256"],
            "emulator identity or target mismatch")
    return image, binary, static


def command(binary, image, profile, ram_mib, qmp):
    args = [str(binary), "-cpu", profile["cpu"], "-machine", profile["machine"]]
    if profile["isa"] == "riscv":
        args += ["-bios", "none", "-m", str(ram_mib)]
    elif profile["machine"] == "lm3s6965evb":
        args += ["-vga", "none"]
    return args + ["-display", "none", "-monitor", "none", "-serial", "stdio",
                   "-nic", "none", "-S", "-no-shutdown", "-qmp",
                   "unix:" + str(qmp) + ",server=on,wait=off", "-kernel", str(image)]


class _QMP:
    """Private local connection with bounded messages and exact reply IDs."""

    def __init__(self, path, process):
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.stream = None
        self.sequence = 0
        try:
            until = time.monotonic() + 10
            while True:
                try:
                    self.socket.connect(str(path))
                    break
                except (FileNotFoundError, ConnectionRefusedError):
                    if process.poll() is not None or time.monotonic() >= until:
                        raise RuntimeError("local QMP startup failed")
                    time.sleep(.05)
            self.socket.settimeout(3)
            self.stream = self.socket.makefile("rb")
            require("QMP" in self._read(), "invalid QMP greeting")
            self.execute("qmp_capabilities")
        except BaseException:
            self.close()
            raise

    def _read(self):
        raw = self.stream.readline(MAX_QMP + 1)
        require(0 < len(raw) <= MAX_QMP and raw.endswith(b"\n"), "invalid QMP message")
        result = json.loads(raw)
        require(type(result) is dict, "invalid QMP object")
        return result

    def execute(self, name, arguments=None):
        require(name in ("qmp_capabilities", "query-status", "query-version", "cont", "stop",
                         "system_reset", "pmemsave"), "unsupported QMP operation")
        self.sequence += 1
        query = {"execute": name, "id": self.sequence}
        if arguments is not None:
            query["arguments"] = arguments
        self.socket.sendall(json.dumps(query).encode() + b"\n")
        until = time.monotonic() + 5
        for _ in range(128):
            self.socket.settimeout(max(.01, min(3, until - time.monotonic())))
            result = self._read()
            if "event" in result and time.monotonic() < until:
                continue
            require(result.get("id") == self.sequence and "return" in result and
                    "error" not in result, "QMP operation refused")
            return result["return"]
        raise RuntimeError("QMP reply missing")

    def close(self):
        if self.stream is not None:
            self.stream.close()
        self.socket.close()


class LiveECU:
    """Assign, open paused, resume, pause, reset, sample RAM, close.

    Only trusted local firmware and emulators; no physical devices, external
    networks, arbitrary monitor commands or synchronized time.
    """

    def __init__(self, configuration):
        self.profile, self.windows = configure(configuration)
        self.configuration = deepcopy(configuration)
        self._assignment = None
        self._state = "CONFIGURED"
        self._process = self._qmp = self._tmp = self._reader = self._timer = None
        self._output = None
        self._generation = 0
        self._capture_error = None
        self._snapshots = []
        self._version = None

    def assign(self, image, binary, metadata):
        require(self._process is None, "close the running ECU first")
        paths = validate_assignment(metadata, image, binary, self.profile, self.windows)
        self._assignment = (*paths, deepcopy(metadata))
        self._state = "LOADED"
        return self.observe()

    def _capture(self, process, output):
        try:
            with (output / "uart.log").open("xb") as target:
                total = 0
                while True:
                    data = process.stdout.read1(4096)
                    if not data:
                        break
                    total += len(data)
                    if total > MAX_UART:
                        self._capture_error = "UART capture limit exceeded"
                        process.kill()
                        break
                    target.write(data)
                    target.flush()
        except (OSError, ValueError) as error:
            self._capture_error = str(error)
            if process.poll() is None:
                process.kill()

    def _expire(self, process):
        if process.poll() is None:
            self._capture_error = "session lifetime exceeded"
            process.kill()

    def open(self, output, lifetime_seconds=60):
        require(self._state == "LOADED" and self._process is None, "loaded ECU required")
        require(type(lifetime_seconds) is int and 1 <= lifetime_seconds <= 120,
                "invalid native session lifetime")
        image, binary, static, metadata = self._assignment
        validate_assignment(metadata, image, binary, self.profile, self.windows)
        output = Path(output).resolve()
        require(not output.exists(), "session output must be new")
        output.mkdir(parents=True, exist_ok=False)
        self._output = output
        self._capture_error, self._snapshots, self._version = None, [], None
        self._generation = 0
        try:
            staged = output / "firmware.elf"
            shutil.copyfile(image, staged)
            require(inspect_image(staged, self.profile, self.windows) == static,
                    "staged firmware mismatch")
            self._tmp = tempfile.TemporaryDirectory(prefix="zarc-qmp-")
            path = Path(self._tmp.name) / "qmp"
            argv = command(binary, staged, self.profile, self.configuration["ram_mib"], path)
            self._process = subprocess.Popen(argv, cwd=output, stdin=subprocess.DEVNULL,
                                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self._reader = Thread(target=self._capture, args=(self._process, output), daemon=True)
            self._reader.start()
            self._timer = Timer(lifetime_seconds, self._expire, args=(self._process,))
            self._timer.daemon = True
            self._timer.start()
            self._qmp = _QMP(path, self._process)
            self._version = self._qmp.execute("query-version")
            require(self._status()["running"] is False, "native CPU did not start paused")
            self._state = "PAUSED"
            return self.observe()
        except BaseException:
            self._capture_error = self._capture_error or "native startup failed"
            self.close()
            raise

    def _status(self):
        require(self._process is not None and self._process.poll() is None and
                self._qmp is not None and self._capture_error is None, "native ECU not available")
        status = self._qmp.execute("query-status")
        require(type(status) is dict and type(status.get("running")) is bool and
                type(status.get("status")) is str, "invalid native run status")
        return status

    def resume(self):
        require(self._state == "PAUSED", "resume requires paused ECU")
        self._status()
        self._qmp.execute("cont")
        require(self._status()["running"] is True, "native resume not observed")
        self._state = "RUNNING"
        return self.observe()

    def pause(self):
        require(self._state == "RUNNING", "pause requires running ECU")
        self._status()
        self._qmp.execute("stop")
        require(self._status()["running"] is False, "native pause not observed")
        self._state = "PAUSED"
        return self.observe()

    def reset(self):
        require(self._state == "PAUSED", "pause before reset")
        self._status()
        self._qmp.execute("system_reset")
        require(self._status()["running"] is False, "native reset did not stay paused")
        self._generation += 1
        return self.observe()

    def sample_ram(self, address, size):
        """Actual paused virtual physical RAM sample; not an allocation measurement."""
        require(self._state == "PAUSED" and self._status()["running"] is False,
                "RAM sample requires paused ECU")
        require(type(address) is int and type(size) is int and 0 < size <= MAX_SNAPSHOT,
                "invalid RAM sample range")
        base, length = self.windows["ram"]
        require(base <= address and address + size <= base + length, "RAM sample outside window")
        require(len(self._snapshots) < 64, "RAM sample inventory limit exceeded")
        path = self._output / ("ram-%02d.bin" % len(self._snapshots))
        require(not path.exists(), "sample already exists")
        self._qmp.execute("pmemsave", {"val": address, "size": size, "filename": str(path)})
        require(path.is_file() and not path.is_symlink() and path.stat().st_size == size,
                "native RAM snapshot missing or incomplete")
        record = {"origin": "QEMU_PHYSICAL_RAM", "address": address, "bytes": size,
                  "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                  "generation": self._generation, "allocation_high_water": "NOT MEASURED"}
        self._snapshots.append(record)
        return deepcopy(record)

    def observe(self):
        actual = self._status() if self._process is not None and self._qmp is not None else None
        return {"configuration": deepcopy(self.configuration), "state": self._state,
                "generation": self._generation, "provider_status": actual,
                "build_metadata": deepcopy(self._assignment[3]) if self._assignment else None,
                "native_version": deepcopy(self._version), "runtime_memory": deepcopy(self._snapshots),
                "ports": {name: {"status": "UNAVAILABLE", "origin": None}
                          for name in self.configuration["functional"]["peripherals"]},
                "acceptance": "NOT RUN"}

    def close(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer.join()
            self._timer = None
        if self._qmp is not None:
            self._qmp.close()
            self._qmp = None
        if self._process is not None:
            if self._process.poll() is not None:
                self._capture_error = self._capture_error or "native process exited before close"
            else:
                self._process.terminate()
                try:
                    self._process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self._process.kill()
                    self._process.wait()
            if self._reader is not None:
                self._reader.join(timeout=3)
                self._reader = None
            self._process.stdout.close()
            self._process = None
        if self._tmp is not None:
            self._tmp.cleanup()
            self._tmp = None
        if self._output is not None:
            output, self._output = self._output, None
            _image, binary, static, metadata = self._assignment
            try:
                unchanged = (inspect_image(output / "firmware.elf", self.profile, self.windows) == static
                             and file_identity(binary, 512 * 1024**2)[0] == metadata["emulator_sha256"])
                self._state = "CLOSED" if unchanged and not self._capture_error else "FAILED"
                report = self.observe()
                report.update(image_identity="MATCH" if unchanged else "MISMATCH",
                              capture_error=self._capture_error,
                              execution_scope="QMP_CONTROL_AND_SAMPLES_ONLY",
                              uart_sha256=file_identity(output / "uart.log", MAX_UART)[0]
                              if (output / "uart.log").is_file() and
                              (output / "uart.log").stat().st_size else None)
                with (output / "session.json").open("x", encoding="utf-8") as target:
                    json.dump(report, target, indent=2, sort_keys=True)
                    target.write("\n")
            except BaseException:
                self._state = "FAILED"
                raise
        return self.observe()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class LiveECULab:
    """Distinct identities; multiple independent native CPUs can remain open."""

    def __init__(self, configurations):
        require(type(configurations) is list and 0 < len(configurations) <= 64,
                "invalid ECU inventory")
        self.instances = {}
        for configuration in configurations:
            instance = LiveECU(configuration)
            name = instance.configuration["functional"]["id"]
            require(name not in self.instances, "duplicate ECU identity")
            self.instances[name] = instance

    def ecu(self, name):
        require(type(name) is str and name in self.instances, "unknown ECU")
        return self.instances[name]

    def close(self):
        errors = []
        for instance in self.instances.values():
            try:
                instance.close()
            except Exception as error:
                errors.append(str(error))
        require(not errors, "one or more native ECUs failed to close: " + "; ".join(errors))
