# SPDX-License-Identifier: Apache-2.0
"""ZARC-declared OPC UA service-layer subset and the Edition 6 ``E6I-11-OPC-UA`` row binding.

Built on the primitives in :mod:`engineering.simulation.oaif6_opcua_binary`. This module adds the three
things a bare type codec does not give you: a chunked message framing (``MSG``/``ERR``/``CLO`` header with
channel id, token id, request id and message size, plus the chunk-size law), a Read/Browse request and
response subset shaped tightly enough that a corrupted field is *detected* rather than absorbed, and the
Edition 6 binding that reads the ``E6I-11-OPC-UA`` row through the interoperability ledger and proves that
value, type, unit, meaning and quality survive ``value -> Variant bytes -> decoded value``.

Declared, not normative. The built-in type encodings in the companion module follow the published Part 6
rules and are pinned by hand-computed byte vectors. The chunk header here, its field order, its reserved
bytes and every structure layout below (``request_header``, ``read_value_id``, ``data_value`` and the
rest) are **ZARC-authored**: they are the subset this repository needs to exercise an encode/decode round
trip, and they are not claimed byte-for-byte identical to a conforming secure-conversation chunk or to the
Part 4 service schemas.

scope_limitation: no OPC UA stack, server, client, broker or SDK -- unified-attention/open62541,
UaNetWorks, Prosys, Softing, the OPC Foundation or any other -- produced or validated these bytes, and no
Edition 6 target behavior is claimed. There is no secure channel, no X.509 certificate, no session, no
discovery and no security policy in this file: the framing is labelled ``SecureChannel``-less on purpose,
so nothing here may be read as authentication, confidentiality, integrity or replay protection, and no
deployment claim is in reach. The NodeId namespace index 2 and its URN are synthetic ZARC declarations for
the row selector; they resolve nothing in any server's address space.
"""
from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
import struct

from engineering.integration.oaif.edition6_interop_ledger import (
    InteropRefusal, catalogue_rows, conversion_factor, implementation_present, load_ledger,
    require_admitted, resolve_named_type, schema_target_vocabulary, tier_rank,
)

from .oaif6_opcua_binary import (
    BUILTIN_TYPE_IDS, CLASS_QUALITIES, Cursor, OpcuaRefusal, QUALITY_CLASSES, STATUS_CLASSES,
    assert_status_class, builtin_name, classify_status, decode_byte_string, decode_datetime,
    decode_expanded_node_id, decode_localized_text, decode_node_id, decode_string,
    decode_variant, encode_byte_string, encode_datetime, encode_expanded_node_id, encode_localized_text,
    encode_node_id, encode_qualified_name, encode_status, encode_string, encode_uint16, encode_variant,
    is_null_node_id, iso_from_ticks, minimal_node_id_encoding, node_id, node_id_text, parse_node_id,
    require, ticks_from_unix, type_id,
)

#: The ledger row this module binds to, read at call time and never copied from memory.
ROW_ID = "E6I-11-OPC-UA"
#: The only built-in type this binding profile carries. A row naming another datatype refuses by name.
SUPPORTED_ROW_TYPES = ("UInt16",)
#: ZARC's own namespace for the synthetic NodeIds this module emits. The row's selector namespace (1) is
#: the catalogue's placeholder; index 2 is declared here as ``urn:zarc-labs:oaif6:synthetic`` -- a ZARC
#: URN, **not** an OPC Foundation namespace URI, and not a claim about any server's address space.
ZARC_NAMESPACE_INDEX = 2
ZARC_NAMESPACE_URI = "urn:zarc-labs:oaif6:synthetic"
#: Which namespace indexes this module will encode or decode. Registration is the caller's act of
#: authority; an index outside it refuses instead of being guessed at.
REGISTERED_NAMESPACES: dict[int, str] = {ZARC_NAMESPACE_INDEX: ZARC_NAMESPACE_URI}
#: Index 0 is reserved by the specification itself: it is where the built-in ``DataType`` NodeIds live, so
#: it is admitted by construction and never re-declarable here. This module deliberately does **not** state
#: the OPC Foundation URI for it, because it ships no copy of that document.
RESERVED_NAMESPACE = 0
RESERVED_NAMESPACE_DECLARATION = "OPC_UA_SPECIFICATION_NAMESPACE_RESERVED_BY_CONSTRUCTION"

#: Message-header law: three ASCII tag bytes, a NUL, a chunk-type byte, the reserved byte 0x30, four
#: UInt32 fields (channel id, token id, request id, message size) and two reserved zero bytes.
CHUNK_HEADER_BYTES = 24
CHUNK_TAGS = ("MSG", "ERR", "CLO")
CHUNK_RESERVED = 0x30
CHUNK_TYPES = {"C": "final", "A": "intermediate"}
DEFAULT_MAXIMUM_CHUNK = 4096
MAX_MESSAGE_BYTES = 1 << 20
MAX_LIST_FIELDS = 65536


def register_namespace(index: int, uri: str) -> dict:
    """Declare a namespace index. Re-declaring an index under a different URI is a refusal."""
    require(type(index) is int and 0 <= index <= 0xFFFF, "NAMESPACE_OUT_OF_RANGE",
            f"namespace index {index!r} is outside 0..65535")
    require(index != RESERVED_NAMESPACE, "NAMESPACE_RESERVED",
            "namespace index 0 belongs to the specification's own node table; this module admits it by"
            " construction and will not let a caller re-point it at a URI of their own")
    require(type(uri) is str and uri.startswith("urn:") and len(uri) <= 256, "NAMESPACE_URI_INVALID",
            f"namespace URI {uri!r} must be a urn: string of at most 256 characters")
    existing = REGISTERED_NAMESPACES.get(index)
    require(existing in (None, uri), "NAMESPACE_CONFLICT",
            f"namespace index {index} is already registered as {existing!r}; re-declaring it under"
            f" {uri!r} would silently rewrite the meaning of every NodeId already emitted with it")
    REGISTERED_NAMESPACES[index] = uri
    return {"index": index, "uri": uri, "declaration": "ZARC_SYNTHETIC_NAMESPACE"}


def require_registered_namespace(index: int) -> str:
    if index == RESERVED_NAMESPACE:
        return RESERVED_NAMESPACE_DECLARATION
    uri = REGISTERED_NAMESPACES.get(index)
    require(uri is not None, "NAMESPACE_UNREGISTERED",
            f"namespace index {index} has no registration; register_namespace() must say which URI it"
            " means, because an unregistered index is a name with no referent")
    return uri


@contextmanager
def namespace_registration(index: int, uri: str):
    """Declare a namespace for the duration of a block, then restore the table exactly as it was.

    ``REGISTERED_NAMESPACES`` is module state that :func:`register_namespace` only ever adds to, so a
    successful registration leaks into every later reader. The declaration is delegated, so every refusal is
    the ordinary one, and the snapshot returns in ``finally``: it bounds a leak and adds no law.
    """
    snapshot = dict(REGISTERED_NAMESPACES)
    try:
        yield register_namespace(index, uri)
    finally:
        REGISTERED_NAMESPACES.clear()
        REGISTERED_NAMESPACES.update(snapshot)


def annotate(error: OpcuaRefusal, where: str) -> OpcuaRefusal:
    """Keep the machine token and add the field the failure happened in."""
    detail = str(error)
    body = detail[len(error.reason) + 2:] if detail.startswith(error.reason + ": ") else detail
    return OpcuaRefusal(error.reason, f"{body} [{where}]")


# --------------------------------------------------------------------------- declared field kinds

def _qualified_encode(value) -> bytes:
    """An absent QualifiedName is namespace 0 with a null name, which no real name can be."""
    if value is None:
        return encode_uint16(0) + encode_string(None)
    return encode_qualified_name(value["namespace"], value["name"])


def _qualified_decode(cursor: "Cursor"):
    namespace = struct.unpack("<H", cursor.take(2))[0]
    name = decode_string(cursor)
    return None if (name is None and namespace == 0) else {"namespace": namespace, "name": name}


def _localized_encode(value) -> bytes:
    return encode_localized_text(None, None) if value is None else encode_localized_text(
        value.get("locale"), value.get("text"))


def _localized_decode(cursor: "Cursor"):
    record = decode_localized_text(cursor)
    return None if record["mask"] == 0 else record


def _number_encoder(fmt: str, kind: str, low: int, high: int):
    """Refuse a bad field value before ``struct`` can raise its own untyped error."""
    def encode(value):
        require(type(value) is int, "FIELD_VALUE_INVALID",
                f"{kind} field value {value!r} is {type(value).__name__}; expected an int")
        require(low <= value <= high, "FIELD_VALUE_RANGE",
                f"{kind} field value {value} is outside {low}..{high}; the encoded width cannot hold it")
        return struct.pack(fmt, value)
    return encode


def _real_encoder(fmt: str, kind: str):
    def encode(value):
        require(type(value) in (int, float) and type(value) is not bool, "FIELD_VALUE_INVALID",
                f"{kind} field value {value!r} is {type(value).__name__}; expected a number")
        return struct.pack(fmt, value)
    return encode


def _status_encoder(value) -> bytes:
    require(type(value) is int, "FIELD_VALUE_INVALID",
            f"StatusCode field value {value!r} is {type(value).__name__}; expected an int, not a"
            " decoded classification record")
    return encode_status(value)


def _variant_encoder(record) -> bytes:
    require(type(record) is dict and {"value", "type_name"} <= set(record), "VARIANT_SHAPE",
            f"Variant field is {record!r}; expected a dict with 'value' and 'type_name'")
    return encode_variant(record["value"], record["type_name"], array=record.get("array", False),
                          dimensions=record.get("dimensions"))


KIND_CODECS = {
    "boolean": (lambda v: bytes([1 if v is True else 0]) if type(v) is bool
                else _refuse_boolean(v), lambda c: _boolean_decode(c)),
    "byte": (_number_encoder("<B", "Byte", 0, 0xFF), lambda c: c.take(1)[0]),
    "sbyte": (_number_encoder("<b", "SByte", -128, 127),
              lambda c: struct.unpack("<b", c.take(1))[0]),
    "uint16": (_number_encoder("<H", "UInt16", 0, 0xFFFF),
               lambda c: struct.unpack("<H", c.take(2))[0]),
    "int16": (_number_encoder("<h", "Int16", -32768, 32767),
              lambda c: struct.unpack("<h", c.take(2))[0]),
    "uint32": (_number_encoder("<I", "UInt32", 0, 0xFFFFFFFF),
               lambda c: struct.unpack("<I", c.take(4))[0]),
    "int32": (_number_encoder("<i", "Int32", -2**31, 2**31 - 1),
              lambda c: struct.unpack("<i", c.take(4))[0]),
    "uint64": (_number_encoder("<Q", "UInt64", 0, 2**64 - 1),
               lambda c: struct.unpack("<Q", c.take(8))[0]),
    "int64": (_number_encoder("<q", "Int64", -2**63, 2**63 - 1),
              lambda c: struct.unpack("<q", c.take(8))[0]),
    "float": (_real_encoder("<f", "Float"), lambda c: struct.unpack("<f", c.take(4))[0]),
    "double": (_real_encoder("<d", "Double"), lambda c: struct.unpack("<d", c.take(8))[0]),
    "string": (encode_string, decode_string),
    "bytestring": (encode_byte_string, decode_byte_string),
    "datetime": (encode_datetime, decode_datetime),
    "status": (_status_encoder, lambda c: classify_status(struct.unpack("<I", c.take(4))[0])),
    "nodeid": (encode_node_id, lambda c: decode_node_id(c)[0]),
    "expanded_nodeid": (encode_expanded_node_id, decode_expanded_node_id),
    "qualified_name": (_qualified_encode, _qualified_decode),
    "localized_text": (_localized_encode, _localized_decode),
    "variant": (_variant_encoder, decode_variant),
    "data_value": (lambda v: encode_data_value(v), lambda c: decode_data_value(c)),
}


def _refuse_boolean(value):
    raise OpcuaRefusal("VALUE_NOT_BOOLEAN", f"Boolean field value {value!r} is {type(value).__name__}")


def _boolean_decode(cursor: "Cursor") -> bool:
    raw = cursor.take(1)[0]
    require(raw in (0, 1), "BOOLEAN_VALUE_INVALID",
            f"Boolean byte 0x{raw:02x} is neither 0x00 nor 0x01")
    return raw == 1


def _kind_codecs(kind: str):
    """Resolve a field kind. ``struct:NAME`` and ``array:KIND`` nest to any depth."""
    codec = KIND_CODECS.get(kind)
    if codec is not None:
        return codec
    if kind.startswith("array:"):
        inner = kind[len("array:"):]
        return (lambda value: _encode_list(inner, value), lambda cursor: _decode_list(inner, cursor))
    if kind.startswith("struct:"):
        name = kind[len("struct:"):]
        codec = KIND_CODECS.get(name)
        if codec is not None:
            return codec
        require(name in STRUCT_SPECS, "STRUCT_UNKNOWN",
                f"field kind {kind!r} names no declared structure; declared structures are"
                f" {sorted(STRUCT_SPECS)}")
        return (lambda value: encode_struct(name, value), lambda cursor: decode_struct_at(name, cursor))
    raise OpcuaRefusal("FIELD_KIND_UNKNOWN",
                       f"field kind {kind!r} is not one of {sorted(KIND_CODECS)} and is not a"
                       " struct:/array: form")


def _encode_list(kind: str, values) -> bytes:
    if values is None:
        return struct.pack("<i", -1)
    require(type(values) in (list, tuple), "ARRAY_INPUT_TYPE",
            f"a list of {kind} is {type(values).__name__}; expected a list, tuple or None")
    require(len(values) <= MAX_LIST_FIELDS, "ARRAY_LENGTH_BOUNDS",
            f"{len(values)} list entries exceed the bound {MAX_LIST_FIELDS}")
    encode_item = _kind_codecs(kind)[0]
    return struct.pack("<i", len(values)) + b"".join(encode_item(item) for item in values)


def _decode_list(kind: str, cursor: "Cursor"):
    length = struct.unpack("<i", cursor.take(4))[0]
    if length == -1:
        return None
    require(0 <= length <= MAX_LIST_FIELDS, "ARRAY_LENGTH_BOUNDS",
            f"peer list length {length} for {kind} is outside 0..{MAX_LIST_FIELDS} and is not the -1 null"
            " marker; trusting it would allocate on an unbounded number")
    decode_item = _kind_codecs(kind)[1]
    return [decode_item(cursor) for _ in range(length)]


# --------------------------------------------------------------------------- declared structures

#: The ``DataValue`` optional-field mask. Declared here rather than in ``STRUCT_SPECS`` because the plain
#: field list cannot express "absent unless the mask says otherwise".
DATA_VALUE_FIELDS = (("value", 0x01, "variant"), ("status", 0x02, "status"),
                     ("source_timestamp", 0x04, "datetime"), ("server_timestamp", 0x08, "datetime"),
                     ("source_picoseconds", 0x10, "uint16"), ("server_picoseconds", 0x20, "uint16"))

#: Field order is part of the declaration: the decoder reads exactly this sequence, so a corrupted or
#: reordered field shifts every later byte and the next field refuses with its own name attached.
STRUCT_SPECS = {
    "request_header": (("authentication_token", "nodeid"), ("timestamp", "datetime"),
                       ("request_handle", "uint32"), ("return_diagnostics", "uint32"),
                       ("audit_entry_id", "uint32"), ("timeout_hint", "uint32")),
    "response_header": (("timestamp", "datetime"), ("request_handle", "uint32"),
                        ("service_result", "status"), ("service_diagnostics", "localized_text"),
                        ("string_table", "array:string")),
    "read_value_id": (("node_id", "nodeid"), ("attribute_id", "uint32"), ("index_range", "string"),
                      ("data_encoding", "qualified_name")),
    "view_description": (("view_id", "nodeid"), ("view_version", "uint32")),
    "browse_reference": (("source_id", "nodeid"), ("reference_type_id", "nodeid"),
                         ("is_forward", "boolean"), ("node_class", "uint32"),
                         ("browse_name", "qualified_name"), ("display_name", "localized_text")),
    "read_request": (("request_header", "struct:request_header"), ("max_age", "double"),
                     ("release_continuation_points", "boolean"),
                     ("nodes_to_read", "array:struct:read_value_id")),
    "read_response": (("request_handle", "uint32"), ("service_result", "status"),
                      ("results", "array:struct:data_value")),
    "browse_request": (("request_header", "struct:request_header"),
                       ("view", "struct:view_description"), ("requested_old_nodes", "boolean"),
                       ("reference_type_id", "nodeid"), ("include_subtypes", "boolean"),
                       ("browse_direction", "byte"), ("node_class_filter", "uint32"),
                       ("result_limit", "uint32"), ("continuation_point_id", "bytestring")),
    "browse_response": (("request_handle", "uint32"), ("service_result", "status"),
                        ("continuation_point", "bytestring"),
                        ("references", "array:struct:browse_reference")),
    "zarc_sample": (("node_id", "nodeid"), ("data_type_id", "nodeid"), ("value", "variant"),
                    ("status", "status"), ("quality", "string"), ("unit", "string"),
                    ("meaning", "localized_text"), ("source_timestamp", "datetime")),
}


def struct_fields(name: str) -> tuple:
    spec = STRUCT_SPECS.get(name)
    require(spec is not None, "STRUCT_UNKNOWN",
            f"structure {name!r} is not declared; declared structures are {sorted(STRUCT_SPECS)}")
    return spec


def encode_struct(name: str, values: dict) -> bytes:
    require(type(values) is dict, "STRUCT_INPUT_SHAPE",
            f"{name} input is {type(values).__name__}; expected a dict of fields")
    declared = {field for field, _ in struct_fields(name)}
    missing = sorted(declared - set(values))
    extra = sorted(set(values) - declared)
    require(not missing and not extra, "STRUCT_FIELDS_INVALID",
            f"{name} is missing {missing} and carries undeclared {extra}; the declared field set is"
            f" {sorted(declared)}")
    out = bytearray()
    for index, (field, kind) in enumerate(struct_fields(name)):
        try:
            out += _kind_codecs(kind)[0](values[field])
        except OpcuaRefusal as error:
            raise annotate(error, f"encode field {field!r} #{index} of {name}") from error
    return bytes(out)


def decode_struct_at(name: str, cursor: "Cursor") -> dict:
    record = {}
    for index, (field, kind) in enumerate(struct_fields(name)):
        try:
            record[field] = _kind_codecs(kind)[1](cursor)
        except OpcuaRefusal as error:
            raise annotate(error, f"decode field {field!r} #{index} of {name}") from error
    return record


def decode_struct(name: str, raw: bytes) -> dict:
    """Decode a whole structure, refusing a short buffer and any trailing byte."""
    require(type(raw) is bytes, "INPUT_NOT_BYTES", f"{name} input is {type(raw).__name__}")
    cursor = Cursor(raw)
    record = decode_struct_at(name, cursor)
    cursor.require_end(f"{name} structure")
    return record


def encode_data_value(record: dict) -> bytes:
    """Mask byte, then only the fields the caller supplied. An absent field stays absent."""
    require(type(record) is dict, "DATA_VALUE_SHAPE", f"DataValue is {type(record).__name__}")
    declared = [name for name, _, _ in DATA_VALUE_FIELDS]
    extra = sorted(set(record) - set(declared) - {"mask", "present"})
    require(not extra, "DATA_VALUE_FIELD_UNKNOWN",
            f"DataValue carries undeclared field(s) {extra}; declared fields are {declared}")
    mask = 0
    for name, bit, _kind in DATA_VALUE_FIELDS:
        if record.get(name) is not None:
            mask |= bit
    out = bytearray([mask])
    for name, bit, kind in DATA_VALUE_FIELDS:
        if mask & bit:
            try:
                out += _kind_codecs(kind)[0](record[name])
            except OpcuaRefusal as error:
                raise annotate(error, f"encode DataValue field {name!r}") from error
    return bytes(out)


def decode_data_value(cursor: "Cursor") -> dict:
    mask = cursor.take(1)[0]
    require(mask & ~0x3F == 0, "DATA_VALUE_MASK_UNKNOWN",
            f"DataValue mask 0x{mask:02x} sets bits outside 0x01..0x20; this subset declares six optional"
            " fields, so a seventh bit is an instruction to guess a layout")
    record = {"mask": mask, "present": []}
    for name, bit, kind in DATA_VALUE_FIELDS:
        if mask & bit:
            try:
                record[name] = _kind_codecs(kind)[1](cursor)
                record["present"].append(name)
            except OpcuaRefusal as error:
                raise annotate(error, f"decode DataValue field {name!r} (mask 0x{mask:02x})") from error
        else:
            record[name] = None
    return record


# --------------------------------------------------------------------------- chunk framing

def chunk_header(tag: str, chunk_type: str, channel_id: int, token_id: int, request_id: int,
                 message_size: int) -> bytes:
    require(type(tag) is str and tag in CHUNK_TAGS, "CHUNK_TAG_UNKNOWN",
            f"message type tag {tag!r} is not one of {list(CHUNK_TAGS)}; an unknown tag names no"
            " operation, so the bytes cannot be dispatched")
    require(type(chunk_type) is str and chunk_type in CHUNK_TYPES, "CHUNK_TYPE_UNKNOWN",
            f"chunk type {chunk_type!r} is not one of {sorted(CHUNK_TYPES)}")
    for label, value in (("channel_id", channel_id), ("token_id", token_id), ("request_id", request_id),
                         ("message_size", message_size)):
        require(type(value) is int and 0 <= value <= 0xFFFFFFFF, "HEADER_FIELD_OUT_OF_RANGE",
                f"{label} {value!r} is not a UInt32")
    require(message_size >= CHUNK_HEADER_BYTES, "CHUNK_SIZE_TOO_SMALL",
            f"declared message_size {message_size} is smaller than the fixed {CHUNK_HEADER_BYTES}-byte"
            " header, so the message cannot contain itself")
    return (tag.encode("ascii") + b"\x00" + chunk_type.encode("ascii") + bytes([CHUNK_RESERVED])
            + struct.pack("<IIII", channel_id, token_id, request_id, message_size) + b"\x00\x00")


def parse_chunk_header(raw: bytes) -> dict:
    """Read a message header. The declared size obeys the same floor that :func:`chunk_header` states."""
    require(type(raw) is bytes and len(raw) >= CHUNK_HEADER_BYTES, "CHUNK_HEADER_SHORT",
            f"a message header needs {CHUNK_HEADER_BYTES} bytes, got"
            f" {len(raw) if type(raw) is bytes else type(raw).__name__}")
    require(raw[3] == 0, "CHUNK_TAG_NOT_TERMINATED",
            f"message tag bytes {raw[:4]!r} are not three characters followed by a NUL")
    try:
        tag = raw[:3].decode("ascii", errors="strict")
    except UnicodeDecodeError as error:
        raise OpcuaRefusal("CHUNK_TAG_UNKNOWN", f"message tag {raw[:3]!r} is not ASCII: {error}") from error
    require(tag in CHUNK_TAGS, "CHUNK_TAG_UNKNOWN",
            f"message type tag {tag!r} is not one of {list(CHUNK_TAGS)}")
    chunk_type = chr(raw[4])
    require(chunk_type in CHUNK_TYPES, "CHUNK_TYPE_UNKNOWN",
            f"chunk type {chunk_type!r} is neither final (C) nor intermediate (A)")
    require(raw[5] == CHUNK_RESERVED, "CHUNK_RESERVED_NONZERO",
            f"reserved header byte is 0x{raw[5]:02x}; the framing declares 0x30, and a reader that ignored"
            " it could not tell a conforming peer from a corrupt one")
    channel_id, token_id, request_id, message_size = struct.unpack("<IIII", raw[6:22])
    require(raw[22:24] == b"\x00\x00", "CHUNK_RESERVED_TAIL_NONZERO",
            f"the two trailing reserved bytes are {raw[22:24]!r}; they are declared zero")
    require(message_size > 0, "CHUNK_SIZE_ZERO",
            "message size 0 declares an empty message, but the header alone is"
            f" {CHUNK_HEADER_BYTES} bytes: a zero size is a contradiction, not a short message")
    require(message_size >= CHUNK_HEADER_BYTES, "CHUNK_SIZE_TOO_SMALL",
            f"declared message_size {message_size} is smaller than the fixed {CHUNK_HEADER_BYTES}-byte"
            " header, so the message cannot contain itself")
    return {"tag": tag, "chunk_type": chunk_type, "chunk_class": CHUNK_TYPES[chunk_type],
            "channel_id": channel_id, "token_id": token_id, "request_id": request_id,
            "message_size": message_size, "header_size": CHUNK_HEADER_BYTES}


def split_message(body: bytes, maximum_chunk: int) -> list:
    """Cut a body into chunks of at most ``maximum_chunk`` payload bytes. Only a full chunk fragments."""
    require(type(body) is bytes, "BODY_NOT_BYTES", f"message body is {type(body).__name__}")
    require(type(maximum_chunk) is int and maximum_chunk > 0, "CHUNK_SIZE_ZERO",
            f"negotiated maximum chunk size {maximum_chunk!r} is not a positive int; a zero or negative"
            " maximum leaves fragmentation undefined")
    require(len(body) <= MAX_MESSAGE_BYTES, "MESSAGE_TOO_LARGE",
            f"message body is {len(body)} bytes; this subset bounds one at {MAX_MESSAGE_BYTES}")
    if not body:
        return [b""]
    return [body[offset:offset + maximum_chunk] for offset in range(0, len(body), maximum_chunk)]


def encode_chunks(body: bytes, *, tag: str = "MSG", channel_id: int = 0, token_id: int = 1,
                  request_id: int = 1, maximum_chunk: int = DEFAULT_MAXIMUM_CHUNK) -> dict:
    """Fragment a body into chunks and return them with the header facts a caller must keep.

    ``MESSAGE_SIZE_OVERFLOW`` below is an invariant self-check, not a live branch: ``split_message`` bounds
    one body at ``MAX_MESSAGE_BYTES``, so the largest size declarable here is ``(CHUNK_HEADER_BYTES + 1) *
    MAX_MESSAGE_BYTES`` -- 26,214,400, four orders under UInt32. The live bound is ``MESSAGE_TOO_LARGE``.
    """
    pieces = split_message(body, maximum_chunk)
    count = len(pieces)
    message_size = CHUNK_HEADER_BYTES * count + len(body)
    require(message_size <= 0xFFFFFFFF, "MESSAGE_SIZE_OVERFLOW",
            f"the assembled message is {message_size} bytes, past a UInt32 message-size field")
    chunks = [chunk_header(tag, "C" if index == count - 1 else "A", channel_id, token_id, request_id,
                           message_size) + piece for index, piece in enumerate(pieces)]
    return {"chunks": chunks, "chunk_count": count, "message_size": message_size, "tag": tag,
            "channel_id": channel_id, "token_id": token_id, "request_id": request_id,
            "maximum_chunk": maximum_chunk, "body_hex": body.hex(),
            "header_bytes": CHUNK_HEADER_BYTES, "scope": "ZARC_DECLARED_CHUNK_FRAMING"}


def decode_chunks(chunks: list, *, maximum_chunk: int = DEFAULT_MAXIMUM_CHUNK,
                  body_struct: str | None = None) -> dict:
    """Reassemble and validate a chunk list. Every framing law below is a refusal, not a warning."""
    require(type(chunks) is list and len(chunks) > 0, "CHUNK_LIST_REQUIRED",
            f"chunks is {type(chunks).__name__} of"
            f" {len(chunks) if type(chunks) is list else 0}; expected a non-empty list of message chunks")
    require(type(maximum_chunk) is int and maximum_chunk > 0, "CHUNK_SIZE_ZERO",
            f"negotiated maximum chunk size {maximum_chunk!r} is not a positive int")
    headers = []
    for index, chunk in enumerate(chunks):
        require(type(chunk) is bytes and len(chunk) >= CHUNK_HEADER_BYTES, "CHUNK_HEADER_SHORT",
                f"chunk {index} is"
                f" {len(chunk) if type(chunk) is bytes else type(chunk).__name__} bytes; the header alone"
                f" is {CHUNK_HEADER_BYTES}")
        payload = len(chunk) - CHUNK_HEADER_BYTES
        require(payload <= maximum_chunk, "CHUNK_EXCEEDS_MAXIMUM",
                f"chunk {index} carries {payload} payload byte(s) against the negotiated maximum of"
                f" {maximum_chunk}; accepting an oversized chunk is how a peer turns a negotiation into a"
                " memory claim")
        headers.append(parse_chunk_header(chunk))
    first = headers[0]
    for index, header in enumerate(headers):
        for field in ("tag", "channel_id", "token_id", "request_id", "message_size"):
            require(header[field] == first[field], "CHUNK_FIELDS_DISAGREE",
                    f"chunk {index} declares {field}={header[field]!r} where chunk 0 declared"
                    f" {first[field]!r}; chunks of one message must agree on tag, channel, token, request"
                    " id and total size")
    total = sum(len(chunk) for chunk in chunks)
    require(total == first["message_size"], "CHUNK_SIZE_LIES",
            f"the header declares a message size of {first['message_size']} byte(s) but the chunks supply"
            f" {total}; a size that disagrees with its own payload is corruption, not compression")
    finals = [index for index, header in enumerate(headers) if header["chunk_type"] == "C"]
    require(len(finals) == 1, "CHUNK_FINAL_COUNT",
            f"a message has exactly one final chunk; found {len(finals)} at {finals}")
    require(finals[0] == len(chunks) - 1, "CHUNK_FINAL_NOT_LAST",
            f"the final chunk sits at index {finals[0]} of {len(chunks)}; bytes after a final chunk belong"
            " to the next message")
    for index in range(len(chunks) - 1):
        payload = len(chunks[index]) - CHUNK_HEADER_BYTES
        # Invariant self-check, kept, and reported under the position law it guards (CHUNK_FINAL_NOT_LAST,
        # which runs above): past those finals laws every non-final chunk is intermediate by construction.
        require(headers[index]["chunk_type"] == "A", "CHUNK_FINAL_NOT_LAST",
                f"chunk {index} of {len(chunks)} declares the final type where an intermediate chunk is"
                " required; bytes after a final chunk belong to the next message")
        require(payload == maximum_chunk, "CHUNK_INTERMEDIATE_SHORT",
                f"chunk {index} is {payload} payload byte(s) against the negotiated maximum"
                f" {maximum_chunk}; only a full chunk may be followed by another chunk")
    if first["tag"] != "MSG":
        require(len(chunks) == 1, "CHUNK_TAG_SINGLE",
                f"a {first['tag']} message must be a single chunk, got {len(chunks)}; an error or close"
                " carries no fragmented body in this subset")
    body = b"".join(chunk[CHUNK_HEADER_BYTES:] for chunk in chunks)
    result = {"tag": first["tag"], "channel_id": first["channel_id"], "token_id": first["token_id"],
              "request_id": first["request_id"], "message_size": first["message_size"],
              "chunk_count": len(chunks), "body_size": len(body), "body_hex": body.hex(),
              "scope": "ZARC_DECLARED_CHUNK_FRAMING", "secure_channel": "NOT_IMPLEMENTED"}
    if body_struct is not None:
        result["body"] = decode_struct(body_struct, body)
    return result


# --------------------------------------------------------------------------- service builders

def request_header(*, request_handle: int, timestamp_ticks: int | None = None,
                   authentication_token: dict | None = None, return_diagnostics: int = 0,
                   timeout_hint: int = 1000) -> dict:
    if authentication_token is None:
        authentication_token = node_id(ZARC_NAMESPACE_INDEX, request_handle)
    require_registered_namespace(authentication_token["namespace"])
    return {"authentication_token": authentication_token,
            "timestamp": ticks_from_unix(1_700_000_000) if timestamp_ticks is None
            else timestamp_ticks,
            "request_handle": request_handle, "return_diagnostics": return_diagnostics,
            "audit_entry_id": 0, "timeout_hint": timeout_hint}


def read_request(*, request_handle: int, node_ids: list, attribute_id: int = 13, index_range=None,
                 data_encoding=None, **header_kwargs) -> dict:
    require(attribute_id in range(1, 33), "ATTRIBUTE_ID_UNSUPPORTED",
            f"attribute id {attribute_id} is outside the 1..32 range this subset names; a value outside it"
            " cannot be checked against the attribute table")
    nodes = []
    for entry in node_ids:
        require_registered_namespace(entry["namespace"])
        nodes.append({"node_id": entry, "attribute_id": attribute_id, "index_range": index_range,
                      "data_encoding": None if data_encoding is None
                      else {"namespace": 0, "name": data_encoding}})
    return {"request_header": request_header(request_handle=request_handle, **header_kwargs),
            "max_age": 0.0, "release_continuation_points": False, "nodes_to_read": nodes}


def read_response(*, request_handle: int, data_values: list, service_result: int = 0) -> dict:
    return {"request_handle": request_handle, "service_result": service_result, "results": data_values}


def browse_request(*, request_handle: int, view_id: dict, reference_type_id: dict,
                   browse_direction: int = 0, result_limit: int = 0, node_class_filter: int = 0xF,
                   continuation_point_id=None, **header_kwargs) -> dict:
    require(browse_direction in (0, 1, 2), "BROWSE_DIRECTION_UNKNOWN",
            f"browse direction {browse_direction} is not forward (0), inverse (1) or both (2)")
    require_registered_namespace(view_id["namespace"])
    require_registered_namespace(reference_type_id["namespace"])
    return {"request_header": request_header(request_handle=request_handle, **header_kwargs),
            "view": {"view_id": view_id, "view_version": 0}, "requested_old_nodes": False,
            "reference_type_id": reference_type_id, "include_subtypes": True,
            "browse_direction": browse_direction, "node_class_filter": node_class_filter,
            "result_limit": result_limit, "continuation_point_id": continuation_point_id}


def browse_response(*, request_handle: int, references: list, service_result: int = 0,
                    continuation_point=None) -> dict:
    for entry in references:
        require_registered_namespace(entry["source_id"]["namespace"])
        require_registered_namespace(entry["reference_type_id"]["namespace"])
    return {"request_handle": request_handle, "service_result": service_result,
            "continuation_point": continuation_point, "references": references}


def encode_zarc_sample(sample: dict) -> bytes:
    return encode_struct("zarc_sample", sample)


def decode_zarc_sample(raw: bytes) -> dict:
    return decode_struct("zarc_sample", raw)


# --------------------------------------------------------------------------- Edition 6 row binding

def ledger_row(row_id: str = ROW_ID) -> dict:
    """The committed interoperability row, read through the ledger module."""
    try:
        record = load_ledger()
    except InteropRefusal as error:
        raise OpcuaRefusal("LEDGER_UNREADABLE", str(error)) from error
    matches = [row for row in record["rows"] if row.get("id") == row_id]
    require(len(matches) == 1, "LEDGER_ROW_UNRESOLVED",
            f"{row_id} matches {len(matches)} ledger rows; exactly one is expected")
    row = matches[0]
    require(row.get("target") == "OPC UA", "LEDGER_ROW_TARGET",
            f"{row_id} names target {row.get('target')!r}; this module binds the OPC UA row only")
    return row


def row_authority(row: dict, *, to_unit: str | None = None) -> dict:
    """Re-derive the row's tuple against the pinned corpus before encoding anything.

    Four separate authorities, each a refusal if it disagrees: the schema's target vocabulary, the
    catalogue's mapping row, the schema's primitive type list (through ``resolve_named_type``) and the
    unit rule (through ``conversion_factor``).

    Two guards are invariant self-checks and are kept, said here because a self-check read as an enforced law
    misleads a reader of the projection report. ``DATATYPE_NOT_PRIMITIVE`` compares a datatype against the
    empty contract, which returns the name it was given (``edition6_interop_ledger.py:274``); the live
    primitive law is that call refusing a name the pinned schema does not enumerate (``TYPE_UNSUPPORTED``
    re-labelled ``AUTHORITY_UNAVAILABLE``), widened by ``DATATYPE_UNSUPPORTED`` and ``ROW_TYPE_UNSUPPORTED``
    below. ``UNIT_CONVERSION_INADMISSIBLE`` is a self-check while ``to_unit`` is absent -- the ledger settles
    an identity with ``Decimal(1)`` at ``edition6_interop_ledger.py:245-246``, where the live law is
    :func:`unit_factor`'s ``UNIT_CONVERSION_REFUSED`` -- and is live once ``to_unit`` is given, because the
    row's own unit then runs through that authority.
    """
    key = (row["target"], row["edition"], row["selector"])
    try:
        vocabulary = schema_target_vocabulary()
        catalogue = catalogue_rows()
        named = resolve_named_type({"types": []}, row["datatype"])
        factor = conversion_factor(row["unit"], row["unit"])
    except InteropRefusal as error:
        raise OpcuaRefusal("AUTHORITY_UNAVAILABLE", str(error)) from error
    require(key[0] in vocabulary, "TARGET_NOT_DECLARED",
            f"target {key[0]!r} is absent from the pinned schema's target vocabulary")
    require(key in catalogue, "ROW_TUPLE_UNDECLARED",
            f"the pinned catalogue carries no row for {key}; the ledger row would be a claim about a tuple"
            " the edition does not declare")
    authority = catalogue[key]
    for field in ("member", "datatype", "unit", "meaning"):
        require(authority.get(field) == row.get(field), "ROW_AUTHORITY_DISAGREES",
                f"ledger {field}={row.get(field)!r} but the pinned catalogue says"
                f" {authority.get(field)!r}")
    require(named.get("primitive") == row["datatype"], "DATATYPE_NOT_PRIMITIVE",
            f"datatype {row['datatype']!r} does not resolve as an Edition 6 primitive")
    if to_unit is not None and to_unit != row["unit"]:
        # The live route: the row's own unit against the unit the caller wants, through the same authority.
        try:
            factor = conversion_factor(row["unit"], to_unit)
        except InteropRefusal as error:
            raise OpcuaRefusal("UNIT_CONVERSION_INADMISSIBLE",
                               f"unit {row['unit']!r} converted to {to_unit!r}: this binding carries the"
                               f" row's unit and Edition 6 admits no conversion between them: {error}") from error
    require(factor == Decimal(1), "UNIT_CONVERSION_INADMISSIBLE",
            f"unit {row['unit']!r} converted to {(row['unit'] if to_unit is None else to_unit)!r} returned"
            f" factor {factor}; the row's placeholder unit is carried unchanged, so none other is admissible")
    return {"tuple": list(key), "member": authority["member"], "datatype": authority["datatype"],
            "unit": authority["unit"], "meaning": authority["meaning"],
            "mandatory": list(authority["mandatory"]), "loss": list(authority["loss"]),
            "conversion_factor": str(factor), "ua_type": builtin_name(authority["datatype"]),
            "ua_type_id": type_id(authority["datatype"])}


def unit_factor(from_unit: str, to_unit: str) -> Decimal:
    """The only admissible conversion for this row is the identity; every other one refuses."""
    try:
        return conversion_factor(from_unit, to_unit)
    except InteropRefusal as error:
        raise OpcuaRefusal("UNIT_CONVERSION_REFUSED", str(error)) from error


def selector_node_id(row: dict, *, namespace: int = ZARC_NAMESPACE_INDEX) -> dict:
    """Map the row's selector text onto a NodeId **declared synthetic** by ZARC.

    The catalogue spells the selector ``ns=1;i=2``. That text is parsed, then the identifier is re-homed
    into namespace index 2, which :func:`register_namespace` declares as a ZARC URN. Both choices are
    declarations: index 1 belongs to whatever address space the placeholder was written against, and an
    OPC Foundation URI here would be a claim about a document this repository does not ship.
    """
    require_registered_namespace(namespace)
    parsed = parse_node_id(row["selector"])
    mapped = node_id(namespace, parsed["identifier"], parsed["id_type"])
    require(not is_null_node_id(mapped), "NODE_ID_NULL",
            f"the mapped NodeId {node_id_text(mapped)} is the null identifier, which names no node")
    return {"node_id": mapped, "row_selector": row["selector"], "synthetic": True,
            "namespace_index": namespace, "namespace_uri": REGISTERED_NAMESPACES[namespace],
            "row_namespace": parsed["namespace"],
            "declaration": "ZARC_SYNTHETIC_NODEID_NOT_ADDRESS_SPACE_RESOLVED"}


def data_type_id(row_datatype: str) -> dict:
    """The built-in ``DataType`` NodeId for a row datatype, or a refusal that names the datatype."""
    name = builtin_name(row_datatype)
    require(name in BUILTIN_TYPE_IDS, "DATATYPE_UNSUPPORTED",
            f"datatype {row_datatype!r} resolves to {name}, which has no built-in type identifier here")
    return node_id(0, BUILTIN_TYPE_IDS[name])


def project_row_sample(value, quality: str = "valid", *, timestamp_seconds: int = 1_700_000_000,
                       array: bool = False, dimensions=None) -> dict:
    """Bind one Edition 6 value to OPC UA bytes and prove the tuple survived the round trip.

    Every entry in the returned preservation report is computed from the **decoded** record, not echoed
    from the input, so a report of True means the bytes carried the fact and not that the caller asserted
    it.
    """
    row = ledger_row()
    authority = row_authority(row)
    require(quality in QUALITY_CLASSES, "QUALITY_UNKNOWN",
            f"quality {quality!r} is not one of {sorted(QUALITY_CLASSES)}")
    require(authority["ua_type"] in SUPPORTED_ROW_TYPES, "ROW_TYPE_UNSUPPORTED",
            f"row {row['id']} datatype {authority['datatype']!r} resolves to {authority['ua_type']}, which"
            f" is outside this binding profile {list(SUPPORTED_ROW_TYPES)}; refusing instead of coercing"
            " the value into a wider type")
    binding = selector_node_id(row)
    node = binding["node_id"]
    status = STATUS_CLASSES[QUALITY_CLASSES[quality]]
    assert_status_class(status, quality)
    timestamp = ticks_from_unix(timestamp_seconds)
    sample = {"node_id": node, "data_type_id": data_type_id(authority["datatype"]),
              "value": {"value": value, "type_name": authority["datatype"], "array": array,
                        "dimensions": dimensions},
              "status": status, "quality": quality, "unit": authority["unit"],
              "meaning": {"locale": "zarc", "text": authority["meaning"]},
              "source_timestamp": timestamp}
    raw = encode_zarc_sample(sample)
    decoded = decode_zarc_sample(raw)
    variant = decoded["value"]
    decoded_status = decoded["status"]
    require(variant["type_name"] == authority["ua_type"], "TYPE_NOT_PRESERVED",
            f"decoded Variant type {variant['type_name']!r} disagrees with the row datatype"
            f" {authority['datatype']!r}")
    require(decoded_status["class"] == QUALITY_CLASSES[quality], "QUALITY_NOT_PRESERVED",
            f"decoded severity class {decoded_status['class']!r} disagrees with the declared quality"
            f" {quality!r}")
    expected = list(value) if isinstance(value, (list, tuple)) else value
    preservation = {
        "value": variant["value"] == expected,
        "type": variant["type_id"] == authority["ua_type_id"] and variant["type_name"] == authority["ua_type"],
        "unit": decoded["unit"] == authority["unit"],
        "meaning": decoded["meaning"]["text"] == authority["meaning"],
        "quality": decoded["quality"] == quality and CLASS_QUALITIES[decoded_status["class"]]
        == QUALITY_CLASSES_TO_WORD[quality],
        "data_type_node": decoded["data_type_id"]["identifier"] == authority["ua_type_id"],
        "node_id": node_id_text(decoded["node_id"]) == node_id_text(node),
        "dimensions": variant["dimensions"] == (tuple(dimensions) if dimensions is not None else None),
    }
    failed = sorted(name for name, flag in preservation.items() if flag is not True)
    require(not failed, "PRESERVATION_INCOMPLETE",
            f"the round trip did not preserve {failed}; the row makes meaning mandatory"
            f" ({authority['mandatory']}) and README.md:19 requires unit and type to survive as well")
    return {"schema": "zarc.oaif6-opcua-sample/1", "row_id": row["id"], "target": row["target"],
            "edition": row["edition"], "member": row["member"], "row_selector": row["selector"],
            "datatype": authority["datatype"], "ua_type": authority["ua_type"],
            "ua_type_id": authority["ua_type_id"], "unit": authority["unit"],
            "meaning": authority["meaning"], "declared_loss": authority["loss"],
            "mandatory": authority["mandatory"], "conversion_factor": authority["conversion_factor"],
            "node_id": {"text": node_id_text(node), "synthetic": True,
                        "namespace_index": ZARC_NAMESPACE_INDEX,
                        "namespace_uri": REGISTERED_NAMESPACES[ZARC_NAMESPACE_INDEX],
                        "encoding": minimal_node_id_encoding(node),
                        "declaration": binding["declaration"]},
            "status_code": decoded_status, "decoded_quality": decoded["quality"],
            "proven_quality": CLASS_QUALITIES[decoded_status["class"]],
            "source_timestamp_iso": iso_from_ticks(decoded["source_timestamp"]),
            "sample_hex": raw.hex(), "sample_size": len(raw), "decoded": decoded,
            "preservation": preservation,
            "scope": "OPCUA_BUILTIN_ENCODING_ROUND_TRIP_NOT_TRANSPORT",
            "native_protocol_support": "NOT_CONFERRED", "security_model": "NONE_DECLARED",
            "address_space": "NOT_RESOLVED", "acceptance": "NOT RUN", "delivery": "NOT RUN",
            "observed_on_target": "NOT_RUN"}


#: Which quality word an Edition 6 caller means, normalised onto the class a severity field proves.
#: ``stale`` and ``unavailable`` collapse to ``uncertain``/``invalid`` on the wire and the report says so.
QUALITY_CLASSES_TO_WORD = {"valid": "valid", "uncertain": "uncertain", "stale": "uncertain",
                           "invalid": "invalid", "unavailable": "invalid"}


def project_row_read_exchange(value, quality: str = "valid", *, request_handle: int = 7,
                              maximum_chunk: int = 64) -> dict:
    """The row sample inside a Read response body, fragmented into chunks and read back."""
    projection = project_row_sample(value, quality)
    variant = projection["decoded"]["value"]
    data_value = {"value": {"value": variant["value"], "type_name": variant["type_name"],
                            "array": variant["is_array"], "dimensions": variant["dimensions"]},
                  "status": projection["decoded"]["status"]["code"],
                  "source_timestamp": projection["decoded"]["source_timestamp"],
                  "source_picoseconds": 0}
    body = encode_struct("read_response", {"request_handle": request_handle, "service_result": 0,
                                           "results": [data_value]})
    framed = encode_chunks(body, channel_id=1, token_id=2, request_id=request_handle,
                           maximum_chunk=maximum_chunk)
    reassembled = decode_chunks(framed["chunks"], maximum_chunk=maximum_chunk,
                                body_struct="read_response")
    results = reassembled["body"]["results"]
    require(type(results) is list and len(results) == 1, "READ_RESULT_COUNT",
            f"the decoded read response carries {len(results) if type(results) is list else results!r}"
            " results; expected exactly 1")
    observed = results[0]["value"]
    require(observed is not None and observed["value"] == variant["value"], "READ_VALUE_NOT_PRESERVED",
            f"the chunked read response returned {None if observed is None else observed['value']!r}"
            f" instead of {variant['value']!r}")
    require(results[0]["status"]["class"] == projection["decoded"]["status"]["class"],
            "READ_QUALITY_NOT_PRESERVED", "the chunked read response changed the severity class")
    return {"schema": "zarc.oaif6-opcua-read-exchange/1", "row_id": projection["row_id"],
            "chunk_count": framed["chunk_count"], "message_size": framed["message_size"],
            "chunk_header_bytes": CHUNK_HEADER_BYTES, "maximum_chunk": maximum_chunk,
            "body_hex": body.hex(), "reassembled_body_hex": reassembled["body_hex"],
            "request_id": reassembled["request_id"], "tag": reassembled["tag"],
            "decoded_result": results[0],
            "body_matches": body.hex() == reassembled["body_hex"],
            "secure_channel": "NOT_IMPLEMENTED", "acceptance": "NOT RUN", "delivery": "NOT RUN",
            "scope": "ZARC_DECLARED_CHUNK_SUBSET_NOT_TRANSPORT"}


def ledger_ceiling(row: dict | None = None) -> dict:
    """What the ledger refuses for the row this module binds, and what it admits for the tuple.

    Two answers rather than one, because the tuple has not had one owner since 2026-12-30. The
    register carries ``E6I-11-OPC-UA`` -- graded ``DECLARATION`` / ``ABSENT``, the row this codec is
    keyed to -- and, added by the interoperability wave, ``E6I-S-OPC-UA-FWD`` at
    ``SYNTHETIC_EXCHANGE`` for the same ``(target, edition, selector)``.

    CORRECTION 2026-12-30 (interoperability wave A): this function was written when the tuple had a
    single row, so it asked ``require_admitted`` -- which answers with the *strongest* row for the
    tuple -- and reported that as the ceiling. With the evidence row present that call returned
    ``ADMITTED``, which reads as though the catalogue had re-graded this binding. It has not. The
    row-scoped verdict is now derived from the bound row through the ledger's own tier comparator,
    and the tuple-level answer is reported beside it, named as the tuple, so a reader can never
    mistake the encoder in these files for an admitted OPC UA stack: LANGUAGE.md:46 confines the
    credit to the projection, and README.md:19 keeps serialization and transport as separate
    evidence. No OPC UA endpoint is contacted; ``acceptance`` stays NOT RUN.
    """
    row = row or ledger_row()
    ceiling = {"row_id": row["id"], "implementation_present": implementation_present(row),
               "row_evidence_tier": row["evidence_tier"],
               "row_binding_surface": row["binding_surface"]}
    if tier_rank(row["evidence_tier"]) < tier_rank("METADATA_PROJECTION"):
        ceiling.update({
            "status": "REFUSED", "reason": "INTEROP_UNSUPPORTED",
            "missing_authority": (f"a ZARC projector for {row['target']} plus the separate "
                                  f"serialization and transport evidence; external owner: "
                                  f"{row['external_owner']}"),
            "row_scope_limitation": row.get("scope_limitation"),
            "decided_on_row": row["id"], "decided_on_tier": row["evidence_tier"]})
    else:
        ceiling.update({"status": "ADMITTED", "reason": None, "missing_authority": None,
                        "decided_on_row": row["id"], "decided_on_tier": row["evidence_tier"]})
    try:
        admitted = require_admitted(row["target"], row["edition"], row["selector"], "out")
        ceiling["tuple_status"] = "ADMITTED"
        ceiling["tuple_row_id"] = admitted["id"]
        ceiling["tuple_evidence_tier"] = admitted["evidence_tier"]
    except InteropRefusal as error:
        ceiling["tuple_status"] = "REFUSED"
        ceiling["tuple_reason"] = error.reason
        ceiling["tuple_row_id"] = None
        ceiling["tuple_evidence_tier"] = None
    return dict(ceiling, scope="LEDGER_CEILING_AS_COMMITTED",
               note=("status is the bound row's own ceiling; tuple_status is what the ledger admits "
                     "for the tuple through any row. They differ whenever an evidence row is keyed to "
                     "a declared tuple, and neither is a normative admission."))


__all__ = ["ROW_ID", "SUPPORTED_ROW_TYPES", "ZARC_NAMESPACE_INDEX", "ZARC_NAMESPACE_URI",
           "REGISTERED_NAMESPACES", "RESERVED_NAMESPACE", "RESERVED_NAMESPACE_DECLARATION",
           "CHUNK_HEADER_BYTES", "CHUNK_TAGS", "CHUNK_TYPES",
           "DEFAULT_MAXIMUM_CHUNK", "STRUCT_SPECS", "DATA_VALUE_FIELDS", "OpcuaRefusal", "Cursor",
           "register_namespace", "namespace_registration", "require_registered_namespace", "encode_struct",
           "decode_struct",
           "encode_data_value", "decode_data_value", "chunk_header", "parse_chunk_header",
           "split_message", "encode_chunks", "decode_chunks", "request_header", "read_request",
           "read_response", "browse_request", "browse_response", "encode_zarc_sample",
           "decode_zarc_sample", "ledger_row", "row_authority", "unit_factor", "selector_node_id",
           "data_type_id", "project_row_sample", "project_row_read_exchange", "ledger_ceiling"]
