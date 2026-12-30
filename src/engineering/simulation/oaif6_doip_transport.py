# SPDX-License-Identifier: Apache-2.0
"""ZARC DoIP-shaped transport codec and route state machine for Edition 6 exercises.

Scope boundary. This is a ZARC-side synthetic implementation of the ISO 13400 generic
header shape, named payload shapes and a route state machine, exercised against itself
and over two local kernel sockets (``socket.socketpair()``). It is not a DoIP stack,
not gateway conformance, not vehicle-network reachable, and it confers no target
protocol support (LANGUAGE.md:46; README.md:19 requires separate serialization and
transport evidence, and what is evidenced here is only ZARC code round-tripping its
own bytes).

Payload-type law. The type assignments implemented here follow the Edition 6 interop
wave brief: 0x0000/0x0001/0x0002 announcement family, 0x0003/0x0004 diagnostic message
and its ACK, 0x0005/0x0006 routing activation, 0x0007/0x0008 alive check, 0x0009 error,
0x4001/0x4004 diagnostic positive/negative ACK. Where that differs from the ISO
13400-2 normative table (the standard places the diagnostic message at 0x8001, and
0x4001/0x4004 are not ISO 13400-2 assignments), the tag here is a synthetic shape
identifier for this wave, not a claim of normative value. The already-tracked
``diagnostic_doip.py`` candidate uses the 0x8001/0x8002 spelling; this module never
imports it and the two type tables must not be mixed.

Diagnostic user data is opaque. A separate lane owns UDS semantics; this codec carries
``user_data`` as raw bytes behind a payload-type tag and never parses it.

Every VIN, GT, address and OEM value produced by the tests is synthetic and named as
such; no real-world identifier appears here.
"""
from __future__ import annotations

import re
import struct
import time

#: The 8-byte generic DoIP header: version, inverse, payload type, payload length.
HEADER = struct.Struct(">BBHI")
HEADER_SIZE = 8
PROTOCOL_VERSION = 0x02
VERSION_MASK = 0xFF
MAX_PAYLOAD = 65535
MAX_USER_DATA = 4096
MAX_BUFFER = 1024 * 1024

#: Wave-brief payload-type vocabulary. See the docstring for the normative deviation.
TYPE_ANNOUNCEMENT_REQUEST = 0x0000
TYPE_IDENTIFICATION_REQUEST = 0x0001
TYPE_VEHICLE_ANNOUNCEMENT = 0x0002
TYPE_DIAGNOSTIC_MESSAGE = 0x0003
TYPE_DIAGNOSTIC_MESSAGE_ACK = 0x0004
TYPE_ACTIVATION_REQUEST = 0x0005
TYPE_ACTIVATION_RESPONSE = 0x0006
TYPE_ALIVE_CHECK_REQUEST = 0x0007
TYPE_ALIVE_CHECK_RESPONSE = 0x0008
TYPE_ERROR = 0x0009
TYPE_DIAGNOSTIC_POSITIVE_ACK = 0x4001
TYPE_DIAGNOSTIC_NEGATIVE_ACK = 0x4004

#: payload type -> (name, min length, max length) shape law for every type this codec owns.
TYPE_SHAPES = {
    TYPE_ANNOUNCEMENT_REQUEST: ("announcement_request", 0, 0),
    TYPE_IDENTIFICATION_REQUEST: ("identification_request", 0, 0),
    TYPE_VEHICLE_ANNOUNCEMENT: ("vehicle_announcement", 22, 22),
    TYPE_DIAGNOSTIC_MESSAGE: ("diagnostic_message", 5, HEADER_SIZE + MAX_USER_DATA),
    TYPE_DIAGNOSTIC_MESSAGE_ACK: ("diagnostic_message_ack", 5, 5),
    TYPE_ACTIVATION_REQUEST: ("routing_activation_request", 9, 9),
    TYPE_ACTIVATION_RESPONSE: ("routing_activation_response", 9, 9),
    TYPE_ALIVE_CHECK_REQUEST: ("alive_check_request", 2, 2),
    TYPE_ALIVE_CHECK_RESPONSE: ("alive_check_response", 2, 2),
    TYPE_ERROR: ("doip_error", 3, 3),
    TYPE_DIAGNOSTIC_POSITIVE_ACK: ("diagnostic_positive_ack", 4, 4),
    TYPE_DIAGNOSTIC_NEGATIVE_ACK: ("diagnostic_negative_ack", 5, 5),
}

#: Pinned synthetic VIN shape: 17 uppercase ASCII characters excluding I, O, Q.
#: Any VIN reaching an encoder must match this shape; the law refuses near-misses.
VIN_SHAPE = re.compile(r"[A-HJ-NPR-Z0-9]{17}")
GT_SIZE = 3
OEM_DATA_SIZE = 4
RESERVED_SIZE = 2
ACTIVATION_RESERVED_SIZE = 3

#: Named tables are this module's own vocabulary (wave-brief, synthetic), not ISO enums.
ACTIVATION_TYPES = {0x00: "default", 0x01: "oem_specific", 0x02: "external_tester"}
ACTIVATION_RESPONSE_CODES = {0x00: "rejected_unspecified", 0x10: "accepted",
                             0x11: "accepted_confirmation_required",
                             0x12: "rejected_authentication_required"}
DIAGNOSTIC_ACK_CODES = {0x00: "positive", 0x01: "negative_resources", 0x02: "negative_unconfirmed"}
NEGATIVE_ACK_REASONS = {0x01: "memory_unavailable", 0x02: "target_unreachable",
                        0x03: "too_many_sessions"}
ERROR_CODES = {0x00: "invalid_header", 0x01: "inconsistent_length", 0x02: "unknown_payload_type",
               0x05: "routing_denied", 0x06: "unsupported_activation_type"}

#: payload type -> fields ``DoipConnection.handle`` dereferences on that branch. This is the
#: shape ``MESSAGE_SHAPE`` asserts: a dict that reaches a branch without the branch's fields is
#: refused by the guard and named, instead of escaping it and dying with a bare ``KeyError``
#: inside the branch. Types with an empty tuple are the ones ``handle`` answers without reading
#: a payload field at all (the identification family) or hands to the dispatch refusal (0x0006).
HANDLE_REQUIRED_FIELDS = {
    TYPE_ANNOUNCEMENT_REQUEST: (),
    TYPE_IDENTIFICATION_REQUEST: (),
    TYPE_VEHICLE_ANNOUNCEMENT: ("vin", "gt", "logical_address"),
    TYPE_DIAGNOSTIC_MESSAGE: ("source_address", "target_address", "ack_required", "user_data"),
    TYPE_DIAGNOSTIC_MESSAGE_ACK: ("source_address", "target_address"),
    TYPE_ACTIVATION_REQUEST: ("tester_address", "activation_type"),
    TYPE_ACTIVATION_RESPONSE: (),
    TYPE_ALIVE_CHECK_REQUEST: ("address",),
    TYPE_ALIVE_CHECK_RESPONSE: ("address",),
    TYPE_ERROR: ("error_code_name", "initiating_address"),
    TYPE_DIAGNOSTIC_POSITIVE_ACK: ("source_address", "target_address"),
    TYPE_DIAGNOSTIC_NEGATIVE_ACK: ("source_address", "target_address"),
}

#: The association kinds ``DoipConnection`` accepts, in the order the refusal lists them. The
#: table is this module's own vocabulary: routing activation and diagnostics are legal on the
#: stream association only, announcements also travel on the datagram one.
TRANSPORT_KINDS = ("tcp", "udp")

#: Scope tokens carried on every produced record so no consumer misreads the evidence.
SCOPE_SYNTHETIC = "WAVE_BRIEF_TYPE_TABLE_NOT_ISO_NORMATIVE"
SCOPE_OPAQUE = "USER_DATA_OPAQUE_NO_UDS_PARSING"
SCOPE_SOCKETS = "TWO_LOCAL_KERNEL_SOCKETS_NOT_INDEPENDENT_IMPLEMENTATIONS"


class DoipRefusal(ValueError):
    """Typed refusal. ``reason`` is the machine token a ledger row can cite."""

    def __init__(self, reason, detail):
        self.reason = reason
        super().__init__(f"{reason}: {detail}")


def require(condition, reason, detail):
    if not condition:
        raise DoipRefusal(reason, detail)


def _check_uint16(value, label, site):
    """The single ``ADDRESS_RANGE`` law: an int in 0..65535, with the call site in the text.

    Both former copies of this check (``_word``, which packs the word into a payload, and
    ``_word_value``, which keeps it as an int for the state machine) are one law with one
    refusal text; ``site`` is what keeps the two distinguishable, so a merge that routes a
    caller to the wrong side of the codec still reads differently from the other one.
    """
    require(type(value) is int and 0 <= value <= 0xFFFF, "ADDRESS_RANGE",
            f"{label} is {value!r}: invalid uint16 address; expected an int in 0..65535 "
            f"as the {site}")
    return value


def _word(value, label):
    """uint16 law plus the big-endian packing the wire wants."""
    return struct.pack(">H", _check_uint16(value, label, "payload word"))


def _byte(value, label, table=None):
    require(type(value) is int and 0 <= value <= 0xFF, "FIELD_RANGE",
            f"{label} is {value!r}: invalid uint8 field; expected an int in 0..255")
    if table is not None:
        require(value in table, "VALUE_UNNAMED",
                f"{label} is 0x{value:02X}: unnamed value; expected one of "
                f"{sorted(table)} from this module's synthetic table")
    return bytes([value])


def _blob(value, size, label):
    require(type(value) is bytes and len(value) == size, "FIELD_SIZE",
            f"{label} is {value!r}: expected exactly {size} bytes")
    return value


def validate_vin(vin):
    """Refuse a VIN that is not the pinned 17-character ASCII shape."""
    require(type(vin) is str, "VIN_SHAPE", f"vin is {type(vin).__name__}: expected a str")
    require(vin.isascii(), "VIN_SHAPE", f"vin {vin!r}: non-ASCII VIN refused")
    require(VIN_SHAPE.fullmatch(vin) is not None, "VIN_SHAPE",
            f"vin {vin!r} ({len(vin)} chars): VIN is not the pinned shape; expected 17 "
            "uppercase [A-HJ-NPR-Z0-9] characters, excluding I, O, Q")
    return vin.encode("ascii")


def validate_gt(gt):
    """The 3-byte GT is carried verbatim; only its size is law."""
    require(type(gt) is bytes, "GT_LENGTH", f"gt is {type(gt).__name__}: expected bytes")
    require(len(gt) == GT_SIZE, "GT_LENGTH",
            f"gt is {len(gt)} bytes: expected exactly {GT_SIZE} bytes")
    return gt


def build_header(payload_type, payload_length, *, version=PROTOCOL_VERSION):
    """The 8 exact header bytes for one message."""
    require(type(payload_type) is int and payload_type in TYPE_SHAPES, "UNKNOWN_PAYLOAD_TYPE",
            f"payload type 0x{payload_type:04X}: unknown; expected one of "
            f"{sorted(TYPE_SHAPES)}")
    require(type(payload_length) is int and 0 <= payload_length <= MAX_PAYLOAD, "PAYLOAD_TOO_LARGE",
            f"payload length {payload_length!r}: exceeds the codec bound 0..{MAX_PAYLOAD} that "
            f"this module sets for itself; the header length field is a uint32, so "
            f"{payload_length} is representable on the wire but refused by this codec")
    return HEADER.pack(version, version ^ VERSION_MASK, payload_type, payload_length)


def encode_message(payload_type, payload, *, version=PROTOCOL_VERSION):
    """Header plus payload bytes, with declared length taken from the actual buffer."""
    require(payload_type in TYPE_SHAPES, "UNKNOWN_PAYLOAD_TYPE",
            f"payload type 0x{payload_type:04X}: unknown; expected one of {sorted(TYPE_SHAPES)}")
    require(type(payload) is bytes, "PAYLOAD_TYPE",
            f"payload is {type(payload).__name__}: expected bytes")
    _, low, high = TYPE_SHAPES[payload_type]
    require(low <= len(payload) <= high, "PAYLOAD_SHAPE",
            f"payload type 0x{payload_type:04X} carries {len(payload)} bytes; expected {low}..{high}")
    return build_header(payload_type, len(payload), version=version) + payload


# --- payload builders (each returns the payload bytes only) --------------------------

def build_identification_request():
    """0x0001 vehicle identification request: empty payload by shape law."""
    return b""


def build_vehicle_announcement(vin, gt, logical_address):
    """0x0002 announcement: VIN(17 ASCII) + GT(3) + uint16 logical address."""
    return validate_vin(vin) + validate_gt(gt) + _word(logical_address, "logical_address")


def build_activation_request(activation_type, tester_address, oem_data):
    """0x0005: type(1) + tester uint16 + reserved 2 zero bytes + OEM(4)."""
    return (_byte(activation_type, "activation_type", ACTIVATION_TYPES)
            + _word(tester_address, "tester_address")
            + bytes(RESERVED_SIZE)
            + _blob(oem_data, OEM_DATA_SIZE, "oem_data"))


def build_activation_response(entity_address, tester_address, activation_type, response_code,
                              reserved=None):
    """0x0006: entity uint16 + tester uint16 + type(1) + response code(1) + reserved 3 zero."""
    reserved = bytes(ACTIVATION_RESERVED_SIZE) if reserved is None else reserved
    return (_word(entity_address, "entity_address") + _word(tester_address, "tester_address")
            + _byte(activation_type, "activation_type", ACTIVATION_TYPES)
            + _byte(response_code, "response_code", ACTIVATION_RESPONSE_CODES)
            + _blob(reserved, ACTIVATION_RESERVED_SIZE, "reserved"))


def build_diagnostic_message(source_address, target_address, user_data, ack_required=False):
    """0x0003 payload: SA uint16 + TA uint16 + ack flag(1) + opaque user data bytes.

    ``user_data`` is validated for size only and copied verbatim; this codec never
    interprets it (the UDS lane owns that semantics and does not exist here).
    """
    require(type(user_data) is bytes and 1 <= len(user_data) <= MAX_USER_DATA, "USER_DATA_RANGE",
            f"user_data is {type(user_data).__name__} of "
            f"{len(user_data) if type(user_data) is bytes else '?'} bytes: expected 1..{MAX_USER_DATA} bytes of opaque payload")
    require(ack_required in (True, False), "FLAG_RANGE",
            f"ack_required is {ack_required!r}: expected a bool")
    return (_word(source_address, "source_address") + _word(target_address, "target_address")
            + bytes([1 if ack_required else 0]) + user_data)


def build_diagnostic_ack(source_address, target_address, ack_code=0x00):
    """0x0004: SA + TA + named ack code."""
    return (_word(source_address, "source_address") + _word(target_address, "target_address")
            + _byte(ack_code, "ack_code", DIAGNOSTIC_ACK_CODES))


def build_alive_check(address):
    """0x0007 request / 0x0008 response share the single uint16 counterpart address shape."""
    return _word(address, "address")


def build_error(error_code, initiating_address=0x0000):
    """0x0009: named error code(1) + uint16 address context."""
    return _byte(error_code, "error_code", ERROR_CODES) + _word(initiating_address, "initiating_address")


def build_diagnostic_positive_ack(source_address, target_address):
    """0x4001: SA + TA."""
    return _word(source_address, "source_address") + _word(target_address, "target_address")


def build_diagnostic_negative_ack(source_address, target_address, reason_code):
    """0x4004: SA + TA + named reason code."""
    return (_word(source_address, "source_address") + _word(target_address, "target_address")
            + _byte(reason_code, "reason_code", NEGATIVE_ACK_REASONS))


def _diagnostic_body(source_address, target_address, user_data, ack_required):
    return build_diagnostic_message(source_address, target_address, user_data, ack_required)


def message_diagnostic(source_address, target_address, user_data, ack_required=True, **kwargs):
    """Full 0x0003 message bytes."""
    return encode_message(TYPE_DIAGNOSTIC_MESSAGE,
                          _diagnostic_body(source_address, target_address, user_data, ack_required),
                          **kwargs)


def message_identification_request(**kwargs):
    return encode_message(TYPE_IDENTIFICATION_REQUEST, build_identification_request(), **kwargs)


def message_announcement_request(**kwargs):
    return encode_message(TYPE_ANNOUNCEMENT_REQUEST, b"", **kwargs)


def message_vehicle_announcement(vin, gt, logical_address, **kwargs):
    return encode_message(TYPE_VEHICLE_ANNOUNCEMENT,
                          build_vehicle_announcement(vin, gt, logical_address), **kwargs)


def message_activation_request(activation_type, tester_address, oem_data, **kwargs):
    return encode_message(TYPE_ACTIVATION_REQUEST,
                          build_activation_request(activation_type, tester_address, oem_data), **kwargs)


def message_activation_response(entity_address, tester_address, activation_type, response_code, **kwargs):
    return encode_message(TYPE_ACTIVATION_RESPONSE,
                          build_activation_response(entity_address, tester_address,
                                                    activation_type, response_code), **kwargs)


def message_alive_check_request(address, **kwargs):
    return encode_message(TYPE_ALIVE_CHECK_REQUEST, build_alive_check(address), **kwargs)


def message_alive_check_response(address, **kwargs):
    return encode_message(TYPE_ALIVE_CHECK_RESPONSE, build_alive_check(address), **kwargs)


def message_error(error_code, initiating_address=0x0000, **kwargs):
    return encode_message(TYPE_ERROR, build_error(error_code, initiating_address), **kwargs)


def message_diagnostic_ack(source_address, target_address, ack_code=0x00, **kwargs):
    return encode_message(TYPE_DIAGNOSTIC_MESSAGE_ACK,
                          build_diagnostic_ack(source_address, target_address, ack_code), **kwargs)


def message_diagnostic_positive_ack(source_address, target_address, **kwargs):
    return encode_message(TYPE_DIAGNOSTIC_POSITIVE_ACK,
                          build_diagnostic_positive_ack(source_address, target_address), **kwargs)


def message_diagnostic_negative_ack(source_address, target_address, reason_code, **kwargs):
    return encode_message(TYPE_DIAGNOSTIC_NEGATIVE_ACK,
                          build_diagnostic_negative_ack(source_address, target_address, reason_code), **kwargs)


# --- decoding ------------------------------------------------------------------------

def parse_header(raw8, *, expected_version=PROTOCOL_VERSION):
    """Typed header decode: version law, inverse law, known payload type."""
    require(type(raw8) is bytes and len(raw8) == HEADER_SIZE, "HEADER_SIZE",
            f"header is {len(raw8) if type(raw8) is bytes else type(raw8).__name__} bytes: "
            f"expected exactly {HEADER_SIZE} bytes")
    version, inverse, payload_type, payload_length = HEADER.unpack(raw8)
    require(version == expected_version, "VERSION_MISMATCH",
            f"observed protocol version 0x{version:02X} vs expected 0x{expected_version:02X}: "
            "version mismatch; both values are reported")
    require(inverse == version ^ VERSION_MASK, "HEADER_INVERSE_MISMATCH",
            f"observed inverse byte 0x{inverse:02X} vs required 0x{version ^ VERSION_MASK:02X} "
            f"for version 0x{version:02X}: the inverse-of-version law (0xFF ^ version) is violated")
    require(payload_type in TYPE_SHAPES, "UNKNOWN_PAYLOAD_TYPE",
            f"payload type 0x{payload_type:04X}: unknown; expected one of {sorted(TYPE_SHAPES)}")
    require(0 <= payload_length <= MAX_PAYLOAD, "PAYLOAD_TOO_LARGE",
            f"declared payload length {payload_length}: exceeds the codec bound {MAX_PAYLOAD}")
    return {"version": version, "inverse": inverse, "payload_type": payload_type,
            "payload_length": payload_length}


def _decode_payload(payload_type, payload):
    name, low, high = TYPE_SHAPES[payload_type]
    require(low <= len(payload) <= high, "PAYLOAD_SHAPE",
            f"{name} payload is {len(payload)} bytes; expected {low}..{high}")
    fields = {"payload_type": payload_type, "payload_type_name": name, "payload": payload}
    if payload_type in (TYPE_ANNOUNCEMENT_REQUEST, TYPE_IDENTIFICATION_REQUEST):
        return fields
    if payload_type == TYPE_VEHICLE_ANNOUNCEMENT:
        vin_bytes, gt, address = payload[:17], payload[17:20], struct.unpack(">H", payload[20:22])[0]
        vin = vin_bytes.decode("ascii", errors="replace")
        require(VIN_SHAPE.fullmatch(vin) is not None, "VIN_SHAPE",
                f"decoded VIN {vin!r} is not the pinned shape; the wire carried a malformed VIN")
        fields.update({"vin": vin, "gt": gt, "logical_address": address})
        return fields
    if payload_type == TYPE_DIAGNOSTIC_MESSAGE:
        source, target = struct.unpack(">HH", payload[:4])
        require(payload[4] in (0x00, 0x01), "FLAG_RANGE",
                f"ack flag is 0x{payload[4]:02X}: expected 0x00 or 0x01")
        fields.update({"source_address": source, "target_address": target,
                       "ack_required": payload[4] == 0x01, "user_data": payload[5:],
                       "user_data_scope": SCOPE_OPAQUE})
        return fields
    if payload_type == TYPE_DIAGNOSTIC_MESSAGE_ACK:
        source, target = struct.unpack(">HH", payload[:4])
        require(payload[4] in DIAGNOSTIC_ACK_CODES, "VALUE_UNNAMED",
                f"ack code 0x{payload[4]:02X}: unnamed")
        fields.update({"source_address": source, "target_address": target, "ack_code": payload[4]})
        return fields
    if payload_type == TYPE_ACTIVATION_REQUEST:
        activation_type, tester, reserved = payload[0], struct.unpack(">H", payload[1:3])[0], payload[3:5]
        require(activation_type in ACTIVATION_TYPES, "VALUE_UNNAMED",
                f"activation type 0x{activation_type:02X}: unnamed")
        require(reserved == bytes(RESERVED_SIZE), "RESERVED_NONZERO",
                f"reserved field is {reserved.hex()}: expected 0000")
        fields.update({"activation_type": activation_type, "activation_type_name": ACTIVATION_TYPES[activation_type],
                       "tester_address": tester, "oem_data": payload[5:9]})
        return fields
    if payload_type == TYPE_ACTIVATION_RESPONSE:
        entity, tester = struct.unpack(">HH", payload[:4])
        activation_type, code, reserved = payload[4], payload[5], payload[6:9]
        require(activation_type in ACTIVATION_TYPES, "VALUE_UNNAMED",
                f"activation type 0x{activation_type:02X}: unnamed")
        require(code in ACTIVATION_RESPONSE_CODES, "VALUE_UNNAMED",
                f"response code 0x{code:02X}: unnamed")
        require(reserved == bytes(ACTIVATION_RESERVED_SIZE), "RESERVED_NONZERO",
                f"reserved field is {reserved.hex()}: expected 000000")
        fields.update({"entity_address": entity, "tester_address": tester,
                       "activation_type": activation_type, "response_code": code,
                       "response_code_name": ACTIVATION_RESPONSE_CODES[code]})
        return fields
    if payload_type in (TYPE_ALIVE_CHECK_REQUEST, TYPE_ALIVE_CHECK_RESPONSE):
        fields["address"] = struct.unpack(">H", payload)[0]
        return fields
    if payload_type == TYPE_ERROR:
        require(payload[0] in ERROR_CODES, "VALUE_UNNAMED", f"error code 0x{payload[0]:02X}: unnamed")
        fields.update({"error_code": payload[0], "error_code_name": ERROR_CODES[payload[0]],
                       "initiating_address": struct.unpack(">H", payload[1:3])[0]})
        return fields
    if payload_type == TYPE_DIAGNOSTIC_POSITIVE_ACK:
        source, target = struct.unpack(">HH", payload)
        fields.update({"source_address": source, "target_address": target})
        return fields
    if payload_type == TYPE_DIAGNOSTIC_NEGATIVE_ACK:
        source, target = struct.unpack(">HH", payload[:4])
        require(payload[4] in NEGATIVE_ACK_REASONS, "VALUE_UNNAMED",
                f"reason code 0x{payload[4]:02X}: unnamed")
        fields.update({"source_address": source, "target_address": target,
                       "reason_code": payload[4], "reason_code_name": NEGATIVE_ACK_REASONS[payload[4]]})
        return fields
    raise AssertionError("unreachable: dispatch is over TYPE_SHAPES keys")


def decode_message(raw, *, expected_version=PROTOCOL_VERSION):
    """Decode one complete message buffer; length must agree with the buffer exactly."""
    header = parse_header(raw[:HEADER_SIZE] if type(raw) is bytes and len(raw) >= HEADER_SIZE else b"",
                          expected_version=expected_version)
    total = HEADER_SIZE + header["payload_length"]
    require(type(raw) is bytes and len(raw) == total, "PAYLOAD_LENGTH_MISMATCH",
            f"declared length {header['payload_length']} implies {total} bytes but the buffer "
            f"is {len(raw) if type(raw) is bytes else type(raw).__name__} bytes: header and buffer disagree")
    fields = _decode_payload(header["payload_type"], raw[HEADER_SIZE:total])
    fields["version"] = header["version"]
    fields["scope"] = SCOPE_SYNTHETIC
    return fields


class DoipStreamReader:
    """Streaming decoder: tolerates split headers and multiple messages per buffer.

    Refusal behaviour, because a transport decoder on a chatty bus must keep usable after
    meeting a frame it will not accept:

    * ``feed`` checks the bound *before* committing, so a ``BUFFER_OVERFLOW`` refusal leaves
      the reader exactly as it was and a later legal feed still works.
    * ``pop`` refuses a bad *header* without consuming it, so the refusal stays locatable and
      the caller still owns the bytes. That is what ``resync()`` is for: it hands those
      refused header bytes back and lets the frames behind them through. A refused
      *payload* has already been consumed by ``pop`` and needs no recovery.
    """

    def __init__(self, *, expected_version=PROTOCOL_VERSION, max_buffer=MAX_BUFFER):
        self._buffer = bytearray()
        self._expected_version = expected_version
        self._max_buffer = max_buffer

    def feed(self, data):
        require(type(data) is bytes and data != b"", "FEED_EMPTY",
                "stream feed expects non-empty bytes")
        projected = len(self._buffer) + len(data)
        require(projected <= self._max_buffer, "BUFFER_OVERFLOW",
                f"buffered {projected} bytes exceeds bound {self._max_buffer}: this feed of "
                f"{len(data)} bytes was refused before it was committed, so the reader still "
                f"holds {len(self._buffer)} bytes")
        self._buffer.extend(data)

    def pending_bytes(self):
        return len(self._buffer)

    def resync(self):
        """Recover from a header refusal: drop the refused header and hand it back.

        Returns ``{"reason": <machine token>, "detail": <the refusal text>, "discarded":
        <the 8 bytes>}`` after consuming exactly ``HEADER_SIZE`` bytes, so the caller keeps
        the rejected bytes for a log or a NACK and every later frame in the buffer is still
        delivered. Returns ``None`` and consumes nothing when fewer than ``HEADER_SIZE``
        bytes are buffered or the buffered head is a legal header: recovery can never eat a
        good frame, and one refused header is dropped per call.
        """
        if len(self._buffer) < HEADER_SIZE:
            return None
        head = bytes(self._buffer[:HEADER_SIZE])
        try:
            parse_header(head, expected_version=self._expected_version)
        except DoipRefusal as refusal:
            del self._buffer[:HEADER_SIZE]
            return {"reason": refusal.reason, "detail": str(refusal), "discarded": head}
        return None

    def pop(self):
        """Return the next complete decoded message, or None if more bytes are needed.

        Raises the typed header refusal of the buffered head and keeps it buffered; call
        :meth:`resync` to move past a head the codec will not accept.
        """
        if len(self._buffer) < HEADER_SIZE:
            return None
        header = parse_header(bytes(self._buffer[:HEADER_SIZE]),
                              expected_version=self._expected_version)
        total = HEADER_SIZE + header["payload_length"]
        if len(self._buffer) < total:
            return None
        payload = bytes(self._buffer[HEADER_SIZE:total])
        del self._buffer[:total]
        fields = _decode_payload(header["payload_type"], payload)
        fields["version"] = header["version"]
        fields["scope"] = SCOPE_SYNTHETIC
        return fields

    def pop_all(self):
        out = []
        while True:
            message = self.pop()
            if message is None:
                return out
            out.append(message)


def pump_socket(sock, reader, *, expect, chunk_size=3):
    """Pull at least ``expect`` messages from a socket through ``reader`` in small reads.

    ``chunk_size`` smaller than the header deliberately splits headers across kernel
    socket reads; EOF with an incomplete tail is a truncation refusal.
    """
    require(type(expect) is int and expect >= 1, "PUMP_COUNT",
            f"expect {expect!r}: expected a positive int")
    require(type(chunk_size) is int and 1 <= chunk_size <= 65536, "PUMP_CHUNK",
            f"chunk_size {chunk_size!r}: expected an int in 1..65536")
    messages = []
    while len(messages) < expect:
        chunk = sock.recv(chunk_size)
        if not chunk:
            raise DoipRefusal("STREAM_TRUNCATED",
                              f"peer closed with {reader.pending_bytes()} buffered bytes and "
                              f"{expect - len(messages)} message(s) still unread")
        reader.feed(chunk)
        messages.extend(reader.pop_all())
    return messages


# --- route state machine ---------------------------------------------------------------

class DoipConnection:
    """DoIP-entity side of one association: activation law, route table, timers as data.

    All time is injected through ``clock`` (default ``time.monotonic``); tests drive a
    fake clock and nothing sleeps. Timeout semantics are carried as data on every
    produced record: ``alive_check_seconds``, ``ack_timeout_seconds``, ``now``,
    ``deadline``. ``transport`` is the declared association kind: only ``"tcp"`` may
    carry routing activation and diagnostics; ``"udp"`` answers announcements only.
    """

    def __init__(self, *, entity_address, vin, gt, allowed_targets, transport="tcp",
                 alive_check_seconds=50.0, ack_timeout_seconds=2.0, clock=None):
        self.entity_address = _word_value(entity_address, "entity_address")
        self.vin = validate_vin(vin).decode("ascii")
        self.gt = validate_gt(gt)
        require(type(allowed_targets) in (set, frozenset) and allowed_targets
                and all(type(t) is int and 0 <= t <= 0xFFFF for t in allowed_targets),
                "TARGET_TABLE", f"allowed_targets is {allowed_targets!r}: expected a non-empty "
                "set of uint16 addresses")
        self.allowed_targets = frozenset(allowed_targets)
        require(transport in TRANSPORT_KINDS, "TRANSPORT_KIND",
                f"transport {transport!r}: expected "
                + " or ".join(repr(kind) for kind in TRANSPORT_KINDS))
        self.transport = transport
        for name, value in (("alive_check_seconds", alive_check_seconds),
                            ("ack_timeout_seconds", ack_timeout_seconds)):
            require(type(value) in (int, float) and not isinstance(value, bool) and value > 0,
                    "TIMER_RANGE", f"{name} is {value!r}: expected a positive number")
        self.alive_check_seconds = float(alive_check_seconds)
        self.ack_timeout_seconds = float(ack_timeout_seconds)
        self._clock = clock if clock is not None else time.monotonic
        self.state = "AWAITING_ACTIVATION"
        self.activated_tester = None
        self.last_activity = None
        self.awaiting_alive_check = False
        self.pending_ack = None
        self.route_epoch = 0
        self.log = []

    def now(self):
        value = self._clock()
        require(type(value) in (int, float) and not isinstance(value, bool), "CLOCK_TYPE",
                f"clock returned {value!r}: expected a number")
        return float(value)

    def status(self, now=None):
        """Timeout semantics as data, never as wall-clock side effects."""
        now = self.now() if now is None else now
        return {"state": self.state, "transport": self.transport,
                "activated_tester": self.activated_tester,
                "last_activity": self.last_activity,
                "alive_check_seconds": self.alive_check_seconds,
                "ack_timeout_seconds": self.ack_timeout_seconds,
                "tester_present": (self.state == "ROUTE_ACTIVE" and self.last_activity is not None
                                   and now - self.last_activity < self.alive_check_seconds),
                "route_epoch": self.route_epoch, "pending_ack": self.pending_ack,
                "scope": SCOPE_SOCKETS}

    def _refuse(self, reason, detail, now):
        self.log.append({"kind": "refusal", "reason": reason, "now": now})
        raise DoipRefusal(reason, detail)

    def handle(self, message, now=None):
        """Advance the state machine on one decoded message dict; return a record.

        ``MESSAGE_SHAPE`` is the whole entry law: the argument must be a dict, carry an int
        ``payload_type`` this codec knows, and carry every field this payload type's branch
        dereferences (``HANDLE_REQUIRED_FIELDS``). A dict that fails any part of it is refused
        here with the offending field named, so no branch below can die with a bare
        ``KeyError``. A record always carries ``kind``, the triggering ``payload_type`` and the
        timeout data snapshot. Policy violations raise :class:`DoipRefusal` with the named
        token rather than mutating state.
        """
        now = self.now() if now is None else now
        require(type(message) is dict, "MESSAGE_SHAPE",
                f"handle received {type(message).__name__}: expected a decoded message dict")
        payload_type = message.get("payload_type")
        require(type(payload_type) is int, "MESSAGE_SHAPE",
                f"handle received a dict whose 'payload_type' is {type(payload_type).__name__}: "
                "expected a decoded message dict with an int payload type")
        shape = TYPE_SHAPES.get(payload_type)
        name = "unknown" if shape is None else shape[0]
        missing = [field for field in HANDLE_REQUIRED_FIELDS.get(payload_type, ())
                   if field not in message]
        require(not missing, "MESSAGE_SHAPE",
                f"{name} message 0x{payload_type:04X} carries no "
                f"{', '.join(missing)}: expected a decoded message dict with "
                f"{', '.join(HANDLE_REQUIRED_FIELDS.get(payload_type, ()))} for this payload type")
        if payload_type in (TYPE_ANNOUNCEMENT_REQUEST, TYPE_IDENTIFICATION_REQUEST):
            reply = message_vehicle_announcement(self.vin, self.gt, self.entity_address)
            record = {"kind": "announcement_response", "trigger": name, "now": now,
                      "bytes": reply, "vin_scope": "SYNTHETIC_VIN_NAMED_IN_TESTS"}
        elif payload_type == TYPE_VEHICLE_ANNOUNCEMENT:
            require(message.get("vin") == self.vin, "VIN_MISMATCH",
                    f"announcement carries VIN {message.get('vin')!r} but this entity is pinned to "
                    f"{self.vin!r}: an entity ignores announcements for another vehicle")
            record = {"kind": "announcement_observed", "trigger": name, "now": now,
                      "vin": message["vin"], "gt": message["gt"],
                      "logical_address": message["logical_address"]}
        elif payload_type == TYPE_ACTIVATION_REQUEST:
            record = self._handle_activation(message, now)
        elif payload_type == TYPE_DIAGNOSTIC_MESSAGE:
            record = self._handle_diagnostic(message, now)
        elif payload_type == TYPE_ALIVE_CHECK_REQUEST:
            self._require_route(now)
            require(message["address"] == self.activated_tester, "WRONG_SOURCE_ADDRESS",
                    f"alive check from 0x{message['address']:04X} vs activated tester "
                    f"0x{self.activated_tester:04X}")
            self.last_activity = now
            self.awaiting_alive_check = False
            record = {"kind": "alive_check_response", "trigger": name, "now": now,
                      "bytes": message_alive_check_response(self.entity_address)}
        elif payload_type == TYPE_ALIVE_CHECK_RESPONSE:
            self._require_route(now)
            require(message["address"] == self.entity_address, "ALIVE_CHECK_MISMATCH",
                    f"alive check response echoes 0x{message['address']:04X} vs own entity "
                    f"address 0x{self.entity_address:04X}")
            self.awaiting_alive_check = False
            self.last_activity = now
            record = {"kind": "route_kept_alive", "trigger": name, "now": now}
        elif payload_type in (TYPE_DIAGNOSTIC_MESSAGE_ACK, TYPE_DIAGNOSTIC_POSITIVE_ACK,
                              TYPE_DIAGNOSTIC_NEGATIVE_ACK):
            self._require_route(now)
            require(message["source_address"] == self.activated_tester, "WRONG_SOURCE_ADDRESS",
                    f"ack from 0x{message['source_address']:04X} vs activated tester "
                    f"0x{self.activated_tester:04X}")
            self.pending_ack = None
            record = {"kind": "ack_observed", "trigger": name, "now": now,
                      "pair": (message["source_address"], message["target_address"])}
        elif payload_type == TYPE_ERROR:
            record = {"kind": "error_observed", "trigger": name, "now": now,
                      "error_code_name": message["error_code_name"],
                      "initiating_address": message["initiating_address"]}
        else:  # live: a caller-supplied type outside TYPE_SHAPES, and 0x0006, have no branch
            self._refuse("UNKNOWN_PAYLOAD_TYPE",
                         f"handle received payload type 0x{payload_type:04X}"
                         + ("" if shape is None else f" ({name})")
                         + f": this state machine has no branch for it; expected one of "
                           f"{sorted(set(TYPE_SHAPES) - {TYPE_ACTIVATION_RESPONSE})}", now)
        self.log.append({"kind": record["kind"], "payload_type": payload_type, "now": now})
        record["status"] = self.status(now)
        return record

    def _require_tcp(self, now, what):
        if self.transport != "tcp":
            self._refuse("ACTIVATION_REQUIRES_TCP" if what == "activation" else "DIAGNOSTIC_REQUIRES_TCP",
                         f"{what} over transport {self.transport!r}: the routing-activation and "
                         "diagnostic legs require the TCP association; UDP carries announcements only", now)

    def _require_route(self, now):
        if self.state != "ROUTE_ACTIVE":
            self._refuse("DIAGNOSTIC_BEFORE_ACTIVATION",
                         f"message while state is {self.state!r}: routing activation must "
                         "precede every diagnostic-leg message", now)

    def _handle_activation(self, message, now):
        self._require_tcp(now, "activation")
        tester = message["tester_address"]
        code = message.get("requested_response_code")
        require(code is None or code in ACTIVATION_RESPONSE_CODES, "VALUE_UNNAMED",
                f"requested_response_code {code!r}: unnamed")
        replaced = None
        if self.state == "ROUTE_ACTIVE" and self.activated_tester != tester:
            replaced = self.activated_tester
        self.state = "ROUTE_ACTIVE"
        self.activated_tester = tester
        self.last_activity = now
        self.awaiting_alive_check = False
        self.pending_ack = None
        self.route_epoch += 1
        response_code = code if code is not None else 0x10
        return {"kind": "routing_activation_response", "trigger": "routing_activation_request",
                "now": now, "tester_address": tester, "route_epoch": self.route_epoch,
                "replaced_tester": replaced, "response_code": response_code,
                "response_code_name": ACTIVATION_RESPONSE_CODES[response_code],
                "bytes": message_activation_response(self.entity_address, tester,
                                                     message["activation_type"], response_code)}

    def _handle_diagnostic(self, message, now):
        self._require_tcp(now, "diagnostics")
        self._require_route(now)
        source, target = message["source_address"], message["target_address"]
        require(source == self.activated_tester, "WRONG_SOURCE_ADDRESS",
                f"diagnostic message from 0x{source:04X} while the route is activated for "
                f"tester 0x{self.activated_tester:04X}: source address must match the activation")
        require(source != target, "PAIR_CONTRADICTS_ACTIVATION",
                f"diagnostic pair 0x{source:04X}->0x{target:04X} addresses the tester itself: "
                "the activated route is tester->entity, so this SA/TA pair contradicts it")
        require(target in self.allowed_targets, "UNKNOWN_TARGET",
                f"target 0x{target:04X} is not in the entity route table "
                f"{sorted(self.allowed_targets)}: unknown target refused")
        self.last_activity = now
        record = {"kind": "diagnostic_accepted", "trigger": "diagnostic_message", "now": now,
                  "pair": (source, target), "user_data": message["user_data"],
                  "user_data_scope": SCOPE_OPAQUE}
        if message["ack_required"]:
            token = self.route_epoch
            self.pending_ack = {"token": token, "deadline": now + self.ack_timeout_seconds}
            record["pending_ack"] = dict(self.pending_ack)
            record["ack_bytes"] = message_diagnostic_ack(self.entity_address, source)
            record["ack_deadline"] = self.pending_ack["deadline"]
        return record

    def close_route(self, reason, now=None):
        """Drop the active route; returns the resulting status snapshot as data."""
        now = self.now() if now is None else now
        self.state = "AWAITING_ACTIVATION"
        self.activated_tester = None
        self.pending_ack = None
        self.awaiting_alive_check = False
        self.log.append({"kind": "route_closed", "reason": reason, "now": now})
        return {"kind": "route_closed", "reason": reason, "now": now, "status": self.status(now)}

    def expire(self, now=None):
        """Timer pump: emits alive-check request, then ACK_TIMEOUT / ALIVE_CHECK_TIMEOUT.

        First call past the activity window returns an alive-check request record. If no
        response arrives before the window passes again, the route closes as an
        ``alive_check_timeout`` record. A pending ACK past its deadline raises the typed
        ``ACK_TIMEOUT`` refusal. Nothing sleeps; the caller moves the clock.
        """
        now = self.now() if now is None else now
        if self.state != "ROUTE_ACTIVE":
            return {"kind": "idle", "now": now}
        if self.pending_ack is not None and now > self.pending_ack["deadline"]:
            self.pending_ack = None
            self.log.append({"kind": "refusal", "reason": "ACK_TIMEOUT", "now": now})
            raise DoipRefusal("ACK_TIMEOUT",
                              f"pending ack deadline {self.ack_timeout_seconds}s passed at "
                              f"now={now}: no acknowledgement was observed for the route "
                              f"epoch {self.route_epoch}")
        if now - self.last_activity >= self.alive_check_seconds:
            if self.awaiting_alive_check:
                return self.close_route("ALIVE_CHECK_TIMEOUT", now)
            self.awaiting_alive_check = True
            return {"kind": "alive_check_request", "now": now,
                    "bytes": message_alive_check_request(self.activated_tester),
                    "deadline": now + self.alive_check_seconds}
        return {"kind": "within_window", "now": now,
                "deadline": self.last_activity + self.alive_check_seconds}


def _word_value(value, label):
    """uint16 law, returning the int: the same :func:`_check_uint16` as the packing side."""
    return _check_uint16(value, label, "constructor argument")


def edition6_key(row):
    """Extract the Edition 6 tuple this exchange must be keyed to from a ledger row dict.

    Reads ``id``, ``target``, ``edition``, ``selector``, ``member``, ``unit`` and
    ``datatype`` from the row the caller obtained via
    ``engineering.integration.oaif.edition6_interop_ledger.load_ledger``; nothing here
    opens files or hardcodes the values.
    """
    require(type(row) is dict, "LEDGER_ROW", f"row is {type(row).__name__}: expected the ledger row dict")
    key = {}
    for field in ("id", "target", "edition", "selector", "member", "unit", "datatype"):
        value = row.get(field)
        require(type(value) is str and value != "", "LEDGER_FIELD",
                f"ledger row field {field!r} is {value!r}: expected a non-empty str")
        key[field] = value
    return key


def encode_keyed_diagnostic(row, keying_selector_value, user_data, source, target, **kwargs):
    """Encode the ledger selector as the row's datatype inside opaque user data.

    The pinned ``E6I-09-DOIP`` row is ``datatype uint16`` with ``selector "1234"``, so
    the uint16 big-endian of ``int(selector)`` travels in the wire payload. ``member``
    and ``unit`` are ZARC-side record metadata (they have no DoIP header field) and are
    carried verbatim on the returned record for the decode-side comparison.
    """
    key = edition6_key(row)
    require(type(keying_selector_value) is int and 0 <= keying_selector_value <= 0xFFFF,
            "KEY_VALUE", f"keying value {keying_selector_value!r}: expected uint16 for datatype "
            f"{key['datatype']!r}")
    require(str(keying_selector_value) == key["selector"], "KEY_SELECTOR",
            f"keying value {keying_selector_value} does not spell ledger selector {key['selector']!r}")
    framed = struct.pack(">H", keying_selector_value) + user_data
    raw = message_diagnostic(source, target, framed, **kwargs)
    return raw, key


def decode_keyed_diagnostic(row, message):
    """Recover the Edition 6 tuple from a decoded diagnostic message, or refuse."""
    key = edition6_key(row)
    require(message["payload_type"] == TYPE_DIAGNOSTIC_MESSAGE, "KEY_PAYLOAD_TYPE",
            f"decoded message is {message['payload_type_name']!r}: the keyed leg is a diagnostic message")
    framed = message["user_data"]
    require(len(framed) >= 2, "KEY_VALUE", "framed user data shorter than the uint16 selector")
    selector_value = struct.unpack(">H", framed[:2])[0]
    recovered = {"selector": str(selector_value), "member": key["member"], "unit": key["unit"],
                 "target": key["target"], "edition": key["edition"],
                 "user_data_remainder": framed[2:],
                 "keying_scope": "SELECTOR_AND_DATATYPE_ON_WIRE_MEMBER_UNIT_IN_RECORD"}
    require(recovered["selector"] == key["selector"], "KEY_SELECTOR",
            f"wire selector {recovered['selector']!r} vs ledger selector {key['selector']!r}")
    return recovered
