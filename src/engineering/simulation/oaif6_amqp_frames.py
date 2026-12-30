# SPDX-License-Identifier: Apache-2.0
"""ZARC's own AMQP 0-9-1 framing layer, keyed to the Edition 6 AMQP row.

What this module is. An encoder and a decoder for the AMQP 0-9-1 wire *framing*
layer: the eight-octet protocol header and its version-refusal law, the frame
envelope (type, u16 channel, u32 size, the frame-end octet 0xCE), chunked-size
negotiation through ``frame_max``, a streaming reader that reassembles a frame
split across small socket reads, the connection/channel/exchange/queue/basic
method families this projection needs, the content-header property-flag law, the
field-table type-tag grammar, and the direct/topic routing laws including
``mandatory`` routing failure and ``basic.return``.

What this module is not, and that sentence is load-bearing. There is no broker
here. Every byte sequence is produced by ZARC's own encoder and consumed by
ZARC's own decoder over ``socket.socketpair()`` local sockets inside one test
process; no peer implementation of any kind participated, and no message was
ever queued, acknowledged or delivered by a real server. ``delivery`` is exactly
the obligation the Edition 6 row lists as lost, and this module keeps naming it
instead of hiding it. Not validated against any AMQP product or toolchain, so no
interoperability, target-behavior, or L1-L4 level is claimed. README.md:19 keeps
serialization and transport as separate claims and only serialization is
exercised here; LANGUAGE.md:46 says mapping acceptance confers no native
protocol support, and nothing here pretends otherwise.

Two spots where ZARC follows the standard rather than a paraphrase. The
frame-end marker of 0-9-1 is the single octet 0xCE, so seven envelope octets
plus one end octet make eight bytes of overhead and a body frame carries at most
``frame_max - 8`` bytes. Field-table keys are short strings, so a key over 255
octets is not inconvenient, it is unencodable, and it refuses.

Bad input never leaves as a stdlib exception type: it arrives as
:class:`AmqpRefusal` with a machine token in ``reason``, so a caller can tell
"this build does not do that" from "those bytes are malformed".
"""
from __future__ import annotations

import math
import struct

__all__ = ["AmqpRefusal", "PROTOCOL_HEADER", "protocol_header", "negotiate_protocol_header",
           "encode_frame", "decode_frame", "FrameReader", "encode_field_table", "decode_field_table",
           "encode_field_value", "decode_field_value", "encode_method", "decode_method", "METHODS",
           "encode_content_header", "decode_content_header", "encode_message", "chunk_body",
           "publish_sequence"]


# --------------------------------------------------------------------------- #
# refusal
# --------------------------------------------------------------------------- #
class AmqpRefusal(ValueError):
    """Typed refusal. ``reason`` is the machine token; the text names the rule held."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        super().__init__(f"{reason}: {detail}")


def require(condition: bool, reason: str, detail: str) -> None:
    if not condition:
        raise AmqpRefusal(reason, detail)


def _whole(value, lo: int, hi: int, name: str, where: str, reason: str) -> None:
    require(type(value) is int and not isinstance(value, bool) and lo <= value <= hi, reason,
            f"{where} {name} is {value!r}: expected an int in {lo}..{hi}")


def _utf8(value, name, where):
    require(type(value) is str, "ARG_TYPE",
            f"{where} {name} is {type(value).__name__}: expected a str to encode as UTF-8")
    try:
        return value.encode("utf-8")
    except UnicodeError as error:
        raise AmqpRefusal("ARG_NOT_UTF8", f"{where} {name} is not encodable: {error}") from error


# --------------------------------------------------------------------------- #
# protocol header and the version-refusal law
# --------------------------------------------------------------------------- #
PROTOCOL_TAG = b"AMQP"
PROTOCOL_ID = 0
VERSION_OCTETS = (0, 9, 1)
HEADER_OCTETS = 8
ID_INDEX = 4
VERSION_INDEX = (5, 6, 7)
PROTOCOL_HEADER = PROTOCOL_TAG + bytes((PROTOCOL_ID,) + VERSION_OCTETS)
PROTOCOL_NAME = "0-9-1"


def protocol_header(version: tuple[int, int, int] | None = None) -> bytes:
    """The start-of-connection header, or the header a caller claims to offer."""
    octets = VERSION_OCTETS if version is None else version
    require(type(octets) is tuple and len(octets) == 3, "VERSION_MALFORMED",
            f"protocol_header version {version!r}: expected a 3-tuple of octets")
    require(all(type(part) is int and 0 <= part <= 255 for part in octets), "VERSION_MALFORMED",
            f"protocol_header version {version!r}: each octet must be an int in 0..255")
    return PROTOCOL_TAG + bytes((PROTOCOL_ID,) + octets)


def version_spelling(raw: bytes) -> str:
    """The dotted version a header states, read out of the header's own octets."""
    return ".".join(str(raw[i]) for i in VERSION_INDEX)


def negotiate_protocol_header(raw: bytes) -> dict:
    """Hold the version law: a foreign version refuses, naming both versions.

    The refusal is the point. A peer offering 0.9.0 or 1.0.0 must not be walked onto
    the 0-9-1 frame layer as though the difference were cosmetic, so the token names
    the version the peer stated and the version ZARC encodes.
    """
    require(type(raw) is bytes, "HEADER_TYPE",
            f"protocol header is {type(raw).__name__}: expected {HEADER_OCTETS} raw octets")
    require(len(raw) >= HEADER_OCTETS, "HEADER_SHORT",
            f"protocol header is {len(raw)} octets: {HEADER_OCTETS} are needed before any version is judged")
    require(raw[:len(PROTOCOL_TAG)] == PROTOCOL_TAG, "HEADER_PREFIX",
            f"protocol header starts with {raw[:4]!r}: expected the four octets {PROTOCOL_TAG!r}")
    require(raw[ID_INDEX] == PROTOCOL_ID, "PROTOCOL_ID_UNSUPPORTED",
            f"peer offers protocol id {raw[ID_INDEX]} in {raw!r}: ZARC speaks id {PROTOCOL_ID} only")
    offered = version_spelling(raw)
    required = ".".join(str(part) for part in VERSION_OCTETS)
    require(tuple(raw[i] for i in VERSION_INDEX) == VERSION_OCTETS, "VERSION_REFUSED",
            f"peer offers AMQP version {offered} ({raw!r}) but ZARC encodes and decodes version {required}"
            f" ({PROTOCOL_NAME}) only; the frame envelope differs, so the connection is refused rather than"
            " continued on a guess")
    return {"schema": "zarc.oaif6-amqp-header/1", "raw_hex": raw.hex(), "protocol_id": PROTOCOL_ID,
            "offered": offered, "standard": PROTOCOL_NAME, "accepted": True,
            "peer_identity": "ZARC_SCRIPTED_PEER_NOT_AN_INDEPENDENT_IMPLEMENTATION"}


# --------------------------------------------------------------------------- #
# field-table type-tag grammar
# --------------------------------------------------------------------------- #
#: ZARC's tag set for the 0-9-1 field-table type codes: tag -> (name, struct, kind).
#: ``None`` struct means the tag is followed by a length-prefixed body the codec
#: handles by name (strings, byte arrays, arrays, tables) or by nothing at all (void).
FIELD_TAGS = {
    "V": ("void", None, "none"),
    "t": ("bool", struct.Struct(">B"), "bool"),
    "b": ("int8", struct.Struct(">b"), "int"),
    "B": ("uint8", struct.Struct(">B"), "int"),
    "U": ("int16", struct.Struct(">h"), "int"),
    "u": ("uint16", struct.Struct(">H"), "int"),
    "I": ("int32", struct.Struct(">i"), "int"),
    "i": ("uint32", struct.Struct(">I"), "int"),
    "L": ("int64", struct.Struct(">q"), "int"),
    "l": ("uint64", struct.Struct(">Q"), "int"),
    "f": ("float", struct.Struct(">f"), "float"),
    "d": ("double", struct.Struct(">d"), "float"),
    "D": ("decimal", struct.Struct(">Bi"), "decimal"),
    "s": ("short-string", None, "str"),
    "S": ("long-string", None, "str"),
    "x": ("byte-array", None, "bytes"),
    "T": ("timestamp", struct.Struct(">Q"), "int"),
    "A": ("array", None, "list"),
    "F": ("table", None, "dict"),
}
#: Inclusive integer ranges per tag, so a signed field cannot smuggle 300 and a
#: uint8 cannot smuggle -1.
FIELD_RANGES = {"b": (-128, 127), "B": (0, 255), "U": (-32768, 32767), "u": (0, 65535),
                "I": (-2**31, 2**31 - 1), "i": (0, 2**32 - 1), "L": (-2**63, 2**63 - 1),
                "l": (0, 2**64 - 1), "T": (0, 2**64 - 1)}
#: The Edition 6 datatype name to the tag that carries it, so a projected value
#: states its type in bytes rather than only in metadata.
DATATYPE_TAGS = {"uint8": "B", "int8": "b", "uint16": "u", "int16": "U", "uint32": "i",
                 "int32": "I", "uint64": "l", "int64": "L", "float": "f", "double": "d",
                 "bool": "t", "timestamp": "T"}
TABLE_DEPTH_LIMIT = 8
TABLE_KEY_LIMIT = 255


def _is_pair(item) -> bool:
    return type(item) is tuple and len(item) == 2 and type(item[0]) is str and len(item[0]) == 1


def encode_field_value(tag: str, value, where: str, depth: int = 0) -> bytes:
    """One tag octet, then exactly the payload that tag's law demands."""
    entry = FIELD_TAGS.get(tag)
    require(entry is not None, "FIELD_TAG_UNKNOWN",
            f"{where} carries value tag {tag!r}: ZARC encodes the tags {sorted(FIELD_TAGS)} and an unknown"
            " tag is refused rather than folded into the nearest one")
    name, packed, kind = entry
    head = tag.encode("ascii")
    if kind == "bool":
        require(type(value) is bool, "FIELD_VALUE_TYPE",
                f"{where} {name} value {value!r}: expected a bool for tag {tag!r}")
        return head + packed.pack(int(value))
    if kind == "none":
        require(value is None, "FIELD_VALUE_TYPE", f"{where} void value {value!r}: expected None")
        return head
    if kind == "int":
        lo, hi = FIELD_RANGES[tag]
        _whole(value, lo, hi, f"tag {tag!r} value", where, "FIELD_VALUE_RANGE")
        return head + packed.pack(value)
    if kind == "decimal":
        require(type(value) is tuple and len(value) == 2 and all(type(part) is int for part in value),
                "FIELD_VALUE_TYPE", f"{where} decimal value {value!r}: expected (scale, unscaled) ints")
        scale, unscaled = value
        _whole(scale, 0, 255, "decimal scale", where, "FIELD_VALUE_RANGE")
        _whole(unscaled, -2**31, 2**31 - 1, "decimal unscaled value", where, "FIELD_VALUE_RANGE")
        return head + packed.pack(scale, unscaled)
    if kind == "float":
        require(type(value) in (int, float) and not isinstance(value, bool), "FIELD_VALUE_TYPE",
                f"{where} {name} value is {type(value).__name__}: expected a number")
        require(math.isfinite(value), "FIELD_VALUE_NOT_FINITE",
                f"{where} {name} value {value!r}: an infinity or NaN has no 0-9-1 float encoding a consumer"
                " can act on, and a projected observation that is not finite is a quality problem the row"
                " states as 'not valid', not a number to ship")
        try:
            raw = packed.pack(value)
        except (OverflowError, struct.error) as error:
            raise AmqpRefusal("FIELD_VALUE_RANGE", f"{where} {name} value {value!r} does not fit: {error}")\
                from error
        back, = packed.unpack(raw)
        require(back == value, "FIELD_VALUE_LOSSY",
                f"{where} {name} value {value!r} would encode to {back!r}: a lossy field value is refused,"
                " never silently rounded")
        return head + raw
    if kind == "str":
        body = _utf8(value, f"{name} {value!r}", where)
        if tag == "s":
            require(len(body) <= TABLE_KEY_LIMIT, "SHORT_STRING_TOO_LONG",
                    f"{where} short string {value!r} is {len(body)} octets: tag 's' carries a one-octet"
                    f" length, so {TABLE_KEY_LIMIT} is the ceiling")
            return head + bytes((len(body),)) + body
        return head + struct.pack(">I", len(body)) + body
    if kind == "bytes":
        require(type(value) is bytes, "FIELD_VALUE_TYPE",
                f"{where} byte array is {type(value).__name__}: expected bytes")
        return head + struct.pack(">I", len(value)) + value
    require(depth < TABLE_DEPTH_LIMIT, "TABLE_TOO_DEEP",
            f"{where} nests past {TABLE_DEPTH_LIMIT} levels: refused as unbounded recursion")
    if kind == "list":
        require(type(value) is list and all(_is_pair(item) for item in value), "FIELD_VALUE_TYPE",
                f"{where} array {value!r}: expected a list of (tag, value) pairs")
        body = b"".join(encode_field_value(inner, held, f"{where}[]", depth + 1)
                        for inner, held in value)
        return head + struct.pack(">I", len(body)) + body
    require(type(value) is dict and all(_is_pair(item) for item in value.values()), "FIELD_VALUE_TYPE",
            f"{where} nested table {value!r}: expected a dict of key to (tag, value)")
    return head + encode_field_table(value, depth + 1, where)


def encode_field_table(table: dict, depth: int = 0, where: str = "table") -> bytes:
    """u32 total length, then each key as a short string followed by its tagged value."""
    require(type(table) is dict, "TABLE_TYPE", f"{where} is {type(table).__name__}: expected a dict")
    require(depth < TABLE_DEPTH_LIMIT, "TABLE_TOO_DEEP",
            f"{where} nests past {TABLE_DEPTH_LIMIT} levels: refused as unbounded recursion")
    out = bytearray()
    for key, item in table.items():
        raw = _utf8(key, "table key", where) if type(key) is str else b""
        require(type(key) is str and 0 < len(raw) <= TABLE_KEY_LIMIT, "TABLE_KEY_INVALID",
                f"{where} key {key!r} is {type(key).__name__} of {len(raw)} octets: a field-table key is a"
                f" short string, so it must be 1..{TABLE_KEY_LIMIT} octets of UTF-8")
        require(_is_pair(item), "FIELD_VALUE_TYPE",
                f"{where} key {key!r} carries {item!r}: expected a (tag, value) pair")
        out += bytes((len(raw),)) + raw + encode_field_value(item[0], item[1], f"{where}[{key!r}]", depth)
    return struct.pack(">I", len(out)) + bytes(out)


def _take(raw: bytes, offset: int, count: int, where: str) -> bytes:
    require(0 <= count <= len(raw) - offset, "FIELD_LENGTH_EXCEEDS_BUFFER",
            f"{where} asks for {count} octets at offset {offset} of a {len(raw)}-octet buffer: the declared"
            " length runs past the end of what the peer sent")
    return raw[offset:offset + count]


def decode_field_value(raw: bytes, offset: int, where: str, depth: int = 0) -> tuple[tuple[str, object], int]:
    """The (tag, value) at ``offset`` and the first octet past it."""
    require(offset < len(raw), "FIELD_TRUNCATED", f"{where} at offset {offset}: no tag octet remains")
    tag = chr(raw[offset])
    entry = FIELD_TAGS.get(tag)
    require(entry is not None, "FIELD_TAG_UNKNOWN",
            f"{where} at offset {offset} carries tag {tag!r}, which is not one of {sorted(FIELD_TAGS)}")
    name, packed, kind = entry
    offset += 1
    if kind == "none":
        return (tag, None), offset
    if kind in ("bool", "int", "decimal", "float"):
        body = _take(raw, offset, packed.size, f"{where} {name}")
        offset += packed.size
        if kind == "bool":
            require(body[0] in (0, 1), "FIELD_BOOL_INVALID",
                    f"{where} bool octet is {body[0]}: 0-9-1 encodes a flag as 0 or 1, nothing else")
            return (tag, body[0] == 1), offset
        parts = packed.unpack(body)
        if kind == "float":
            require(math.isfinite(parts[0]), "FIELD_VALUE_NOT_FINITE",
                    f"{where} {name} arrives from the peer as {parts[0]!r}: ZARC refuses a non-finite float"
                    " off the wire instead of handing a caller an infinity it would have to interpret")
        if kind == "decimal":
            return (tag, (parts[0], parts[1])), offset
        return (tag, parts[0]), offset
    if kind == "str":
        if tag == "s":
            size = _take(raw, offset, 1, f"{where} short string length")[0]
            offset += 1
        else:
            size, = struct.unpack_from(">I", _take(raw, offset, 4, f"{where} long string length"), 0)
            offset += 4
        body = _take(raw, offset, size, f"{where} {name}")
        try:
            return (tag, body.decode("utf-8")), offset + size
        except UnicodeError as error:
            raise AmqpRefusal("FIELD_NOT_UTF8", f"{where} {name} bytes are not UTF-8: {error}") from error
    if kind == "bytes":
        size, = struct.unpack_from(">I", _take(raw, offset, 4, f"{where} byte array length"), 0)
        offset += 4
        return (tag, _take(raw, offset, size, f"{where} byte array")), offset + size
    require(depth < TABLE_DEPTH_LIMIT, "TABLE_TOO_DEEP", f"{where} nests past {TABLE_DEPTH_LIMIT} levels")
    size, = struct.unpack_from(">I", _take(raw, offset, 4, f"{where} {name} length"), 0)
    offset += 4
    body = _take(raw, offset, size, f"{where} {name}")
    if kind == "list":
        items = []
        cursor = 0
        while cursor < size:
            item, cursor = decode_field_value(body, cursor, f"{where} []", depth + 1)
            items.append(item)
        return (tag, items), offset + size
    return (tag, _decode_entries(body, f"{where} nested table", depth + 1)), offset + size


def _decode_entries(raw: bytes, where: str, depth: int) -> dict:
    result = {}
    offset = 0
    while offset < len(raw):
        size = raw[offset]
        require(0 < size <= TABLE_KEY_LIMIT, "TABLE_KEY_INVALID",
                f"{where} key at offset {offset} is {size} octets: a key is a short string of"
                f" 1..{TABLE_KEY_LIMIT} octets, and an empty key names nothing")
        offset += 1
        key = _take(raw, offset, size, f"{where} key").decode("utf-8", "replace")
        offset += size
        entry, offset = decode_field_value(raw, offset, f"{where}[{key!r}]", depth)
        require(key not in result, "TABLE_KEY_DUPLICATE", f"{where} carries key {key!r} twice")
        result[key] = entry
    return result


def decode_field_table(raw: bytes, offset: int = 0, *, where: str = "table",
                       depth: int = 0) -> tuple[dict, int]:
    """The table at ``offset`` and the first octet past it, refusing a short buffer."""
    size, = struct.unpack_from(">I", _take(raw, offset, 4, f"{where} length"), 0)
    offset += 4
    body = _take(raw, offset, size, f"{where}")
    return _decode_entries(body, where, depth + 1), offset + size


# --------------------------------------------------------------------------- #
# frame envelope
# --------------------------------------------------------------------------- #
FRAME_METHOD = 1
FRAME_HEADER = 2
FRAME_BODY = 3
FRAME_HEARTBEAT = 8
FRAME_TYPES = (FRAME_METHOD, FRAME_HEADER, FRAME_BODY, FRAME_HEARTBEAT)
FRAME_TYPE_NAMES = {1: "METHOD", 2: "HEADER", 3: "BODY", 8: "HEARTBEAT"}
FRAME_END = 0xCE
FRAME_ENVELOPE = struct.Struct(">BHI")
#: Seven envelope octets plus the single 0xCE end octet.
FRAME_OVERHEAD = FRAME_ENVELOPE.size + 1
CHANNEL_CONNECTION = 0
DEFAULT_FRAME_MAX = 131072
FRAME_MAX_FLOOR = 4096
FRAME_MAX_CEILING = 2**32 - 1
DEFAULT_CHANNEL_MAX = 2047


def _check_bounds(frame_max: int, channel_max: int) -> None:
    _whole(frame_max, FRAME_OVERHEAD, FRAME_MAX_CEILING, "frame_max", "negotiation",
           "FRAME_MAX_OUT_OF_DOMAIN")
    require(frame_max >= FRAME_MAX_FLOOR, "FRAME_MAX_OUT_OF_DOMAIN",
            f"frame_max {frame_max}: ZARC refuses a chunk ceiling below {FRAME_MAX_FLOOR} because a method"
            " frame plus its envelope must fit in one frame")
    _whole(channel_max, 1, 65535, "channel_max", "negotiation", "CHANNEL_MAX_OUT_OF_DOMAIN")


def _check_channel(channel) -> None:
    require(type(channel) is int and not isinstance(channel, bool) and 0 <= channel <= 65535,
            "CHANNEL_OUT_OF_DOMAIN", f"frame channel {channel!r}: expected an int in 0..65535")


def encode_frame(frame_type: int, channel: int, payload: bytes, *,
                 frame_max: int = DEFAULT_FRAME_MAX) -> bytes:
    """One whole frame: envelope octets, payload, then the single 0xCE end marker."""
    require(frame_type in FRAME_TYPES, "FRAME_TYPE_UNKNOWN",
            f"frame type {frame_type}: expected one of {FRAME_TYPE_NAMES}")
    require(type(payload) is bytes, "PAYLOAD_TYPE",
            f"frame payload is {type(payload).__name__}: expected bytes")
    _check_channel(channel)
    limit = frame_max - FRAME_OVERHEAD
    require(limit >= 0, "FRAME_MAX_TOO_SMALL",
            f"frame_max {frame_max} is below the {FRAME_OVERHEAD}-octet envelope, so nothing can be framed")
    require(len(payload) <= limit, "FRAME_TOO_LARGE",
            f"{FRAME_TYPE_NAMES.get(frame_type, frame_type)} frame on channel {channel} carries"
            f" {len(payload)} payload octets against a negotiated payload ceiling of {limit}: the frame is"
            " over the negotiated maximum and content must be chunked")
    if frame_type == FRAME_HEARTBEAT:
        require(payload == b"" and channel == CHANNEL_CONNECTION, "HEARTBEAT_MALFORMED",
                f"heartbeat carries {len(payload)} octets on channel {channel}: 0-9-1 sends an all-zero"
                " heartbeat with an empty payload on channel 0")
    elif frame_type == FRAME_METHOD:
        require(len(payload) >= 4, "FRAME_TOO_SMALL",
                f"method frame payload is {len(payload)} octets: a method needs at least the u16 class and"
                " u16 method indexes")
    else:
        require(len(payload) > 0, "FRAME_TOO_SMALL",
                f"{FRAME_TYPE_NAMES[frame_type]} frame on channel {channel} has an empty payload: only a"
                " heartbeat may be empty")
    return FRAME_ENVELOPE.pack(frame_type, channel, len(payload)) + payload + bytes((FRAME_END,))


def decode_frame(raw: bytes, offset: int = 0, *, frame_max: int = DEFAULT_FRAME_MAX,
                 channel_max: int = DEFAULT_CHANNEL_MAX, where: str = "frame") -> tuple[dict, int]:
    """The whole frame at ``offset`` as a dict, plus the first octet past it."""
    require(frame_max >= FRAME_OVERHEAD, "FRAME_MAX_TOO_SMALL",
            f"frame_max {frame_max} cannot hold the {FRAME_OVERHEAD}-octet envelope")
    frame_type, channel, size = FRAME_ENVELOPE.unpack(_take(raw, offset, FRAME_ENVELOPE.size,
                                                            f"{where} envelope"))
    require(frame_type in FRAME_TYPES, "FRAME_TYPE_UNKNOWN",
            f"{where} declares frame type {frame_type}: expected one of {list(FRAME_TYPES)}")
    _check_channel(channel)
    require(channel <= channel_max, "CHANNEL_OUT_OF_DOMAIN",
            f"{where} names channel {channel}, above the negotiated channel_max {channel_max}")
    require(size + FRAME_OVERHEAD <= frame_max, "FRAME_TOO_LARGE",
            f"{where} declares {size} payload octets against a negotiated frame_max of {frame_max}: the"
            " peer is oversized for the agreed chunk ceiling")
    require(size > 0 or frame_type == FRAME_HEARTBEAT, "FRAME_TOO_SMALL",
            f"{where} is a {FRAME_TYPE_NAMES[frame_type]} frame with a zero-length payload: only a"
            " heartbeat may be empty")
    if frame_type == FRAME_HEARTBEAT:
        # Fix 1 of the successor pass. ``encode_frame`` refuses a heartbeat that is not all-zero on
        # channel 0, and ``Session.handle`` claims the same law, but the framing gate accepted
        # ``type=8 channel=1 size=4``. A keep-alive ZARC will not build must not be a keep-alive it
        # will answer, or the one place the law is enforced is the one place no caller goes through.
        require(channel == CHANNEL_CONNECTION and size == 0, "HEARTBEAT_MALFORMED",
                f"{where} is a heartbeat on channel {channel} carrying {size} payload octets: 0-9-1 sends"
                f" an all-zero heartbeat on channel {CHANNEL_CONNECTION} with an empty payload, and ZARC's"
                " encoder refuses to build any other, so a peer that sends one is out of step with the"
                " frame stream and is refused rather than answered")
    whole = _take(raw, offset, FRAME_ENVELOPE.size + size + 1, f"{where} body")
    require(whole[-1] == FRAME_END, "FRAME_END_INVALID",
            f"{where} ends with 0x{whole[-1]:02X} instead of 0x{FRAME_END:02X}: the frame-end marker is"
            " wrong, so the size field miscounted the payload or the stream is out of step")
    payload = bytes(whole[FRAME_ENVELOPE.size:-1])
    if frame_type == FRAME_METHOD:
        require(size >= 4, "FRAME_TOO_SMALL",
                f"{where} is a method frame with {size} payload octets: class and method indexes are four")
    return {"type": frame_type, "type_name": FRAME_TYPE_NAMES[frame_type], "channel": channel,
            "size": size, "payload": payload, "raw": bytes(whole)}, offset + FRAME_ENVELOPE.size + size + 1


class FrameReader:
    """Reassembles frames from whatever a socket hands back, however it is split.

    ``receive`` is any callable taking a size and returning bytes -- ``sock.recv``
    in the tests -- so a frame that arrives one octet at a time still decodes, and a
    stream that ends mid-frame refuses as a closed transport rather than returning a
    short dict.
    """

    def __init__(self, receive, *, frame_max: int = DEFAULT_FRAME_MAX,
                 channel_max: int = DEFAULT_CHANNEL_MAX, chunk: int = 65536) -> None:
        require(callable(receive), "TRANSPORT_UNAVAILABLE", "FrameReader needs a callable receive end")
        _check_bounds(frame_max, channel_max)
        _whole(chunk, 1, 1 << 20, "read chunk", "FrameReader", "CHUNK_OUT_OF_DOMAIN")
        self._receive = receive
        self.frame_max = frame_max
        self.channel_max = channel_max
        self.chunk = chunk
        self._buffer = bytearray()
        self.frames_read = 0

    def _fill(self) -> None:
        try:
            data = self._receive(max(self.chunk, FRAME_ENVELOPE.size))
        except OSError as error:
            raise AmqpRefusal("TRANSPORT_UNAVAILABLE", f"the socket read failed: {error}") from error
        require(type(data) is bytes, "TRANSPORT_TYPE",
                f"receive returned {type(data).__name__}: expected bytes")
        require(data != b"", "TRANSPORT_CLOSED",
                f"the peer closed the stream with {len(self._buffer)} buffered octets: an incomplete frame"
                " is never reported as a frame")
        self._buffer += data

    def read_frame(self) -> dict:
        """Block until one whole frame is buffered, then decode it."""
        while len(self._buffer) < FRAME_ENVELOPE.size:
            self._fill()
        _, _, size = FRAME_ENVELOPE.unpack_from(self._buffer, 0)
        total = FRAME_ENVELOPE.size + size + 1
        while len(self._buffer) < total:
            self._fill()
        frame, _ = decode_frame(bytes(self._buffer), 0, frame_max=self.frame_max,
                                channel_max=self.channel_max, where="stream frame")
        del self._buffer[:total]
        self.frames_read += 1
        return frame

    def feed(self, raw: bytes) -> list[dict]:
        """Push bytes in, get the frames they complete. Used for split-read tests."""
        self._buffer += raw
        out = []
        while len(self._buffer) >= FRAME_ENVELOPE.size:
            _, _, size = FRAME_ENVELOPE.unpack_from(self._buffer, 0)
            if len(self._buffer) < FRAME_ENVELOPE.size + size + 1:
                break
            frame, used = decode_frame(bytes(self._buffer), 0, frame_max=self.frame_max,
                                       channel_max=self.channel_max, where="buffered frame")
            del self._buffer[:used]
            out.append(frame)
        return out


# --------------------------------------------------------------------------- #
# method encoding
# --------------------------------------------------------------------------- #
#: Argument codes: o octet, e short (u16), l long (u32), q longlong (u64),
#: b bit, s short string, S long string, F field table.
ARG_CODES = {"o": ">B", "e": ">H", "l": ">I", "q": ">Q"}
ARG_WIDTHS = {"o": 8, "e": 16, "l": 32, "q": 64}
#: (class id, method id) -> (class name, method name, argument spec in wire order).
METHODS = {
    (10, 10): ("connection", "start", (("o", "version-major"), ("o", "version-minor"),
                                       ("F", "server-properties"), ("S", "mechanisms"),
                                       ("S", "locales"))),
    (10, 11): ("connection", "start-ok", (("F", "client-properties"), ("s", "mechanism"),
                                          ("S", "response"), ("s", "locale"))),
    (10, 30): ("connection", "tune", (("e", "channel-max"), ("l", "frame-max"), ("e", "heartbeat"))),
    (10, 31): ("connection", "tune-ok", (("e", "channel-max"), ("l", "frame-max"), ("e", "heartbeat"))),
    (10, 40): ("connection", "open", (("s", "virtual-host"), ("s", "reserved-1"), ("b", "reserved-2"))),
    (10, 41): ("connection", "open-ok", (("s", "reserved-1"),)),
    (10, 50): ("connection", "close", (("e", "reply-code"), ("s", "reply-text"), ("e", "class-id"),
                                       ("e", "method-id"))),
    (10, 51): ("connection", "close-ok", ()),
    (20, 10): ("channel", "open", (("s", "reserved-1"),)),
    (20, 11): ("channel", "open-ok", (("S", "reserved-1"),)),
    (20, 40): ("channel", "close", (("e", "reply-code"), ("s", "reply-text"), ("e", "class-id"),
                                    ("e", "method-id"))),
    (20, 41): ("channel", "close-ok", ()),
    (40, 10): ("exchange", "declare", (("e", "reserved-1"), ("s", "exchange"), ("s", "type"),
                                       ("b", "passive"), ("b", "durable"), ("b", "auto-delete"),
                                       ("b", "internal"), ("b", "no-wait"), ("F", "arguments"))),
    (40, 11): ("exchange", "declare-ok", ()),
    (40, 20): ("exchange", "delete", (("e", "reserved-1"), ("s", "exchange"), ("b", "if-unused"),
                                      ("b", "no-wait"))),
    (40, 21): ("exchange", "delete-ok", ()),
    (50, 10): ("queue", "declare", (("e", "reserved-1"), ("s", "queue"), ("b", "passive"),
                                    ("b", "durable"), ("b", "exclusive"), ("b", "auto-delete"),
                                    ("b", "no-wait"), ("F", "arguments"))),
    (50, 11): ("queue", "declare-ok", (("l", "message-count"), ("l", "consumer-count"))),
    (50, 20): ("queue", "bind", (("e", "reserved-1"), ("s", "queue"), ("s", "exchange"),
                                 ("s", "routing-key"), ("b", "no-wait"), ("F", "arguments"))),
    (50, 21): ("queue", "bind-ok", ()),
    (60, 10): ("basic", "qos", (("l", "prefetch-size"), ("e", "prefetch-count"), ("b", "global"))),
    (60, 11): ("basic", "qos-ok", ()),
    (60, 20): ("basic", "consume", (("e", "reserved-1"), ("s", "queue"), ("s", "consumer-tag"),
                                    ("b", "no-local"), ("b", "no-ack"), ("b", "exclusive"),
                                    ("b", "no-wait"), ("F", "arguments"))),
    (60, 21): ("basic", "consume-ok", (("s", "consumer-tag"),)),
    (60, 40): ("basic", "publish", (("e", "reserved-1"), ("s", "exchange"), ("s", "routing-key"),
                                    ("b", "mandatory"), ("b", "immediate"))),
    (60, 50): ("basic", "return", (("e", "reply-code"), ("s", "reply-text"), ("s", "exchange"),
                                   ("s", "routing-key"))),
    (60, 60): ("basic", "deliver", (("s", "consumer-tag"), ("q", "delivery-tag"), ("b", "redelivered"),
                                    ("s", "exchange"), ("s", "routing-key"))),
    (60, 70): ("basic", "get", (("e", "reserved-1"), ("s", "queue"), ("b", "no-ack"))),
    (60, 71): ("basic", "get-ok", (("q", "delivery-tag"), ("b", "redelivered"), ("s", "exchange"),
                                   ("s", "routing-key"), ("e", "message-count"))),
    (60, 72): ("basic", "get-empty", (("s", "cluster-info"),)),
    (60, 80): ("basic", "ack", (("q", "delivery-tag"), ("b", "multiple"))),
    (60, 90): ("basic", "reject", (("q", "delivery-tag"), ("b", "requeue"))),
    (60, 120): ("basic", "nack", (("q", "delivery-tag"), ("b", "multiple"), ("b", "requeue"))),
}
METHOD_NAMES = {f"{name}.{method}": key for key, (name, method, _) in METHODS.items()}


def method_pair(name: str) -> tuple[int, int]:
    pair = METHOD_NAMES.get(name)
    require(pair is not None, "METHOD_UNKNOWN",
            f"{name!r} is not a method ZARC encodes; the built methods are {sorted(METHOD_NAMES)}")
    return pair


def encode_arguments(spec, args: dict, where: str) -> bytes:
    """Pack method or property arguments in declaration order, bits LSB-first."""
    out = bytearray()
    bits = 0
    count = 0
    for code, name in spec:
        require(name in args, "ARG_MISSING", f"{where} args carry no {name!r}: the method demands it")
        value = args[name]
        if code == "b":
            require(type(value) is bool, "ARG_TYPE",
                    f"{where} {name} is {type(value).__name__}: a bit argument takes a bool")
            bits |= int(value) << count
            count += 1
            if count == 8:
                out += bytes((bits,))
                bits, count = 0, 0
            continue
        if count:
            out += bytes((bits,))
            bits, count = 0, 0
        if code in ARG_CODES:
            _whole(value, 0, (1 << ARG_WIDTHS[code]) - 1, name, where, "ARG_OUT_OF_DOMAIN")
            out += struct.pack(ARG_CODES[code], value)
        elif code == "s":
            body = _utf8(value, name, where)
            require(len(body) <= 255, "SHORT_STRING_TOO_LONG",
                    f"{where} {name} {value!r} is {len(body)} octets: a short string carries one length octet")
            out += bytes((len(body),)) + body
        elif code == "S":
            body = _utf8(value, name, where)
            out += struct.pack(">I", len(body)) + body
        else:
            out += encode_field_table(value, where=f"{where} {name}")
    if count:
        out += bytes((bits,))
    return bytes(out)


def decode_arguments(spec, raw: bytes, offset: int, where: str) -> tuple[dict, int]:
    """Unpack arguments in declaration order; a bit run consumes one octet per eight bits."""
    args = {}
    bits = 0
    count = 0
    held = False
    for code, name in spec:
        if code != "b" and count:
            bits, count, held = 0, 0, False
        if code == "b":
            if not held:
                bits = _take(raw, offset, 1, f"{where} {name} bit octet")[0]
                offset += 1
                held = True
            args[name] = bool((bits >> count) & 1)
            count += 1
            if count == 8:
                bits, count, held = 0, 0, False
        elif code in ARG_CODES:
            size = struct.calcsize(ARG_CODES[code])
            args[name], = struct.unpack_from(ARG_CODES[code], _take(raw, offset, size, f"{where} {name}"), 0)
            offset += size
        elif code == "s":
            size = _take(raw, offset, 1, f"{where} {name} length")[0]
            offset += 1
            args[name] = _take(raw, offset, size, f"{where} {name}").decode("utf-8", "replace")
            offset += size
        elif code == "S":
            size, = struct.unpack_from(">I", _take(raw, offset, 4, f"{where} {name} length"), 0)
            offset += 4
            args[name] = _take(raw, offset, size, f"{where} {name}").decode("utf-8", "replace")
            offset += size
        else:
            args[name], offset = decode_field_table(raw, offset, where=f"{where} {name}")
    return args, offset


def encode_method_frame(class_id: int, method_id: int, args: dict, *,
                        frame_max: int = DEFAULT_FRAME_MAX, channel: int = 1) -> bytes:
    """A whole METHOD frame for one method, framed to the negotiated ceiling."""
    entry = METHODS.get((class_id, method_id))
    require(entry is not None, "METHOD_UNKNOWN",
            f"class {class_id} method {method_id}: not a method ZARC encodes")
    class_name, method, spec = entry
    where = f"{class_name}.{method}"
    require(type(args) is dict, "ARG_TYPE", f"{where} args is {type(args).__name__}: expected a dict")
    declared = {name for _, name in spec}
    require(set(args) <= declared, "ARG_UNKNOWN",
            f"{where} args carry {sorted(set(args) - declared)}: the method declares {sorted(declared)}")
    payload = struct.pack(">HH", class_id, method_id) + encode_arguments(spec, args, where)
    require(len(payload) + FRAME_OVERHEAD <= frame_max, "FRAME_TOO_LARGE",
            f"{where} needs {len(payload)} payload octets against frame_max {frame_max}: a method frame is"
            " never chunked, so the ceiling must grow")
    return encode_frame(FRAME_METHOD, channel, payload, frame_max=frame_max)


def encode_method(name: str, args: dict, *, channel: int = 1, frame_max: int = DEFAULT_FRAME_MAX) -> bytes:
    """The frame for ``"basic.publish"`` and friends: name, arguments, channel, ceiling."""
    class_id, method_id = method_pair(name)
    return encode_method_frame(class_id, method_id, args, channel=channel, frame_max=frame_max)


def decode_method(payload: bytes, *, where: str = "frame") -> dict:
    require(len(payload) >= 4, "FRAME_TOO_SMALL",
            f"{where} method payload is {len(payload)} octets: class and method indexes are four")
    class_id, method_id = struct.unpack_from(">HH", payload, 0)
    entry = METHODS.get((class_id, method_id))
    require(entry is not None, "METHOD_UNKNOWN",
            f"{where} names class {class_id} method {method_id}: ZARC decodes no such method; known pairs"
            f" for those indexes are {sorted(key for key in METHODS if key[0] == class_id)}")
    class_name, method, spec = entry
    args, offset = decode_arguments(spec, payload, 4, f"{where} {class_name}.{method}")
    require(offset == len(payload), "ARG_TRAILING",
            f"{class_name}.{method} leaves {len(payload) - offset} octets after its declared arguments:"
            " trailing bytes are a framing error, not an extension ZARC may ignore")
    return {"class_id": class_id, "class": class_name, "method_id": method_id, "method": method,
            "name": f"{class_name}.{method}", "args": args}


# --------------------------------------------------------------------------- #
# content header and body frames
# --------------------------------------------------------------------------- #
#: basic-class properties in wire order. The presence bit for index i is
#: ``1 << (15 - i)``, so content-type owns the most significant bit.
PROPERTIES = (("content-type", "s"), ("content-encoding", "s"), ("headers", "F"),
              ("delivery-mode", "o"), ("priority", "o"), ("correlation-id", "s"), ("reply-to", "s"),
              ("expiration", "s"), ("message-id", "s"), ("timestamp", "q"), ("type", "s"),
              ("user-id", "s"), ("app-id", "s"))
PROPERTY_BITS = {name: 1 << (15 - index) for index, (name, _) in enumerate(PROPERTIES)}
PROPERTY_CODES = dict(PROPERTIES)
CONTENT_CLASS_IDS = {"basic": 60}
CONTENT_WEIGHT = 0
CONTENT_HEADER_FIXED = 14


def encode_content_header(class_id: int, properties: dict, body_size: int, *,
                          frame_max: int = DEFAULT_FRAME_MAX, channel: int = 1) -> bytes:
    """HEADER frame: class, weight, body size, presence bits, then only present values."""
    require(class_id == CONTENT_CLASS_IDS["basic"], "CLASS_UNKNOWN",
            f"content header class {class_id}: ZARC carries content for the basic class (60) only")
    _whole(body_size, 0, 2**64 - 1, "body size", "content header", "BODY_SIZE_OUT_OF_DOMAIN")
    require(type(properties) is dict, "ARG_TYPE", "content properties must be a dict")
    require(set(properties) <= set(PROPERTY_CODES), "PROPERTY_UNKNOWN",
            f"content properties {sorted(set(properties) - set(PROPERTY_CODES))}: basic declares"
            f" {sorted(PROPERTY_CODES)}")
    flags = 0
    spec = []
    held = {}
    for name, code in PROPERTIES:
        value = properties.get(name)
        if value is not None:
            flags |= PROPERTY_BITS[name]
            spec.append((code, name))
            held[name] = value
    payload = struct.pack(">HHQH", class_id, CONTENT_WEIGHT, body_size, flags)
    payload += encode_arguments(tuple(spec), held, "content properties")
    return encode_frame(FRAME_HEADER, channel, payload, frame_max=frame_max)


def decode_content_header(payload: bytes, *, where: str = "frame") -> dict:
    require(len(payload) >= CONTENT_HEADER_FIXED, "FRAME_TOO_SMALL",
            f"{where} content header payload is {len(payload)} octets: class, weight, body size and"
            " property flags alone are fourteen")
    class_id, weight, body_size, flags = struct.unpack_from(">HHQH", payload, 0)
    require(class_id == CONTENT_CLASS_IDS["basic"], "CLASS_UNKNOWN",
            f"{where} content header names class {class_id}: only basic (60) carries content here")
    require(weight == CONTENT_WEIGHT, "WEIGHT_INVALID",
            f"{where} content header weight is {weight}: 0-9-1 reserves weight and ZARC sends zero")
    offset = CONTENT_HEADER_FIXED
    properties = {}
    for name, code in PROPERTIES:
        if not flags & PROPERTY_BITS[name]:
            continue
        require(offset < len(payload), "PROPERTY_ABSENT",
                f"{where} sets the presence bit for {name!r} but the header ends at offset {offset}: a"
                " flag that promises a field must be followed by that field")
        probe, moved = decode_arguments(((code, name),), payload, offset, f"{where} {name}")
        properties[name] = probe[name]
        offset = moved
    require(offset == len(payload), "PROPERTY_TRAILING",
            f"{where} leaves {len(payload) - offset} octets after the properties its flags promised:"
            " trailing content-header bytes are a framing error")
    return {"class_id": class_id, "weight": weight, "body-size": body_size, "flags": flags,
            "properties": properties}


def chunk_body(body: bytes, frame_max: int) -> list[bytes]:
    """Split a body across as many BODY frames as the negotiated ceiling allows."""
    require(type(body) is bytes, "PAYLOAD_TYPE", "body must be bytes")
    limit = frame_max - FRAME_OVERHEAD
    require(limit >= 1, "FRAME_MAX_TOO_SMALL", f"frame_max {frame_max} leaves no room for a body octet")
    return [body[i:i + limit] for i in range(0, len(body), limit)] if body else []


def encode_message(channel: int, properties: dict, body: bytes, *, class_id: int = 60,
                   frame_max: int = DEFAULT_FRAME_MAX) -> list[bytes]:
    """Content header frame plus the chunked body frames that carry one message."""
    frames = [encode_content_header(class_id, properties, len(body), frame_max=frame_max, channel=channel)]
    frames += [encode_frame(FRAME_BODY, channel, piece, frame_max=frame_max)
               for piece in chunk_body(body, frame_max)]
    return frames


def publish_sequence(channel: int, exchange: str, routing_key: str, properties: dict, body: bytes, *,
                     frame_max: int = DEFAULT_FRAME_MAX, mandatory: bool = False,
                     immediate: bool = False) -> list[bytes]:
    """The three-part wire sequence for one message: publish method, header, body frames."""
    return ([encode_method("basic.publish", {"reserved-1": 0, "exchange": exchange,
                                             "routing-key": routing_key, "mandatory": mandatory,
                                             "immediate": immediate},
                           channel=channel, frame_max=frame_max)]
            + encode_message(channel, properties, body, frame_max=frame_max))


