"""Configurable, isolated QEMU fixture ECU instances (development SIL only)."""
# SPDX-License-Identifier: MIT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct

from ._utilities import require
from .virtual_lab import FunctionalVehicleLab
from .qemu_native_evidence import verify, file_identity, hex_value
from .cross_provider import qemu_observations, read_bounded

# Fixed machine windows, not measured memory or dynamically resized hardware.
# Each profile is tied to the existing pinned QEMU fixture runner.
_PROFILES = {
    "arm-m3": {"isa": "arm", "cpu": "cortex-m3", "board": "qemu_cortex_m3",
               "machine": "lm3s6965evb", "elf_machine": 40,
               "memory": {"flash": [0, 256 * 1024], "ram": [0x20000000, 64 * 1024]}},
    "riscv-rv32": {"isa": "riscv", "cpu": "rv32", "board": "qemu_riscv32",
                   "machine": "virt", "elf_machine": 243,
                   "memory": {"ram": [0x80000000, 256 * 1024 * 1024]}},
}
_CHANNELS = {"button": "gpio", "duty": "pwm"}
MAX_ELF = 128 * 1024**2


def profiles():
    """Return supported fixed native machine profiles and scoped capabilities."""
    return {name: {**deepcopy(profile), "firmware": "zarc-qemu-logical-fixture",
                   "logical_channels": dict(_CHANNELS),
                   "native_peripheral_equivalence": "NOT ASSERTED",
                   "runtime_memory": "guest main-thread unused stack or unavailable"}
            for name, profile in _PROFILES.items()}


def _windows(profile, requested):
    require(type(requested) is dict and set(requested) == set(profile["memory"]),
            "memory windows must match the selected board inventory")
    for kind, window in requested.items():
        require(type(window) is list and len(window) == 2 and
                all(type(x) is int for x in window), "invalid memory window")
        start, size = window
        base, limit = profile["memory"][kind]
        require(base <= start < base + limit and 0 < size <= base + limit - start,
                "memory window outside fixed native machine")
    return deepcopy(requested)


def inspect_image(path, profile, windows):
    """Check little-endian executable ELF32/ELF64 and its load windows."""
    bits = profile.get("elf_bits", 32)
    require(bits in (32, 64), "unsupported ELF class")
    header_size, program_size = (52, 32) if bits == 32 else (64, 56)
    digest, header = file_identity(Path(path), MAX_ELF, header_size)
    magic = b"\x7fELF" + bytes((1 if bits == 32 else 2, 1, 1))
    require(len(header) == header_size and header[:7] == magic and
            struct.unpack_from("<HHI", header, 16) == (2, profile["elf_machine"], 1),
            "firmware ELF target mismatch")
    entry, offset = struct.unpack_from("<II" if bits == 32 else "<QQ", header, 24)
    ehsize, phsize, count = struct.unpack_from("<HHH", header, 40 if bits == 32 else 52)
    require(ehsize == header_size and phsize == program_size and 0 < count <= 128 and
            offset >= header_size, "invalid ELF program header table")
    length = Path(path).stat().st_size
    require(offset + phsize * count <= length, "truncated ELF header table")

    def covered(address, size):
        return any(base <= address and address + size <= base + limit
                   for base, limit in windows.values())

    segments = []
    with Path(path).open("rb") as stream:
        stream.seek(offset)
        for _ in range(count):
            raw = stream.read(program_size)
            if bits == 32:
                kind, pos, virt, phys, filesz, memsz, flags, _align = struct.unpack("<8I", raw)
            else:
                kind, flags, pos, virt, phys, filesz, memsz, _align = struct.unpack("<II6Q", raw)
            if kind != 1 or memsz == 0:
                continue
            require(filesz <= memsz and pos + filesz <= length and covered(virt, memsz)
                    and (not filesz or covered(phys, filesz)), "ELF load outside admitted memory")
            segments.append({"virtual_address": virt, "physical_address": phys,
                             "file_bytes": filesz, "memory_bytes": memsz, "flags": flags})
    pc = entry & ~1 if profile["isa"] == "arm" and bits == 32 else entry
    require(any(s["flags"] & 1 and s["virtual_address"] <= pc <
                s["virtual_address"] + s["memory_bytes"] for s in segments),
            "ELF entry is outside executable load segments")
    require(file_identity(Path(path), MAX_ELF)[0] == digest, "ELF changed during inspection")
    return {"sha256": digest, "entry": entry, "load_segments": segments,
            "origin": "ELF_STATIC", "runtime_usage": "NOT MEASURED"}


def _runtime_stack(raw):
    # qemu_observations has already validated ordering and completeness.
    marker = next(line.strip() for line in raw.decode("utf-8").splitlines()
                  if line.strip().startswith("ZARC-QEMU STACK "))
    _, _, state, number = marker.split()
    value = int(number)
    return {"origin": "GUEST_UART", "metric": "main_thread_stack_unused_bytes",
            "status": "OBSERVED" if state == "UNUSED" else "UNAVAILABLE",
            "value_bytes": value if state == "UNUSED" else None,
            "error_code": value if state == "UNAVAILABLE" else None}


class NativeECU:
    """One synchronous batch ECU. Reset means a fresh emulator launch, not live reset."""

    def __init__(self, configuration):
        require(type(configuration) is dict and set(configuration) ==
                {"profile", "cpu", "board", "functional", "memory", "port_map"},
                "invalid native ECU configuration")
        name = configuration["profile"]
        require(type(name) is str and name in _PROFILES, "unsupported native profile")
        profile = _PROFILES[name]
        require(configuration["cpu"] == profile["cpu"] and
                configuration["board"] == profile["board"], "CPU/board mismatch")
        logical = FunctionalVehicleLab()
        logical.configure([configuration["functional"]])
        functional = configuration["functional"]
        require(functional["isa"] == profile["isa"], "functional ISA mismatch")
        windows = _windows(profile, configuration["memory"])
        require(functional["memory_bytes"] <= sum(size for _, size in windows.values()),
                "logical allocation exceeds declared native windows")
        mapping = configuration["port_map"]
        require(type(mapping) is dict and set(mapping) == set(functional["peripherals"]),
                "map every logical port explicitly")
        channels = []
        for port, channel in mapping.items():
            if channel is not None:
                require(type(channel) is str and channel in _CHANNELS and
                        functional["peripherals"][port] == _CHANNELS[channel],
                        "unsupported logical channel mapping")
                channels.append(channel)
        require(len(channels) == len(set(channels)), "duplicate channel mapping")
        self._configuration = deepcopy(configuration)
        self._profile = deepcopy(profile)
        self._windows = windows
        self._state = "CONFIGURED"
        self._assignment = None
        self._report = None
        self._generation = 0

    def assign(self, evidence_root, source_commit, record_sha256, binary):
        """Assign a previously built fixture with externally supplied provenance pins."""
        require(self._state != "RUNNING", "ECU running")
        root, binary = Path(evidence_root), Path(binary)
        require(not root.is_symlink() and not binary.is_symlink(), "symlink input")
        root, binary = root.resolve(), binary.resolve()
        import os
        require(binary.suffix.lower() != ".py" and os.access(binary, os.X_OK),
                "native executable required")
        checked = verify(root, source_commit, record_sha256, binary)
        require(checked["board"] == self._profile["board"], "firmware board mismatch")
        elf = root / "build/zephyr/zephyr.elf"
        image = inspect_image(elf, self._profile, self._windows)
        require(image["sha256"] == checked["elf_sha256"], "firmware identity mismatch")
        record = json.loads(read_bounded(root / "qemu-provider.json"))
        require(record["zephyr_commit"] == "413b789deb391d3a37d06b463288a5fe765ee57e",
                "unpinned Zephyr revision")
        self._assignment = {"root": root, "binary": binary, "source_commit": source_commit,
                            "record_sha256": record_sha256, "image": image,
                            "build": {"zephyr_commit": record["zephyr_commit"],
                                      "sdk_version": record["sdk_version"],
                                      "board": record["board"],
                                      "qemu_version": record["qemu_version"],
                                      "qemu_sha256": record["qemu_sha256"]}}
        self._report = None
        self._state = "LOADED"
        return self.observe()

    def run(self, output):
        """Run the unchanged assigned ELF using the existing bounded native oracle."""
        require(self._state == "LOADED", "fresh loaded ECU required")
        output = Path(output).resolve()
        assignment = self._assignment
        root, binary = assignment["root"], assignment["binary"]
        require(not output.exists() and root not in output.parents,
                "output must be new and outside assigned evidence")
        self._state = "RUNNING"
        self._report = None
        try:
            checked = verify(root, assignment["source_commit"], assignment["record_sha256"], binary)
            require(checked["elf_sha256"] == assignment["image"]["sha256"],
                    "assigned image changed")
            output.mkdir(parents=True, exist_ok=False)
            elf = output / "firmware.elf"
            shutil.copyfile(root / "build/zephyr/zephyr.elf", elf)
            require(inspect_image(elf, self._profile, self._windows) == assignment["image"],
                    "staged firmware differs")
            uart = output / "uart.txt"
            from simulation.providers.qemu.run import run
            run(binary, elf, uart, self._profile["board"])
            raw = read_bounded(uart)
            observations = qemu_observations(raw)
            require(inspect_image(elf, self._profile, self._windows) == assignment["image"],
                    "firmware changed during execution")
            require(file_identity(binary, 512 * 1024**2)[0] == assignment["build"]["qemu_sha256"],
                    "emulator changed during execution")
            ports = {}
            for port, channel in self._configuration["port_map"].items():
                ports[port] = {"origin": "UNAVAILABLE", "samples": None} if channel is None else {
                    "origin": "NATIVE_GUEST_LOGICAL",
                    "samples": {variant: [int(row[channel]) *
                                (100 if channel == "duty" else 1) for row in rows]
                                for variant, rows in observations.items()}}
            report = {"schema": "zarc.native-ecu-run/1",
                      "ecu": self._configuration["functional"]["id"],
                      "configuration": deepcopy(self._configuration),
                      "generation": self._generation, "source_commit": assignment["source_commit"],
                      "build": deepcopy(assignment["build"]), "image": deepcopy(assignment["image"]),
                      "uart_sha256": hashlib.sha256(raw).hexdigest(),
                      "assignment_record_sha256": assignment["record_sha256"],
                      "logical_observations": observations, "mapped_ports": ports,
                      "runtime_memory": _runtime_stack(raw), "native_result": "PASS",
                      "physical_equivalence": "NOT ASSERTED", "acceptance": "NOT RUN"}
            with (output / "native-ecu.json").open("x", encoding="utf-8") as stream:
                json.dump(report, stream, indent=2, sort_keys=True)
                stream.write("\n")
            self._report = report
            self._state = "COMPLETED"
            return self.observe()
        except BaseException:
            self._state = "FAILED"
            raise

    def reset(self):
        require(self._state in ("LOADED", "COMPLETED", "FAILED"), "reset not admitted")
        self._generation += 1
        self._report = None
        self._state = "LOADED"
        return self.observe()

    def observe(self):
        return {"state": self._state, "generation": self._generation,
                "configuration": deepcopy(self._configuration),
                "assignment": deepcopy({k: v for k, v in self._assignment.items()
                                        if k not in ("root", "binary")}) if self._assignment else None,
                "report": deepcopy(self._report), "acceptance": "NOT RUN"}


class NativeECULab:
    """An inventory of independent batch ECU instances; no shared simulated clock."""

    def __init__(self, configurations):
        require(type(configurations) is list and 0 < len(configurations) <= 64,
                "invalid native ECU inventory")
        self._instances = {}
        for config in configurations:
            instance = NativeECU(config)
            name = instance.observe()["configuration"]["functional"]["id"]
            require(name not in self._instances, "duplicate ECU identity")
            self._instances[name] = instance

    def ecu(self, name):
        require(type(name) is str and name in self._instances, "unknown ECU")
        return self._instances[name]

    def observe(self):
        return {name: instance.observe() for name, instance in self._instances.items()}
