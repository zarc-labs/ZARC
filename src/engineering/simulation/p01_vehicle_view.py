"""Read-only P01 native plant observation adapter for the existing 3D Studio."""
# SPDX-License-Identifier: MIT
import json
from pathlib import Path
import re

from copy import deepcopy
from .reference_vehicle_view import geometry_profiles, configured_profiles, validate_geometry, geometry_document

ROLES = ("front", "rear", "body", "power")
MAX_LOG = 16 * 1024 * 1024
MAX_TRACE = 65536
SAMPLE = re.compile(r"ZARC-P01-PLANT (front|rear) adc=([0-9]+) demand=([01]) output=([01]) seq=([0-9]+)")
GRANT = re.compile(r"ZARC-P01-GRANT step=([0-9]+) logical_ms=([0-9]+) front=([0-9]+) rear=([0-9]+) bits=([0-9]+)")
FAIL = re.compile(r"(?<![A-Za-z0-9])FAIL(?![A-Za-z0-9])")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def complete_lines(path, limit):
    """Read only complete newline-terminated records; never synthesize a tail."""
    path = Path(path)
    if not path.exists():
        return []
    require(path.is_file() and not path.is_symlink(), "invalid capture file")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    require(len(raw) <= limit, "capture exceeds bound")
    return [line.rstrip(b"\r").decode("utf-8", errors="strict")
            for line in raw.split(b"\n")[:-1]]


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, "duplicate JSON field")
        value[key] = item
    return value


def uart_inventory(lines, role):
    samples = {}
    previous = 0
    for line in lines:
        require(not FAIL.search(line), "native ECU failure marker")
        match = SAMPLE.fullmatch(line)
        if not match:
            continue
        observed_role, adc, demand, output, seq = match.groups()
        require(observed_role == role, "cross-role UART observation")
        adc, demand, output, seq = map(int, (adc, demand, output, seq))
        require(integer(adc, 0, 65535) and integer(seq, 1, 0xffffffff)
                and seq > previous, "invalid or repeated native sample")
        previous = seq
        samples[seq] = (adc, demand, output)
    return samples


def native_grants(lines):
    grants = {}
    for line in lines:
        require(not FAIL.search(line), "native HPC failure marker")
        match = GRANT.fullmatch(line)
        if not match:
            continue
        step, logical_ms, front, rear, bits = map(int, match.groups())
        require(step == len(grants) + 1 and step <= 1024
                and logical_ms == step * 1000 and integer(front, 1, 0xffffffff)
                and integer(rear, 1, 0xffffffff) and integer(bits, 0, 3),
                "invalid native HPC grant")
        grants[step] = (logical_ms, front, rear, bits)
    return grants


def capture_frames(directory, guest):
    """Match complete plant grants against native ECU UART and native HPC UART.

    This is an observation consistency check, not the P01 acceptance oracle.
    The host plant's voltage is a model input and is kept explicitly separate.
    """
    directory = Path(directory)
    trace = complete_lines(directory / "grants.jsonl", MAX_TRACE)
    require(len(trace) <= 1024, "too many grants")
    logs = {role: complete_lines(directory / (role + ".uart"), MAX_LOG) for role in ROLES}
    guest_lines = complete_lines(guest, MAX_LOG)
    samples = {role: uart_inventory(lines, role) for role, lines in logs.items()}
    grants = native_grants(guest_lines)
    nodes = {role: {"capture": "AVAILABLE" if lines else "WAITING",
                    "boot_marker_observed": "ZARC-P01-NET " + role + " READY runtime=1" in lines}
             for role, lines in logs.items()}
    nodes["hpc"] = {"capture": "AVAILABLE" if guest_lines else "WAITING",
                    "boot_marker_observed": "ZARC-P01-HPC READY runtime=1 zones=2" in guest_lines}
    frames, previous = [], {"front": 0, "rear": 0}
    for index, line in enumerate(trace, 1):
        row = json.loads(line, object_pairs_hook=unique_object)
        require(type(row) is dict and set(row) == {
            "step", "logical_ms", "hpc_ack", "samples", "next_voltage_uv"},
            "invalid plant grant fields")
        require(integer(row["step"], index, index)
                and integer(row["logical_ms"], index * 1000, index * 1000)
                and row["hpc_ack"] is True, "invalid five-node application grant")
        require(type(row["samples"]) is list and len(row["samples"]) == 2,
                "invalid zone inventory")
        require(type(row["next_voltage_uv"]) is dict
                and set(row["next_voltage_uv"]) == {"front", "rear"}
                and all(integer(v, 0, 3300000) for v in row["next_voltage_uv"].values()),
                "invalid model voltage inventory")
        outputs, inputs = {}, {}
        bits = 0
        for bit, (role, sample) in enumerate(zip(("front", "rear"), row["samples"])):
            require(type(sample) is dict and set(sample) == {
                "role", "adc", "demand", "output", "seq", "voltage_uv"}
                and sample["role"] == role, "invalid native zone sample fields")
            require(integer(sample["adc"], 0, 65535)
                    and integer(sample["demand"], 0, 1)
                    and integer(sample["output"], 0, 1)
                    and integer(sample["seq"], previous[role] + 1, 0xffffffff)
                    and integer(sample["voltage_uv"], 0, 3300000),
                    "invalid native zone sample")
            require(samples[role].get(sample["seq"]) ==
                    (sample["adc"], sample["demand"], sample["output"]),
                    "plant grant disagrees with native ECU UART")
            previous[role] = sample["seq"]
            bits |= sample["output"] << bit
            inputs[role] = {"model_adc_input_uv": sample["voltage_uv"]}
            outputs[role] = {key: sample[key] for key in ("adc", "demand", "output", "seq")}
        require(grants.get(index) == (row["logical_ms"], previous["front"], previous["rear"], bits),
                "plant grant disagrees with native HPC UART")
        require(all(node["boot_marker_observed"] for node in nodes.values()),
                "five-node boot marker inventory incomplete")
        outputs["hpc"] = {"grant_observed": True, "front_seq": previous["front"],
                          "rear_seq": previous["rear"], "bits": bits}
        # Body and power are part of the topology, but this grant does not
        # contain per-frame observations for them. Do not copy later boot
        # markers or infer current readiness into a historical frame.
        outputs["body"], outputs["power"] = {}, {}
        frames.append({"sequence": index, "end_ms": row["logical_ms"],
                       "inputs": inputs, "outputs": outputs})
    return frames, nodes


def p01_geometry():
    parts = [part for part in geometry_profiles()[0]["components"]
             if part["role"] is None]
    def part(id_, label, role, field, center, size):
        parts.append({"id": id_, "label": label, "role": role, "output_field": field,
                      "center": center, "size": size, "color": "#526273"})
    for role, x, z in (("front", 1.4, 0), ("rear", -1.4, 0),
                       ("body", .5, -.5), ("power", -.5, .5), ("hpc", 0, 0)):
        part("ecu:" + role, role.upper() + " ECU", role,
             "grant_observed" if role == "hpc" else None,
             [x, .85, z], [.25, .25, .25])
    for role, x in (("front", 1.75), ("rear", -1.75)):
        part("actuator:" + role, role + " reported GPIO/PWM output", role, "output",
             [x, .55, .55], [.2, .2, .3])
        part("sensor:" + role, role + " native ADC count", role, "adc",
             [x, .55, -.55], [.2, .2, .2])
    wide = deepcopy(parts)
    for part in wide:
        part["center"][0] *= 1.25
        part["size"][0] *= 1.25
        part["center"][2] *= 1.1
        part["size"][2] *= 1.1
    return [{"id": "p01-native", "label": "P01 five-node illustrative vehicle", "components": parts},
            {"id": "p01-extended", "label": "P01 extended illustrative vehicle", "components": wide}]


class P01NativeView:
    """Observe a running or retained five-node thermal campaign, never control it."""

    def __init__(self, directory, guest, *, geometry=None):
        self.directory, self.guest = Path(directory), Path(guest)
        self.geometry = validate_geometry(geometry_document(geometry), p01_geometry()[0]) if geometry is not None else None

    def snapshot(self):
        try:
            frames, nodes = capture_frames(self.directory, self.guest)
            quality = "NATIVE_CAPTURE_MATCHED" if frames else "WAITING"
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            frames, nodes, quality = [], {}, "INVALID_OR_UNAVAILABLE"
        components = {role: {"source": "RETAINED_NATIVE_UART",
                            "inputs": {"model_adc_input_uv": "host model microvolts"},
                            "outputs": {"adc": "16-bit ADC count", "demand": "binary demand",
                                        "output": "reported GPIO/PWM enable", "seq": "device sequence"}}
                      for role in ("front", "rear")}
        for role in ("body", "power"):
            components[role] = {"source": "NO_PER_GRANT_SAMPLE", "outputs": {}}
        components["hpc"] = {"source": "RETAINED_NATIVE_HPC_UART",
                             "outputs": {"grant_observed": "boolean", "front_seq": "device sequence",
                                         "rear_seq": "device sequence", "bits": "grant output mask"}}
        return {"schema": "zarc.reference-studio/1", "state": "FOLLOWING_TRACE",
                "quality": quality, "topology": {"networks": [
                    {"id": "frontbus", "protocol": "CAN FD", "members": ["front", "body"]},
                    {"id": "rearbus", "protocol": "CAN FD", "members": ["rear", "power"]},
                    {"id": "p01switch", "protocol": "Ethernet", "members": ["front", "rear", "hpc"]},
                ], "routes": []},
                "topology_basis": "P01_DECLARED_FIXTURE_NOT_WIRE_OBSERVATIONS",
                "components": components, "steps": len(frames), "frames": frames,
                "evidence_sha256": None, "transport_mode": "P01_NATIVE_UART_AND_PLANT_GRANTS",
                "transport_evidence_sha256": None, "delivery": {
                    "capture_nodes": nodes, "scope": "retained boot markers, not current health"},
                "target_execution": "NOT CLAIMED", "wire_execution": "NOT RUN",
                "reverse_authority": False, "acceptance": "NOT RUN", "conformance": "NOT CLAIMED",
                "communication": None, "vehicle_view": {
                    "schema": "zarc.reference-interactive-vehicle/1",
                    "source": "P01_NATIVE_CAPTURE_OBSERVATIONS", "reverse_authority": False,
                    "fidelity": {"geometry": "ILLUSTRATIVE_NOT_CAD",
                                 "signals": "CROSS_CHECKED_UART_AND_APPLICATION_GRANT",
                                 "clock": "APPLICATION_LOGICAL_GRANT_NOT_SHARED_EMULATOR_CLOCK",
                                 "provenance": "NOT_AUTHENTICATED",
                                 "liveness": "NOT_ESTABLISHED", "acceptance": "NOT RUN"},
                    "models": configured_profiles(p01_geometry(), self.geometry), "motion": [], "comparisons": []}}
