# SPDX-License-Identifier: Apache-2.0
"""The gRPC-over-HTTP/2 wire pieces ZARC needs to carry its Edition 6 speed tuple.

``src/engineering/simulation/communication_ipc.py`` runs ZARC's read-only local observation exchange through
the *upstream* ``grpc`` package under a pinned dependency-version check, and nothing in
``engineering.simulation`` resolved the Edition 6 row ``("gRPC", "proto3", "/vehicle/speed")`` through the
register -- which is why ``E6I-12-GRPC`` sits at DECLARATION with ``binding_surface=FIXTURE_ONLY``. This
module is the missing half: the framing a gRPC call needs, computed as bytes by ZARC and keyed to the tuple
the pinned catalogue declares. Four layers, each with its own byte law and its own named refusals: the
HTTP/2 frame header (RFC 7540 §6.1: 24-bit length, 8-bit type, 8-bit flags, a 31-bit stream identifier with
the reserved bit forced zero) with the DATA/HEADERS frames that use it and an incremental parser that
reassembles a stream from arbitrary byte boundaries; the gRPC Length-Prefixed-Message envelope (one
compressed-flag octet, a 4-byte big-endian length, the message); the proto3 payload inside it
(``field_number << 3 | wire_type`` and a base-128 varint for the ``uint16`` sample, including proto3's
default-value elision); and the trailer status as bytes -- an HPACK-style literal header block (RFC 7541
§5.1 prefix integers, §6.2.2 literal-without-indexing) naming ``grpc-status``/``grpc-message``, carried in a
HEADERS frame flagged END_STREAM.

:func:`resolve_grpc_row` is the register read, through the read-only seam :mod:`.oaif6_binding_seam` -- a
same-package import, so no ``simulation -> integration`` layering edge is added -- and a tuple the catalogue
does not declare refuses ``EDITION6_TUPLE_UNREGISTERED``. The seam's ``FAMILY_MEMBERS`` table lists only AMQP
and FMI, so the gRPC family law (member ``operation``, direction ``out``, a path-shaped selector, a datatype
this module has a codec for) is stated here against the *read* row, and the committed ledger row must agree
with the catalogue copy field-for-field before either is trusted.

What a pass here does not establish. No socket is opened, no port bound, no server started and no ``grpc``
distribution imported: values become octets and octets become values inside one process. No HTTP/2 handshake,
CONTINUATION, flow-control window, HPACK dynamic table or Huffman coding is implemented, and a Huffman-coded
field refuses by name rather than being guessed. Therefore RPC execution and delivery are NOT RUN, target
behaviour is NOT_ESTABLISHED and, per LANGUAGE.md:46, native protocol support is NOT_CONFERRED;
:data:`OBSERVED_ON` is carried in every record this module returns.
"""
from __future__ import annotations

import struct
from typing import Any

from . import oaif6_binding_seam as seam

#: The tuple this lane is written for. A default argument only: the register, not this constant, is what
#: decides the row's member, datatype, unit and obligation sets, and every path resolves it.
SPEED_TUPLE = ("gRPC", "proto3", "/vehicle/speed")

#: Fail-closed vocabulary carried in every record: metadata was read, no target was contacted.
OBSERVED_ON = "NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET"
NOT_RUN = "NOT_RUN_ENCODED_IN_PROCESS_NO_RPC_EXECUTED"
NOT_ESTABLISHED = "TARGET_BEHAVIOUR_NOT_ESTABLISHED_NO_INDEPENDENT_PARSER"
NOT_CONFERRED = "NOT_CONFERRED"
SCRIPTED_PEER = "ZARC_SCRIPTED_PEER_NOT_AN_INDEPENDENT_IMPLEMENTATION"
TIER_CEILING = "SYNTHETIC_EXCHANGE"

# --------------------------------------------------------------------------- HTTP/2 framing law
FRAME_DATA = 0x0
FRAME_HEADERS = 0x1
FRAME_PRIORITY = 0x2
FRAME_RST_STREAM = 0x3
FRAME_SETTINGS = 0x4
FRAME_PUSH_PROMISE = 0x5
FRAME_PING = 0x6
FRAME_GOAWAY = 0x7
FRAME_WINDOW_UPDATE = 0x8
FRAME_CONTINUE = 0x9

#: The frame types this layer can read. Anything else refuses by number: guessing a frame's length from a
#: type ZARC does not know would desynchronise the whole stream.
KNOWN_FRAME_TYPES = {FRAME_DATA: "DATA", FRAME_HEADERS: "HEADERS", FRAME_RST_STREAM: "RST_STREAM",
                     FRAME_SETTINGS: "SETTINGS", FRAME_PING: "PING", FRAME_GOAWAY: "GOAWAY",
                     FRAME_WINDOW_UPDATE: "WINDOW_UPDATE"}

FLAG_END_STREAM = 0x1
FLAG_ACK = 0x1
FLAG_END_HEADERS = 0x4
FLAG_PADDED = 0x8
FLAG_PRIORITY = 0x20

FRAME_HEADER_SIZE = 9
MAX_STREAM_ID = 0x7FFFFFFF
#: RFC 7540 §6.5.2: SETTINGS_MAX_FRAME_SIZE starts at 2^14 and may not be raised past 2^24-1 here.
DEFAULT_MAX_FRAME_SIZE = 16384
MAX_FRAME_SIZE_LIMIT = 0xFFFFFF
#: The client connection preface (RFC 7540 §3.5), spelled for the frame-splitting tests; no handshake runs.
CONNECTION_PREFACE = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"
PROTOCOL_ID = "h2"

# --------------------------------------------------------------------------- gRPC / proto3 law
LPM_HEADER_SIZE = 5
WIRE_VARINT = 0
WIRE_FIXED64 = 1
WIRE_LENGTH_DELIMITED = 2
WIRE_START_GROUP = 3
WIRE_END_GROUP = 4
WIRE_FIXED32 = 5
SPEED_FIELD_NUMBER = 1
UINT16_MAX = 65535
VARINT_MAX_BYTES = 10

#: The trailer status vocabulary gRPC puts on the wire. Names are the spec's; the numeric space is closed,
#: so an out-of-range status refuses instead of decoding as a name this table does not hold.
TRAILER_STATUS = {0: "OK", 1: "CANCELLED", 2: "UNKNOWN", 3: "INVALID_ARGUMENT", 4: "DEADLINE_EXCEEDED",
                  5: "NOT_FOUND", 6: "ALREADY_EXPIRED", 7: "PERMISSION_DENIED", 8: "RESOURCE_EXHAUSTED",
                  9: "FAILED_PRECONDITION", 10: "ABORTED", 11: "OUT_OF_RANGE", 12: "UNIMPLEMENTED",
                  13: "INTERNAL", 14: "UNAVAILABLE", 15: "DATA_LOSS", 16: "UNAUTHENTICATED"}
STATUS_GRPC = "grpc-status"
STATUS_MESSAGE = "grpc-message"
TIMEOUT_HEADER = "grpc-timeout"
METHOD_HEADER = ":method"
PATH_HEADER = ":path"
SCHEME_HEADER = ":scheme"
#: The few RFC 7541 appendix A static-table entries this module spells by index; everything else -- the
#: ``:path`` the tuple names included -- is a literal octet string. No dynamic table, no Huffman.
HPACK_STATIC = {(METHOD_HEADER, "POST"): 3, (METHOD_HEADER, "GET"): 2, (PATH_HEADER, "/"): 4,
                (SCHEME_HEADER, "http"): 6, (SCHEME_HEADER, "https"): 7}
#: The same table read the other way, for a block that arrives with an indexed field.
HPACK_STATIC_BY_INDEX = {index: pair for pair, index in HPACK_STATIC.items()}
HPACK_INDEXED = 0x80
HPACK_LITERAL_WITHOUT_INDEXING = 0x00
HPACK_HUFFMAN_MASK = 0x80
HPACK_PREFIX_BITS = 7
HPACK_INDEX_LIMIT = 61


class GrpcWireRefusal(ValueError):
    """Every rejection this module makes, carrying a machine-readable reason token."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        self.token = reason
        super().__init__(f"{reason}: {detail}")


def require(condition: bool, reason: str, detail: str) -> None:
    """Refuse with a named reason, never with a bare IndexError, struct.error or a silent default."""
    if not condition:
        raise GrpcWireRefusal(reason, detail)


# --------------------------------------------------------------------------- base-128 varints
def encode_varint(value: int) -> bytes:
    """proto3/HPACK base-128 varint: low 7 bits per octet, high bit set while more octets follow."""
    require(type(value) is int, "VALUE_TYPE", f"{value!r} is not an int: a varint has no float or bool"
            " spelling that an independent reader would agree with")
    require(value >= 0, "VALUE_NEGATIVE", f"{value} cannot be a varint: unsigned encoding has no sign")
    out = bytearray()
    remaining = value
    while True:
        out.append(remaining & 0x7F)
        remaining >>= 7
        if remaining:
            out[-1] |= 0x80
        else:
            break
    return bytes(out)


def decode_varint(buffer: bytes, offset: int = 0) -> tuple[int, int]:
    """The (value, octets-consumed) pair a varint at ``offset`` carries; refuses a truncated run."""
    require(type(buffer) is bytes, "BUFFER_TYPE", f"{type(buffer).__name__}: this layer reads bytes")
    require(0 <= offset < len(buffer), "VARINT_EMPTY", f"no octet at offset {offset} of a {len(buffer)}"
            f"-byte buffer")
    value = 0
    shift = 0
    used = 0
    while True:
        require(offset + used < len(buffer), "VARINT_TRUNCATED",
                f"a varint at offset {offset} runs past the {len(buffer)}-byte buffer: a continuation bit"
                " with no following octet is an incomplete field, not a value")
        octet = buffer[offset + used]
        used += 1
        value |= (octet & 0x7F) << shift
        if not octet & 0x80:
            return value, used
        shift += 7
        require(used < VARINT_MAX_BYTES, "VARINT_OVERFLOW",
                f"a varint at offset {offset} needs an octet past {VARINT_MAX_BYTES}: a varint that wide"
                " has no 64-bit value and may not be guessed")


def encode_hpack_integer(value: int, prefix_bits: int) -> bytes:
    """RFC 7541 §5.1: an integer in the low ``prefix_bits`` of the first octet, then a base-128 suffix."""
    require(1 <= prefix_bits <= 8, "HPACK_PREFIX_WIDE", f"{prefix_bits} is not a prefix width")
    require(type(value) is int and value >= 0, "VALUE_NEGATIVE", f"{value!r} is not a prefix integer")
    low = (1 << prefix_bits) - 1
    if value < low:
        return bytes([value])
    out = bytearray([low])
    remaining = value - low
    while remaining >= 0x80:
        out.append((remaining & 0x7F) | 0x80)
        remaining >>= 7
    out.append(remaining)
    return bytes(out)


def decode_hpack_integer(buffer: bytes, offset: int, prefix_bits: int) -> tuple[int, int]:
    """The (value, octets-consumed) pair for a prefix integer; refuses past the buffer."""
    require(1 <= prefix_bits <= 8, "HPACK_PREFIX_WIDE", f"{prefix_bits} is not a prefix width")
    require(type(buffer) is bytes, "BUFFER_TYPE", f"{type(buffer).__name__}: this layer reads bytes")
    require(offset < len(buffer), "HPACK_BLOCK_TRUNCATED",
            f"prefix integer at {offset} of a {len(buffer)}-byte block")
    low = (1 << prefix_bits) - 1
    value = buffer[offset] & low
    used = 1
    if value < low:
        return value, used
    shift = 0
    while True:
        require(offset + used < len(buffer), "HPACK_BLOCK_TRUNCATED",
                f"prefix integer at {offset} runs past the {len(buffer)}-byte block")
        octet = buffer[offset + used]
        used += 1
        value += (octet & 0x7F) << shift
        require(shift <= 42, "VARINT_OVERFLOW", f"prefix integer at {offset} has no bounded value")
        if not octet & 0x80:
            return value, used
        shift += 7


# --------------------------------------------------------------------------- HTTP/2 frame layer
def encode_frame_header(length: int, frame_type: int, flags: int, stream_id: int) -> bytes:
    """The nine octets that open every HTTP/2 frame: 24-bit length, type, flags, 31-bit stream id."""
    require(type(length) is int and 0 <= length <= MAX_FRAME_SIZE_LIMIT, "FRAME_LENGTH_WIDE",
            f"{length} does not fit the 24-bit length field")
    require(type(frame_type) is int and 0 <= frame_type <= 0xFF, "FRAME_TYPE_WIDE",
            f"{frame_type} is not an octet-sized frame type")
    require(type(flags) is int and 0 <= flags <= 0xFF, "FLAGS_WIDE", f"{flags} is not an octet of flags")
    require(type(stream_id) is int and 0 <= stream_id <= MAX_STREAM_ID, "STREAM_ID_RESERVED",
            f"{stream_id} exceeds the 31-bit stream identifier: the reserved high bit may not be used")
    return (struct.pack("!I", length)[1:] + struct.pack("!BB", frame_type, flags)
            + struct.pack("!I", stream_id))


def decode_frame_header(raw: bytes) -> dict[str, Any]:
    """The frame header's fields, with the reserved bit checked rather than masked away."""
    require(type(raw) is bytes, "BUFFER_TYPE", f"{type(raw).__name__}: frame headers are bytes")
    require(len(raw) >= FRAME_HEADER_SIZE, "FRAME_HEADER_SHORT",
            f"{len(raw)} octets: a frame header is exactly {FRAME_HEADER_SIZE}")
    require(not raw[5] & 0x80, "STREAM_ID_RESERVED",
            f"reserved bit set in the stream identifier of {raw[:FRAME_HEADER_SIZE].hex()}")
    length = int.from_bytes(raw[0:3], "big")
    frame_type = raw[3]
    flags = raw[4]
    stream_id = int.from_bytes(raw[5:FRAME_HEADER_SIZE], "big")
    return {"length": length, "type": frame_type, "type_name": KNOWN_FRAME_TYPES.get(frame_type),
            "flags": flags, "padded": bool(flags & FLAG_PADDED), "priority": bool(flags & FLAG_PRIORITY),
            "end_headers": bool(flags & FLAG_END_HEADERS), "end_stream": bool(flags & FLAG_END_STREAM),
            "ack": bool(flags & FLAG_ACK), "stream_id": stream_id,
            "header_hex": raw[:FRAME_HEADER_SIZE].hex(), "known": frame_type in KNOWN_FRAME_TYPES}


def encode_frame(payload: bytes, frame_type: int, *, stream_id: int = 0, flags: int = 0,
                 max_frame_size: int = DEFAULT_MAX_FRAME_SIZE) -> bytes:
    """One complete frame: header whose declared length is the payload's actual length."""
    require(type(payload) is bytes, "BUFFER_TYPE", f"{type(payload).__name__}: frames carry bytes")
    require(0 <= stream_id <= MAX_STREAM_ID, "STREAM_ID_RESERVED", f"{stream_id} is not a 31-bit id")
    require(len(payload) <= max_frame_size, "DATA_OVER_FRAME_SIZE",
            f"{len(payload)} payload octets exceed the frame size {max_frame_size}: RFC 7540 §6.5.2 makes"
            " this a flow-control error, not something to split silently")
    return encode_frame_header(len(payload), frame_type, flags, stream_id) + payload


def encode_data_frame(payload: bytes, stream_id: int, *, end_stream: bool = False) -> bytes:
    """A DATA frame: the transport a gRPC Length-Prefixed-Message travels in."""
    return encode_frame(payload, FRAME_DATA, stream_id=stream_id,
                        flags=FLAG_END_STREAM if end_stream else 0)


def decode_frame(raw: bytes, *, max_frame_size: int = DEFAULT_MAX_FRAME_SIZE) -> dict[str, Any]:
    """Exactly one frame from a buffer. A declared length that disagrees with the buffer refuses."""
    header = decode_frame_header(raw)
    require(header["known"], "FRAME_TYPE_UNKNOWN",
            f"frame type {header['type']} ({raw[3]:#04x}) in {raw[:FRAME_HEADER_SIZE].hex()} is not one"
            f" this layer reads: {sorted(KNOWN_FRAME_TYPES)}")
    expected = FRAME_HEADER_SIZE + header["length"]
    require(len(raw) == expected, "FRAME_LENGTH_DISAGREES",
            f"the header declares {header['length']} payload octets but the buffer holds"
            f" {len(raw) - FRAME_HEADER_SIZE} (buffer {len(raw)}, frame {expected}): reading past or"
            " short of the declared length desynchronises every frame after this one")
    require(header["length"] <= max_frame_size, "DATA_OVER_FRAME_SIZE",
            f"declared length {header['length']} exceeds the frame size {max_frame_size}")
    payload = raw[FRAME_HEADER_SIZE:]
    header["payload"] = payload
    header["payload_hex"] = payload.hex()
    header["frame"] = raw
    return header


def frame_span(raw: bytes) -> int:
    """The total octets the first complete frame in ``raw`` occupies, or -1 when it is still short."""
    if len(raw) < FRAME_HEADER_SIZE:
        return -1
    header = decode_frame_header(raw)
    total = FRAME_HEADER_SIZE + header["length"]
    return total if len(raw) >= total else -1


def split_frames(buffer: bytes) -> tuple[list[dict[str, Any]], bytes]:
    """Every whole frame in a buffer plus the leftover tail, so a mid-frame split is not a refusal."""
    require(type(buffer) is bytes, "BUFFER_TYPE", f"{type(buffer).__name__}: streams are bytes")
    frames: list[dict[str, Any]] = []
    offset = 0
    while offset < len(buffer):
        span = frame_span(buffer[offset:])
        require(span >= 0, "FRAME_TRUNCATED",
                f"{len(buffer) - offset} octets left at offset {offset}: not a whole frame")
        frames.append(decode_frame(buffer[offset:offset + span]))
        offset += span
    return frames, b""


# --------------------------------------------------------------------------- proto3 payload
def encode_tag(field_number: int, wire_type: int) -> bytes:
    """The proto3 key: ``field_number << 3 | wire_type`` as a varint."""
    require(type(field_number) is int and field_number > 0, "FIELD_NUMBER_ZERO",
            f"{field_number}: field number 0 is not addressable in proto3")
    require(field_number <= 536870911, "FIELD_NUMBER_WIDE", f"{field_number} exceeds 29 bits")
    require(wire_type in (WIRE_VARINT, WIRE_FIXED64, WIRE_LENGTH_DELIMITED, WIRE_FIXED32),
            "WIRE_TYPE_UNSUPPORTED", f"{wire_type}: groups are deprecated and no other type is emitted")
    return encode_varint((field_number << 3) | wire_type)


def encode_speed_message(value: int) -> bytes:
    """The proto3 body for the registered uint16 speed sample, with default-value elision."""
    require(type(value) is int, "VALUE_TYPE", f"speed {value!r} is {type(value).__name__}, not int")
    require(0 <= value <= UINT16_MAX, "SPEED_RANGE",
            f"{value} is outside uint16 (0..{UINT16_MAX}): the register declares the row's datatype, and"
            " a wider value would be a different row")
    if value == 0:
        return b""
    return encode_tag(SPEED_FIELD_NUMBER, WIRE_VARINT) + encode_varint(value)


def decode_speed_message(raw: bytes) -> dict[str, Any]:
    """The speed value plus what proto3 kept: unknown fields refuse rather than being skipped."""
    require(type(raw) is bytes, "BUFFER_TYPE", f"{type(raw).__name__}: a message body is bytes")
    offset = 0
    value: int | None = None
    seen = 0
    while offset < len(raw):
        tag, used = decode_varint(raw, offset)
        offset += used
        field_number, wire_type = tag >> 3, tag & 0x07
        require(field_number > 0, "FIELD_NUMBER_ZERO", f"tag {tag:#04x} addresses field 0")
        require(field_number == SPEED_FIELD_NUMBER, "FIELD_UNKNOWN",
                f"field {field_number} is not the registered speed field {SPEED_FIELD_NUMBER}: retaining"
                " it would be a claim about a field this row does not declare")
        require(wire_type == WIRE_VARINT, "WIRE_TYPE_MISMATCH",
                f"field {field_number} arrives as wire type {wire_type}, not varint {WIRE_VARINT}:"
                " uint16 is a varint-typed scalar")
        require(value is None, "FIELD_REPEATED",
                f"field {field_number} appears twice: a singular uint16 has no merge rule here")
        require(offset < len(raw), "VARINT_TRUNCATED",
                f"field {field_number} carries a tag at offset {offset - 1} with no value octet after it")
        value, used = decode_varint(raw, offset)
        offset += used
        seen += 1
        require(value <= UINT16_MAX, "SPEED_RANGE",
                f"decoded {value} exceeds uint16: the register's datatype is the bound")
    require(offset == len(raw), "MESSAGE_TRAILING_BYTES", f"{len(raw) - offset} octets after the last field")
    require(seen == 1 or raw == b"", "SPEED_FIELD_ABSENT",
            "a non-empty body carries no speed field; proto3 states the default only by absence")
    return {"value": 0 if value is None else value, "fields_present": seen,
            "default_elided": value is None, "datatype": "uint16", "wire_type": WIRE_VARINT,
            "field_number": SPEED_FIELD_NUMBER, "message_hex": raw.hex()}


# --------------------------------------------------------------------------- gRPC LPM envelope
def encode_lpm(message: bytes, *, compressed: int = 0) -> bytes:
    """The Length-Prefixed-Message: one flag octet, a 4-byte big-endian length, then the message."""
    require(type(message) is bytes, "BUFFER_TYPE", f"{type(message).__name__}: a message is bytes")
    require(compressed in (0, 1), "LPM_FLAG_RESERVED",
            f"compressed flag {compressed}: the wire form reserves 2..255, only 0 and 1 are defined")
    require(compressed == 0, "LPM_COMPRESSION_UNSUPPORTED",
            "compressed messages are refused rather than passed through: this codec negotiates no"
            " grpc-encoding, so a flag-1 envelope has no agreed payload to decode")
    require(len(message) <= 0xFFFFFFFF, "LPM_LENGTH_WIDE", "message length does not fit 4 bytes")
    return struct.pack("!BI", compressed, len(message)) + message


def decode_lpm(raw: bytes, *, offset: int = 0) -> dict[str, Any]:
    """One envelope out of ``raw``; a prefix or payload that runs short refuses, never guesses."""
    require(type(raw) is bytes, "BUFFER_TYPE", f"{type(raw).__name__}: envelopes are bytes")
    require(0 <= offset <= len(raw), "LPM_PREFIX_SHORT", f"offset {offset} is past the buffer")
    available = len(raw) - offset
    require(available >= LPM_HEADER_SIZE, "LPM_PREFIX_SHORT",
            f"{available} octets at offset {offset}: the Length-Prefixed-Message header is"
            f" {LPM_HEADER_SIZE} octets (1 flag + 4 big-endian length)")
    flag = raw[offset]
    require(flag in (0, 1), "LPM_FLAG_RESERVED",
            f"compressed flag {flag} ({flag:#04x}) is in the reserved range")
    length = struct.unpack_from("!I", raw, offset + 1)[0]
    require(flag == 0, "LPM_COMPRESSION_UNSUPPORTED",
            f"flag 1 declares a compressed message with no negotiated grpc-encoding: {length} octets"
            " cannot be read as proto3")
    require(available - LPM_HEADER_SIZE >= length, "LPM_MESSAGE_TRUNCATED",
            f"the header declares {length} message octets but only {available - LPM_HEADER_SIZE} follow"
            f" at offset {offset}: refusing to decode a partial message as a whole one")
    message = raw[offset + LPM_HEADER_SIZE:offset + LPM_HEADER_SIZE + length]
    return {"compressed_flag": flag, "compressed": bool(flag), "length": length, "message": message,
            "message_hex": message.hex(), "consumed": LPM_HEADER_SIZE + length,
            "envelope": raw[offset:offset + LPM_HEADER_SIZE + length],
            "header_hex": raw[offset:offset + LPM_HEADER_SIZE].hex()}


def decode_lpm_stream(buffer: bytes) -> tuple[list[dict[str, Any]], int]:
    """Every whole envelope at the front of a buffer, and how many octets that consumed."""
    envelopes: list[dict[str, Any]] = []
    offset = 0
    while len(buffer) - offset >= LPM_HEADER_SIZE:
        length = struct.unpack_from("!I", buffer, offset + 1)[0]
        if len(buffer) - offset - LPM_HEADER_SIZE < length:
            break
        envelope = decode_lpm(buffer, offset=offset)
        envelopes.append(envelope)
        offset += envelope["consumed"]
    return envelopes, offset


# --------------------------------------------------------------------------- HPACK-style header block
def encode_string_literal(text: str) -> bytes:
    """A length-prefixed octet string (RFC 7541 §5.2), always Huffman-off."""
    require(type(text) is str, "HPACK_NOT_ASCII", f"{type(text).__name__}: header fields are text")
    try:
        raw = text.encode("ascii")
    except UnicodeEncodeError as error:
        raise GrpcWireRefusal("MESSAGE_NOT_ASCII",
                              f"header text {text!r} is not ASCII: {error}") from error
    return encode_hpack_integer(len(raw), HPACK_PREFIX_BITS) + raw


def decode_string_literal(buffer: bytes, offset: int) -> tuple[str, int]:
    """The (text, octets-consumed) pair for a length-prefixed octet string; Huffman refuses by name."""
    require(offset < len(buffer), "HPACK_BLOCK_TRUNCATED", f"no string literal at offset {offset}")
    huffman = bool(buffer[offset] & HPACK_HUFFMAN_MASK)
    require(not huffman, "HPACK_HUFFMAN_UNSUPPORTED",
            f"the Huffman flag is set on the length prefix at offset {offset}: this codec emits and reads"
            " literal octets only, and decoding a table it never installed would be a guess")
    length, used = decode_hpack_integer(buffer, offset, HPACK_PREFIX_BITS)
    start = offset + used
    require(start + length <= len(buffer), "HPACK_BLOCK_TRUNCATED",
            f"a {length}-octet string at {start} runs past the {len(buffer)}-octet block")
    raw = buffer[start:start + length]
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError as error:
        raise GrpcWireRefusal("HPACK_NOT_ASCII", f"header octets {raw!r} are not ASCII: {error}") from error
    return text, used + length


def _printable(text: str) -> bool:
    """Whether a header name or value is spellable as a literal octet string here."""
    return bool(text) and all(0x20 <= ord(ch) <= 0x7E for ch in text)


def encode_header_pairs(pairs: list[tuple[str, str]]) -> bytes:
    """A header block of literal-without-indexing fields, with indexed static entries where they exist.

    Only the entries named in :data:`HPACK_STATIC` are ever spelled by index; the path a tuple resolves to
    is a literal, because indexing it would claim a table this module does not maintain.
    """
    out = bytearray()
    for name, value in pairs:
        index = HPACK_STATIC.get((name, value))
        if index is not None:
            out += struct.pack("!B", HPACK_INDEXED | index)
            continue
        require(_printable(name) and _printable(value), "MESSAGE_NOT_PRINTABLE",
                f"header {name!r}={value!r}: a literal field needs printable ASCII on both sides")
        out += struct.pack("!B", HPACK_LITERAL_WITHOUT_INDEXING)
        out += encode_string_literal(name)
        out += encode_string_literal(value)
    return bytes(out)


def decode_header_block(block: bytes) -> list[tuple[str, str]]:
    """The pairs a header block states; a dynamic-table or template reference refuses rather than inventing."""
    require(type(block) is bytes, "BUFFER_TYPE", f"{type(block).__name__}: a header block is bytes")
    pairs: list[tuple[str, str]] = []
    offset = 0
    while offset < len(block):
        octet = block[offset]
        if octet & HPACK_INDEXED:
            index, used = decode_hpack_integer(block, offset, 6)
            entry = HPACK_STATIC_BY_INDEX.get(index)
            require(entry is not None, "HPACK_INDEX_UNKNOWN",
                    f"indexed field {index} is outside the static entries this module reads:"
                    f" {sorted(HPACK_STATIC_BY_INDEX)}")
            pairs.append(entry)
            offset += used
            continue
        if octet & 0xC0 == 0x40:
            index, used = decode_hpack_integer(block, offset, 6)
            require(index == 0, "HPACK_DYNAMIC_TABLE",
                    f"literal-with-incremental-indexing names template {index}: no dynamic table is"
                    " installed here, so the named template cannot be resolved")
            offset += used
        elif octet & 0xF0 == 0x00:
            index, used = decode_hpack_integer(block, offset, 4)
            require(index == 0, "HPACK_INDEX_UNKNOWN",
                    f"a literal header field names template {index}, which this module does not hold")
            offset += used
        else:
            raise GrpcWireRefusal("HPACK_FORM_UNSUPPORTED",
                                  f"representation octet {octet:#04x} at offset {offset} is none of the"
                                  " indexed, incremental-literal or plain-literal forms this module writes")
        name, used = decode_string_literal(block, offset)
        offset += used
        value, used = decode_string_literal(block, offset)
        offset += used
        pairs.append((name, value))
    return pairs


def status_name(code: int) -> str:
    """The gRPC status name for a numeric code; the space is closed, so an unknown code refuses."""
    require(type(code) is int and code in TRAILER_STATUS, "STATUS_UNKNOWN",
            f"{code!r} is not a trailer status code: {sorted(TRAILER_STATUS)}")
    return TRAILER_STATUS[code]


def encode_trailer_block(status: int, message: str = "") -> bytes:
    """The trailer-status representation as bytes: grpc-status, plus grpc-message when it says more."""
    status_name(status)
    pairs = [(STATUS_GRPC, str(status))]
    if message:
        require(message.isascii(), "MESSAGE_NOT_ASCII",
                f"grpc-message {message!r} is not ASCII: the trailer is a percent-free octet string here")
        require(all(0x20 <= ord(ch) <= 0x7E for ch in message), "MESSAGE_NOT_PRINTABLE",
                f"grpc-message {message!r} carries a control character or a space-delimited ambiguity")
        pairs.append((STATUS_MESSAGE, message))
    return encode_header_pairs(pairs)


def encode_trailers(status: int, stream_id: int, message: str = "") -> bytes:
    """A HEADERS frame carrying the trailer block, flagged END_STREAM the way gRPC sends trailers."""
    require(stream_id > 0, "STREAM_ID_ZERO", "trailers belong to a request stream, never to stream 0")
    block = encode_trailer_block(status, message)
    return encode_frame(block, FRAME_HEADERS, stream_id=stream_id,
                        flags=FLAG_END_HEADERS | FLAG_END_STREAM)


def decode_trailers(raw: bytes) -> dict[str, Any]:
    """The status a trailer frame states, with END_STREAM checked rather than assumed."""
    frame = decode_frame(raw)
    require(frame["type"] == FRAME_HEADERS, "TRAILER_FRAME_TYPE",
            f"trailers arrive in a HEADERS frame, not {frame['type_name'] or frame['type']}")
    require(frame["end_headers"], "TRAILER_INCOMPLETE",
            "END_HEADERS is clear: a CONTINUATION is not implemented, so the block cannot be read")
    require(frame["end_stream"], "TRAILER_MISSING_END_STREAM",
            "a HEADERS frame without END_STREAM on a request stream is the response header, not a trailer")
    pairs = decode_header_block(frame["payload"])
    lookup = dict(pairs)
    require(STATUS_GRPC in lookup, "TRAILER_STATUS_ABSENT",
            f"the trailer block states {sorted(lookup) or 'nothing'} and no {STATUS_GRPC}")
    spelled = lookup[STATUS_GRPC]
    require(spelled.isdigit(), "STATUS_UNKNOWN", f"grpc-status {spelled!r} is not a decimal code")
    code = int(spelled)
    return {"grpc_status": code, "status_name": status_name(code), "message": lookup.get(STATUS_MESSAGE, ""),
            "headers": pairs, "stream_id": frame["stream_id"], "end_stream": True,
            "block_hex": frame["payload"].hex(), "trailer_status": f"{code} {status_name(code)}"}


# --------------------------------------------------------------------------- the register read
def resolve_grpc_row(target: str, edition: str, selector: str, *, direction: str = "out") -> dict[str, Any]:
    """Resolve one tuple through the read-only seam and return the row the gRPC family may bind to.

    Nothing here approximates a row: :func:`.oaif6_binding_seam.catalogue_row_for` is the authority, and a
    tuple it does not declare arrives as ``EDITION6_TUPLE_UNREGISTERED`` naming the register corpus. The
    family law the seam does not hold for gRPC -- member ``operation``, an outbound leg, a path-shaped
    selector, a datatype this module has a codec for -- is stated against the *read* row, not a copy.
    """
    seam.require(direction == "out", "DIRECTION_UNSUPPORTED",
                 f"{target} {edition} {selector} direction {direction!r}: this module projects the"
                 " outbound leg only, and the catalogue row is filed direction=out")
    seam.require(selector.startswith("/"), "SELECTOR_NOT_AN_RPC_PATH",
                 f"selector {selector!r} is not an RPC path: a gRPC tuple's selector is the :path, which"
                 " begins with '/'")
    try:
        authority = seam.catalogue_row_for(target, edition, selector)
    except seam.SeamRefusal as error:
        if error.reason != "MAPPING_ROW_ABSENT":
            raise
        raise GrpcWireRefusal("EDITION6_TUPLE_UNREGISTERED",
                              f"the pinned Edition 6 register declares no mapping row for"
                              f" {(target, edition, selector)} (seam said {error}): a tuple the"
                              " authority does not state has no wire spelling to invent") from error
    seam.require(authority["member"] == "operation", "MEMBER_UNSUPPORTED",
                 f"the register declares member {authority['member']!r} for {(target, edition, selector)}:"
                 " gRPC binds an operation, and a tuple of any other kind is a different projection")
    seam.require(authority["datatype"] == "uint16", "DATATYPE_UNSUPPORTED",
                 f"the register declares datatype {authority['datatype']!r}: this module carries a varint"
                 f" uint16 and will not relabel another datatype as one")
    declared = seam.ledger_rows(target, edition, selector)
    catalogue = [row for row in declared if row.get("kind") == "catalogue"]
    seam.require(len(catalogue) == 1, "LEDGER_ROW_ABSENT",
                 f"the interoperability ledger carries {len(catalogue)} catalogue rows for"
                 f" {(target, edition, selector)}: exactly one is required before a family may bind to it")
    filed = catalogue[0]
    drift = seam.row_drift_from_register(authority, filed)
    seam.require(not drift, "ROW_DISAGREES_WITH_REGISTER",
                 f"the ledger row {filed.get('id')!r} and the pinned register disagree on {list(drift)}")
    obligations = seam.obligations(authority)
    unit_factor = seam.unscaled_unit_factor(authority["unit"], seam.conversion_factor, seam.require)
    return {"schema": "zarc.oaif6-grpc-tuple-binding/1", "family": "gRPC",
            "tuple": [target, edition, selector], "row_id": filed["id"], "row": dict(authority),
            "ledger_row": {"id": filed["id"], "evidence_tier": filed.get("evidence_tier"),
                           "binding_surface": filed.get("binding_surface"),
                           "implementation": filed.get("implementation")},
            "path": authority["selector"], "datatype": authority["datatype"], "unit": authority["unit"],
            "meaning": authority["meaning"], "direction": filed["direction"],
            "declared_loss": list(obligations["loss"]), "mandatory": sorted(obligations["mandatory"]),
            "unit_self_factor": str(unit_factor), "admission": seam.admission(target, edition, selector,
                                                                            direction),
            "authority": seam.authority_state(), "native_protocol_support": NOT_CONFERRED,
            "acceptance": NOT_RUN, "observed_on": OBSERVED_ON,
            "scope": "REGISTER_ROW_RESOLUTION_AND_FRAME_ENCODING_NO_TARGET_CONTACTED"}


# --------------------------------------------------------------------------- the incremental parser
class StreamParser:
    """A byte-boundary-agnostic reader over one HTTP/2 stream's frames and their gRPC envelopes.

    gRPC has no message boundary of its own at the transport layer: the DATA frames a call arrives in can
    split anywhere, including inside the five-octet Length-Prefixed-Message header. This parser keeps the
    residue between feeds and only reports a message once its declared length is actually present, which is
    what makes a stream re-split at every byte offset produce the same messages as one whole buffer.
    """

    def __init__(self, *, max_frame_size: int = DEFAULT_MAX_FRAME_SIZE, expect_stream: int | None = None) -> None:
        self.max_frame_size = max_frame_size
        self.expect_stream = expect_stream
        self._residue = b""
        self._pending: dict[int, bytes] = {}
        self.frames: list[dict[str, Any]] = []
        self.messages: list[dict[str, Any]] = []

    def feed(self, chunk: bytes) -> list[dict[str, Any]]:
        """Absorb more octets; hand back the messages that became complete on this call."""
        require(type(chunk) is bytes, "BUFFER_TYPE", f"{type(chunk).__name__}: feed takes bytes")
        self._residue += chunk
        delivered: list[dict[str, Any]] = []
        while True:
            span = frame_span(self._residue)
            if span < 0:
                break
            frame = decode_frame(self._residue[:span], max_frame_size=self.max_frame_size)
            self._residue = self._residue[span:]
            if self.expect_stream is not None:
                require(frame["stream_id"] == self.expect_stream, "STREAM_ID_MISMATCH",
                        f"a frame for stream {frame['stream_id']} arrived while reading stream"
                        f" {self.expect_stream}: interleaved streams may not be glued into one message")
            self.frames.append(frame)
            if frame["type"] == FRAME_DATA:
                require(not frame["padded"], "DATA_PADDING_UNSUPPORTED",
                        "PADDED DATA frames need the pad-length octet law this module does not implement")
                self._absorb(frame["stream_id"], frame["payload"])
            elif frame["type"] == FRAME_HEADERS:
                if frame["end_stream"]:
                    self.messages.append({"kind": "trailers", "stream_id": frame["stream_id"],
                                          "trailers": decode_trailers(frame["frame"])})
                else:
                    delivered.append({"kind": "headers", "stream_id": frame["stream_id"],
                                      "headers": decode_header_block(frame["payload"])})
            elif frame["type"] == FRAME_RST_STREAM:
                require(len(frame["payload"]) == 4, "RST_PAYLOAD_WIDE", "RST_STREAM carries a 4-byte code")
                self.messages.append({"kind": "reset", "stream_id": frame["stream_id"],
                                      "error_code": struct.unpack("!I", frame["payload"])[0]})
        return delivered + self._flush()

    def close(self) -> dict[str, Any]:
        """Finish the stream: residue that does not form a message is a refusal, not an empty read."""
        require(not self._residue, "FRAME_TRUNCATED",
                f"{len(self._residue)} octets of partial frame left in the residue: {self._residue.hex()}"
                " never completed a frame header and payload")
        for stream_id, pending in sorted(self._pending.items()):
            if not pending:
                continue
            declared = struct.unpack_from("!I", pending, 1)[0] if len(pending) >= LPM_HEADER_SIZE else 0
            raise GrpcWireRefusal(
                "LPM_MESSAGE_TRUNCATED",
                f"stream {stream_id} ended inside an envelope: {len(pending)} octets held, the header"
                f" declares {declared} message octets -- a short tail is not a zero-length message")
        return {"frames": len(self.frames), "messages": len(self.messages), "residue": 0}

    def _absorb(self, stream_id: int, payload: bytes) -> None:
        self._pending[stream_id] = self._pending.get(stream_id, b"") + payload

    def _flush(self) -> list[dict[str, Any]]:
        ready: list[dict[str, Any]] = []
        for stream_id in sorted(self._pending):
            buffer = self._pending[stream_id]
            envelopes, consumed = decode_lpm_stream(buffer)
            if not envelopes:
                continue
            self._pending[stream_id] = buffer[consumed:]
            for envelope in envelopes:
                record = {"kind": "message", "stream_id": stream_id, **envelope,
                          "speed": decode_speed_message(envelope["message"])}
                self.messages.append(record)
                ready.append(record)
        return ready

    @property
    def residue_length(self) -> int:
        return len(self._residue)


# --------------------------------------------------------------------------- the keyed entrypoint
def request_frames(path: str, *, stream_id: int = 1, scheme: str = "http",
                   deadline_ms: int | None = None) -> bytes:
    """The request side of the call: HEADERS with the tuple's selector as ``:path``, then no body yet."""
    pairs = [(METHOD_HEADER, "POST"), (PATH_HEADER, path), (SCHEME_HEADER, scheme)]
    if deadline_ms is not None:
        require(type(deadline_ms) is int and 0 < deadline_ms <= 99999999, "TIMEOUT_WIDE",
                f"{deadline_ms} does not fit an integer gRPC timeout with an ms unit")
        pairs.append((TIMEOUT_HEADER, f"{deadline_ms}m"))
    block = encode_header_pairs(pairs)
    return encode_frame(block, FRAME_HEADERS, stream_id=stream_id, flags=FLAG_END_HEADERS)


def encode_call(value: int, *, path: str, stream_id: int = 1, deadline_ms: int | None = None,
                status: int = 0, status_message: str = "") -> dict[str, Any]:
    """One outbound call as octets: request headers, the DATA frame carrying the envelope, then trailers.

    The DATA frame deliberately does not carry END_STREAM: on a gRPC call the stream ends in the trailer
    HEADERS frame, so a reader that took END_STREAM off the DATA frame would never wait for the status.
    """
    headers = request_frames(path, stream_id=stream_id, deadline_ms=deadline_ms)
    message = encode_speed_message(value)
    envelope = encode_lpm(message)
    data = encode_data_frame(envelope, stream_id, end_stream=False)
    trailers = encode_trailers(status, stream_id, status_message)
    return {"headers": headers, "message": message, "envelope": envelope, "data": data,
            "trailers": trailers, "stream": headers + data + trailers, "stream_id": stream_id,
            "deadline_carried": deadline_ms is not None, "data_end_stream": False,
            "end_stream_on": "trailers", "byte_count": len(headers) + len(data) + len(trailers)}


def decode_call(raw: bytes, *, stream_id: int | None = None) -> dict[str, Any]:
    """Read a whole scripted call back: the speed value, the request path and the trailer status."""
    parser = StreamParser(expect_stream=stream_id)
    parser.feed(raw)
    report = parser.close()
    messages = [entry for entry in parser.messages if entry["kind"] == "message"]
    trailers = [entry for entry in parser.messages if entry["kind"] == "trailers"]
    require(len(messages) == 1, "CALL_MESSAGE_COUNT",
            f"a scripted call carries exactly one Length-Prefixed-Message, saw {len(messages)}")
    require(len(trailers) == 1, "CALL_TRAILER_COUNT",
            f"a scripted call ends in exactly one trailer frame, saw {len(trailers)}")
    opening = [frame for frame in parser.frames if frame["type"] == FRAME_HEADERS and not frame["end_stream"]]
    require(len(opening) == 1, "CALL_HEADER_COUNT",
            f"a scripted call opens with exactly one HEADERS frame, saw {len(opening)}")
    fields = dict(decode_header_block(opening[0]["payload"]))
    speed = messages[0]["speed"]
    return {"value": speed["value"], "default_elided": speed["default_elided"],
            "stream_id": messages[0]["stream_id"], "message_hex": messages[0]["message_hex"],
            "envelope_hex": messages[0]["header_hex"] + messages[0]["message_hex"],
            "path": fields.get(PATH_HEADER), "method": fields.get(METHOD_HEADER),
            "request_headers": fields, "trailers": trailers[0]["trailers"], "frames": report["frames"],
            "delivery": "SCRIPTED_IN_PROCESS_BYTE_EXCHANGE_NOT_A_DELIVERED_RPC"}


def edition6_grpc_exchange(value: int, target: str = SPEED_TUPLE[0], edition: str = SPEED_TUPLE[1],
                           selector: str = SPEED_TUPLE[2], *, direction: str = "out",
                           stream_id: int = 1, deadline_ms: int | None = None) -> dict[str, Any]:
    """The registered tuple as octets: resolve the row, encode its uint16 sample, read it back, report.

    This is the symbol the ledger cites. It resolves ``(target, edition, selector)`` through the read-only
    binding seam, packs the frame layers the resolved row authorises, decodes its own bytes back through
    the incremental parser and states what the register declares as preserved and as lost -- then says
    plainly that no server, channel or HTTP/2 connection was involved.
    """
    binding = resolve_grpc_row(target, edition, selector, direction=direction)
    call = encode_call(value, path=binding["path"], stream_id=stream_id, deadline_ms=deadline_ms)
    readback = decode_call(call["stream"], stream_id=stream_id)
    require(readback["value"] == value, "ROUND_TRIP_DISAGREES",
            f"encoded {value} and read back {readback['value']}: the codec disagrees with itself")
    preserved = {"meaning": binding["meaning"], "datatype": binding["datatype"], "unit": binding["unit"]}
    loss_applied = ([] if call["deadline_carried"] else ["deadline"])
    require(set(binding["mandatory"]).issubset(preserved), "OBLIGATION_UNMET",
            f"the register makes {sorted(binding['mandatory'])} mandatory and this projection preserved"
            f" {sorted(preserved)}")
    require(set(loss_applied).issubset(binding["declared_loss"]), "LOSS_UNDECLARED",
            f"this exchange loses {loss_applied}, which the register does not permit for {binding['row_id']}")
    return {"schema": "zarc.oaif6-grpc-exchange/1", "row_id": binding["row_id"],
            "tuple": binding["tuple"], "direction": binding["direction"], "stream_id": stream_id,
            "value": value, "unit": binding["unit"], "datatype": binding["datatype"],
            "message": call["message"], "envelope": call["envelope"], "data_frame": call["data"],
            "headers_frame": call["headers"], "trailer_frame": call["trailers"],
            "stream": call["stream"], "stream_hex": call["stream"].hex(), "byte_count": call["byte_count"],
            "readback": readback, "round_trip": readback["value"] == value,
            "preserved": preserved, "loss_applied": loss_applied,
            "declared_loss": binding["declared_loss"], "mandatory": binding["mandatory"],
            "admission": binding["admission"], "binding": binding,
            "protocol": {"id": PROTOCOL_ID, "frame_header_octets": FRAME_HEADER_SIZE,
                         "lpm_header_octets": LPM_HEADER_SIZE,
                         "stream_identifier_bits": 31, "byte_order": "big-endian",
                         "spec": "RFC 7540 framing + gRPC Length-Prefixed-Message + proto3 varint"},
            "execution": {"rpc_execution": "NOT RUN", "delivery": "NOT RUN",
                          "http2_connection": "NOT RUN", "server": "NOT RUN",
                          "target_behaviour": NOT_ESTABLISHED,
                          "native_protocol_support": NOT_CONFERRED,
                          "peer_identity": SCRIPTED_PEER, "observed_on": OBSERVED_ON,
                          "acceptance": NOT_RUN, "tier_ceiling": TIER_CEILING,
                          "dependency_check": "UPSTREAM_GRPC_PACKAGE_NOT_IMPORTED"}}


__all__ = ["CONNECTION_PREFACE", "DEFAULT_MAX_FRAME_SIZE", "FLAG_ACK", "FLAG_END_HEADERS",
           "FLAG_END_STREAM", "FLAG_PADDED", "FLAG_PRIORITY", "FRAME_DATA", "FRAME_HEADER_SIZE",
           "FRAME_HEADERS", "FRAME_SETTINGS", "GrpcWireRefusal", "HPACK_STATIC", "LPM_HEADER_SIZE",
           "MAX_FRAME_SIZE_LIMIT", "MAX_STREAM_ID", "NOT_CONFERRED", "NOT_ESTABLISHED", "NOT_RUN",
           "OBSERVED_ON", "PATH_HEADER", "PROTOCOL_ID", "SCRIPTED_PEER", "SPEED_FIELD_NUMBER",
           "SPEED_TUPLE", "STATUS_GRPC", "STATUS_MESSAGE", "TIER_CEILING", "TRAILER_STATUS", "UINT16_MAX",
           "WIRE_VARINT", "decode_call", "decode_frame", "decode_frame_header", "decode_header_block",
           "decode_lpm", "decode_lpm_stream", "decode_speed_message", "decode_string_literal",
           "decode_trailers", "decode_varint", "edition6_grpc_exchange", "encode_call",
           "encode_data_frame", "encode_frame", "encode_frame_header", "encode_lpm", "encode_speed_message",
           "encode_string_literal", "encode_tag", "encode_trailer_block", "encode_trailers",
           "encode_header_pairs", "encode_hpack_integer", "encode_varint", "frame_span", "require",
           "request_frames", "resolve_grpc_row", "split_frames", "status_name", "StreamParser"]
