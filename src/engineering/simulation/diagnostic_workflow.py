"""Offline read-only diagnostic interop experiment for the four-ECU fixture.

No CAN/Ethernet sockets, routing, vehicle addressing, security access, writes,
calibration changes, or live ECU operations. Wire examples are local byte arrays.
"""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from html import escape
import struct

from engineering.local_exchange.serialization import sha256_object
from ._utilities import require
from .provider import VARIANTS

SCHEMA = "zarc.fixture-diagnostic-workflow/1"
CONFORMANCE_DECLARATION_SCHEMA = "zarc.fixture-conformance-declaration/1"
MAX_PAYLOAD = 128
MAX_STEPS = 16
# Private example identifier, valid only within the isolated test fixture.
FIXTURE_DID = b"\xf2\xa0"
READS = ("inventory", "observations", "events", "availability")
UNSUPPORTED = ("live", "write", "clear", "reset", "routing", "calibration-change")
# Every exported quantity carries an explicit unit declaration; nothing else
# is exported as a measured value.
FIELD_UNITS = (("fixture_duty_command", "percent"), ("duty_command_percent", "percent"))


def segment(payload):
    """Classic CAN ISO-TP-style data frames, without bus/flow-control execution."""
    require(type(payload) is bytes and 0 < len(payload) <= MAX_PAYLOAD, f"encode payload is {len(payload) if type(payload) is bytes else type(payload).__name__}: invalid payload; expected bytes of 1..{MAX_PAYLOAD}")
    if len(payload) <= 7:
        return [bytes([len(payload)]) + payload]
    frames = [bytes([0x10, len(payload)]) + payload[:6]]
    for index, offset in enumerate(range(6, len(payload), 7), 1):
        frames.append(bytes([0x20 | (index % 16)]) + payload[offset:offset + 7])
    return frames


def reassemble(frames):
    """Strict inverse for this unpadded, bounded, in-memory frame subset."""
    require(type(frames) is list and 0 < len(frames) <= 19
            and all(type(f) is bytes and 1 <= len(f) <= 8 for f in frames), f"decode input is {type(frames).__name__} of {len(frames) if type(frames) is list else 0} frames: invalid frames; expected 1..19 byte strings of 1..8 bytes each")
    first = frames[0]
    if first[0] >> 4 == 0:
        require(len(frames) == 1 and 1 <= first[0] <= 7
                and len(first) == first[0] + 1, f"first frame length byte {first[0]} with {len(first)} bytes across {len(frames)} frames: invalid single frame; expected one frame of first[0] + 1 bytes")
        return first[1:]
    require(len(first) == 8 and first[0] == 0x10 and 8 <= first[1] <= MAX_PAYLOAD,
            f"first frame {first[:2].hex()} of {len(first)} bytes: invalid first frame; expected the 0x10 escape, exactly 8 bytes and a total size in 8..{MAX_PAYLOAD}")
    size = first[1]
    payload = first[2:]
    for index, frame in enumerate(frames[1:], 1):
        require(len(payload) < size and frame[0] == (0x20 | (index % 16))
                and len(frame) == 1 + min(7, size - len(payload)), f"consecutive frame {index} starts {first[:1].hex()} with {len(frame)} bytes at {len(payload)} of {size}: invalid consecutive frame; expected the 0x20 sequence pattern and 1 + min(7, size - len(payload)) bytes")
        payload += frame[1:]
    require(len(payload) == size, f"segmented payload reached {len(payload)} of {size} bytes: incomplete segmented payload; expected exactly the size the first frame declared")
    return payload


def envelope(payload):
    """DoIP-style generic diagnostic header; fixed abstract fixture addresses."""
    require(type(payload) is bytes and 0 < len(payload) <= MAX_PAYLOAD, f"packet payload is {len(payload) if type(payload) is bytes else type(payload).__name__}: invalid payload; expected bytes of 1..{MAX_PAYLOAD}")
    body = b"\x00\x01\x00\x02" + payload
    return struct.pack(">BBHI", 2, 253, 0x8001, len(body)) + body


def unwrap(packet):
    require(type(packet) is bytes and 13 <= len(packet) <= 12 + MAX_PAYLOAD, f"packet is {len(packet) if type(packet) is bytes else type(packet).__name__}: invalid packet; expected bytes of 13..{12 + MAX_PAYLOAD}")
    version, inverse, kind, size = struct.unpack(">BBHI", packet[:8])
    require((version, inverse, kind) == (2, 253, 0x8001) and size == len(packet) - 8
            and packet[8:12] == b"\x00\x01\x00\x02", f"envelope version/inverse/kind/size {version}/{inverse}/{kind}/{size} with addresses {packet[8:12].hex()}: unsupported fixture envelope; expected 2/253/32769, size {len(packet) - 8} and the fixture addresses 00010002")
    return packet[12:]


def _read(api, principal, token, operation):
    require(operation in READS, f"operation {operation!r}: unsupported read; expected one of {sorted(READS)}")
    result = api.request(principal, token, operation)
    require(result["status"] == "OK" and result["operation"] == operation
            and result["acceptance"] == "NOT RUN", f"result.status/result.operation/result.acceptance: invalid session result; expected OK for {operation!r} with acceptance NOT RUN")
    return result["payload"]


def uds_example(api, principal, token, request):
    """Read one private bench identifier; no standardized DTC or vehicle data."""
    require(type(request) is bytes and 1 <= len(request) <= MAX_PAYLOAD, f"bench request is {len(request) if type(request) is bytes else type(request).__name__}: invalid request; expected bytes of 1..{MAX_PAYLOAD}")
    # Validate session for all requests, including unsupported services.
    inventory = _read(api, principal, token, "inventory")
    if request[0] != 0x22:
        return bytes([0x7f, request[0], 0x11])
    if len(request) != 3:
        return b"\x7f\x22\x13"
    if request[1:] != FIXTURE_DID or inventory["role"] != "body":
        return b"\x7f\x22\x31"
    records = _read(api, principal, token, "observations")
    # Three historical command values, never physical feedback or a live reading.
    values = [r["duty_command_percent"] for r in records]
    require(len(values) == 3 and all(type(v) is int and 0 <= v <= 100 for v in values),
            f"duty_command_percent values {values}: invalid fixture observations; expected exactly three ints in 0..100")
    return b"\x62" + FIXTURE_DID + bytes(values)


def obd_example(api, principal, token, request):
    """Only a local supported-PID bitmap example: no emissions data available."""
    require(type(request) is bytes and 1 <= len(request) <= MAX_PAYLOAD, f"supported-PID request is {len(request) if type(request) is bytes else type(request).__name__}: invalid request; expected bytes of 1..{MAX_PAYLOAD}")
    _read(api, principal, token, "inventory")
    if request == b"\x01\x00":
        return {"status": "FIXTURE_ONLY", "response": bytes([0x41, 0, 0, 0, 0, 0]),
                "vehicle_data": "UNAVAILABLE"}
    return {"status": "UNSUPPORTED", "response": None, "vehicle_data": "UNAVAILABLE"}


def discovery(api, principal, token):
    """Local SOVD-inspired projection, not an HTTP API or ASAM conformance."""
    inventory = _read(api, principal, token, "inventory")
    availability = _read(api, principal, token, "availability")
    return {"schema": SCHEMA, "role": inventory["role"], "identity": inventory["identity"],
            "resources": list(READS), "availability": availability,
            "binding": "LOCAL_ONLY", "acceptance": "NOT RUN"}


def measurement(api, principal, token):
    """Read-only calibration/measurement projection; not XCP or CCP transport."""
    inventory = _read(api, principal, token, "inventory")
    if inventory["role"] != "body":
        return {"status": "UNAVAILABLE", "measurements": []}
    observations = _read(api, principal, token, "observations")
    return {"status": "RECORDED_REPLAY", "parameter": "fixture_duty_command",
            "configured_percent": VARIANTS[inventory["identity"]["variant"]],
            "unit": "percent", "measurements": observations, "write_authority": False}


def description():
    """Machine-readable fixture description; deliberately not an ODX document."""
    return {"schema": SCHEMA, "operations": list(READS), "fixture_identifier": FIXTURE_DID.hex(),
            "fixture_identifier_scope": "BODY_RECORDED_ONLY", "unit": "percent",
            "schema_registry": [{"schema": SCHEMA, "version": 1,
                                 "fields": [{"name": name, "unit": unit}
                                            for name, unit in FIELD_UNITS],
                                 "unsupported_fields": list(UNSUPPORTED),
                                 "conformance_scope": "FIXTURE_ONLY"}],
            "unsupported": list(UNSUPPORTED),
            "conformance_claim_policy": "PINNED_SCOPE_AND_EVIDENCE_REQUIRED",
            "standard_conformance": "NOT ASSERTED"}


def _pinned_digest(value, field):
    require(type(value) is str and len(value) == 64
            and all(c in "0123456789abcdef" for c in value), f"invalid {field}")


def declare_conformance(claim, *, scope_sha256, evidence_sha256):
    """Record a standard-conformance claim only against pinned scope and evidence.

    The declaration never asserts conformance: an independent selected
    consumer validating the export (ASAM TDF, MDF or ODX where allocated)
    remains a separate external step, and the returned record stays pending
    that validation with ``asserted`` false.
    """
    require(type(claim) is dict and set(claim) == {"standard", "scope"},
            f"claim is {type(claim).__name__}: invalid conformance claim; expected an object with exactly standard and scope")
    require(type(claim["standard"]) is str and 0 < len(claim["standard"].strip()) <= 120,
            f"claim.standard: invalid standard; expected a str of 1..120 characters once stripped")
    require(type(claim["scope"]) is str and 0 < len(claim["scope"].strip()) <= 1024,
            f"claim.scope: invalid scope; expected a str of 1..1024 characters once stripped")
    _pinned_digest(scope_sha256, "scope pin")
    _pinned_digest(evidence_sha256, "evidence pin")
    return {"schema": CONFORMANCE_DECLARATION_SCHEMA,
            "standard": claim["standard"].strip(), "scope": claim["scope"].strip(),
            "scope_sha256": scope_sha256, "evidence_sha256": evidence_sha256,
            "source_schema": SCHEMA,
            "status": "DECLARED_PENDING_INDEPENDENT_VALIDATION",
            "asserted": False, "acceptance": "NOT RUN"}


def description_xml():
    operations = "".join('<read name="' + escape(op, quote=True) + '"/>' for op in READS)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<fixture-description xmlns="urn:zarc:fixture-diagnostics:1" conformance="not-asserted">'
            + operations + '<identifier scope="body-recorded-only" unit="percent">'
            + FIXTURE_DID.hex() + '</identifier></fixture-description>\n')


def run_sequence(api, principal, role, sequence):
    """Bounded local OTX-inspired read sequence; validation precedes session open."""
    require(type(sequence) is dict and set(sequence) == {"schema", "steps"}
            and sequence["schema"] == SCHEMA, f"sequence keys {sorted(sequence) if type(sequence) is dict else type(sequence).__name__} with schema {sequence.get('schema')!r}: unsupported sequence schema; expected exactly schema and steps with the pinned schema id")
    steps = sequence["steps"]
    require(type(steps) is list and 1 <= len(steps) <= MAX_STEPS
            and all(type(step) is str and step in READS for step in steps), f"sequence.steps is {type(steps).__name__} of {len(steps) if type(steps) is list else 0}: invalid read sequence; expected 1..{MAX_STEPS} names from {sorted(READS)}")
    token = api.open(principal, role)
    try:
        outputs = [{"operation": op, "payload": _read(api, principal, token, op)} for op in steps]
        export = api.request(principal, token, "export")
    finally:
        api.close(principal, token)
    record = {"schema": SCHEMA, "sequence": deepcopy(sequence), "outputs": outputs,
              "evidence": export, "mode": "RECORDED_REPLAY", "native_execution": "NOT RUN",
              "acceptance": "NOT RUN", "conformance": "C0"}
    return {"record": record, "record_sha256": sha256_object(record)}
