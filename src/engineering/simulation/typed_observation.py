"""One read-only typed observation profile and generated host bindings."""
# SPDX-License-Identifier: Apache-2.0
import json
import re
from functools import lru_cache

from . import typed_cbor

MAX_WIRE = 512
U32 = 2**32 - 1
# Closed provenance vocabulary, strongest claim first. See
# simulation/vehicle/typed-observation.md for the admission rule of each token.
# A record must state one of these; absence is a refusal and never a default.
ORIGINS = ("runtime", "simulated", "fixture", "demo")
_ORIGIN_RULE = {"enum": list(ORIGINS), "minLength": min(len(t) for t in ORIGINS),
                "maxLength": max(len(t) for t in ORIGINS)}
# name, field number, protobuf type, JSON Schema constraints
FIELDS = (
    ("version", 1, "uint32", {"const": 1}),
    ("producer", 2, "string", {"minLength": 1, "maxLength": 32, "pattern": r"^[A-Za-z0-9_-]+(?![\s\S])"}),
    ("epoch", 3, "uint32", {"minimum": 1, "maximum": U32}),
    ("generation", 4, "uint32", {"minimum": 0, "maximum": U32}),
    ("tick", 5, "uint32", {"minimum": 0, "maximum": U32}),
    ("value", 6, "sint32", {"minimum": -2**31, "maximum": 2**31 - 1}),
    ("quality", 7, "uint32", {"enum": [0, 1, 2]}),
    ("origin", 8, "string", _ORIGIN_RULE),
)
LIMITS = typed_cbor.Limits(max_bytes=MAX_WIRE, max_items=len(FIELDS), max_depth=1, max_string=32)
_NAMES = frozenset(name for name, *_ in FIELDS)
_IDENTIFIER = re.compile(r"[A-Za-z0-9_-]+\Z")


class ObservationError(ValueError):
    """Malformed, unsupported or inadmissible observation."""


def json_schema():
    """Generate a fresh draft 2020-12 schema from the field table."""
    from copy import deepcopy
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object",
            "required": [name for name, *_ in FIELDS], "additionalProperties": False,
            "properties": {name: {"type": "string" if kind == "string" else "integer",
                                   **deepcopy(rules)} for name, _, kind, rules in FIELDS}}


def _validate_string(name, rules, value):
    """Enforce the generated schema's string constraints in the codec too.

    A hand-constructed record therefore cannot bypass the enum that the schema
    declares; the closed origin set is checked here and not only by JSON Schema.
    """
    if type(value) is not str or not rules["minLength"] <= len(value) <= rules["maxLength"]:
        raise ObservationError("PRODUCER" if name == "producer" else "STRING:" + name)
    if "enum" in rules:
        if value not in rules["enum"]:
            raise ObservationError("ORIGIN")
    elif not _IDENTIFIER.match(value):
        raise ObservationError("PRODUCER" if name == "producer" else "STRING:" + name)


def validate(record):
    if type(record) is not dict:
        raise ObservationError("RECORD_TYPE")
    if "origin" not in record:
        # Records serialized before the origin field existed are refused
        # explicitly. A missing origin is never defaulted to a live-looking
        # value, so an old fixture cannot be replayed as a current claim.
        raise ObservationError("ORIGIN_ABSENT")
    if set(record) != _NAMES:
        raise ObservationError("FIELDS")
    for name, _, kind, rules in FIELDS:
        value = record[name]
        if kind == "string":
            _validate_string(name, rules, value)
        elif type(value) is not int or ("const" in rules and value != rules["const"]) or (
            "enum" in rules and value not in rules["enum"]
        ) or not rules.get("minimum", 0) <= value <= rules.get("maximum", U32):
            raise ObservationError("VALUE:" + name)
    return dict(record)


def _wire(data):
    if type(data) is not bytes or not 0 < len(data) <= MAX_WIRE:
        raise ObservationError("WIRE_SIZE_OR_TYPE")


def _pairs(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ObservationError("DUPLICATE_FIELD")
        result[name] = value
    return result


def _flat_json(data):
    # Reject nested containers before invoking the JSON parser. Escaped quotes
    # cannot turn a literal brace into a structural token.
    depth = 0
    quoted = escaped = False
    for byte in data:
        if quoted:
            if escaped:
                escaped = False
            elif byte == 92:
                escaped = True
            elif byte == 34:
                quoted = False
        elif byte == 34:
            quoted = True
        elif byte in (123, 91):
            depth += 1
            if depth > 1 or byte == 91:
                raise ObservationError("DEPTH")
        elif byte in (125, 93):
            depth -= 1
            if depth < 0:
                raise ObservationError("DEPTH")


def protobuf_descriptor():
    from google.protobuf import descriptor_pb2
    file = descriptor_pb2.FileDescriptorProto(name="zarc_fixture_observation.proto", package="zarc.fixture", syntax="proto2")
    message = file.message_type.add(name="Observation")
    types = {"uint32": 13, "string": 9, "sint32": 17}
    for name, number, kind, _ in FIELDS:
        message.field.add(name=name, number=number, label=2, type=types[kind])
    return file


@lru_cache(maxsize=1)
def protobuf_class():
    from google.protobuf import descriptor_pool, message_factory
    pool = descriptor_pool.DescriptorPool()
    pool.Add(protobuf_descriptor())
    return message_factory.GetMessageClass(pool.FindMessageTypeByName("zarc.fixture.Observation"))


def _protobuf_shape(data):
    # Only the eight known scalar fields, in canonical order, no duplicates.
    # Before library parsing, reject unknown wire types, nested groups, long
    # strings, overlong varints and values outside the declared uint32 width.
    pos = 0
    for name, number, kind, _ in FIELDS:
        tag = (number << 3) | (2 if kind == "string" else 0)
        if pos >= len(data):
            # A payload that ends exactly where origin begins was serialized
            # before the origin field existed. Refuse it by name, not by shape.
            raise ObservationError("ORIGIN_ABSENT" if name == "origin" else "PROTO_TRUNCATED")
        if data[pos] != tag:
            raise ObservationError("PROTO_FIELD")
        pos += 1
        if kind == "string":
            if pos >= len(data) or not 1 <= data[pos] <= 32:
                raise ObservationError("PROTO_LENGTH")
            pos += 1 + data[pos]
            if pos > len(data):
                raise ObservationError("PROTO_TRUNCATED")
        else:
            for i in range(5):
                if pos >= len(data):
                    raise ObservationError("PROTO_TRUNCATED")
                byte = data[pos]
                pos += 1
                if i == 4 and byte > 15:
                    raise ObservationError("PROTO_WIDTH")
                if byte < 128:
                    if i and byte == 0:
                        raise ObservationError("PROTO_NON_MINIMAL")
                    break
            else:
                raise ObservationError("PROTO_WIDTH")
    if pos != len(data):
        raise ObservationError("PROTO_TRAILING")


def encode(record, binding):
    record = validate(record)
    if binding == "json":
        wire = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    elif binding == "cbor":
        wire = typed_cbor.encode(record, LIMITS)
    elif binding == "protobuf":
        wire = protobuf_class()(**record).SerializeToString(deterministic=True)
    else:
        raise ObservationError("BINDING")
    _wire(wire)
    return wire


def decode(data, binding):
    _wire(data)
    if binding == "json":
        _flat_json(data)
        try:
            record = json.loads(data.decode("ascii"), object_pairs_hook=_pairs)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ObservationError("JSON") from exc
    elif binding == "cbor":
        try:
            record = typed_cbor.decode(data, LIMITS)
        except typed_cbor.CborError as exc:
            raise ObservationError("CBOR") from exc
    elif binding == "protobuf":
        from google.protobuf.message import DecodeError
        _protobuf_shape(data)
        message = protobuf_class()()
        try:
            message.ParseFromString(data)
        except DecodeError as exc:
            raise ObservationError("PROTO_PARSE") from exc
        if not message.IsInitialized():
            raise ObservationError("PROTO_REQUIRED")
        record = {name: getattr(message, name) for name, *_ in FIELDS}
    else:
        raise ObservationError("BINDING")
    record = validate(record)
    if encode(record, binding) != data:
        raise ObservationError("NON_CANONICAL")
    return record


def transcode(data, source, target):
    return encode(decode(data, source), target)


def export_csv(records):
    """Export a bounded read-only observation table, with explicit provenance.

    This is a host exchange projection, not a native wire binding. The header
    is the field table in contract order; UTF-8 ASCII subset and CRLF records
    make the output directly consumable by conventional CSV readers.
    """
    import csv
    from io import StringIO

    if type(records) not in (list, tuple) or not 1 <= len(records) <= 256:
        raise ObservationError("CSV: expected 1 to 256 observation records")
    names = [name for name, *_ in FIELDS]
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=names, lineterminator="\r\n")
    writer.writeheader()
    for record in records:
        writer.writerow(validate(record))
    raw = stream.getvalue().encode("ascii")
    if len(raw) > 65536:
        raise ObservationError("CSV: table exceeds 65536 bytes")
    return raw


def import_csv(data):
    """Read the selected CSV table without guessing types or dropping fields."""
    import csv
    from io import StringIO

    if type(data) is not bytes or not 0 < len(data) <= 65536:
        raise ObservationError("CSV: expected 1 to 65536 bytes")
    names = [name for name, *_ in FIELDS]
    records = []
    try:
        reader = csv.reader(StringIO(data.decode("ascii"), newline=""), strict=True)
        if next(reader, None) != names:
            raise ObservationError("CSV: exact contract header required")
        for row in reader:
            if len(records) == 256 or len(row) != len(names):
                raise ObservationError("CSV: row count or column count exceeds profile")
            record = {}
            for (name, _, kind, _), value in zip(FIELDS, row):
                if kind != "string":
                    if len(value) > 11 or re.fullmatch(r"0|-?[1-9][0-9]*", value) is None:
                        raise ObservationError("CSV: canonical decimal required for " + name)
                    value = int(value)
                record[name] = value
            records.append(validate(record))
    except (UnicodeError, csv.Error) as exc:
        raise ObservationError("CSV: invalid text or quoting") from exc
    if not records:
        raise ObservationError("CSV: at least one observation required")
    return tuple(records)


def import_json(data):
    """Import ordinary JSON into the closed observation contract.

    Unlike canonical wire decode, accept insignificant whitespace and member
    order from peers. Do not repair types, provenance, duplicates or unknown
    fields. Use encode(record, "json") for the canonical representation.
    """
    _wire(data)
    _flat_json(data)
    try:
        record = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ObservationError("JSON: invalid UTF-8 or JSON syntax") from exc
    return validate(record)


def import_protobuf(data):
    """Import known unique scalar fields in any wire order; no unknown fields.

    Protobuf peers need not serialize fields in numerical order. Preserve the
    strict native profile by reordering complete field bytes, then using its
    existing width, minimal encoding, required-field and semantic checks.
    """
    _wire(data)
    by_tag = {(number << 3) | (2 if kind == "string" else 0): kind
              for _, number, kind, _ in FIELDS}
    fields = {}
    pos = 0
    while pos < len(data):
        start = pos
        tag = data[pos]
        pos += 1
        if tag not in by_tag or tag in fields:
            raise ObservationError("data[%d].tag: PROTO_FIELD; expected a tag of one of the eight "
                                   "declared fields, and no tag twice in one payload" % start)
        if by_tag[tag] == "string":
            if pos >= len(data) or not 1 <= data[pos] <= 32:
                raise ObservationError("data[%d].length: PROTO_LENGTH; expected a string field "
                                       "whose declared byte length is 1 to 32" % pos)
            pos += 1 + data[pos]
        else:
            for _ in range(5):
                if pos >= len(data):
                    raise ObservationError("data[%d].varint: PROTO_TRUNCATED; expected the varint "
                                           "to finish inside the payload" % start)
                byte = data[pos]
                pos += 1
                if byte < 128:
                    break
            else:
                raise ObservationError("data[%d].varint: PROTO_WIDTH; expected at most five bytes "
                                       "for a 32-bit varint" % start)
        if pos > len(data):
            raise ObservationError("data[%d]: PROTO_TRUNCATED; expected the whole field the tag at "
                                   "this offset declares, and the payload ends first" % start)
        fields[tag] = data[start:pos]
    if set(fields) != set(by_tag):
        raise ObservationError("fields: PROTO_REQUIRED; expected all eight declared field tags, "
                               "missing at least one of them")
    return decode(b"".join(fields[tag] for tag in sorted(fields)), "protobuf")
