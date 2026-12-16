"""Read-only P01 native plant observation adapter for the existing 3D Studio."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import re

from copy import deepcopy
from .reference_vehicle_view import geometry_profiles, configured_profiles, validate_geometry, geometry_document

ROLES = ("front", "rear", "body", "power")
MAX_LOG = 16 * 1024 * 1024
MAX_TRACE = 4 * 1024 * 1024
MAX_GRANTS = 3600
SAMPLE = re.compile(r"ZARC-P01-PLANT (front|rear) adc=([0-9]+) demand=([01]) output=([01]) seq=([0-9]+)")
GRANT = re.compile(r"ZARC-P01-GRANT step=([0-9]+) logical_ms=([0-9]+) front=([0-9]+) rear=([0-9]+) bits=([0-9]+)")
FAIL = re.compile(r"(?<![A-Za-z0-9])FAIL(?![A-Za-z0-9])")
CAN_TX = re.compile(r"ZARC-P01-CAN-TX (body|power) epoch=([0-9]+) seq=([0-9]+) demand=([01])")
CAN_RX = re.compile(r"ZARC-P01-CAN-RX (front|rear) epoch=([0-9]+) tx_seq=([0-9]+) rx_seq=([0-9]+) demand=([01])")
EDGES = {"front": "body", "rear": "power"}


class PendingCapture(ValueError):
    """A complete trace row references a not-yet-visible native record."""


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
        require(step == len(grants) + 1 and step <= MAX_GRANTS
                and logical_ms == step * 1000 and integer(front, 1, 0xffffffff)
                and integer(rear, 1, 0xffffffff) and integer(bits, 0, 3),
                "invalid native HPC grant")
        grants[step] = (logical_ms, front, rear, bits)
    return grants


def endpoint_inventory(logs):
    """Match native CAN endpoint records; no bus capture or timing inference."""
    tx, rx = {}, {}
    for zone, edge in EDGES.items():
        tx[edge], rx[zone] = {}, {}
        last_tx = last_rx = 0
        for line in logs[edge]:
            if not line.startswith("ZARC-P01-CAN-"):
                continue
            match = CAN_TX.fullmatch(line)
            require(match is not None and match[1] == edge, "invalid native CAN transmit record")
            epoch, seq, demand = map(int, match.groups()[1:])
            require(integer(epoch, 1, 0xffffffff) and integer(seq, last_tx + 1, 0xffffffff),
                    "invalid native CAN transmit sequence")
            tx[edge][(epoch, seq)] = demand
            last_tx = seq
        for line in logs[zone]:
            if not line.startswith("ZARC-P01-CAN-"):
                continue
            match = CAN_RX.fullmatch(line)
            require(match is not None and match[1] == zone, "invalid native CAN receive record")
            epoch, sent, received, demand = map(int, match.groups()[1:])
            require(integer(epoch, 1, 0xffffffff) and integer(sent, 1, 0xffffffff)
                    and integer(received, last_rx + 1, 0xffffffff), "invalid native CAN receive sequence")
            rx[zone][received] = (epoch, sent, demand)
            last_rx = received
    return tx, rx


def capture_frames(directory, guest):
    """Match complete plant grants against native ECU UART and native HPC UART.

    This is an observation consistency check, not the P01 acceptance oracle.
    The host plant's voltage is a model input and is kept explicitly separate.
    """
    directory = Path(directory)
    trace = complete_lines(directory / "grants.jsonl", MAX_TRACE)
    require(len(trace) <= MAX_GRANTS, "too many grants")
    logs = {role: complete_lines(directory / (role + ".uart"), MAX_LOG) for role in ROLES}
    guest_lines = complete_lines(guest, MAX_LOG)
    samples = {role: uart_inventory(lines, role) for role, lines in logs.items()}
    grants = native_grants(guest_lines)
    tx, rx = endpoint_inventory(logs)
    endpoint_available = any(tx.values()) or any(rx.values())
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
            if sample["seq"] not in samples[role]:
                raise PendingCapture("waiting for native ECU UART observation")
            require(samples[role].get(sample["seq"]) ==
                    (sample["adc"], sample["demand"], sample["output"]),
                    "plant grant disagrees with native ECU UART")
            previous[role] = sample["seq"]
            bits |= sample["output"] << bit
            inputs[role] = {"model_adc_input_uv": sample["voltage_uv"]}
            outputs[role] = {key: sample[key] for key in ("adc", "demand", "output", "seq")}
        if index not in grants:
            raise PendingCapture("waiting for native HPC UART grant")
        require(grants.get(index) == (row["logical_ms"], previous["front"], previous["rear"], bits),
                "plant grant disagrees with native HPC UART")
        if not all(node["boot_marker_observed"] for node in nodes.values()):
            raise PendingCapture("five-node boot marker inventory incomplete")
        outputs["hpc"] = {"grant_observed": True, "front_seq": previous["front"],
                          "rear_seq": previous["rear"], "bits": bits}
        # Legacy captures deliberately remain empty for unsampled edge roles.
        outputs["body"], outputs["power"] = {}, {}
        if endpoint_available:
            for zone, edge in EDGES.items():
                received = outputs[zone]["seq"]
                if received not in rx[zone]:
                    raise PendingCapture("waiting for native CAN receive observation")
                epoch, sent, demand = rx[zone][received]
                if (epoch, sent) not in tx[edge]:
                    raise PendingCapture("waiting for native CAN transmit observation")
                require(tx[edge].get((epoch, sent)) == demand == outputs[zone]["demand"],
                        "native CAN endpoint observations disagree")
                outputs[edge] = {"demand": demand, "epoch": epoch, "tx_seq": sent,
                                 "matched_zone_rx_seq": received}
        frames.append({"sequence": index, "end_ms": row["logical_ms"],
                       "inputs": inputs, "outputs": outputs})
    return frames, nodes


DIAG_RECORD = re.compile(r"ZARC-P01-DIAG (front|rear|body|power) kind=([01]) code=([0-9]+) value=([0-9]+) tick=([0-9]+) epoch=([0-9]+)")
LIFE_RECORD = re.compile(r"ZARC-P01-LIFE (front|rear|body|power) (HOLD reason=|REARM seq=|PEER-EPOCH )([0-9]+)")
HPC_STATE = re.compile(r"ZARC-P01-HPC (front|rear) STATE ([01]) seq=([0-9]+) delivered=([0-9]+)")
DIAGNOSTIC_LIMIT = 256


def diagnostic_projection(directory, guest):
    """Bounded role-local UART events, including failed runs; no diagnostic commands."""
    nodes = {}
    paths = {role: Path(directory) / (role + ".uart") for role in ROLES}
    paths["hpc"] = Path(guest)
    for role, path in paths.items():
        events, omitted = [], 0
        try:
            lines = complete_lines(path, MAX_LOG)
            for ordinal, line in enumerate(lines):
                if not line.startswith(("ZARC-P01-DIAG ", "ZARC-P01-LIFE ", "ZARC-P01-NET ", "ZARC-P01-HPC ")):
                    continue
                event = None
                if match := DIAG_RECORD.fullmatch(line):
                    require(match[1] == role, "cross-role diagnostic marker")
                    kind, code, value, tick, epoch = map(int, match.groups()[1:])
                    require(all(integer(x, 0, 0xffffffff) for x in (code, value, tick))
                            and integer(epoch, 1, 0xffffffff), "invalid native diagnostic value")
                    event = {"kind": "FAULT" if kind == 0 else "LOG", "code": code,
                             "value": value, "tick": tick, "epoch": epoch,
                             "clock_domain": role + ".device-tick"}
                elif match := LIFE_RECORD.fullmatch(line):
                    require(match[1] == role, "cross-role lifecycle marker")
                    value = int(match[3])
                    require(integer(value, 0, 0xffffffff), "invalid lifecycle value")
                    event = {"kind": "LIFECYCLE", "marker": match[2].strip(), "value": value}
                elif role == "hpc" and (match := HPC_STATE.fullmatch(line)):
                    value, seq, delivered = map(int, match.groups()[1:])
                    require(integer(seq, 1, 0xffffffff) and integer(delivered, 1, 0xffffffff),
                            "invalid HPC state marker")
                    event = {"kind": "HPC_ZONE_STATE", "zone": match[1], "value": value,
                             "sequence": seq, "delivered": delivered}
                elif FAIL.search(line):
                    prefix = "ZARC-P01-HPC " if role == "hpc" else None
                    if prefix is None:
                        require(any(line.startswith("ZARC-P01-" + family + " " + role + " ")
                                    for family in ("DIAG", "LIFE", "NET")), "cross-role failure marker")
                    else:
                        require(line.startswith(prefix), "cross-role failure marker")
                    require(len(line) <= 512, "oversized failure marker")
                    event = {"kind": "FAILURE_MARKER", "raw": line}
                elif line == ("ZARC-P01-HPC READY runtime=1 zones=2" if role == "hpc"
                              else "ZARC-P01-NET " + role + " READY runtime=1"):
                    event = {"kind": "BOOT_MARKER"}
                elif line.startswith("ZARC-P01-DIAG ") and " kind=" in line:
                    raise ValueError("malformed native diagnostic record")
                if event is not None:
                    if len(events) == DIAGNOSTIC_LIMIT:
                        omitted += 1
                        continue
                    events.append(dict(event, uart_line=ordinal + 1))
            status = "RETAINED_UART" if lines else "UNAVAILABLE"
        except (OSError, ValueError, UnicodeError):
            events, omitted, status = [], 0, "INVALID_OR_UNAVAILABLE"
        nodes[role] = {"capture": status, "events": events, "omitted_events": omitted,
                       "maximum_retained_events": DIAGNOSTIC_LIMIT}
    return {"schema": "zarc.p01-native-diagnostics/1", "nodes": nodes,
            "source": "RETAINED_NATIVE_UART", "health": "NOT ASSERTED",
            "source_authentication": "NOT VERIFIED", "cross_clock_order": "NOT ASSERTED",
            "reverse_authority": False, "acceptance": "NOT RUN"}


def endpoint_report(frames):
    if not frames or not all(f["outputs"]["body"] and f["outputs"]["power"] for f in frames):
        return None
    observations = []
    for frame in frames:
        for zone, edge in EDGES.items():
            value = frame["outputs"][edge]
            observations.append({"sequence": frame["sequence"], "logical_ms": frame["end_ms"],
                "source": edge, "destination": zone, "signal": "native demand",
                "value": value["demand"], "declared_protocol": "CAN FD",
                "network": zone + "bus", "hop": 0, "route": edge + "-to-" + zone,
                "actual_transport": "matched native CAN send/receive UART records",
                "verification": "MATCHED_ENDPOINTS", "epoch": value["epoch"],
                "tx_seq": value["tx_seq"], "rx_seq": value["matched_zone_rx_seq"]})
    return {"report": {"schema": "zarc.p01-native-endpoint-observations/1",
        "profile": "P01_NATIVE_CAN_ENDPOINTS", "source": "NATIVE_UART",
        "provider_campaign": "MATCHED_SELECTED_GRANTS", "providers": [{"protocol": "CAN FD"}],
        "observations": observations, "cross_clock_synchronization": "NOT ASSERTED",
        "wire_execution": "NOT RUN", "acceptance": "NOT RUN"}}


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
        communication = endpoint_report(frames)
        for role in ("body", "power"):
            components[role] = ({"source": "MATCHED_NATIVE_CAN_ENDPOINT",
                                 "outputs": {"demand": "binary demand", "epoch": "sender epoch",
                                             "tx_seq": "sender sequence",
                                             "matched_zone_rx_seq": "receiver-local sequence"}}
                                if communication else {"source": "NO_PER_GRANT_SAMPLE", "outputs": {}})
        components["hpc"] = {"source": "RETAINED_NATIVE_HPC_UART",
                             "outputs": {"grant_observed": "boolean", "front_seq": "device sequence",
                                         "rear_seq": "device sequence", "bits": "grant output mask"}}
        return {"schema": "zarc.reference-studio/1", "state": "FOLLOWING_TRACE",
                "quality": quality, "topology": {"networks": [
                    {"id": "frontbus", "protocol": "CAN FD", "members": ["front", "body"]},
                    {"id": "rearbus", "protocol": "CAN FD", "members": ["rear", "power"]},
                    {"id": "p01switch", "protocol": "Ethernet", "members": ["front", "rear", "hpc"]},
                ], "routes": [{"id": edge + "-to-" + zone, "source": edge,
                               "destination": zone, "network": zone + "bus",
                               "protocol": "CAN FD"} for zone, edge in EDGES.items()]},
                "topology_basis": "P01_DECLARED_FIXTURE_NOT_WIRE_OBSERVATIONS",
                "components": components, "steps": len(frames), "frames": frames,
                "evidence_sha256": None, "transport_mode": "P01_NATIVE_UART_AND_PLANT_GRANTS",
                "transport_evidence_sha256": None, "delivery": {
                    "capture_nodes": nodes, "scope": "retained boot markers, not current health"},
                "target_execution": "NOT CLAIMED", "wire_execution": "NOT RUN",
                "reverse_authority": False, "acceptance": "NOT RUN", "conformance": "NOT CLAIMED",
                "communication": communication,
                "diagnostics": diagnostic_projection(self.directory, self.guest),
                "vehicle_view": {
                    "schema": "zarc.reference-interactive-vehicle/1",
                    "source": "P01_NATIVE_CAPTURE_OBSERVATIONS", "reverse_authority": False,
                    "fidelity": {"geometry": "ILLUSTRATIVE_NOT_CAD",
                                 "signals": "CROSS_CHECKED_UART_AND_APPLICATION_GRANT",
                                 "clock": "APPLICATION_LOGICAL_GRANT_NOT_SHARED_EMULATOR_CLOCK",
                                 "provenance": "NOT_AUTHENTICATED",
                                 "liveness": "NOT_ESTABLISHED", "acceptance": "NOT RUN"},
                    "models": configured_profiles(p01_geometry(), self.geometry), "motion": [], "comparisons": []}}
