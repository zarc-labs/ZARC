# SPDX-License-Identifier: Apache-2.0
"""ZARC-authored OPC UA (IEC 62541) binary encoding primitives for the Edition 6 subset.

What this is. A real, self-contained encoder and decoder for the OPC UA *built-in type* binary
representations -- the Part 6 primitive layer: the built-in type identifier table, the NodeId encodings
(two-byte, four-byte, numeric, string, GUID, opaque) with the smallest-legal-encoding law, ``Guid`` with
its mixed-endianness law, ``DateTime`` as 100-nanosecond ticks since 1601-01-01 UTC, ``StatusCode`` with
the severity / automatic-bit / sub-code / namespace law, ``LocalizedText``, ``QualifiedName``,
``ExpandedNodeId`` and ``Variant`` with its array, dimension and null law. Every rule the tests assert is
pinned to bytes computed by hand in the test, so the codec is pinned rather than merely self-consistent.

Naming. "OPC" here means **OPC UA, the IEC 62541 family** -- not OLE for Process Control (OPC Classic,
the COM-based DA/AE/HDA family). This module implements neither OPC Classic nor any COM interface, and
shares no bytes, no identifiers and no semantics with it; only the three-letter acronym overlaps, so the
distinction is stated here once instead of being left for a reader to guess.

scope_limitation: no OPC UA stack, server, client, broker, SDK or certificate infrastructure --
unified-attention/open62541, UaNetWorks, Prosys, Softing, the OPC Foundation or anything else --
participated in producing or validating the bytes this module emits. There is no secure channel, no
X.509 certificate handling, no session, no discovery, no subscription and no security policy in this
file, so it carries **no security model at all** and no interoperability, deployment or target-behavior
claim can rest on it. What it does support is in-process evidence: a value encoded here and decoded here
against its own reader, plus hand-computed byte vectors that anchor each primitive to the published
built-in-type rules. The service-layer chunk framing lives in ``oaif6_opcua_service.py``; that framing
and every structure field order there are a ZARC-declared subset, not a normative secure-conversation
encoding.
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import math
import re
import struct

#: Every malformed, truncated or out-of-domain input below refuses through this type, so a caller never
#: has to read a stdlib exception name to learn what was wrong.
class OpcuaRefusal(ValueError):
    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        super().__init__(f"{reason}: {detail}")


def require(condition: bool, reason: str, detail: str) -> None:
    if not condition:
        raise OpcuaRefusal(reason, detail)


#: The built-in type identifiers this module encodes, in the specification's own numbering.
#: ``XmlElement`` (16) and ``DiagnosticInfo`` (22) are named for the table's completeness and have no
#: codec here; ``Structure`` (21) needs a data dictionary, which an in-process subset does not own.
BUILTIN_TYPE_IDS = {
    "Boolean": 1, "SByte": 2, "Byte": 3, "Int16": 4, "UInt16": 5, "Int32": 6, "UInt32": 7,
    "Int64": 8, "UInt64": 9, "Float": 10, "Double": 11, "String": 12, "DateTime": 13, "Guid": 14,
    "ByteString": 15, "NodeId": 17, "StatusCode": 18, "QualifiedName": 19, "LocalizedText": 20,
}
#: Reverse of :data:`BUILTIN_TYPE_IDS`. A Variant type identifier outside this set refuses.
BUILTIN_TYPE_NAMES = {value: name for name, value in BUILTIN_TYPE_IDS.items()}
#: Built-in identifiers this module names but does not encode: an element or a structure needs a schema
#: or a data dictionary, which an in-process subset does not own. A Variant carrying one refuses with
#: ``TYPE_CODEC_ABSENT`` instead of decoding it into a plausible-looking guess.
RESERVED_TYPE_CODES = {16: "XmlElement", 21: "Structure", 22: "DiagnosticInfo"}

#: Edition 6 primitive spellings (the vocabulary ``edition6_interop_ledger`` reads out of the pinned
#: schema) mapped to UA built-in names. ``float16``, ``duration`` and ``void`` deliberately have no
#: entry, so a row naming one refuses with its own name instead of being coerced into a near neighbour.
OAIF_PRIMITIVE_NAMES = {
    "bool": "Boolean", "int8": "SByte", "uint8": "Byte", "int16": "Int16", "uint16": "UInt16",
    "int32": "Int32", "uint32": "UInt32", "int64": "Int64", "uint64": "UInt64", "float32": "Float",
    "float64": "Double", "string": "String", "bytes": "ByteString", "timestamp": "DateTime",
}

#: Allocation bounds. A decoder never trusts a peer length: it bounds it before it allocates.
MAX_STRING_BYTES = 1 << 20
MAX_BYTES_STRING = 1 << 20
MAX_ARRAY_ELEMENTS = 65536
MAX_DIMENSIONS = 16
#: The UA null NodeId is ``ns=0;i=0``. The Edition 6 projection must never publish one.
NULL_NODE_ID = {"id_type": "numeric", "namespace": 0, "identifier": 0, "encoded": 0}

#: ``Guid`` text form: 8-4-4-4-12 hexadecimal.
GUID_TEXT = re.compile(r"\A([0-9a-fA-F]{8})-([0-9a-fA-F]{4})-([0-9a-fA-F]{4})-"
                       r"([0-9a-fA-F]{4})-([0-9a-fA-F]{12})\Z")
#: The Edition 6 / UA textual NodeId grammar: ``ns=N;i=..``, ``ns=N;s=..``, ``ns=N;g=..``, ``ns=N;b=..``
#: plus the implicit-namespace-0 short forms.
NODE_ID_TEXT = re.compile(r"\A(?:ns=(?P<ns>[0-9]{1,10});)?(?P<kind>[isgb])=(?P<value>.*)\Z")
NODE_ID_KINDS = {"i": "numeric", "s": "string", "g": "guid", "b": "opaque"}

#: ``DateTime`` epoch law: 100-nanosecond intervals since 1601-01-01T00:00:00Z. The offset between the
#: two epochs is the constant a codec gets wrong, so it is named once and re-derived in the tests.
TICKS_PER_SECOND = 10_000_000
TICKS_PER_MICROSECOND = 10
UNIX_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
UA_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)
#: Ticks between 1601-01-01T00:00:00Z and 1970-01-01T00:00:00Z.
EPOCH_TICKS = 116_444_736_000_000_000
MAX_TICKS = 2**63 - 1

#: ``StatusCode`` law: bits 31-30 severity (00 good, 01 uncertain, 10 bad, 11 reserved), bits 29-28 the
#: automatic bits, bits 27-16 the sub-code, bits 15-0 the status namespace.
STATUS_SEVERITY_MASK = 0xC0000000
STATUS_SEVERITY_SHIFT = 30
STATUS_AUTO_MASK = 0x30000000
STATUS_SUBCODE_MASK = 0x0FFF
STATUS_SUBCODE_SHIFT = 16
STATUS_NAMESPACE_MASK = 0xFFFF
#: The three severity base values, taken from the numeric ranges the specification states -- good
#: 0x00000000..0x3FFFFFFF, uncertain 0x40000000..0x7FFFFFFF, bad 0x80000000..0xBFFFFFFF, with
#: 0xC0000000..0xFFFFFFFF reserved and naming no state. They are the severity field alone with an empty
#: sub-code, so they are exact. The *named* codes of the specification (BadUnexpectedError and the rest)
#: belong to the OPC Foundation document and are deliberately not restated or claimed as a table here.
STATUS_CLASSES = {"good": 0x00000000, "uncertain": 0x40000000, "bad": 0x80000000}
#: Derived from :data:`STATUS_CLASSES` so the class of a code cannot drift from its own base value: bits
#: 31-30 read 00 good, 01 uncertain, 10 bad, and 11 is the reserved pair that refuses.
STATUS_SEVERITY_CLASSES = {value >> STATUS_SEVERITY_SHIFT: name for name, value in STATUS_CLASSES.items()}
STATUS_RESERVED_SEVERITY = 0b11
#: The Edition 6 quality vocabulary and the severity class each one may carry. A non-valid quality never
#: becomes good: the promotion the ledger refuses is refused on the wire here as well.
QUALITY_CLASSES = {"valid": "good", "uncertain": "uncertain", "stale": "uncertain",
                   "invalid": "bad", "unavailable": "bad"}
#: Which quality word a decoded severity class proves. Deliberately the class word rather than the input
#: word: ``stale`` arrives reporting ``uncertain`` and the codec says so instead of hiding the collapse.
CLASS_QUALITIES = {"good": "valid", "uncertain": "uncertain", "bad": "invalid"}

#: ``LocalizedText`` mask: bit 0 locale present, bit 1 text present.
TEXT_HAS_LOCALE = 0x01
TEXT_HAS_TEXT = 0x02
#: ``ExpandedNodeId`` mask bits riding on the NodeId encoding byte.
EXPANDED_HAS_URI = 0x80
EXPANDED_HAS_SERVER = 0x40
#: ``NodeId`` encoding bytes.
NODE_ID_TWO_BYTE = 0x00
NODE_ID_FOUR_BYTE = 0x01
NODE_ID_NUMERIC = 0x02
NODE_ID_STRING = 0x03
NODE_ID_GUID = 0x04
NODE_ID_OPAQUE = 0x05
#: ``Variant`` mask: bits 0-5 built-in type id, bit 7 array, bit 6 array dimensions present.
VARIANT_ARRAY = 0x80
VARIANT_DIMENSIONS = 0x40
VARIANT_TYPE_MASK = 0x3F
#: ``NodeId`` of each built-in data type in namespace 0, used only to label a decoded Variant.
BUILTIN_DATA_TYPE_IDS = {name: {"id_type": "numeric", "namespace": 0, "identifier": value,
                                "encoded": value, "encoding": "numeric"}
                         for name, value in BUILTIN_TYPE_IDS.items()}


def _int_codec(name: str, fmt: str, low: int, high: int):
    """Build a little-endian fixed-width integer codec with its range law attached."""
    width = struct.calcsize("<" + fmt)

    def encode(value):
        require(type(value) is int, "VALUE_NOT_INTEGER",
                f"{name} value {value!r} is {type(value).__name__}; expected an int in {low}..{high}")
        require(low <= value <= high, "VALUE_OUT_OF_RANGE",
                f"{name} value {value} is outside {low}..{high}")
        return struct.pack("<" + fmt, value)

    def decode(cursor):
        return struct.unpack("<" + fmt, cursor.take(width))[0]

    return encode, decode


def _float_codec(name: str, fmt: str):
    """IEEE-754 little-endian, refusing an input the format cannot hold exactly."""
    width = struct.calcsize("<" + fmt)

    def encode(value):
        require(type(value) in (int, float) and not isinstance(value, bool), "VALUE_NOT_NUMBER",
                f"{name} value {value!r} is {type(value).__name__}; expected a finite int or float")
        require(math.isfinite(value), "VALUE_NOT_FINITE",
                f"{name} value {value!r} is not finite; this subset encodes no NaN and no infinity")
        try:
            packed = struct.pack("<" + fmt, value)
        except (OverflowError, struct.error) as error:
            raise OpcuaRefusal("VALUE_OUT_OF_RANGE",
                               f"{name} value {value!r} does not fit {fmt}: {error}") from error
        actual = struct.unpack("<" + fmt, packed)[0]
        require(actual == value, "PRECISION_LOSS",
                f"{name} value {value!r} would become {actual!r}; this subset requires the exact"
                " representable value, the law edition6_data_projection.exact_float32 states")
        return packed

    def decode(cursor):
        return struct.unpack("<" + fmt, cursor.take(width))[0]

    return encode, decode


def encode_boolean(value: bool) -> bytes:
    """One byte, 0x00 or 0x01. No other byte is a legal Boolean on the wire."""
    require(type(value) is bool, "VALUE_NOT_BOOLEAN",
            f"Boolean value {value!r} is {type(value).__name__}; expected bool")
    return bytes([1 if value else 0])


def decode_boolean(cursor: "Cursor") -> bool:
    raw = cursor.take(1)[0]
    require(raw in (0, 1), "BOOLEAN_VALUE_INVALID",
            f"Boolean byte 0x{raw:02x} is neither 0x00 nor 0x01; the specification reserves every other"
            " value, so reading it as True would invent a fact the peer never sent")
    return raw == 1


def encode_string(value) -> bytes:
    """Int32 length + UTF-8; -1 for a null string. Never a replacement character."""
    if value is None:
        return struct.pack("<i", -1)
    require(type(value) is str, "VALUE_NOT_STRING",
            f"String value {value!r} is {type(value).__name__}; expected str or None")
    raw = value.encode("utf-8", errors="strict")
    require(len(raw) <= MAX_STRING_BYTES, "STRING_TOO_LONG",
            f"String is {len(raw)} UTF-8 bytes; this subset bounds one at {MAX_STRING_BYTES}")
    return struct.pack("<i", len(raw)) + raw


def decode_string(cursor: "Cursor"):
    length = struct.unpack("<i", cursor.take(4))[0]
    if length == -1:
        return None
    require(length >= 0, "STRING_LENGTH_NEGATIVE",
            f"String length {length} is negative but not -1; -1 is the only legal null marker")
    raw = cursor.take(length)
    try:
        return raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise OpcuaRefusal("STRING_NOT_UTF8",
                           f"String body of {length} byte(s) is not well-formed UTF-8 ({error}); a codec"
                           " that substituted U+FFFD would publish different text than the peer sent"
                           ) from error


def encode_byte_string(value) -> bytes:
    if value is None:
        return struct.pack("<i", -1)
    require(type(value) is bytes, "VALUE_NOT_BYTES",
            f"ByteString value is {type(value).__name__}; expected bytes or None")
    require(len(value) <= MAX_BYTES_STRING, "BYTE_STRING_TOO_LONG",
            f"ByteString is {len(value)} bytes; this subset bounds one at {MAX_BYTES_STRING}")
    return struct.pack("<i", len(value)) + value


def decode_byte_string(cursor: "Cursor"):
    length = struct.unpack("<i", cursor.take(4))[0]
    if length == -1:
        return None
    require(length >= 0, "BYTE_STRING_LENGTH_NEGATIVE",
            f"ByteString length {length} is negative but not the -1 null marker")
    return cursor.take(length)


def encode_guid(value: str) -> bytes:
    """The mixed-endianness law: Data1, Data2 and Data3 are little-endian integers; the trailing
    eight bytes travel in the order they are written.

    ``Guid`` is the built-in type where a codec is most often wrong -- a uniform little-endian reading
    of the whole 16 bytes, or a uniform big-endian one, both round-trip against themselves and both
    disagree with any other implementation. ``test_guid_mixed_endian_exact_bytes`` pins the split.
    """
    require(type(value) is str, "VALUE_NOT_GUID",
            f"Guid value {value!r} is {type(value).__name__}; expected the 8-4-4-4-12 text form")
    match = GUID_TEXT.match(value)
    require(match is not None, "GUID_TEXT_INVALID", f"Guid text {value!r} is not 8-4-4-4-12 hexadecimal")
    data1, data2, data3, part4, part5 = match.groups()
    return (struct.pack("<IHH", int(data1, 16), int(data2, 16), int(data3, 16))
            + bytes.fromhex(part4 + part5))


def decode_guid(raw: bytes) -> str:
    require(len(raw) == 16, "GUID_WIDTH", f"Guid needs 16 bytes, got {len(raw)}")
    data1, data2, data3 = struct.unpack("<IHH", raw[:8])
    return f"{data1:08x}-{data2:04x}-{data3:04x}-{raw[8:10].hex()}-{raw[10:16].hex()}"


def ticks_from_input(value) -> int:
    """Exact ticks for an ``int`` tick count or a timezone-aware :class:`datetime.datetime`."""
    if isinstance(value, datetime):
        require(value.tzinfo is not None and value.tzinfo.utcoffset(value) is not None,
                "DATETIME_NAIVE",
                f"datetime {value!r} carries no timezone; an unaware instant cannot be placed on the UA"
                " epoch without inventing an offset")
        delta = value.astimezone(timezone.utc) - UA_EPOCH
        whole = delta // timedelta(seconds=1)
        ticks = whole * TICKS_PER_SECOND + delta.microseconds * TICKS_PER_MICROSECOND
    else:
        require(type(value) is int, "VALUE_NOT_DATETIME",
                f"DateTime value {value!r} is {type(value).__name__}; expected int ticks or an aware"
                " datetime")
        ticks = value
    require(0 <= ticks <= MAX_TICKS, "DATETIME_OUT_OF_RANGE",
            f"DateTime ticks {ticks} are outside 0..{MAX_TICKS}; 0 means unspecified")
    return ticks


def encode_datetime(value) -> bytes:
    """Int64 100-nanosecond ticks since 1601-01-01T00:00:00Z."""
    return struct.pack("<q", ticks_from_input(value))


def ticks_from_unix(seconds: int, microseconds: int = 0) -> int:
    """Convert a Unix-epoch instant into UA ticks. The conversion the row binding needs."""
    require(type(seconds) is int and type(microseconds) is int, "UNIX_INSTANT_NOT_INTEGER",
            f"unix instant ({seconds!r}, {microseconds!r}) is not a pair of ints")
    require(0 <= microseconds < 1_000_000, "UNIX_MICROSECONDS_RANGE",
            f"microsecond field {microseconds} is outside 0..999999")
    ticks = EPOCH_TICKS + seconds * TICKS_PER_SECOND + microseconds * TICKS_PER_MICROSECOND
    require(0 <= ticks <= MAX_TICKS, "DATETIME_OUT_OF_RANGE",
            f"unix seconds {seconds} maps to ticks {ticks}, outside 0..{MAX_TICKS}")
    return ticks


def unix_from_ticks(ticks: int) -> tuple[int, int]:
    """Inverse of :func:`ticks_from_unix`, as (whole seconds, microseconds)."""
    require(type(ticks) is int and 0 <= ticks <= MAX_TICKS, "TICKS_OUT_OF_RANGE",
            f"ticks {ticks!r} are outside 0..{MAX_TICKS}")
    seconds, sub = divmod(ticks - EPOCH_TICKS, TICKS_PER_SECOND)
    return seconds, sub // TICKS_PER_MICROSECOND


def iso_from_ticks(ticks: int) -> str:
    """Deterministic UTC text with all seven fractional digits, so no wall clock enters an assert."""
    require(type(ticks) is int and 0 <= ticks <= MAX_TICKS, "TICKS_OUT_OF_RANGE",
            f"ticks {ticks!r} are outside 0..{MAX_TICKS}")
    seconds, sub = divmod(ticks, TICKS_PER_SECOND)
    return f"{UA_EPOCH + timedelta(seconds=seconds):%Y-%m-%dT%H:%M:%S}.{sub:07d}Z"


def decode_datetime(cursor: "Cursor") -> int:
    return struct.unpack("<q", cursor.take(8))[0]


def status_severity(value: int) -> int:
    return (value & STATUS_SEVERITY_MASK) >> STATUS_SEVERITY_SHIFT


def classify_status(value: int) -> dict:
    """Apply the severity / automatic-bit / sub-code / namespace law to one status code."""
    require(type(value) is int and 0 <= value <= 0xFFFFFFFF, "STATUS_NOT_UINT32",
            f"StatusCode {value!r} is not a UInt32")
    severity = status_severity(value)
    require(severity in STATUS_SEVERITY_CLASSES, "STATUS_SEVERITY_RESERVED",
            f"StatusCode 0x{value:08x} has severity bits 0b{severity:02b}; 0b11 is reserved and names no"
            " good, bad or uncertain state, so accepting it would guess a quality")
    require(not value & STATUS_AUTO_MASK, "STATUS_AUTO_BITS_SET",
            f"StatusCode 0x{value:08x} sets automatic bits to 0x{(value & STATUS_AUTO_MASK) >> 28:02x};"
            " this subset carries only codes whose automatic bits are clear")
    namespace = value & STATUS_NAMESPACE_MASK
    require(namespace == 0, "STATUS_NAMESPACE_NONZERO",
            f"StatusCode 0x{value:08x} names status namespace {namespace}; resolving a non-system code"
            " needs the server's own namespace table, which no in-process codec holds")
    return {"code": value, "code_hex": f"0x{value:08x}", "severity": severity,
            "class": STATUS_SEVERITY_CLASSES[severity],
            "sub_code": (value >> STATUS_SUBCODE_SHIFT) & STATUS_SUBCODE_MASK}


def assert_status_class(value: int, quality: str) -> dict:
    """Refuse a quality word that contradicts the severity bits of the code carrying it."""
    require(type(quality) is str and quality in QUALITY_CLASSES, "QUALITY_UNKNOWN",
            f"quality {quality!r} is not one of {sorted(QUALITY_CLASSES)}")
    record = classify_status(value)
    require(QUALITY_CLASSES[quality] == record["class"], "STATUS_SEVERITY_MISMATCH",
            f"StatusCode 0x{value:08x} is {record['class']} (severity 0b{record['severity']:02b}) but the"
            " caller declared quality " + repr(quality) + "; the severity field is the wire fact, and a"
            " report that overrode it would promote a bad value to a good one")
    return record


def encode_status(value: int) -> bytes:
    classify_status(value)
    return struct.pack("<I", value)


def decode_status(cursor: "Cursor") -> dict:
    return classify_status(struct.unpack("<I", cursor.take(4))[0])


def encode_localized_text(locale=None, text=None) -> bytes:
    mask = (TEXT_HAS_LOCALE if locale is not None else 0) | (TEXT_HAS_TEXT if text is not None else 0)
    return bytes([mask]) + (encode_string(locale) if locale is not None else b"") \
        + (encode_string(text) if text is not None else b"")


def decode_localized_text(cursor: "Cursor") -> dict:
    mask = cursor.take(1)[0]
    require(mask & ~0x03 == 0, "LOCALIZED_TEXT_MASK_UNKNOWN",
            f"LocalizedText mask 0x{mask:02x} sets bits outside 0x01/0x02; this subset implements only the"
            " length-prefixed locale and text flags")
    locale = decode_string(cursor) if mask & TEXT_HAS_LOCALE else None
    text = decode_string(cursor) if mask & TEXT_HAS_TEXT else None
    return {"locale": locale, "text": text, "mask": mask}


def encode_uint16(value: int) -> bytes:
    require(type(value) is int and 0 <= value <= 0xFFFF, "VALUE_OUT_OF_RANGE",
            f"UInt16 value {value!r} is outside 0..65535")
    return struct.pack("<H", value)


def encode_qualified_name(namespace: int, name) -> bytes:
    return encode_uint16(namespace) + encode_string(name)


def decode_qualified_name(cursor: "Cursor") -> dict:
    return {"namespace": struct.unpack("<H", cursor.take(2))[0], "name": decode_string(cursor)}


def node_id(namespace: int, identifier, id_type: str = "numeric") -> dict:
    """Build a validated NodeId record. The null identifier is refused here, at its source.

    ``identifier`` is the caller's spelling: an int for numeric, the 8-4-4-4-12 text for guid, bytes for
    opaque. ``record["encoded"]`` is the wire value the encoder writes and :func:`encode_node_id` reads.
    """
    require(type(namespace) is int and 0 <= namespace <= 0xFFFFFFFF, "NAMESPACE_OUT_OF_RANGE",
            f"namespace index {namespace!r} is not a UInt32")
    require(id_type in ("numeric", "string", "guid", "opaque"), "NODE_ID_KIND_UNKNOWN",
            f"identifier type {id_type!r} is not numeric, string, guid or opaque")
    if id_type == "numeric":
        require(type(identifier) is int and not isinstance(identifier, bool)
                and 0 <= identifier <= 0xFFFFFFFF, "NODE_ID_NUMERIC_RANGE",
                f"numeric NodeId identifier {identifier!r} is not a UInt32")
        encoded = identifier
    elif id_type == "string":
        require(type(identifier) is str, "NODE_ID_STRING_TYPE",
                f"string NodeId identifier {identifier!r} is {type(identifier).__name__}")
        encoded = identifier
    elif id_type == "guid":
        require(type(identifier) is str, "NODE_ID_GUID_TYPE",
                f"guid NodeId identifier {identifier!r} is {type(identifier).__name__}")
        encoded = encode_guid(identifier.lower())
    else:
        require(type(identifier) is bytes, "NODE_ID_OPAQUE_TYPE",
                f"opaque NodeId identifier {identifier!r} is {type(identifier).__name__}; expected bytes")
        encoded = identifier
    record = {"id_type": id_type, "namespace": namespace, "identifier": identifier, "encoded": encoded}
    require(not is_null_node_id(record), "NODE_ID_NULL",
            "the null NodeId ns=0;i=0 names no node; publishing a projection under it would address a"
            " value that does not exist")
    return record


def is_null_node_id(record: dict) -> bool:
    return (record["id_type"] == "numeric" and record["namespace"] == 0 and record["encoded"] == 0)


def minimal_node_id_encoding(record: dict) -> str:
    """The smallest legal encoding. Non-numeric identifier kinds each have exactly one form."""
    if record["id_type"] != "numeric":
        return record["id_type"]
    namespace, identifier = record["namespace"], record["encoded"]
    if namespace == 0 and identifier <= 0xFF:
        return "two_byte"
    if namespace <= 0xFF and identifier <= 0xFFFF:
        return "four_byte"
    return "numeric"


NODE_ID_FORMS = ("two_byte", "four_byte", "numeric", "string", "guid", "opaque")


def encode_node_id(record: dict, *, encoding: str | None = None) -> bytes:
    """Encode a NodeId. ``encoding`` lets a caller ask for a specific form; the default is the smallest
    legal one, and asking for a form that is larger than necessary or that cannot hold the value refuses.
    """
    require(type(record) is dict and {"id_type", "namespace", "encoded"} <= set(record),
            "NODE_ID_SHAPE", f"NodeId {record!r} is not a record built by node_id() or decode_node_id()")
    wanted = minimal_node_id_encoding(record)
    form = wanted if encoding is None else encoding
    require(form in NODE_ID_FORMS, "NODE_ID_FORM_UNKNOWN", f"NodeId form {form!r} is not one of"
                                                           f" {list(NODE_ID_FORMS)}")
    if form != wanted:
        raise OpcuaRefusal(
            "NODE_ID_NOT_MINIMAL",
            f"NodeId {node_id_text(record)} must be written in the {wanted} form; {form} is a larger legal"
            " encoding and the encode side refuses it so this codec never emits bytes a conforming peer"
            " would have to special-case. decode_node_id accepts a non-minimal encoding and reports it")
    namespace, value = record["namespace"], record["encoded"]
    if form == "two_byte":
        return bytes([NODE_ID_TWO_BYTE, value])
    if form == "four_byte":
        return bytes([NODE_ID_FOUR_BYTE, namespace]) + struct.pack("<H", value)
    if form == "numeric":
        return struct.pack("<BII", NODE_ID_NUMERIC, namespace, value)
    if form == "string":
        return struct.pack("<BI", NODE_ID_STRING, namespace) + encode_string(value)
    if form == "guid":
        return struct.pack("<BI", NODE_ID_GUID, namespace) + value
    return struct.pack("<BI", NODE_ID_OPAQUE, namespace) + encode_byte_string(value)


def _decode_node_id_body(cursor: "Cursor", tag: int) -> dict:
    """Decode a NodeId whose encoding byte is already known (mask bits stripped by the caller)."""
    if tag == NODE_ID_TWO_BYTE:
        record = {"id_type": "numeric", "namespace": 0, "identifier": cursor.take(1)[0]}
    elif tag == NODE_ID_FOUR_BYTE:
        raw = cursor.take(3)
        record = {"id_type": "numeric", "namespace": raw[0], "identifier": struct.unpack("<H", raw[1:])[0]}
    elif tag == NODE_ID_NUMERIC:
        namespace, identifier = struct.unpack("<II", cursor.take(8))
        record = {"id_type": "numeric", "namespace": namespace, "identifier": identifier}
    elif tag == NODE_ID_STRING:
        namespace = struct.unpack("<I", cursor.take(4))[0]
        record = {"id_type": "string", "namespace": namespace, "identifier": decode_string(cursor)}
    elif tag == NODE_ID_GUID:
        namespace = struct.unpack("<I", cursor.take(4))[0]
        raw = cursor.take(16)
        record = {"id_type": "guid", "namespace": namespace, "identifier": decode_guid(raw),
                  "raw": raw}
    elif tag == NODE_ID_OPAQUE:
        namespace = struct.unpack("<I", cursor.take(4))[0]
        record = {"id_type": "opaque", "namespace": namespace,
                  "identifier": decode_byte_string(cursor)}
    else:
        raise OpcuaRefusal("NODE_ID_ENCODING_UNKNOWN", f"NodeId encoding byte 0x{tag:02x} is outside"
                                                      " 0x00..0x05")
    record["encoded"] = record["identifier"] if record["id_type"] != "guid" else record["raw"]
    return record


def decode_node_id(cursor: "Cursor") -> tuple[dict, dict]:
    """Decode any legal encoding -- a non-minimal one included -- and report the minimality verdict."""
    tag = cursor.take(1)[0]
    record = _decode_node_id_body(cursor, tag)
    names = {NODE_ID_TWO_BYTE: "two_byte", NODE_ID_FOUR_BYTE: "four_byte", NODE_ID_NUMERIC: "numeric",
             NODE_ID_STRING: "string", NODE_ID_GUID: "guid", NODE_ID_OPAQUE: "opaque"}
    form = names[tag]
    record["encoding"] = form
    wanted = minimal_node_id_encoding(record)
    report = {"encoding": form, "minimal_encoding": wanted, "minimal": form == wanted,
              "null_identifier": is_null_node_id(record)}
    if form == "four_byte":
        report["namespace_index_width"] = "uint8"
    elif form == "two_byte":
        report["namespace_index_width"] = "implicit_zero"
    else:
        report["namespace_index_width"] = "uint32"
    return record, report


def encode_expanded_node_id(record: dict) -> bytes:
    """NodeId bytes whose encoding byte carries the namespace-URI and server-index mask bits.

    Declared subset law: a server index re-qualifies the NodeId's own namespace field, so it is offered
    only on the forms that carry a UInt32 namespace (numeric, string, guid, opaque). The two-byte form has
    no namespace byte and the four-byte form's UInt8 namespace belongs to the local server, so both refuse
    a server index instead of silently dropping it.
    """
    require(type(record) is dict and "node_id" in record, "EXPANDED_NODE_ID_SHAPE",
            f"ExpandedNodeId {record!r} names no node_id")
    inner = record["node_id"]
    uri = record.get("namespace_uri")
    server = record.get("server_index")
    require(uri is None or (type(uri) is str and uri != ""), "NAMESPACE_URI_INVALID",
            f"namespace URI {uri!r} is neither absent nor a non-empty str")
    require(server is None or (type(server) is int and 0 <= server <= 0xFFFFFFFF),
            "SERVER_INDEX_OUT_OF_RANGE", f"server index {server!r} is not a UInt32")
    if server is not None:
        require(minimal_node_id_encoding(inner) in ("numeric", "string", "guid", "opaque"),
                "SERVER_INDEX_FORM_UNSUPPORTED",
                f"a server index cannot ride on the {minimal_node_id_encoding(inner)} NodeId form; this"
                " subset carries it only on the forms with a UInt32 namespace field")
    body = encode_node_id(inner)
    mask = (EXPANDED_HAS_URI if uri is not None else 0) | (EXPANDED_HAS_SERVER if server is not None else 0)
    return bytes([body[0] | mask]) + body[1:] + (encode_string(uri) if uri is not None else b"") \
        + (struct.pack("<I", server) if server is not None else b"")


def decode_expanded_node_id(cursor: "Cursor") -> dict:
    """Decode an ExpandedNodeId, reporting which mask bits the peer set.

    The server-index form law of :func:`encode_expanded_node_id` is enforced on this side as well: a peer
    that sets the server bit on a form carrying no UInt32 namespace is refused, not silently decoded into a
    value this codec would never emit.
    """
    raw = cursor.take(1)[0]
    tag = raw & ~(EXPANDED_HAS_URI | EXPANDED_HAS_SERVER)
    record = _decode_node_id_body(cursor, tag)
    require(tag > NODE_ID_FOUR_BYTE or not raw & EXPANDED_HAS_SERVER, "EXPANDED_NODE_ID_MASK",
            f"ExpandedNodeId byte 0x{raw:02x} sets the server-index bit on the {names_for_tag(tag)} NodeId"
            " form, which carries no UInt32 namespace for it to re-qualify; this subset offers a server"
            " index only on the forms that do, as the encode side's SERVER_INDEX_FORM_UNSUPPORTED does")
    uri = decode_string(cursor) if raw & EXPANDED_HAS_URI else None
    server = struct.unpack("<I", cursor.take(4))[0] if raw & EXPANDED_HAS_SERVER else None
    return {"node_id": record, "namespace_uri": uri, "server_index": server, "mask": raw}


def names_for_tag(tag: int) -> str:
    return {NODE_ID_TWO_BYTE: "two-byte", NODE_ID_FOUR_BYTE: "four-byte",
            NODE_ID_NUMERIC: "numeric", NODE_ID_STRING: "string", NODE_ID_GUID: "guid",
            NODE_ID_OPAQUE: "opaque"}.get(tag, f"0x{tag:02x}")


def parse_node_id(text: str) -> dict:
    """Parse the Edition 6 / UA textual NodeId grammar, e.g. the row selector ``ns=1;i=2``.

    The Edition 6 catalogue writes OPC UA selectors in this grammar, so the row's selector becomes a
    NodeId through real parsing rather than a hand-written integer.
    """
    require(type(text) is str, "NODE_ID_TEXT_TYPE", f"NodeId text {text!r} is {type(text).__name__}")
    match = NODE_ID_TEXT.match(text.strip())
    require(match is not None, "NODE_ID_TEXT_INVALID",
            f"NodeId text {text!r} is not ns=N;i=.., ns=N;s=.., ns=N;g=.., ns=N;b=.. or the namespace-0"
            " short form")
    index = 0 if match.group("ns") is None else int(match.group("ns"))
    raw = match.group("value")
    kind = NODE_ID_KINDS[match.group("kind")]
    if kind == "numeric":
        require(re.fullmatch(r"[0-9]{1,10}", raw) is not None, "NODE_ID_NUMERIC_INVALID",
                f"numeric NodeId identifier {raw!r} is not a decimal integer")
        return node_id(index, int(raw), "numeric")
    if kind == "string":
        return node_id(index, raw, "string")
    if kind == "guid":
        return node_id(index, raw.lower(), "guid")
    try:
        blob = base64.b64decode(raw.encode("ascii"), validate=True)
    except (ValueError, UnicodeError) as error:
        raise OpcuaRefusal("NODE_ID_OPAQUE_BASE64", f"opaque NodeId {raw!r} is not base64: {error}"
                           ) from error
    return node_id(index, blob, "opaque")


def node_id_text(record: dict) -> str:
    """The textual spelling of a NodeId, so a report can name it without re-deriving the grammar."""
    marker = {"numeric": "i", "string": "s", "guid": "g", "opaque": "b"}[record["id_type"]]
    value = record["identifier"]
    if record["id_type"] == "opaque":
        value = base64.b64encode(value).decode("ascii")
    prefix = "" if record["namespace"] == 0 else f"ns={record['namespace']};"
    return f"{prefix}{marker}={value}"


#: Per-type scalar codecs. Types with an identifier but no codec (XmlElement, Structure, DiagnosticInfo)
#: are absent from both tables and refuse by name.
_INT_CODECS = {
    "SByte": _int_codec("SByte", "b", -128, 127), "Byte": _int_codec("Byte", "B", 0, 255),
    "Int16": _int_codec("Int16", "h", -32768, 32767), "UInt16": _int_codec("UInt16", "H", 0, 65535),
    "Int32": _int_codec("Int32", "i", -2**31, 2**31 - 1), "UInt32": _int_codec("UInt32", "I", 0, 2**32 - 1),
    "Int64": _int_codec("Int64", "q", -2**63, 2**63 - 1), "UInt64": _int_codec("UInt64", "Q", 0, 2**64 - 1),
    "Float": _float_codec("Float", "f"), "Double": _float_codec("Double", "d"),
}
SCALAR_ENCODERS = {
    "Boolean": encode_boolean, "String": encode_string, "ByteString": encode_byte_string,
    "Guid": encode_guid, "DateTime": encode_datetime, "StatusCode": encode_status,
    "NodeId": encode_node_id, "QualifiedName": lambda value: encode_qualified_name(
        value["namespace"], value["name"]),
    "LocalizedText": lambda value: encode_localized_text(value.get("locale"), value.get("text")),
    **{name: codec[0] for name, codec in _INT_CODECS.items()},
}
SCALAR_DECODERS = {
    "Boolean": decode_boolean, "String": decode_string, "ByteString": decode_byte_string,
    "Guid": lambda cursor: decode_guid(cursor.take(16)), "DateTime": decode_datetime,
    "StatusCode": decode_status, "NodeId": lambda cursor: decode_node_id(cursor)[0],
    "QualifiedName": decode_qualified_name, "LocalizedText": decode_localized_text,
    **{name: codec[1] for name, codec in _INT_CODECS.items()},
}


def builtin_name(type_name: str) -> str:
    """Resolve an Edition 6 spelling or a UA name to the built-in name this codec implements."""
    require(type_name in OAIF_PRIMITIVE_NAMES or type_name in BUILTIN_TYPE_IDS, "DATATYPE_UNSUPPORTED",
            f"data type {type_name!r} has no OPC UA built-in encoding in this subset; implemented types"
            f" are {sorted(OAIF_PRIMITIVE_NAMES)}")
    return OAIF_PRIMITIVE_NAMES.get(type_name, type_name)


def type_id(type_name: str) -> int:
    return BUILTIN_TYPE_IDS[builtin_name(type_name)]


def encode_element(type_name: str, value) -> bytes:
    name = builtin_name(type_name)
    codec = SCALAR_ENCODERS.get(name)
    require(codec is not None, "TYPE_CODEC_ABSENT",
            f"data type {type_name!r} resolves to {name}, whose encoding this subset does not carry")
    return codec(value)


def decode_element(type_name: str, cursor: "Cursor"):
    name = builtin_name(type_name)
    codec = SCALAR_DECODERS.get(name)
    require(codec is not None, "TYPE_CODEC_ABSENT",
            f"data type {type_name!r} resolves to {name}, whose decoding this subset does not carry")
    return codec(cursor)


class Cursor:
    """Bounded reader. Every take is checked against the buffer before it is served."""

    __slots__ = ("raw", "position")

    def __init__(self, raw: bytes, position: int = 0) -> None:
        require(type(raw) is bytes, "INPUT_NOT_BYTES",
                f"encoded input is {type(raw).__name__}; expected bytes")
        require(type(position) is int and 0 <= position <= len(raw), "CURSOR_POSITION",
                f"start offset {position!r} is outside the buffer")
        self.raw = raw
        self.position = position

    @property
    def remaining(self) -> int:
        return len(self.raw) - self.position

    def take(self, count: int) -> bytes:
        require(type(count) is int and count >= 0, "TAKE_COUNT", f"cannot take {count!r} bytes")
        require(self.position + count <= len(self.raw), "BUFFER_TRUNCATED",
                f"field needs {count} more byte(s) at offset {self.position}, but the buffer holds"
                f" {len(self.raw)}; a truncated input refuses instead of decoding short")
        chunk = self.raw[self.position:self.position + count]
        self.position += count
        return chunk

    def require_end(self, what: str) -> None:
        require(self.remaining == 0, "BYTES_REMAINING",
                f"{what} decoded with {self.remaining} unread byte(s) at offset {self.position}; trailing"
                " bytes mean the reader and the writer disagree about the field layout")


def encode_scalar(type_name: str, value) -> bytes:
    """One built-in value on its own, for the byte-exact vectors a test pins against."""
    return encode_element(type_name, value)


def decode_scalar(type_name: str, raw: bytes):
    """Decode exactly one value, refusing any leftover byte."""
    cursor = Cursor(raw)
    value = decode_element(type_name, cursor)
    cursor.require_end(f"{type_name} scalar")
    return value


def encode_length(length: int) -> bytes:
    require(type(length) is int and -1 <= length <= MAX_ARRAY_ELEMENTS, "ARRAY_LENGTH_BOUNDS",
            f"array length {length!r} is outside -1 (the null marker) .. {MAX_ARRAY_ELEMENTS}")
    return struct.pack("<i", length)


def decode_length(cursor: "Cursor") -> int:
    length = struct.unpack("<i", cursor.take(4))[0]
    require(length == -1 or 0 <= length <= MAX_ARRAY_ELEMENTS, "ARRAY_LENGTH_BOUNDS",
            f"peer array length {length} is negative without being the -1 null marker, or above the bound"
            f" {MAX_ARRAY_ELEMENTS}; trusting it would allocate on an unbounded number")
    return length


def encode_dimensions(count: int, dimensions) -> bytes:
    if dimensions is None:
        return b""
    require(type(dimensions) in (tuple, list) and len(dimensions) > 0, "ARRAY_DIMENSIONS_SHAPE",
            f"array dimensions {dimensions!r} must be a non-empty sequence when supplied")
    require(len(dimensions) <= MAX_DIMENSIONS, "ARRAY_DIMENSION_COUNT",
            f"{len(dimensions)} dimensions exceed the bound {MAX_DIMENSIONS}")
    product = 1
    for entry in dimensions:
        require(type(entry) is int and 0 < entry <= MAX_ARRAY_ELEMENTS, "ARRAY_DIMENSION_RANGE",
                f"dimension {entry!r} is not a positive length")
        product *= entry
    require(product == count, "ARRAY_DIMENSION_PRODUCT",
            f"dimensions {list(dimensions)} multiply to {product} but {count} element(s) are encoded; the"
            " shape and the element count must describe the same array")
    return struct.pack("<i", len(dimensions)) + b"".join(struct.pack("<i", d) for d in dimensions)


def encode_array(type_name: str, values, dimensions=None) -> bytes:
    """Int32 count + elements. -1 is a null array, 0 is an empty one; those are different facts."""
    require(type(values) in (list, tuple), "ARRAY_INPUT_TYPE",
            f"array value is {type(values).__name__}; expected a list or tuple")
    items = list(values)
    require(len(items) <= MAX_ARRAY_ELEMENTS, "ARRAY_LENGTH_BOUNDS",
            f"{len(items)} elements exceed the bound {MAX_ARRAY_ELEMENTS}")
    return (encode_length(len(items)) + b"".join(encode_element(type_name, item) for item in items)
            + encode_dimensions(len(items), dimensions))


def decode_array(type_name: str, cursor: "Cursor", dimensions: bool = False):
    length = decode_length(cursor)
    if length == -1:
        require(not dimensions, "ARRAY_NULL_WITH_DIMENSIONS",
                "a null array (-1) cannot also declare dimensions; the shape of nothing is undefined")
        return None, None
    values = [decode_element(type_name, cursor) for _ in range(length)]
    if not dimensions:
        return values, None
    count = struct.unpack("<i", cursor.take(4))[0]
    require(0 < count <= MAX_DIMENSIONS, "ARRAY_DIMENSION_COUNT",
            f"peer declares {count} dimensions; this subset bounds a Variant at {MAX_DIMENSIONS}")
    dims = tuple(decode_length(cursor) for _ in range(count))
    product = 1
    for entry in dims:
        require(entry > 0, "ARRAY_DIMENSION_RANGE", f"dimension {entry} is not positive")
        product *= entry
    require(product == length, "ARRAY_DIMENSION_PRODUCT",
            f"dimensions {list(dims)} multiply to {product} but the array carries {length} element(s)")
    return values, dims


NULLABLE_SCALARS = frozenset({"String", "ByteString", "NodeId", "QualifiedName", "LocalizedText"})


def encode_variant(value, type_name: str, *, array: bool = False, dimensions=None) -> bytes:
    """Variant = type-id byte (plus array / dimension mask bits) plus the value or values.

    ``value=None`` with ``array=True`` is a null array (length -1); ``value=[]`` is an empty array;
    ``value=None`` on String/ByteString is a null scalar; a null on a numeric scalar refuses, because
    "absent number" and "number zero" are not the same claim.
    """
    require(type_name is not None, "VARIANT_TYPE_REQUIRED",
            "a Variant carries a built-in type identifier; pass type_name=None for the null Variant")
    name = builtin_name(type_name)
    require(name in SCALAR_ENCODERS, "TYPE_CODEC_ABSENT",
            f"data type {type_name!r} resolves to {name}, whose Variant encoding this subset does not carry")
    identifier = BUILTIN_TYPE_IDS[name]
    if dimensions is not None:
        require(array or isinstance(value, (list, tuple)), "VARIANT_DIMENSION_ON_SCALAR",
                f"dimensions {dimensions!r} belong to an array; the value is a scalar")
    if isinstance(value, (list, tuple)) or array:
        body = (encode_length(-1) if value is None
                else encode_array(name, value, dimensions))
        mask = VARIANT_ARRAY | (VARIANT_DIMENSIONS if dimensions is not None else 0)
        return bytes([identifier | mask]) + body
    if value is None:
        require(name in NULLABLE_SCALARS, "VARIANT_NULL_SCALAR",
                f"a null {name} Variant has no encoding; only {sorted(NULLABLE_SCALARS)} carry a null"
                " marker, so a missing number must be reported as no value at all, not as zero")
        return bytes([identifier]) + encode_element(name, None)
    require(dimensions is None, "VARIANT_DIMENSION_ON_SCALAR",
            f"scalar value {value!r} cannot carry dimensions {dimensions!r}")
    return bytes([identifier]) + encode_element(name, value)


def decode_variant(cursor: "Cursor") -> dict:
    """Decode a Variant, reporting its type, value, array shape and null state."""
    tag = cursor.take(1)[0]
    is_array = bool(tag & VARIANT_ARRAY)
    has_dimensions = bool(tag & VARIANT_DIMENSIONS)
    identifier = tag & VARIANT_TYPE_MASK
    require(not (has_dimensions and not is_array), "VARIANT_DIMENSION_ON_SCALAR",
            f"Variant tag 0x{tag:02x} sets the dimensions bit without the array bit")
    if identifier == 0:
        require(not is_array, "VARIANT_NULL_ARRAY_TAG",
                f"Variant tag 0x{tag:02x} combines the null type id with the array bit; a Variant with no"
                " type cannot also claim to be an array of it")
        return {"type_id": 0, "type_name": None, "value": None, "is_array": False, "dimensions": None,
                "null": True, "data_type": None}
    reserved = RESERVED_TYPE_CODES.get(identifier)
    require(reserved is None, "TYPE_CODEC_ABSENT",
            f"Variant type identifier {identifier} is {reserved}, which this subset names but does not"
            " encode; a structure needs a schema, so decoding it would invent a field layout")
    name = BUILTIN_TYPE_NAMES.get(identifier)
    require(name is not None, "VARIANT_TYPE_ID_UNKNOWN",
            f"Variant type identifier {identifier} is not a built-in type this codec knows; known"
            f" identifiers are {sorted(BUILTIN_TYPE_IDS.values())}")
    require(name in SCALAR_DECODERS, "TYPE_CODEC_ABSENT",
            f"type {name} has a known identifier but no decoder in this subset")
    if is_array:
        values, dims = decode_array(name, cursor, dimensions=has_dimensions)
        return {"type_id": identifier, "type_name": name, "value": values, "is_array": True,
                "dimensions": dims, "null": values is None, "data_type": BUILTIN_DATA_TYPE_IDS[name]}
    value = decode_element(name, cursor)
    return {"type_id": identifier, "type_name": name, "value": value, "is_array": False,
            "dimensions": None, "null": value is None, "data_type": BUILTIN_DATA_TYPE_IDS[name]}


def variant_bytes(value, type_name: str, *, array: bool = False, dimensions=None) -> bytes:
    return encode_variant(value, type_name, array=array, dimensions=dimensions)


def read_variant(raw: bytes) -> dict:
    """Decode exactly one Variant from a byte string, refusing leftovers."""
    require(type(raw) is bytes, "INPUT_NOT_BYTES", f"Variant input is {type(raw).__name__}")
    cursor = Cursor(raw)
    record = decode_variant(cursor)
    cursor.require_end("Variant")
    return record


def quality_status(quality: str) -> dict:
    """The severity base code an Edition 6 quality word may carry, plus its decoded report."""
    require(type(quality) is str and quality in QUALITY_CLASSES, "QUALITY_UNKNOWN",
            f"quality {quality!r} names no severity class; expected one of {sorted(QUALITY_CLASSES)}")
    return assert_status_class(STATUS_CLASSES[QUALITY_CLASSES[quality]], quality)


__all__ = ["OpcuaRefusal", "require", "Cursor", "BUILTIN_TYPE_IDS", "BUILTIN_TYPE_NAMES",
           "OAIF_PRIMITIVE_NAMES", "NODE_ID_FORMS", "NULLABLE_SCALARS", "QUALITY_CLASSES",
           "CLASS_QUALITIES", "STATUS_CLASSES", "EPOCH_TICKS", "TICKS_PER_SECOND", "MAX_TICKS",
           "NULL_NODE_ID", "MAX_ARRAY_ELEMENTS", "node_id", "is_null_node_id", "parse_node_id",
           "node_id_text", "encode_node_id", "decode_node_id", "minimal_node_id_encoding",
           "encode_expanded_node_id", "decode_expanded_node_id", "encode_variant", "decode_variant",
           "variant_bytes", "read_variant", "encode_scalar", "decode_scalar", "encode_element",
           "decode_element", "builtin_name", "type_id", "encode_guid", "decode_guid", "encode_string",
           "decode_string", "encode_byte_string", "decode_byte_string", "encode_array", "decode_array",
           "ticks_from_unix", "unix_from_ticks", "iso_from_ticks", "encode_datetime", "decode_datetime",
           "classify_status", "assert_status_class", "quality_status", "encode_localized_text",
           "decode_localized_text", "encode_qualified_name", "decode_qualified_name"]
