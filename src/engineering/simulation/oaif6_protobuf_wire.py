# SPDX-License-Identifier: Apache-2.0
"""ZARC Edition 6 protobuf wire-format codec: base-128 varints, tags and schema messages.

What this module **is**: a from-scratch implementation of the Protocol Buffers *wire format*
(base-128 varint, zigzag signed integers, fixed 32/64-bit little-endian scalars, length-delimited
fields, and the ``tag = (field_number << 3) | wire_type`` framing) plus a schema-driven message
encoder and decoder. Python standard library only.

What the schema **is not**: the field tables here are Python data structures built by
:func:`schema_from_table`, not ``.proto`` declarations. There is no ``protoc`` in this environment and
this module vendors no ``.proto`` file and no generated descriptor, so the "schema" is a hand-written
``(name, number, kind, repeated, packed, nested)`` table -- the same information a compiler would have
consumed. That is stated rather than hidden because it bounds what a passing test can claim.

Honest boundary. ZARC writes this encoder and ZARC reads it back. Nothing here has been validated
against a real protobuf implementation, a ``protoc``-generated message, an MQTT broker or a Sparkplug
host. The honest tier is SYNTHETIC_EXCHANGE: an in-process round-trip against its own reader. Per
``LANGUAGE.md:46`` a mapping row's acceptance confers no native protocol support, and per
``README.md:19`` serialization and transport need separate evidence; only serialization is exercised.

Refusal law. Malformed, truncated, out-of-range or reserved input raises :class:`WireRefusal`, which
carries a machine-readable ``token``. No ``struct.error``, ``UnicodeDecodeError`` or ``IndexError`` is
allowed to escape the codec.

Edition 6 keying: the tuple :func:`edition6_protobuf_exchange` binds is resolved against the pinned
mapping register at call time -- :func:`register_mapping_row` reads
``engineering.integration.oaif.edition6_interop_ledger.catalogue_rows()`` and refuses
``MAPPING_ROW_ABSENT`` when the catalogue declares no row for it. The selector, member, datatype and
unit are read out of that resolved row; no tuple table is kept here, and a row handed in by a caller is
no longer accepted as authority for itself.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field as dataclass_field

#: Highest field number Edition 6 admits (LANGUAGE.md:48: 1 through 536870911).
MAX_FIELD_NUMBER = (1 << 29) - 1
#: The reserved field-number range LANGUAGE.md:48 names for protocol-buffer internals.
RESERVED_FIELD_RANGE = (19000, 19999)
#: A varint is capped at ten octets because it must fit an unsigned 64-bit value.
MAX_VARINT_OCTETS = 10
#: Bound on any length-delimited value or message buffer, so a corrupt header cannot claim RAM.
MAX_LENGTH_DELIMITED = 64 * 1024 * 1024
#: How deep a ZARC field table may nest a message inside a message. A leaf is depth 0, so a schema whose
#: deepest child chain has this many levels is the last one admitted. The upstream format bounds nesting
#: only by what a parser can hold; here the bound is what makes ``SCHEMA_SELF_REFERENCE``'s promise of a
#: finite nesting depth a measured property instead of a hope.
MAX_SCHEMA_DEPTH = 8

WIRE_VARINT = 0
WIRE_FIXED64 = 1
WIRE_LENGTH_DELIMITED = 2
WIRE_START_GROUP = 3
WIRE_END_GROUP = 4
WIRE_FIXED32 = 5
#: The only wire types this codec frames. Groups (3/4) and the unassigned (6/7) are absent by design.
DECLARABLE_WIRES = (WIRE_VARINT, WIRE_FIXED64, WIRE_LENGTH_DELIMITED, WIRE_FIXED32)

#: scalar kind -> (declared wire type, packable as a repeated blob)
KIND_WIRES = {
    "int32": (WIRE_VARINT, True), "int64": (WIRE_VARINT, True),
    "uint32": (WIRE_VARINT, True), "uint64": (WIRE_VARINT, True),
    "sint32": (WIRE_VARINT, True), "sint64": (WIRE_VARINT, True),
    "bool": (WIRE_VARINT, True), "enum": (WIRE_VARINT, True),
    "fixed32": (WIRE_FIXED32, True), "sfixed32": (WIRE_FIXED32, True), "float": (WIRE_FIXED32, True),
    "fixed64": (WIRE_FIXED64, True), "sfixed64": (WIRE_FIXED64, True), "double": (WIRE_FIXED64, True),
    "string": (WIRE_LENGTH_DELIMITED, False), "bytes": (WIRE_LENGTH_DELIMITED, False),
    "message": (WIRE_LENGTH_DELIMITED, False),
}
SINT_WIDTHS = {"sint32": 32, "sint64": 64}
VARINT_WIDTHS = {"int32": 32, "uint32": 32, "int64": 64, "uint64": 64}
#: kind -> (wire type, struct format, octet count)
FIXED_SPECS = {"fixed32": (WIRE_FIXED32, "<I", 4), "sfixed32": (WIRE_FIXED32, "<i", 4),
               "float": (WIRE_FIXED32, "<f", 4), "fixed64": (WIRE_FIXED64, "<Q", 8),
               "sfixed64": (WIRE_FIXED64, "<q", 8), "double": (WIRE_FIXED64, "<d", 8)}


class WireRefusal(ValueError):
    """A refusal that names itself: ``token`` is stable, ``detail`` quotes the offending input."""

    def __init__(self, token, detail, expectation):
        self.token = token
        self.detail = detail
        self.expectation = expectation
        super().__init__(f"{token}: {detail} (expected {expectation})")


def require(condition, token, detail, expectation):
    if not condition:
        raise WireRefusal(token, detail, expectation)


# --------------------------------------------------------------------------- varint and zigzag


def encode_varint(value):
    """Base-128 little-endian varint for ``0 <= value < 2**64``."""
    require(type(value) is int, "VALUE_TYPE", f"encode_varint value is {type(value).__name__}",
            "an exact int, not a bool or float")
    require(0 <= value < (1 << 64), "VALUE_RANGE", f"varint value {value} is outside 0..2**64-1",
            "an unsigned 64-bit integer")
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def decode_varint(buffer, offset):
    """``(value, next_offset)``. Refuses truncation, over-long, over-wide and padded spellings."""
    require(type(buffer) is bytes, "INPUT_TYPE",
            f"decode_varint buffer is {type(buffer).__name__}", "bytes")
    require(type(offset) is int and 0 <= offset <= len(buffer), "INPUT_TYPE",
            f"decode_varint offset is {offset!r} against a {len(buffer)}-octet buffer",
            "an in-bounds int offset")
    result = shift = 0
    index = offset
    while True:
        require(index - offset < MAX_VARINT_OCTETS, "VARINT_OVERFLOW",
                f"the varint at offset {offset} runs past {MAX_VARINT_OCTETS} octets",
                "at most ten base-128 groups for a 64-bit value")
        require(index < len(buffer), "VARINT_TRUNCATED",
                f"the varint at offset {offset} ends on a continuation bit at offset {index}",
                "a final octet without the 0x80 continuation bit")
        octet = buffer[index]
        result |= (octet & 0x7F) << shift
        index += 1
        shift += 7
        if not octet & 0x80:
            break
    require(result < (1 << 64), "VARINT_WIDTH_OVERFLOW",
            f"the varint at offset {offset} decodes to {result}, wider than 64 bits",
            "a value below 2**64")
    require(index - offset == 1 or buffer[index - 1], "VARINT_NON_CANONICAL",
            f"the varint at offset {offset} spends {index - offset} octets on the value {result}",
            "the shortest base-128 spelling: a multi-octet varint never ends in a zero group")
    return result, index


def encode_zigzag(value, width):
    """Zigzag map, so a small-magnitude negative stays short: ``-1 -> 1``, ``1 -> 2``."""
    require(type(value) is int, "VALUE_TYPE", f"encode_zigzag value is {type(value).__name__}",
            "an exact int")
    require(width in (32, 64), "ZIGZAG_WIDTH", f"zigzag width {width!r}", "a 32 or 64 int width")
    limit = 1 << (width - 1)
    require(-limit <= value < limit, "ZIGZAG_RANGE",
            f"sint{width} value {value} is outside {-limit}..{limit - 1}",
            "a value that fits the signed width")
    return (value << 1) ^ (value >> (width - 1)) if value < 0 else value << 1


def decode_zigzag(raw, width):
    require(type(raw) is int, "VALUE_TYPE", f"decode_zigzag raw is {type(raw).__name__}", "an exact int")
    require(width in (32, 64), "ZIGZAG_WIDTH", f"zigzag width {width!r}", "a 32 or 64 int width")
    require(0 <= raw < (1 << width), "ZIGZAG_RANGE", f"encoded zigzag value {raw} does not fit {width} bits",
            f"an unsigned integer below 2**{width}")
    return (raw >> 1) ^ -(raw & 1)


def encode_tag(number, wire):
    """``(field_number << 3) | wire_type`` written as a varint."""
    validate_field_number(number)
    require(wire in DECLARABLE_WIRES, "WIRE_TYPE_UNASSIGNED",
            f"the tag for field {number} asks for wire type {wire}",
            "wire type 0, 1, 2 or 5; groups and the unassigned types are not encodable")
    return encode_varint((number << 3) | wire)


def decode_tag(buffer, offset):
    """``(field_number, wire_type, next_offset)``; groups and unassigned types refuse here."""
    raw, cursor = decode_varint(buffer, offset)
    number, wire = raw >> 3, raw & 0x07
    require(number != 0, "FIELD_NUMBER_ZERO", f"a tag at offset {offset} with field number 0",
            "a field number of at least 1 (LANGUAGE.md:48)")
    if wire in (WIRE_START_GROUP, WIRE_END_GROUP):
        raise WireRefusal("GROUP_WIRE_TYPE_UNSUPPORTED",
                          f"field {number} at offset {offset} uses wire type {wire}, which is a group",
                          "no groups: this Edition 6 profile frames message fields with 0, 1, 2 or 5")
    require(wire in DECLARABLE_WIRES, "WIRE_TYPE_UNASSIGNED",
            f"field {number} at offset {offset} uses the unassigned wire type {wire}",
            "wire type 0, 1, 2 or 5")
    validate_field_number(number)
    return number, wire, cursor


def validate_field_number(number):
    """Edition 6 field-number law: 1..536870911, never 0, never 19000..19999."""
    require(type(number) is int, "FIELD_NUMBER_TYPE", f"field number is {type(number).__name__}",
            "an exact int")
    require(number != 0, "FIELD_NUMBER_ZERO", "field number 0",
            "a field number of at least 1 (LANGUAGE.md:48)")
    require(number > 0, "FIELD_NUMBER_NEGATIVE", f"field number {number}", "a positive field number")
    require(number <= MAX_FIELD_NUMBER, "FIELD_NUMBER_MAX",
            f"field number {number} exceeds {MAX_FIELD_NUMBER}", f"1..{MAX_FIELD_NUMBER}")
    lo, hi = RESERVED_FIELD_RANGE
    require(not lo <= number <= hi, "FIELD_NUMBER_RESERVED",
            f"field number {number} is inside the reserved range {lo}..{hi}",
            f"a field number outside {lo}..{hi}")
    return number


# --------------------------------------------------------------------------- schema tables


@dataclass(frozen=True)
class Field:
    """One wire field: name, number, scalar kind and the repeated/packed/nested options."""

    name: str
    number: int
    kind: str
    repeated: bool = False
    packed: bool = False
    schema: "MessageSchema | None" = None

    @property
    def wire(self):
        return KIND_WIRES[self.kind][0]


def schema_depth(schema, limit=None):
    """How many message levels sit below ``schema``: a leaf measures 0.

    Wave C added this measurement because ``SCHEMA_SELF_REFERENCE`` promised "a finite nesting depth"
    while deciding only whether a schema nests its *own name*. Two things bound the walk: it stops
    descending once the path reaches ``limit`` (default :data:`MAX_SCHEMA_DEPTH`), and it carries the
    identities on the current path, so a graph that never terminates -- reachable only by writing a
    dataclass field past :class:`MessageSchema`'s frozen guard -- refuses on this law instead of
    recursing until the interpreter does.
    """
    cap = MAX_SCHEMA_DEPTH if limit is None else limit

    def walk(node, seen):
        require(id(node) not in seen, "SCHEMA_NESTING_DEPTH",
                f"the message nesting under {node.name!r} does not terminate",
                f"a nesting depth of at most {cap}")
        deepest = 0
        for child_field in node.fields:
            if child_field.kind != "message" or not isinstance(child_field.schema, MessageSchema):
                continue
            if len(seen) + 1 > cap:
                return cap + 1
            deepest = max(deepest, walk(child_field.schema, seen | {id(node)}) + 1)
        return deepest

    return walk(schema, frozenset())


@dataclass(frozen=True)
class MessageSchema:
    """A message shape held as a Python field table. No ``.proto``, no descriptor, no compiler."""

    name: str
    fields: tuple = dataclass_field(default_factory=tuple)

    def __post_init__(self):
        require(type(self.name) is str and self.name != "", "SCHEMA_NAME",
                f"message name {self.name!r}", "a non-empty str message name")
        require(type(self.fields) is tuple and self.fields, "SCHEMA_FIELDS",
                f"fields are {type(self.fields).__name__} with "
                f"{len(self.fields) if type(self.fields) is tuple else 0} entries",
                "a non-empty tuple of Field")
        names, numbers = set(), set()
        for item in self.fields:
            require(type(item) is Field, "SCHEMA_FIELD_TYPE",
                    f"a schema entry of type {type(item).__name__}", "a Field instance")
            require(type(item.name) is str and item.name and item.name not in names, "SCHEMA_NAME_DUPLICATE",
                    f"field name {item.name!r} appears twice in {self.name}", "each field name once")
            require(item.kind in KIND_WIRES, "SCHEMA_KIND_UNKNOWN",
                    f"field {item.name!r} has kind {item.kind!r}", f"one of {sorted(KIND_WIRES)}")
            require(item.number not in numbers, "SCHEMA_NUMBER_DUPLICATE",
                    f"field number {item.number} appears twice in {self.name}", "each field number once")
            names.add(item.name)
            numbers.add(item.number)
            validate_field_number(item.number)
            if item.kind == "message":
                require(isinstance(item.schema, MessageSchema), "SCHEMA_NESTED_MISSING",
                        f"field {item.name!r} is kind message but carries schema {item.schema!r}",
                        "a nested MessageSchema")
                require(item.schema.name != self.name, "SCHEMA_SELF_REFERENCE",
                        f"field {item.name!r} nests {self.name} inside itself",
                        "a nested schema that is not the schema being built")
                depth = schema_depth(item.schema)
                require(depth + 1 <= MAX_SCHEMA_DEPTH, "SCHEMA_NESTING_DEPTH",
                        f"field {item.name!r} nests {self.name!r} to depth {depth + 1}, past the "
                        f"{MAX_SCHEMA_DEPTH} levels this profile admits",
                        f"a nesting depth of at most {MAX_SCHEMA_DEPTH}")
            else:
                require(item.schema is None, "SCHEMA_NESTED_UNEXPECTED",
                        f"scalar field {item.name!r} of kind {item.kind!r} carries a nested schema",
                        "no schema on a scalar field")
            require(not item.packed or (item.repeated and KIND_WIRES[item.kind][1]), "PACKED_NOT_ALLOWED",
                    f"field {item.name!r} asks for packed encoding with repeated={item.repeated} "
                    f"kind={item.kind!r}", "packed only on a repeated varint or fixed scalar")

    @property
    def lookup(self):
        return {item.number: item for item in self.fields}

    def field(self, name):
        for item in self.fields:
            if item.name == name:
                return item
        raise WireRefusal("SCHEMA_FIELD_ABSENT", f"{self.name} declares no field {name!r}",
                          f"one of {sorted(item.name for item in self.fields)}")


def schema_from_table(name, table):
    """Build a :class:`MessageSchema` from a Python field table.

    Each row is ``(field_name, field_number, scalar_kind)`` optionally followed by a mapping of
    ``{"repeated": bool, "packed": bool, "message": MessageSchema}``. This is the only way to describe a
    message here: the repository has no ``.proto`` compiler, so the table *is* the schema.
    """
    require(type(table) in (tuple, list), "SCHEMA_TABLE_TYPE", f"schema table is {type(table).__name__}",
            "a sequence of field rows")
    fields = []
    for row in table:
        require(type(row) in (tuple, list) and 3 <= len(row) <= 4, "SCHEMA_TABLE_ROW",
                f"schema row {row!r}", "a (name, number, kind[, options]) row")
        options = dict(row[3]) if len(row) == 4 else {}
        require(set(options) <= {"repeated", "packed", "message"}, "SCHEMA_TABLE_OPTION",
                f"schema row options {sorted(options)}", "only repeated, packed and message")
        nested = options.get("message")
        require(nested is None or isinstance(nested, MessageSchema), "SCHEMA_NESTED_TYPE",
                f"the nested schema option is {type(nested).__name__}", "a MessageSchema or absent")
        fields.append(Field(row[0], row[1], row[2], repeated=bool(options.get("repeated", False)),
                            packed=bool(options.get("packed", False)), schema=nested))
    return MessageSchema(name, tuple(fields))


# --------------------------------------------------------------------------- scalar bodies


def encode_body(kind, value, nested=None):
    """The value octets for one field item, without its tag."""
    if kind in SINT_WIDTHS:
        return encode_varint(encode_zigzag(value, SINT_WIDTHS[kind]))
    if kind == "bool":
        require(type(value) is bool, "BOOL_VALUE_TYPE", f"bool field value is {type(value).__name__}",
                "a Python bool")
        return bytes([int(value)])
    if kind in ("string", "bytes"):
        if kind == "string":
            require(type(value) is str, "STRING_VALUE_TYPE",
                    f"string field value is {type(value).__name__}", "a str")
            value = value.encode("utf-8")
        else:
            require(type(value) is bytes, "BYTES_VALUE_TYPE",
                    f"bytes field value is {type(value).__name__}", "a bytes")
        require(len(value) <= MAX_LENGTH_DELIMITED, "LENGTH_TOO_LARGE",
                f"a length-delimited value of {len(value)} octets exceeds {MAX_LENGTH_DELIMITED}",
                f"at most {MAX_LENGTH_DELIMITED} octets")
        return value
    if kind == "message":
        if isinstance(value, DecodedMessage):
            # A nested decode result carries its own retained unknown fields; write them back too.
            return encode_message(nested, value.values, unknown=value.unknown)
        require(type(value) is dict, "MESSAGE_VALUE_TYPE",
                f"nested message value is {type(value).__name__}", "a dict of field name to value")
        return encode_message(nested, value)
    if kind in FIXED_SPECS:
        fmt = FIXED_SPECS[kind][1]
        if fmt in ("<f", "<d"):
            require(type(value) in (int, float) and type(value) is not bool, "FLOAT_VALUE_TYPE",
                    f"{kind} field value is {type(value).__name__}", "an int or float")
            require(value == value and value not in (float("inf"), float("-inf")), "FLOAT_NON_FINITE",
                    f"{kind} field carries the non-finite value {value!r}",
                    "a finite float or double (a ZARC profile limit, not an upstream wire rule)")
        try:
            return struct.pack(fmt, value)
        except (struct.error, OverflowError, TypeError) as error:
            raise WireRefusal("FIXED_VALUE_RANGE", f"{kind} value {value!r} does not fit {fmt}: {error}",
                              f"a value representable in the {kind} width") from error
    require(type(value) is int, "VALUE_TYPE", f"{kind} field value is {type(value).__name__}",
            "an exact int")
    if kind in ("int32", "int64"):
        limit = 1 << (VARINT_WIDTHS[kind] - 1)
        require(-limit <= value < limit, "VALUE_RANGE",
                f"{kind} value {value} is outside {-limit}..{limit - 1}", "a value within the signed width")
        # A negative signed integer travels as its 64-bit two's complement, which is what a varint is.
        return encode_varint(value & ((1 << 64) - 1))
    require(kind in ("uint32", "uint64", "enum"), "SCHEMA_KIND_UNKNOWN", f"unknown varint kind {kind!r}",
            "int32, int64, uint32, uint64 or enum")
    width = 32 if kind in ("uint32", "enum") else 64
    require(0 <= value < (1 << width), "VALUE_RANGE",
            f"{kind} value {value} is outside 0..{(1 << width) - 1}", "a value within the unsigned width")
    return encode_varint(value)


def decode_varint_scalar(kind, raw):
    """Interpret a decoded varint under the field's declared width, refusing an over-wide body."""
    if kind in SINT_WIDTHS:
        return decode_zigzag(raw, SINT_WIDTHS[kind])
    if kind == "bool":
        require(raw in (0, 1), "BOOL_VALUE_OUT_OF_RANGE", f"a bool field carries the varint {raw}", "0 or 1")
        return bool(raw)
    if kind in ("int32", "int64"):
        signed = raw - (1 << 64) if raw >= (1 << 63) else raw
        limit = 1 << (VARINT_WIDTHS[kind] - 1)
        require(-limit <= signed < limit, "VALUE_RANGE",
                f"an {kind} field carries the varint {raw}, which is outside "
                f"{-limit}..{limit - 1}", "a value within the signed width")
        return signed
    # ``encode_body`` caps an ``enum`` at 32 bits, so the decode side must read the same width: a value
    # this codec can parse but cannot re-emit would break the decode/re-encode losslessness the module
    # promises, and ``VARINT_WIDTHS`` describes the signed/unsigned int kinds only.
    width = 32 if kind == "enum" else VARINT_WIDTHS.get(kind, 64)
    require(raw < (1 << width), "VALUE_RANGE",
            f"a {kind} field carries the varint {raw}, wider than {width} bits",
            f"a value below 2**{width}")
    return raw


def decode_fixed_scalar(kind, body):
    _, fmt, size = FIXED_SPECS[kind]
    require(len(body) == size, "FIXED_WIDTH",
            f"a {kind} field spans {len(body)} octets", f"exactly {size} octets")
    try:
        value, = struct.unpack_from(fmt, body)
    except struct.error as error:
        raise WireRefusal("FIXED_WIDTH", f"cannot unpack {fmt} from {len(body)} octets: {error}",
                          "exactly the octets the declared width needs") from error
    if fmt in ("<f", "<d"):
        require(value == value and value not in (float("inf"), float("-inf")), "FLOAT_NON_FINITE",
                f"a {kind} field carries the non-finite value {value!r}",
                "a finite float or double (a ZARC profile limit, not an upstream wire rule)")
    return value


def decode_length_scalar(kind, body, nested=None):
    if kind == "bytes":
        return body
    if kind == "string":
        try:
            return body.decode("utf-8", errors="strict")
        except UnicodeError as error:
            raise WireRefusal("STRING_UTF8_INVALID",
                              f"a string field holds {len(body)} octets that are not UTF-8: {error}",
                              "UTF-8 encoded text") from error
    require(kind == "message", "SCHEMA_KIND_UNKNOWN", f"length-delimited kind {kind!r}",
            "string, bytes or message")
    return decode_message(nested, body)


def read_length(buffer, cursor):
    """Length-delimited header: the declared length and where its data starts."""
    length, data_start = decode_varint(buffer, cursor)
    require(length <= MAX_LENGTH_DELIMITED, "LENGTH_TOO_LARGE",
            f"a field at offset {cursor} declares {length} octets, past the {MAX_LENGTH_DELIMITED} bound",
            f"a declared length of at most {MAX_LENGTH_DELIMITED}")
    require(data_start + length <= len(buffer), "LENGTH_EXCEEDS_BUFFER",
            f"the field at offset {cursor} declares {length} octets but only "
            f"{len(buffer) - data_start} remain", "a declared length that fits the remaining buffer")
    return length, data_start


def packed_span(buffer, cursor, wire, bound=None):
    """The octets one non-length-delimited element occupies, checked against ``bound`` or the buffer.

    The varint limb is a restatement of :func:`decode_varint` and the fixed limb of the widths in
    :data:`FIXED_SPECS`; callers of :func:`decode_message` may also supply their own extent, in which case
    the element guards are where the two derivations have to agree.
    """
    limit = len(buffer) if bound is None else bound
    if wire == WIRE_VARINT:
        _, end = decode_varint(buffer, cursor)
        return end - cursor
    size = 4 if wire == WIRE_FIXED32 else 8
    require(cursor + size <= limit, "TRUNCATED_FIXED",
            f"a fixed element at offset {cursor} needs {size} octets but the field ends at {limit}",
            "a complete fixed-width element")
    return size


# --------------------------------------------------------------------------- message codec


@dataclass(frozen=True)
class UnknownField:
    """One field the schema did not name, kept verbatim so a decode/encode loses nothing silently."""

    number: int
    wire: int
    raw: bytes

    def encode(self):
        return encode_tag(self.number, self.wire) + self.raw


@dataclass(frozen=True)
class DecodedMessage:
    """Schema-decoded values, the retained unknown fields, and how much buffer was consumed."""

    schema_name: str
    values: dict
    unknown: tuple = ()
    consumed: int = 0

    def as_dict(self):
        return {"schema": self.schema_name, "values": dict(self.values),
                "unknown": [{"number": item.number, "wire": item.wire, "raw_hex": item.raw.hex()}
                            for item in self.unknown]}


def encode_message(schema, values, *, unknown=()):
    """Encode ``values`` against ``schema`` in declaration order, then any retained unknown fields.

    Field order is deterministic (declaration order, then the decode order of the unknown fields). The
    upstream format does not promise an order; this profile pins one so a byte vector is testable.
    """
    require(isinstance(schema, MessageSchema), "SCHEMA_TYPE",
            f"encode_message schema is {type(schema).__name__}", "a MessageSchema")
    require(type(values) is dict, "MESSAGE_VALUE_TYPE", f"encode_message values are {type(values).__name__}",
            "a dict of field name to value")
    declared = {item.name for item in schema.fields}
    extra = sorted(set(values) - declared)
    require(not extra, "MESSAGE_FIELD_UNDECLARED",
            f"{schema.name} values name {extra}, which the schema does not declare", f"only {sorted(declared)}")
    require(type(unknown) is tuple and all(type(item) is UnknownField for item in unknown), "UNKNOWN_TYPE",
            f"unknown fields are {type(unknown).__name__}", "a tuple of UnknownField")
    out = bytearray()
    for item in schema.fields:
        if item.name not in values:
            continue
        value = values[item.name]
        if item.repeated:
            require(type(value) in (tuple, list) and value, "REPEATED_VALUE_TYPE",
                    f"repeated field {item.name!r} holds {type(value).__name__} with "
                    f"{len(value) if type(value) in (tuple, list) else 0} items",
                    "a non-empty sequence of values")
            bodies = [encode_body(item.kind, entry, item.schema) for entry in value]
            if item.wire == WIRE_LENGTH_DELIMITED:
                bodies = [encode_varint(len(body)) + body for body in bodies]
            if item.packed:
                blob = b"".join(bodies)
                out += encode_tag(item.number, WIRE_LENGTH_DELIMITED)
                out += encode_varint(len(blob)) + blob
            else:
                for body in bodies:
                    out += encode_tag(item.number, item.wire) + body
            continue
        require(type(value) not in (tuple, list), "REPEATED_VALUE_TYPE",
                f"field {item.name!r} is singular but holds a sequence",
                "a scalar value for a singular field")
        body = encode_body(item.kind, value, item.schema)
        if item.wire == WIRE_LENGTH_DELIMITED:
            # A length-delimited field is its own length as a varint, then its octets.
            body = encode_varint(len(body)) + body
        out += encode_tag(item.number, item.wire) + body
    for item in unknown:
        out += item.encode()
    return bytes(out)


def reencode_message(schema, decoded):
    """Lossless re-encode of a decode result: unknown fields go back byte-for-byte.

    This is the codec's default posture: a :class:`DecodedMessage` can always be written back without
    losing the fields its schema did not name. Losing them is only possible on request, in
    :func:`encode_dropping_unknown`.
    """
    require(isinstance(decoded, DecodedMessage), "DECODED_TYPE",
            f"reencode_message got {type(decoded).__name__}", "a DecodedMessage")
    return encode_message(schema, decoded.values, unknown=decoded.unknown)


def encode_dropping_unknown(schema, decoded, *, acknowledge_unknown_loss=False):
    """Re-encode while discarding fields the schema does not declare -- only if said out loud."""
    require(isinstance(decoded, DecodedMessage), "DECODED_TYPE",
            f"encode_dropping_unknown got {type(decoded).__name__}", "a DecodedMessage")
    if decoded.unknown:
        require(acknowledge_unknown_loss, "UNKNOWN_FIELDS_DROPPED",
                f"{schema.name} parsed {len(decoded.unknown)} field(s) it does not declare "
                f"({[item.number for item in decoded.unknown]}) and the caller offered no acknowledgement",
                "acknowledge_unknown_loss=True, or reencode_message for the lossless path")
    return encode_message(schema, decoded.values)


def decode_message(schema, buffer, *, bound=None):
    """Parse ``buffer`` against ``schema``; unnamed fields are retained, never discarded.

    ``bound`` is the bounded, forward-compatible limb of this decoder: an octet offset the *caller*
    claims about its own frame -- a length-delimited outer field, a transport record, a stream the sender
    may have cut -- inside of which the caller wants complete fields only. It is never derived from
    :func:`decode_varint`, which is exactly why the scan stops there and why an element whose octets
    disagree with the claim refuses instead of being read as far as the buffer happens to reach. Without
    ``bound`` the extent of a non-length-delimited element has a single source, :func:`packed_span`, and
    the element helper's own re-read is the second source the guards compare; a cut element then lands on
    ``FIELD_LENGTH_MISMATCH`` (varint) or ``FIXED_WIDTH`` (fixed) with the caller's number in the detail.
    """
    require(isinstance(schema, MessageSchema), "SCHEMA_TYPE",
            f"decode_message schema is {type(schema).__name__}", "a MessageSchema")
    require(type(buffer) is bytes, "INPUT_TYPE", f"decode_message buffer is {type(buffer).__name__}", "bytes")
    require(len(buffer) <= MAX_LENGTH_DELIMITED, "LENGTH_TOO_LARGE",
            f"a message buffer of {len(buffer)} octets exceeds {MAX_LENGTH_DELIMITED}", "a bounded buffer")
    require(bound is None or (type(bound) is int and 0 <= bound <= len(buffer)), "INPUT_TYPE",
            f"decode_message bound {bound!r} against a {len(buffer)}-octet buffer",
            "None, or an int offset no further than the buffer ends")
    values, unknown = {}, []
    cursor = 0
    stop = len(buffer) if bound is None else bound
    while cursor < stop:
        start = cursor
        number, wire, cursor = decode_tag(buffer, cursor)
        length = None
        value_start = cursor
        if wire == WIRE_LENGTH_DELIMITED:
            length, cursor = read_length(buffer, cursor)
            end = cursor + length
        else:
            end = cursor + packed_span(buffer, cursor, wire)
        item = schema.lookup.get(number)
        if bound is not None and end > bound:
            if item is not None and wire != WIRE_LENGTH_DELIMITED:
                # The caller's frame ends this element, not packed_span: what the octets themselves spell
                # is read again inside _decode_element, and the two answers must agree.
                end = bound
            else:
                label = item.name if item is not None else f"field {number}"
                raise WireRefusal(
                    "FIELD_CROSSES_BOUND",
                    f"{schema.name}.{label!r} at offset {start} runs to {end}, past the bound {bound} "
                    f"the caller claimed for its frame",
                    "a field that ends inside the caller's bound, so nothing is half-read")
        if item is None:
            # The retained slice starts at the length header, so re-emitting it is byte-identical -- but
            # only if the framing agrees with the varint it is slicing, which is the one thing here that
            # has no second reader without this check.
            if wire == WIRE_VARINT:
                _, span_end = decode_varint(buffer, cursor)
                require(span_end == end, "FIELD_LENGTH_MISMATCH",
                        f"the retained extent of field {number} at offset {start} ends at {span_end} "
                        f"while the framing derived from packed_span runs to {end}",
                        "exactly one varint per varint-wire field")
            unknown.append(UnknownField(number, wire, buffer[value_start:end]))
            cursor = end
            continue
        require(wire == item.wire or (item.repeated and item.packed and wire == WIRE_LENGTH_DELIMITED),
                "WIRE_TYPE_MISMATCH",
                f"{schema.name}.{item.name} declares wire type {item.wire} but the stream carries {wire} "
                f"at offset {start}", "the declared wire type for that field")
        if item.repeated:
            collected = values.setdefault(item.name, [])
            if item.packed and wire == WIRE_LENGTH_DELIMITED:
                require(length > 0, "PACKED_EMPTY",
                        f"a packed field {item.name!r} at offset {start} declares zero length",
                        "a non-empty packed blob")
                inner = cursor
                while inner < end:
                    if item.wire == WIRE_VARINT:
                        raw, after = decode_varint(buffer, inner)
                        require(after <= end, "PACKED_TRUNCATED",
                                f"a packed {item.kind} element at offset {inner} runs past its blob",
                                "elements fully inside the packed length")
                        collected.append(decode_varint_scalar(item.kind, raw))
                        inner = after
                        continue
                    size = FIXED_SPECS[item.kind][2]
                    require(inner + size <= end, "PACKED_TRUNCATED",
                            f"a packed {item.kind} element at offset {inner} needs {size} octets "
                            f"but the blob ends at {end}", "elements fully inside the packed length")
                    collected.append(decode_fixed_scalar(item.kind, buffer[inner:inner + size]))
                    inner += size
            else:
                body = buffer[cursor:end]
                collected.append(_decode_element(item, buffer, cursor, end, body))
            cursor = end
            continue
        values[item.name] = _decode_element(item, buffer, cursor, end, buffer[cursor:end])
        cursor = end
    return DecodedMessage(schema.name, {k: (tuple(v) if isinstance(v, list) else v)
                                        for k, v in values.items()}, tuple(unknown), cursor)


def _decode_element(item, buffer, cursor, end, body):
    """One occurrence of one declared field, dispatched on its observed wire type.

    ``end`` and ``body`` arrive from the caller, so both guards below compare two readers whenever the
    caller is :func:`decode_message` with a ``bound`` (the extent is the caller's claim) and on any direct
    call (the extent is whatever the caller counted). Through the unbounded path the two readers coincide
    by construction, because :func:`packed_span` derives the extent from this same :func:`decode_varint`
    and the fixed width from the same table; that identity is what
    ``test_packed_span_agrees_with_decode_varint_and_the_fixed_table_widths`` pins, so an edit to
    ``packed_span`` meets a red test rather than a codec that silently frames fields differently from the
    values it returns. The guards stay because a helper's contract is with its caller, not with one caller.
    """
    if item.kind in FIXED_SPECS:
        return decode_fixed_scalar(item.kind, body)
    if item.wire == WIRE_LENGTH_DELIMITED:
        return decode_length_scalar(item.kind, body, item.schema)
    raw, after = decode_varint(buffer, cursor)
    require(after == end, "FIELD_LENGTH_MISMATCH",
            f"a varint for {item.name!r} ends at {after} inside a field that runs to {end}",
            "exactly one varint per varint-wire field")
    return decode_varint_scalar(item.kind, raw)


# --------------------------------------------------------------------------- Edition 6 binding


#: The Edition 6 catalogue target whose tuple this codec binds, spelled as the register spells it.
REGISTER_TARGET = "Protobuf"


def register_mapping_row(target, edition, selector):
    """The pinned Edition 6 mapping row for one ``(target, edition, selector)`` tuple, or a refusal.

    This replaces the private read this module kept until wave D: ``ledger_protobuf_row`` filtered the
    ledger *document* for a hand-copied row id, and the entrypoint below then encoded whatever mapping
    its caller handed it, so the tuple travelling on the wire was the caller's assertion. The register
    is the only source now: the row's ``selector``, ``member``, ``datatype`` and ``unit`` are read out of
    the digest-pinned Edition 6 catalogue, a tuple the catalogue does not declare refuses with
    ``MAPPING_ROW_ABSENT`` before an octet is written, and a row whose mandatory and lost obligations
    intersect refuses with the ledger's own ``MANDATORY_LOSS`` rather than being encoded as if admitted.
    """
    from engineering.integration.oaif import edition6_interop_ledger as ledger

    for name, part in (("target", target), ("edition", edition), ("selector", selector)):
        require(type(part) is str and part != "", "MAPPING_TUPLE_TYPE",
                f"the mapping {name} is {type(part).__name__} {part!r}; a row is resolved from a tuple of "
                f"strings, never from a pre-supplied row", "a non-empty str")
    try:
        rows = ledger.catalogue_rows()
    except ledger.InteropRefusal as error:
        raise WireRefusal("MAPPING_REGISTER_UNREADABLE",
                          f"the pinned Edition 6 catalogue cannot be read, so no tuple can be resolved "
                          f"against it: {error}",
                          "the digest-pinned contract/edition6/mappings.json corpus") from error
    key = (target, edition, selector)
    row = rows.get(key)
    require(row is not None, "MAPPING_ROW_ABSENT",
            f"the pinned Edition 6 register declares no mapping row for {key}, so this codec will not "
            f"encode it", f"a (target, edition, selector) the Edition 6 catalogue declares")
    require((row.get("target"), row.get("edition"), row.get("selector")) == key, "MAPPING_ROW_DRIFT",
            f"the register row filed under {key} spells its own tuple "
            f"{(row.get('target'), row.get('edition'), row.get('selector'))!r}",
            "a row whose target, edition and selector are the tuple it is keyed by")
    try:
        ledger.assert_no_mandatory_loss(row, f"{key[0]} {key[1]} {key[2]}")
    except ledger.InteropRefusal as error:
        raise WireRefusal("MANDATORY_LOSS", str(error),
                          "a register row whose mandatory and loss sets do not intersect") from error
    return row


def protobuf_schema_for(row):
    """The field table the Edition 6 row describes: ``selector`` is the field number.

    ``E6I-31-PROTOBUF`` is ``member="field"``, ``selector="123"``, ``datatype="uint32"``, ``unit="1"``
    with ``permitted_loss: ["unit"]``. So the message is one ``uint32`` field whose *number* is the
    selector and whose *name* is the member, and the unit is deliberately not on the wire.
    """
    require(type(row) is dict, "LEDGER_ROW_TYPE", f"row is {type(row).__name__}", "a mapping row")
    for key in ("target", "edition", "selector", "member", "datatype", "unit"):
        require(key in row and type(row[key]) is str, "LEDGER_ROW_FIELDS", f"row lacks a str {key!r}",
                "a row naming target, edition, selector, member, datatype and unit")
    require(row["target"] == REGISTER_TARGET, "TARGET_MISMATCH", f"row target {row['target']!r}",
            "the Protobuf catalogue row")
    require(row["datatype"] in VARINT_WIDTHS, "DATATYPE_UNSUPPORTED",
            f"row datatype {row['datatype']!r}", "an integer datatype this row-binding spells")
    number = row["selector"]
    require(number.isdigit() and 1 <= int(number) <= MAX_FIELD_NUMBER, "SELECTOR_NOT_FIELD_NUMBER",
            f"selector {number!r} is not a decimal field number",
            f"a selector spelling a field number in 1..{MAX_FIELD_NUMBER}")
    lo, hi = RESERVED_FIELD_RANGE
    require(not lo <= int(number) <= hi, "FIELD_NUMBER_RESERVED",
            f"selector {number!r} lands in the reserved range {lo}..{hi}",
            f"1..{MAX_FIELD_NUMBER} minus {lo}..{hi}")
    return schema_from_table(f"{row['edition']}.{row['member']}",
                             [(row["member"], int(number), row["datatype"])])


def edition6_protobuf_exchange(target, edition, selector, value):
    """Resolve the tuple in the register, then value -> wire bytes -> parsed value and its loss.

    The caller hands a tuple, not a row: :func:`register_mapping_row` is what turns it into the Edition 6
    mapping this codec binds, and a tuple the register does not declare refuses with
    ``MAPPING_ROW_ABSENT`` here instead of producing bytes for a mapping nobody admitted.

    The unit is reported as *not* carried because the resolved row's own ``loss`` says so; this function
    does not pretend a faithful encode recovers it.
    """
    row = register_mapping_row(target, edition, selector)
    schema = protobuf_schema_for(row)
    member = schema.fields[0].name
    as_int_value = value
    require(type(as_int_value) is int, "VALUE_TYPE", f"exchange value is {type(as_int_value).__name__}",
            "an exact int matching the row's integer datatype")
    raw = encode_message(schema, {member: as_int_value})
    decoded = decode_message(schema, raw)
    loss = row.get("permitted_loss") or row.get("loss") or []
    return {"schema": "zarc.oaif6-protobuf-wire/1", "target": row["target"], "edition": row["edition"],
            "selector": row["selector"], "member": member, "datatype": row["datatype"],
            "wire_hex": raw.hex(), "wire_len": len(raw), "value": as_int_value,
            "reparsed": decoded.values[member], "round_trip": decoded.values[member] == as_int_value,
            "unknown_retained": len(decoded.unknown), "unit": row["unit"], "unit_on_wire": False,
            "declared_loss": list(loss), "meaning": row["meaning"],
            "mapping_source": "contract/edition6/mappings.json",
            "scope": "PROTOBUF_WIRE_CODEC_ZARC_PROFILE_NOT_PROTOC_VALIDATED",
            "acceptance": "NOT RUN", "transport": "NOT RUN"}
