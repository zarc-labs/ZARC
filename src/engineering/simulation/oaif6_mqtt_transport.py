# SPDX-License-Identifier: Apache-2.0
"""ZARC Edition 6 MQTT 3.1.1 control-packet wire codec, standard library only.

This module encodes and decodes the MQTT 3.1.1 control-packet set ZARC needs for an
Edition 6 event exchange: CONNECT (with will), CONNACK, PUBLISH at QoS 0 and QoS 1, PUBACK,
SUBSCRIBE, SUBACK, UNSUBSCRIBE, UNSUBACK, PINGREQ, PINGRESP and DISCONNECT. It carries the
fixed-header builder, the remaining-length varint including its 127/128, 16383/16384 and
268435455 boundaries, the packet-identifier presence rules, topic-name versus topic-filter
validation with the ``+``/``#`` placement rules, and a streaming reader that reassembles
packets from arbitrarily chunked bytes.

Two things this module refuses to pretend. First, scope: no MQTT broker exists in this
repository and none is contacted. Every byte here is ZARC-encoded and ZARC-decoded against
itself, so this is a wire codec, not target interoperability, not broker behaviour and not
conformance to any external test suite. Second, edition: the pinned Edition 6 row names OAIF
``edition`` ``5.0``, which is an OAIF mapping axis and is *not* MQTT 5. The wire protocol
spoken here is MQTT 3.1.1, protocol level 4, and a level-5 connect is refused rather than
reinterpreted.

ZARC payload law (not an MQTT law): MQTT 3.1.1 section 2.3.3 defines the PUBLISH payload as
opaque application bytes and prescribes no encoding for them. The encoding below is therefore
ZARC's own law, pinned as ``zarc.oaif6-mqtt-payload/1``: signed and unsigned integers and
IEEE-754 binary32/binary64 are big-endian (network byte order) at their exact declared width
with no padding; a ``bool`` is one byte that is 0x00 or 0x01; a ``string`` is raw UTF-8 with
no length prefix because the packet framing already carries the length; ``bytes`` is the value
verbatim. Integers must fit the declared width and floats must be exactly representable, else
the packet is refused instead of silently rounded. No MQTT payload library is imported or
followed, and none is needed.

Where a rule is stricter than, or merely chosen by, MQTT 3.1.1 it is labelled a ZARC law in
the docstring of the function enforcing it, so no reader mistakes ZARC's choice for the
normative text.
"""
from __future__ import annotations

import math
import struct

#: The only protocol name and level this codec speaks. Section 3.1.2.1 fixes the name and
#: section 3.1.2.2 fixes the level at 4 for MQTT 3.1.1.
PROTOCOL_NAME = b"MQTT"
PROTOCOL_LEVEL = 4
PROTOCOL_VERSION = "MQTT 3.1.1"

CONNECT, CONNACK, PUBLISH, PUBACK, PUBREC, PUBREL, PUBCOMP = 1, 2, 3, 4, 5, 6, 7
SUBSCRIBE, SUBACK, UNSUBSCRIBE, UNSUBACK, PINGREQ, PINGRESP, DISCONNECT = 8, 9, 10, 11, 12, 13, 14

#: The QoS 2 handshake packets. ZARC does not implement QoS 2 at all, so both directions
#: refuse them explicitly instead of downgrading a QoS 2 publish to QoS 1.
QOS_TWO_TYPES = (PUBREC, PUBREL, PUBCOMP)

TYPE_NAMES = {CONNECT: "CONNECT", CONNACK: "CONNACK", PUBLISH: "PUBLISH", PUBACK: "PUBACK", PUBREC: "PUBREC",
    PUBREL: "PUBREL", PUBCOMP: "PUBCOMP", SUBSCRIBE: "SUBSCRIBE", SUBACK: "SUBACK", UNSUBSCRIBE: "UNSUBSCRIBE",
    UNSUBACK: "UNSUBACK", PINGREQ: "PINGREQ", PINGRESP: "PINGRESP", DISCONNECT: "DISCONNECT"}
NAME_TYPES = {name: kind for kind, name in TYPE_NAMES.items()}
CODEC_TYPES = tuple(kind for kind in TYPE_NAMES if kind not in QOS_TWO_TYPES)

#: Section 2.2.3 allows at most four continuation bytes, so 268435455 is the ceiling.
MAX_REMAINING_LENGTH = 268_435_455
#: Sections 1.2.4 and 4.7: a UTF-8 string is prefixed by two length bytes.
MAX_STRING_BYTES = 65_535
#: Section 2.3.1: a packet identifier is never zero and never exceeds two bytes.
MAX_PACKET_ID = 65_535
#: The QoS values this codec encodes. Section 2.2.2 reserves QoS 3.
SUPPORTED_QOS = (0, 1)
#: ZARC's own bound on one subscription packet, not a protocol rule.
MAX_SUBSCRIPTIONS = 64
#: ZARC's own bound on a buffered packet, so a hostile varint cannot allocate freely.
MAX_PACKET_BYTES = 1024 * 1024

#: The exact low nibble a fixed header must carry for types whose flags are not information.
#: Sections 3.8.1 and 3.10.1 require 0b0010 for SUBSCRIBE and UNSUBSCRIBE; every other type
#: here must be 0. PUBLISH is absent because its flags are its own three axes.
FIXED_FLAGS = {CONNECT: (0,), CONNACK: (0,), PUBACK: (0,), SUBACK: (0,), UNSUBACK: (0,),
               PINGREQ: (0,), PINGRESP: (0,), DISCONNECT: (0,), SUBSCRIBE: (0x02,),
               UNSUBSCRIBE: (0x02,)}

#: The code points section 1.2.4 forbids inside any UTF-8 encoded string.
FORBIDDEN_CODE_POINTS = frozenset({0x0000, 0xFFFE, 0xFFFF} | set(range(0xD800, 0xE000)))
#: Section 3.2.2 connect return codes, spelled so a caller names a value not a magic number.
CONNACK_CODES = (0, 1, 2, 3, 4, 5)
#: Section 3.9.3 subscription return codes; 0x80 is the only failure spelling.
SUBACK_CODES = (0, 1, 2, 0x80)

#: ZARC's Edition 6 topic namespace. Both levels are lowercase because MQTT topic names are
#: case sensitive, so the mapping must be derived deterministically from the row.
TOPIC_NAMESPACE = ("zarc", "oaif6")
#: The name of the payload law this module implements, recorded in every Edition 6 artifact.
PAYLOAD_LAW = "zarc.oaif6-mqtt-payload/1"

#: The Edition 6 primitives this codec can carry as a PUBLISH payload, as (width, struct code).
#: The tuple under the pinned MQTT row needs ``uint16``; the rest are the sibling widths of the
#: same ZARC law, so a row re-pinned to another primitive does not need a second codec.
PAYWIDTH = {"uint8": (1, "B"), "uint16": (2, "H"), "uint32": (4, "I"), "uint64": (8, "Q"),
            "int8": (1, "b"), "int16": (2, "h"), "int32": (4, "i"), "int64": (8, "q"),
            "float32": (4, "f"), "float64": (8, "d")}
#: The non-numeric Edition 6 primitives, spelled out so the refusal message can name them.
PAYLOAD_OTHER = ("bool", "string", "bytes")


class MqttTransportRefusal(ValueError):
    """Refusal type. ``reason`` is the machine token and ``missing_authority`` names what would
    have to exist (a broker, a normative payload law) for the request to succeed, so a caller
    separates "ZARC forbids this" from "ZARC has not written this"."""

    def __init__(self, reason, detail, missing_authority=""):
        self.reason = reason
        self.missing_authority = missing_authority
        super().__init__(f"{reason}: {detail}" + (f" Missing authority: {missing_authority}." if
            missing_authority else ""))


def require(condition, reason, detail):
    if not condition:
        raise MqttTransportRefusal(reason, detail)


def is_sequence(value):
    """True for the list-or-tuple shapes a control packet carries and for nothing else."""
    return isinstance(value, (list, tuple))


def is_buffer(value):
    """True for any bytes-like object the reader can consume without re-encoding it."""
    return isinstance(value, (bytes, bytearray, memoryview))


def string_bytes(value, where):
    """Encode a control-packet string per section 1.2.4, refusing the forbidden code points."""
    require(type(value) is str, "STRING_TYPE_INVALID",
        f"{where} is {type(value).__name__}: invalid control-packet string; expected str")
    banned = sorted({ord(c) for c in value} & FORBIDDEN_CODE_POINTS)
    require(not banned, "STRING_CODE_POINT_FORBIDDEN",
        f"{where} contains code points {['U+%04X' % c for c in banned]}: forbidden content;" " section 1.2.4 rejects U+0000, the surrogate range and U+FFFE/FFFF")
    raw = value.encode("utf-8")
    require(len(raw) <= MAX_STRING_BYTES, "STRING_TOO_LONG",
        f"{where} encodes to {len(raw)} bytes: overlong string; section 1.2.4 caps a UTF-8" f" string at {MAX_STRING_BYTES} bytes")
    return raw


def encode_text(value, where):
    """Two-byte big-endian length followed by the UTF-8 bytes (section 1.2.4)."""
    raw = string_bytes(value, where)
    return struct.pack("!H", len(raw)) + raw


def decode_text(raw, offset, where):
    """Return (value, next offset); a short prefix is a truncation, never a guess."""
    require(0 <= offset <= len(raw), "STRING_OFFSET_INVALID",
        f"{where} offset {offset} against {len(raw)} bytes: offset outside the packet body")
    require(len(raw) - offset >= 2, "PACKET_TRUNCATED",
        f"{where} at offset {offset} of a {len(raw)}-byte packet: truncated string; expected the" " two length bytes section 1.2.4 puts before every string")
    body, next_offset = decode_bytes(raw, offset, where)
    try:
        value = body.decode("utf-8")
    except UnicodeError as error:
        raise MqttTransportRefusal("STRING_NOT_UTF8",
            f"{where} body {body!r}: undecodable string; section 1.2.4" f" requires well-formed UTF-8 ({error})") from error
    banned = sorted({ord(c) for c in value} & FORBIDDEN_CODE_POINTS)
    require(not banned, "STRING_CODE_POINT_FORBIDDEN",
        f"{where} decodes with code points {['U+%04X' % c for c in banned]}: forbidden content;" " section 1.2.4 rejects NUL, surrogates and U+FFFE/FFFF")
    return value, next_offset


def decode_bytes(body, offset, where):
    """Return (raw, next offset) for a length-prefixed binary field."""
    require(len(body) - offset >= 2, "PACKET_TRUNCATED",
        f"{where} at offset {offset} of a {len(body)}-byte body: truncated binary field;" " expected the two length bytes of section 1.2.4")
    size = struct.unpack_from("!H", body, offset)[0]
    start = offset + 2
    require(len(body) - start >= size, "PACKET_TRUNCATED",
        f"{where} declares {size} bytes at offset {offset} but only {len(body) - start} remain:" " truncated binary field; expected the whole declared body")
    return body[start:start + size], start + size


def encode_length(value):
    """Remaining length as the 1..4 byte varint of section 2.2.3.

    ZARC law: the minimal encoding only. A padded varint such as ``80 00`` for zero is
    refused here rather than accepted as a legal reading of the same number.
    """
    require(type(value) is int and not isinstance(value, bool), "LENGTH_TYPE_INVALID",
        f"remaining length is {type(value).__name__}: invalid length; expected int")
    require(0 <= value <= MAX_REMAINING_LENGTH, "LENGTH_OUT_OF_RANGE",
        f"remaining length {value}: out of range; section 2.2.3 allows 0..{MAX_REMAINING_LENGTH}" " in at most four bytes")
    out = bytearray()
    rest = value
    while True:
        digit = rest % 128
        rest //= 128
        out.append(digit | 0x80 if rest > 0 else digit)
        if rest == 0:
            return bytes(out)


def decode_length(raw, offset):
    """Return (value, next offset) for a varint, refusing a truncated, padded or oversized one."""
    require(0 <= offset < len(raw), "PACKET_TRUNCATED",
        f"remaining length at offset {offset} of a {len(raw)}-byte buffer: empty packet;" " expected a fixed header followed by at least one remaining-length byte")
    value, shift, size = 0, 1, 0
    while True:
        require(offset + size < len(raw), "PACKET_TRUNCATED",
            f"remaining length varint at offset {offset} runs past the end of a {len(raw)}-byte" " buffer: truncated packet; the continuation bit of section 2.2.3 was set in a byte" " that never arrives")
        byte = raw[offset + size]
        value += (byte & 0x7F) * shift
        size += 1
        if not byte & 0x80:
            break
        require(size < 4, "LENGTH_TOO_LONG",
            f"remaining length varint at offset {offset} exceeds four continuation bytes:" " oversized packet; section 2.2.2 caps the encoding at four bytes")
        shift *= 128
    require(value <= MAX_REMAINING_LENGTH, "LENGTH_OUT_OF_RANGE",
        f"remaining length {value} decoded at offset {offset}: out of range; section 2.2.3" f" allows at most {MAX_REMAINING_LENGTH}")
    encoded = encode_length(value)
    require(len(encoded) == size, "LENGTH_NOT_CANONICAL",
        f"remaining length {value} written in {size} byte(s) as" f" {bytes(raw[offset:offset + size]).hex()}: padded varint; ZARC's law is the minimal" " encoding, so the value must round-trip to the same bytes")
    return value, offset + size


def fixed_header(kind, flags, body, where):
    """Assemble fixed header plus varint remaining length plus body, refusing an oversized packet."""
    require(kind in TYPE_NAMES, "PACKET_TYPE_UNSUPPORTED",
        f"{where} packet type {kind!r}: unknown control packet; section 2.2.1 defines types 1..14" f" and ZARC encodes {sorted(CODEC_TYPES)}")
    require(kind not in QOS_TWO_TYPES, "QOS_UNSUPPORTED",
        f"{where} packet type {TYPE_NAMES[kind]}: QoS 2 handshake unsupported; ZARC encodes QoS 0" " and QoS 1 only and refuses rather than silently downgrading")
    require(type(flags) is int and 0 <= flags <= 0x0F, "PACKET_FLAGS_INVALID",
        f"{where} header flags {flags!r}: invalid flag nibble; expected an int in 0..15")
    allowed = FIXED_FLAGS.get(kind)
    if allowed is not None:
        require(flags in allowed, "PACKET_FLAGS_INVALID",
            f"{where} {TYPE_NAMES[kind]} with header flags 0x{flags:02X}: reserved bits set; the" f" low nibble must be one of {['0x%02X' % v for v in allowed]}")
    require(len(body) <= MAX_REMAINING_LENGTH, "LENGTH_OUT_OF_RANGE",
        f"{where} body is {len(body)} bytes: packet exceeds the remaining-length ceiling of" f" {MAX_REMAINING_LENGTH} bytes")
    return bytes([kind << 4 | flags]) + encode_length(len(body)) + body


def check_packet_id(packet_id, where):
    """Section 2.3.1: a packet identifier is an int in 1..65535 and zero is reserved."""
    require(type(packet_id) is int and not isinstance(packet_id, bool) and 1 <= packet_id <= MAX_PACKET_ID,
        "PACKET_ID_OUT_OF_RANGE",
        f"{where} packet identifier {packet_id!r}: invalid packet identifier; section 2.3.1" f" requires an int in 1..{MAX_PACKET_ID} and reserves zero")
    return packet_id


def validate_topic_name(name):
    """Validate a PUBLISH topic *name*, where no wildcard is legal at all (section 4.7).

    ZARC law on top of the spec: a zero-byte name is refused, and an empty interior level
    (``a//b``) is accepted, because section 4.7.1.1 permits an empty topic level in a name
    while warning that it makes the topic invisible to the ``#`` filter.
    """
    string_bytes(name, "topic name")
    require(name, "TOPIC_EMPTY",
        "topic name is zero bytes: empty topic name; ZARC's law refuses a PUBLISH whose topic" " carries no level at all, since no filter can address it")
    require("+" not in name and "#" not in name, "WILDCARD_IN_TOPIC_NAME",
        f"topic name {name!r}: wildcard in a publish topic; section 4.7 forbids '+' and '#' in a" " topic name and legalizes them only in a topic filter")
    return name


def validate_topic_filter(pattern):
    """Validate a SUBSCRIBE topic *filter*: wildcards are legal, but only in place (section 4.7)."""
    string_bytes(pattern, "topic filter")
    require(pattern, "TOPIC_EMPTY",
        "topic filter is zero bytes: empty subscription filter; a filter must name at least one" " level before it can match anything")
    levels = pattern.split("/")
    require(not levels[0].startswith("$"), "SYS_FILTER_REFUSED",
        f"topic filter {pattern!r} leads its first level with '$': refused; brokers reserve the" " '$' prefix for their own $SYS namespace, so reading it needs that broker's operator as" " an external authority rather than ZARC guessing it")
    for index, level in enumerate(levels):
        require("#" not in level or (level == "#" and index == len(levels) - 1),
            "MULTILEVEL_WILDCARD_MISPLACED",
            f"topic filter {pattern!r} level {index} {level!r}: misplaced multi-level wildcard;" " section 4.7.1.2 allows '#' only alone in the final level")
        require("+" not in level or level == "+", "SINGLE_LEVEL_WILDCARD_MISPLACED",
            f"topic filter {pattern!r} level {index} {level!r}: misplaced single-level wildcard;" " section 4.7.1.2 allows '+' only as a whole level")
    return pattern


def topic_matches(pattern, name):
    """Subscription matching per section 4.7.1.2, evaluated on ZARC's own decoded bytes."""
    require(type(pattern) is str and type(name) is str, "TOPIC_TYPE_INVALID",
        f"topic_matches pattern is {type(pattern).__name__} and name is {type(name).__name__}:" " matching needs two str values")
    wanted, observed = pattern.split("/"), name.split("/")
    for index, level in enumerate(wanted):
        if level == "#":
            return index == len(wanted) - 1
        if index >= len(observed):
            return False
        if level != "+" and level != observed[index]:
            return False
    return len(wanted) == len(observed)


def normalize_level(value, where):
    """Fold one Edition 6 axis into a lowercase, separator-free topic level."""
    require(type(value) is str and value.strip(), "MAPPING_AXIS_INVALID",
        f"mapping {where} {value!r}: invalid mapping axis; expected a non-empty str read from" " the pinned Edition 6 row")
    level = value.strip().lower().replace(" ", "-")
    require(level and "+" not in level and "#" not in level and "/" not in level and not level.startswith("$")
        and not any(ord(c) in FORBIDDEN_CODE_POINTS for c in level), "MAPPING_LEVEL_INVALID",
        f"mapping {where} {value!r} normalizes to topic level {level!r}: unusable level; an" " Edition 6 axis must fold to a non-empty level with no separator, no wildcard and no" " '$' lead")
    return level


def selector_to_topic(selector, *, target, edition):
    """Map an Edition 6 selector onto a ZARC MQTT topic name: ``zarc/oaif6/<target>/<edition>/<selector>``.

    Nothing about the Edition 6 MQTT row is spelled as a literal here. The caller passes the
    triple it read from the pinned ledger, so the topic exists because the row does. A selector
    is already ``/``-separated, so its levels are carried through unchanged after the topic-name
    rules reject any wildcard inside them.
    """
    validate_topic_name(selector)
    levels = list(TOPIC_NAMESPACE) + [normalize_level(target, "target"), normalize_level(edition, "edition")]
    topic = "/".join(levels + [selector])
    validate_topic_name(topic)
    require(len(string_bytes(topic, "mapped topic")) <= MAX_STRING_BYTES, "TOPIC_TOO_LONG",
        f"mapped topic is too long after namespacing; section 1.2.4 caps a UTF-8 string at" f" {MAX_STRING_BYTES} bytes")
    return topic


def topic_to_selector(topic):
    """Inverse of :func:`selector_to_topic`; a topic outside the namespace refuses."""
    validate_topic_name(topic)
    levels = topic.split("/")
    depth = len(TOPIC_NAMESPACE) + 2
    require(len(levels) > depth and tuple(levels[:depth - 2]) == TOPIC_NAMESPACE, "TOPIC_NAMESPACE_MISMATCH",
        f"topic {topic!r} is not under {'/'.join(TOPIC_NAMESPACE)} with a target and an edition" " level: unmappable topic; only the ZARC Edition 6 namespace round-trips to a selector," " and a foreign topic has no row to resolve against")
    return {"target_level": levels[2], "edition_level": levels[3], "selector": "/".join(levels[depth:])}


def check_qos(qos, where):
    """QoS 2 refuses loudly: a downgrade would change the delivery claim the tuple makes."""
    require(type(qos) is int and not isinstance(qos, bool), "QOS_TYPE_INVALID",
        f"{where} qos is {type(qos).__name__}: invalid QoS; expected int")
    require(qos != 2, "QOS_UNSUPPORTED",
        f"{where} requests QoS 2: unsupported delivery class; ZARC implements QoS 0 and 1 only" " and refuses instead of downgrading, because a silent downgrade would publish an" " at-least-once guarantee as at-most-once")
    require(qos in SUPPORTED_QOS, "QOS_RESERVED",
        f"{where} requests QoS {qos}: reserved value; section 2.2.2 reserves QoS 3 and ZARC" f" encodes {list(SUPPORTED_QOS)}")
    return qos


def encode_qos_row(qos, retain, dup, where):
    """PUBLISH header flags as ``DUP<<3 | QoS<<1 | RETAIN`` (section 3.3.1)."""
    check_qos(qos, where)
    require(type(retain) is bool and type(dup) is bool, "PUBLISH_FLAG_TYPE_INVALID",
        f"{where} retain is {type(retain).__name__} and dup is {type(dup).__name__}: invalid" " PUBLISH flags; expected bool for both")
    require(not dup or qos > 0, "DUP_FLAG_INVALID",
        f"{where} sets DUP at QoS {qos}: illegal flag combination; section 3.6.1 requires DUP" " to be zero for a QoS 0 message")
    return (int(dup) << 3) | (qos << 1) | int(retain)


def decode_qos_row(flags, where):
    """Split PUBLISH header flags, refusing a reserved QoS or a stray DUP."""
    dup, qos, retain = (flags >> 3) & 1, (flags >> 1) & 0x03, flags & 1
    require(qos != 2, "QOS_UNSUPPORTED",
        f"{where} arrives with QoS 2 in the header: unsupported delivery class; ZARC refuses a" " QoS 2 PUBLISH rather than decoding it as QoS 1, and it never emits PUBREC/PUBREL/PUBCOMP")
    require(qos in SUPPORTED_QOS, "QOS_RESERVED",
        f"{where} arrives with reserved QoS {qos} in the header: invalid delivery class;" " section 2.2.2 reserves the value 3")
    require(not dup or qos > 0, "DUP_FLAG_INVALID",
        f"{where} sets DUP at QoS {qos}: illegal flag combination; section 3.6.1 requires DUP" " to be zero at QoS 0")
    return bool(dup), qos, bool(retain)


def encode_frame(packet):
    """Encode one packet dict into the exact MQTT 3.1.1 bytes for it.

    The recognized keys of each type are checked exhaustively: an unknown or misspelled key is
    a refusal, so a typo cannot quietly drop a will, a credential or a packet identifier.
    """
    require(type(packet) is dict, "PACKET_SHAPE_INVALID",
        f"encode_frame packet is {type(packet).__name__}: invalid packet; expected a dict")
    name = packet.get("type")
    require(type(name) is str and name in NAME_TYPES, "PACKET_TYPE_UNSUPPORTED",
        f"packet type {name!r}: unknown control packet; expected one of {sorted(NAME_TYPES)}")
    kind = NAME_TYPES[name]
    require(kind not in QOS_TWO_TYPES, "QOS_UNSUPPORTED",
        f"{name}: QoS 2 handshake packet unsupported; ZARC encodes QoS 0 and QoS 1 only")
    extra = sorted(set(packet) - KEYS[kind] - {"type"})
    require(not extra, "PACKET_KEYS_UNKNOWN",
        f"{name} carries unknown keys {extra}: invalid packet; expected only {sorted(KEYS[kind])}")
    missing = sorted(MANDATORY[kind] - set(packet))
    require(not missing, "PACKET_KEY_MISSING",
        f"{name} omits the required fields {missing}: incomplete packet; a dict missing a field is"
        " refused rather than encoded with a default that silently changes the wire")
    return BUILDERS[kind](packet)


def _encode_connect(packet):
    name = "CONNECT"
    client_id, keep_alive = packet["client_id"], packet["keep_alive"]
    clean_session = packet.get("clean_session", True)
    require(type(clean_session) is bool, "CLEAN_SESSION_TYPE_INVALID",
        f"{name} clean_session is {type(clean_session).__name__}: invalid flag; expected bool")
    # The ceiling is the two-byte Keep Alive width; MAX_STRING_BYTES supplies that value only.
    require(type(keep_alive) is int and not isinstance(keep_alive, bool) and 0 <= keep_alive <= MAX_STRING_BYTES
        , "KEEPALIVE_OUT_OF_RANGE",
        f"{name} keep_alive {keep_alive!r}: out of range; section 3.1.2.10 puts the interval in" f" a two-byte Keep Alive field, so the whole field is 0..65535 seconds")
    will, username, password = packet.get("will"), packet.get("username"), packet.get("password")
    protocol = packet.get("protocol_name", PROTOCOL_NAME.decode("ascii"))
    level = packet.get("protocol_level", PROTOCOL_LEVEL)
    require(protocol == PROTOCOL_NAME.decode("ascii"), "PROTOCOL_NAME_MISMATCH",
        f"{name} asks to declare protocol name {protocol!r}: wrong protocol family; ZARC speaks" f" {PROTOCOL_VERSION} and refuses to write a CONNECT for a family it cannot read back")
    require(level == PROTOCOL_LEVEL, "PROTOCOL_LEVEL_MISMATCH",
        f"{name} asks to declare protocol level {level} (0x{level:02X}): version negotiation" f" failed; ZARC speaks {PROTOCOL_VERSION} at level {PROTOCOL_LEVEL} and will not encode" " a 3.1 or MQTT 5.0 connect it cannot decode")
    # Section 3.1.3.1: a zero-length client identifier is only meaningful with a clean session.
    require(string_bytes(client_id, f"{name} client_id") or clean_session, "CLIENT_ID_EMPTY_PERSISTENT",
            f"{name} sends an empty client_id with clean_session {clean_session}: a persistent"
            " session cannot be resumed without an identifier, so ZARC refuses to send it")
    require(will is None or keep_alive > 0, "KEEPALIVE_ZERO_WITH_WILL",
        f"{name} declares a will with keep_alive 0: contradictory connect; with no keep-alive" " interval the broker has no dead-connection detection to hang a will on, so the packet" " promises a message that can never be published")
    require(will is None or clean_session, "CLEAN_SESSION_WILL_CONTRADICTION",
        f"{name} declares a will with clean_session False: contradictory connect; ZARC holds no" " resumable session state, so a persistent-session flag beside a will asserts a durability" " the codec does not implement. ZARC law, not an MQTT 3.1.1 rule")
    flags, body = int(clean_session) << 1, encode_text(client_id, f"{name} client_id")
    if will is not None:
        # The exact-key spelling of SUBSCRIPTION_SHAPE_INVALID: a missing topic refuses here instead of raising KeyError on the next line.
        absent = sorted(WILL_MANDATORY - set(will)) if type(will) is dict else []
        require(type(will) is dict and not absent and not set(will) - WILL_KEYS, "WILL_SHAPE_INVALID",
            f"{name} will is {type(will).__name__} with keys" f" {sorted(will) if type(will) is dict else ''}"
            + (f" and omits {absent}" if absent else "") + ": invalid will; expected a dict stating"
            " topic, optionally with payload, qos and retain")
        validate_topic_name(will["topic"])
        will_qos = check_qos(will.get("qos", 0), f"{name} will")
        retain = will.get("retain", False)
        require(type(retain) is bool, "WILL_RETAIN_TYPE_INVALID",
            f"{name} will retain is {type(retain).__name__}: invalid flag; expected bool")
        payload = will.get("payload", b"")
        require(type(payload) is bytes, "WILL_PAYLOAD_TYPE_INVALID",
            f"{name} will payload is {type(payload).__name__}: invalid will payload; expected bytes")
        flags |= 0x04 | (will_qos << 3) | int(retain) << 5
        body += encode_text(will["topic"], f"{name} will topic")
        body += struct.pack("!H", len(payload)) + payload
    if username is not None:
        flags |= 0x80
        body += encode_text(username, f"{name} username")
    if password is not None:
        require(username is not None, "CREDENTIAL_FLAG_INCONSISTENT",
            f"{name} carries a password with no username: inconsistent credentials; section" " 3.1.2.9 requires the user name flag to be set when the password flag is")
        flags |= 0x40
        body += struct.pack("!H", len(password)) + password
    header = encode_text(protocol, f"{name} protocol name")
    header += bytes([level, flags]) + struct.pack("!H", keep_alive)
    return fixed_header(CONNECT, 0, header + body, name)


def _encode_connack(packet):
    name = "CONNACK"
    session_present, code = packet.get("session_present", False), packet["return_code"]
    require(type(session_present) is bool, "SESSION_PRESENT_TYPE_INVALID",
        f"{name} session_present is {type(session_present).__name__}: invalid flag; expected bool")
    require(type(code) is int and code in CONNACK_CODES, "CONNACK_CODE_INVALID",
        f"{name} return_code {code!r}: unknown acknowledgment; section 3.2.2 defines" f" {list(CONNACK_CODES)}, where 1 is the unacceptable-protocol-version answer")
    return fixed_header(CONNACK, 0, bytes([int(session_present), code]), name)


def _encode_publish(packet):
    name = "PUBLISH"
    topic = validate_topic_name(packet["topic"])
    payload = packet.get("payload", b"")
    require(type(payload) is bytes, "PUBLISH_PAYLOAD_TYPE_INVALID",
        f"{name} payload is {type(payload).__name__}: invalid payload; section 2.3 carries the" " application payload as raw bytes")
    dup, qos, retain = packet.get("dup", False), packet.get("qos", 0), packet.get("retain", False)
    flags = encode_qos_row(qos, retain, dup, name)
    body = encode_text(topic, f"{name} topic")
    if qos:
        packet_id = packet.get("packet_id")
        require(packet_id is not None, "PACKET_ID_MISSING",
            f"{name} at QoS {qos} carries no packet_id: absent identifier; section 2.3.1 puts a"
            " two-byte identifier in the variable header of every QoS 1 publish")
        body += struct.pack("!H", check_packet_id(packet_id, f"{name} QoS {qos}"))
    else:
        require(packet.get("packet_id") is None, "PACKET_ID_UNEXPECTED",
            f"{name} at QoS 0 carries packet_id {packet.get('packet_id')!r}: stray identifier;" " section 2.3.1 includes the variable header only for QoS 1 and 2, so those two" " bytes would be read back as payload")
    return fixed_header(PUBLISH, flags, body + payload, name)


def _encode_identifier(packet, kind):
    name = TYPE_NAMES[kind]
    return fixed_header(kind, 0, struct.pack("!H", check_packet_id(packet["packet_id"], name)), name)


def _encode_subscribe(packet):
    name = "SUBSCRIBE"
    subscription = packet["subscriptions"]
    require(is_sequence(subscription) and 1 <= len(subscription) <= MAX_SUBSCRIPTIONS,
        "SUBSCRIPTION_COUNT_INVALID",
        f"{name} carries {len(subscription) if is_sequence(subscription) else type(subscription).__name__}" f" subscriptions: invalid subscription list; section 3.8.3 requires at least one filter" f" and ZARC bounds one packet at {MAX_SUBSCRIPTIONS}")
    body = struct.pack("!H", check_packet_id(packet["packet_id"], name))
    filters = []
    for item in subscription:
        require(type(item) is dict and set(item) == {"filter", "qos"}, "SUBSCRIPTION_SHAPE_INVALID",
            f"{name} entry is {type(item).__name__} with keys" f" {sorted(item) if type(item) is dict else ''}: invalid subscription; expected" " exactly the keys filter and qos")
        pattern = validate_topic_filter(item["filter"])
        require(pattern not in filters, "SUBSCRIPTION_DUPLICATE",
            f"{name} lists the filter {pattern!r} twice: duplicate subscription; ZARC's law is" " one requested QoS per filter, so a packet cannot carry two answers to itself")
        filters.append(pattern)
        body += encode_text(pattern, f"{name} filter")
        body += bytes([check_qos(item["qos"], f"{name} filter {pattern!r}")])
    # Section 3.8.1: the reserved nibble of a SUBSCRIBE fixed header must be 0b0010.
    return fixed_header(SUBSCRIBE, 0x02, body, name)


def _encode_suback(packet):
    name = "SUBACK"
    codes = packet["return_codes"]
    require(is_sequence(codes) and 1 <= len(codes) <= MAX_SUBSCRIPTIONS, "SUBACK_COUNT_INVALID",
        f"{name} carries {len(codes) if is_sequence(codes) else type(codes).__name__} return" f" codes: invalid acknowledgment list; section 3.9.3 returns one code per filter and" f" ZARC bounds one packet at {MAX_SUBSCRIPTIONS}")
    for code in codes:
        require(type(code) is int and code in SUBACK_CODES, "SUBACK_CODE_INVALID",
            f"{name} return code {code!r}: unknown subscription result; section 3.9.3 defines" f" {[hex(c) for c in SUBACK_CODES]}")
    return fixed_header(SUBACK, 0, struct.pack("!H", check_packet_id(packet["packet_id"], name)) + bytes(codes),
        name)


def _encode_unsubscribe(packet):
    name = "UNSUBSCRIBE"
    filters = packet["filters"]
    require(is_sequence(filters) and 1 <= len(filters) <= MAX_SUBSCRIPTIONS, "UNSUBSCRIBE_COUNT_INVALID",
        f"{name} carries {len(filters) if is_sequence(filters) else type(filters).__name__}" f" filters: invalid filter list; section 3.10 lists at least one filter and ZARC bounds" f" one packet at {MAX_SUBSCRIPTIONS}")
    body, seen = struct.pack("!H", check_packet_id(packet["packet_id"], name)), []
    for pattern in filters:
        validate_topic_filter(pattern)
        require(pattern not in seen, "SUBSCRIPTION_DUPLICATE",
            f"{name} lists the filter {pattern!r} twice: duplicate unsubscribe; ZARC refuses to" " spell the same removal twice in one packet")
        seen.append(pattern)
        body += encode_text(pattern, f"{name} filter")
    return fixed_header(UNSUBSCRIBE, 0x02, body, name)


def _encode_empty(packet, kind):
    name = TYPE_NAMES[kind]
    return fixed_header(kind, 0, b"", name)


#: The exact key set each packet dict may carry, used to build and to refuse a stray field.
KEYS = {CONNECT: {"client_id", "keep_alive", "clean_session", "will", "username", "password",
                  "protocol_name", "protocol_level"},
        CONNACK: {"session_present", "return_code"},
        PUBLISH: {"topic", "payload", "qos", "packet_id", "retain", "dup"},
        PUBACK: {"packet_id"}, UNSUBACK: {"packet_id"}, SUBSCRIBE: {"packet_id", "subscriptions"},
        SUBACK: {"packet_id", "return_codes"}, UNSUBSCRIBE: {"packet_id", "filters"},
        PINGREQ: set(), PINGRESP: set(), DISCONNECT: set()}
BUILDERS = {CONNECT: _encode_connect, CONNACK: _encode_connack, PUBLISH: _encode_publish, SUBSCRIBE:
    _encode_subscribe, SUBACK: _encode_suback, UNSUBSCRIBE: _encode_unsubscribe, PUBACK: lambda packet:
    _encode_identifier(packet, PUBACK), UNSUBACK: lambda packet: _encode_identifier(packet, UNSUBACK), PINGREQ:
    lambda packet: _encode_empty(packet, PINGREQ), PINGRESP: lambda packet: _encode_empty(packet, PINGRESP),
    DISCONNECT: lambda packet: _encode_empty(packet, DISCONNECT)}
#: The fields a packet dict must state before it can be encoded, so a missing one is a typed
#: refusal rather than a KeyError escaping the codec.
MANDATORY = {CONNECT: {"client_id", "keep_alive"}, CONNACK: {"return_code"}, PUBLISH: {"topic"},
             PUBACK: {"packet_id"}, UNSUBACK: {"packet_id"}, SUBSCRIBE: {"packet_id", "subscriptions"},
             SUBACK: {"packet_id", "return_codes"}, UNSUBSCRIBE: {"packet_id", "filters"},
             PINGREQ: set(), PINGRESP: set(), DISCONNECT: set()}
#: The CONNECT will key law, spelled here because ``MANDATORY`` above reaches the packet level only.
WILL_KEYS, WILL_MANDATORY = {"topic", "payload", "qos", "retain"}, {"topic"}


def decode_frame(raw):
    """Decode exactly one whole packet from ``raw``; trailing bytes are a refusal here."""
    packet, rest = _decode_one(raw)
    require(not rest, "PACKET_TRAILER",
        f"decode_frame received {len(raw)} bytes with {len(rest)} left after one packet:" " trailing bytes; use PacketStream for a buffer holding several packets")
    return packet


def _decode_one(raw):
    require(is_buffer(raw), "PACKET_TYPE_INVALID",
        f"decode input is {type(raw).__name__}: invalid packet bytes; expected bytes")
    data = bytes(raw)
    require(data, "PACKET_TRUNCATED",
        "decode input is zero bytes: empty packet; expected at least a fixed header and one" " remaining-length byte of section 2.2")
    kind, flags = data[0] >> 4, data[0] & 0x0F
    require(kind in TYPE_NAMES, "PACKET_TYPE_UNSUPPORTED",
        f"control packet type {kind} at offset 0: unknown type; section 2.2.1 defines 1..14 and" " leaves 0 and 15 reserved")
    require(kind not in QOS_TWO_TYPES, "QOS_UNSUPPORTED",
        f"{TYPE_NAMES[kind]} (type {kind}): QoS 2 handshake unsupported; ZARC refuses PUBREC," " PUBREL and PUBCOMP instead of pretending the exchange reached exactly-once")
    length, offset = decode_length(data, 1)
    require(offset + length <= len(data), "PACKET_TRUNCATED",
        f"{TYPE_NAMES[kind]} declares {length} remaining bytes at offset {offset} of a" f" {len(data)}-byte buffer: truncated packet; expected {offset + length} bytes in all")
    allowed = FIXED_FLAGS.get(kind)
    if allowed is not None:
        require(flags in allowed, "PACKET_FLAGS_INVALID",
            f"{TYPE_NAMES[kind]} with header flags 0x{flags:02X}: reserved bits set; the low" f" nibble must be one of {['0x%02X' % v for v in allowed]}")
    body = data[offset:offset + length]
    if kind == PUBLISH:
        # PUBLISH is the one type whose information bits live in the fixed header, so the
        # decoder takes the nibble directly instead of having it reconstructed from the body.
        packet = _decode_publish(body, flags)
    else:
        packet = DECODERS.get(kind, _decode_identifier)(body, TYPE_NAMES[kind])
    return packet, data[offset + length:]


def _decode_connect(body, name):
    require(len(body) >= 12, "PACKET_TRUNCATED",
        f"CONNECT body is {len(body)} bytes: short variable header; expected the 12+ bytes of" " protocol name, level, flags and keep alive in section 3.1.2")
    protocol, offset = decode_text(body, 0, "CONNECT protocol name")
    require(protocol.encode("utf-8") == PROTOCOL_NAME, "PROTOCOL_NAME_MISMATCH",
        f"CONNECT declares protocol name {protocol!r}: wrong protocol family; ZARC speaks" f" {PROTOCOL_VERSION} and will not reinterpret a packet for another name")
    level = body[offset]
    require(level == PROTOCOL_LEVEL, "PROTOCOL_LEVEL_MISMATCH",
        f"CONNECT declares protocol level {level} (0x{level:02X}): version negotiation failed;" f" ZARC speaks {PROTOCOL_VERSION} at level {PROTOCOL_LEVEL}, so a level 3 (MQTT 3.1) or" " level 5 (MQTT 5.0) connect is refused rather than decoded on hope")
    flags, offset = body[offset + 1], offset + 2
    keep_alive = struct.unpack_from("!H", body, offset)[0]
    offset += 2
    username_flag, password_flag = flags >> 7, (flags >> 6) & 1
    will_retain, will_qos = (flags >> 5) & 1, (flags >> 3) & 0x03
    will_flag, clean_session = (flags >> 2) & 1, (flags >> 1) & 1
    require(flags & 0x01 == 0, "PACKET_FLAGS_INVALID",
        f"CONNECT reserved bit 0 is set in flags 0x{flags:02X}: reserved bit in use; section" " 3.1.2.3 requires it to be zero")
    require(will_qos != 2, "QOS_UNSUPPORTED",
        f"CONNECT declares a will at QoS {will_qos}: unsupported delivery class; ZARC refuses a" " QoS 2 will rather than downgrading the durability the packet claims")
    require(will_flag or will_qos == 0, "WILL_QOS_WITHOUT_WILL",
        f"CONNECT declares will QoS {will_qos} with the will flag clear: inconsistent flags;" " section 3.1.2.4 requires a zero will QoS when the will flag is 0")
    require(will_flag or not will_retain, "WILL_RETAIN_WITHOUT_WILL",
        f"CONNECT sets will retain without the will flag: inconsistent connect flags; a retained" " will needs a will to retain")
    client_id, offset = decode_text(body, offset, "CONNECT client_id")
    require(bool(client_id) or clean_session, "CLIENT_ID_EMPTY_PERSISTENT",
        f"CONNECT sends an empty client_id with clean_session {bool(clean_session)}: a persistent" " session cannot be resumed without an identifier; section 3.1.3.1 makes that a protocol" " error, so ZARC refuses the packet instead of answering it")
    packet = {"type": "CONNECT", "protocol_name": protocol, "protocol_level": level, "keep_alive": keep_alive,
        "clean_session": bool(clean_session), "client_id": client_id}
    if will_flag:
        topic, offset = decode_text(body, offset, "CONNECT will topic")
        validate_topic_name(topic)
        payload, offset = decode_bytes(body, offset, "CONNECT will payload")
        packet["will"] = {"topic": topic, "payload": payload, "qos": will_qos, "retain": bool(will_retain)}
    if password_flag:
        require(username_flag, "CREDENTIAL_FLAG_INCONSISTENT",
            f"CONNECT sets the password flag without the username flag (flags 0x{flags:02X}):" " inconsistent credentials; section 3.1.2.9 requires the user name flag to be set" " whenever the password flag is")
    if username_flag:
        packet["username"], offset = decode_text(body, offset, "CONNECT username")
    if password_flag:
        packet["password"], offset = decode_bytes(body, offset, "CONNECT password")
    require(offset == len(body), "REMAINING_LENGTH_MISMATCH",
        f"CONNECT remaining length covers {len(body)} bytes but its fields consume {offset}:" " packet disagrees with its own header; ZARC refuses rather than guessing which trailing" " bytes belong to a field")
    return packet


def _decode_connack(body, name):
    require(len(body) == 2, "REMAINING_LENGTH_MISMATCH",
        f"CONNACK remaining length is {len(body)}: wrong acknowledgment size; section 3.2 fixes" " CONNACK at exactly two bytes")
    require(body[0] & 0xFE == 0, "PACKET_FLAGS_INVALID",
        f"CONNACK session-present byte 0x{body[0]:02X} sets a reserved bit: malformed" " acknowledgment; section 3.2.2.2.1 reserves the high seven bits")
    require(body[1] in CONNACK_CODES, "CONNACK_CODE_INVALID",
        f"CONNACK return code {body[1]}: unknown acknowledgment; section 3.2.2 defines" f" {list(CONNACK_CODES)}")
    return {"type": "CONNACK", "session_present": bool(body[0] & 1), "return_code": body[1]}


def _decode_publish(body, flags):
    name = "PUBLISH"
    dup, qos, retain = decode_qos_row(flags, name)
    topic, offset = decode_text(body, 0, "PUBLISH topic")
    require(topic, "TOPIC_EMPTY",
        f"PUBLISH arrives with a zero-byte topic: empty topic name; ZARC refuses it instead of" " routing the payload nowhere")
    packet_id = None
    if qos:
        require(len(body) - offset >= 2, "PACKET_ID_MISSING",
            f"PUBLISH at QoS {qos} has no packet identifier: absent identifier; section 2.3.1" " puts a two-byte identifier in the variable header of every QoS 1 publish")
        packet_id = struct.unpack_from("!H", body, offset)[0]
        check_packet_id(packet_id, f"PUBLISH QoS {qos}")
        offset += 2
    return {"type": "PUBLISH", "topic": topic, "payload": body[offset:], "qos": qos, "packet_id": packet_id,
        "retain": retain, "dup": dup}


def _decode_identifier(body, name):
    require(len(body) == 2, "REMAINING_LENGTH_MISMATCH",
        f"{name} remaining length is {len(body)}: wrong identifier size; section 2.3.1 spells an" " acknowledgment variable header as exactly the two identifier bytes")
    packet_id = struct.unpack_from("!H", body, 0)[0]
    return {"type": name, "packet_id": check_packet_id(packet_id, name)}


def _decode_empty(body, name):
    require(not body, "PACKET_BODY_UNEXPECTED",
        f"{name} carries {len(body)} body bytes: stray packet content; sections 3.12 and 3.14" " give PINGREQ, PINGRESP and DISCONNECT an empty variable header and no payload, so a" " nonzero remaining length has nothing to mean")
    return {"type": name}


def _decode_subscribe(body, name):
    require(len(body) >= 3, "PACKET_TRUNCATED",
        f"SUBSCRIBE body is {len(body)} bytes: too short for an identifier and one filter;" " section 3.8 carries a two-byte identifier then at least one topic filter")
    packet_id, offset = struct.unpack_from("!H", body, 0)[0], 2
    check_packet_id(packet_id, name)
    subscriptions = []
    while offset < len(body):
        pattern, offset = decode_text(body, offset, "SUBSCRIBE filter")
        require(len(body) - offset >= 1, "PACKET_TRUNCATED",
            f"SUBSCRIBE filter {pattern!r} has no requested-QoS byte: truncated subscription;" " section 3.8.3 pairs every filter with one byte of requested QoS")
        qos = body[offset]
        offset += 1
        check_qos(qos, f"SUBSCRIBE filter {pattern!r}")
        validate_topic_filter(pattern)
        subscriptions.append({"filter": pattern, "qos": qos})
    require(1 <= len(subscriptions) <= MAX_SUBSCRIPTIONS, "SUBSCRIPTION_COUNT_INVALID",
        f"SUBSCRIBE with packet identifier {packet_id} lists {len(subscriptions)} filters:" f" invalid subscription packet; section 3.8.3 requires at least one and ZARC bounds one" f" packet at {MAX_SUBSCRIPTIONS}")
    return {"type": "SUBSCRIBE", "packet_id": packet_id, "subscriptions": subscriptions}


def _decode_suback(body, name):
    require(len(body) >= 3, "PACKET_TRUNCATED",
        f"SUBACK body is {len(body)} bytes: too short for an identifier and one return code;" " section 3.9 carries the identifier then one byte per filter")
    packet_id, codes = struct.unpack_from("!H", body, 0)[0], list(body[2:])
    check_packet_id(packet_id, name)
    require(1 <= len(codes) <= MAX_SUBSCRIPTIONS, "SUBACK_COUNT_INVALID",
        f"SUBACK for packet identifier {packet_id} returns {len(codes)} codes: invalid" f" acknowledgment; section 3.9.3 returns one per filter and ZARC bounds {MAX_SUBSCRIPTIONS}")
    for code in codes:
        require(code in SUBACK_CODES, "SUBACK_CODE_INVALID",
            f"SUBACK return code {code}: unknown subscription result; section 3.9.3 defines" f" {[hex(c) for c in SUBACK_CODES]}, where 0x80 is a refused filter not a success")
    return {"type": "SUBACK", "packet_id": packet_id, "return_codes": codes}


def _decode_unsubscribe(body, name):
    require(len(body) >= 3, "PACKET_TRUNCATED",
        f"UNSUBSCRIBE body is {len(body)} bytes: too short for an identifier and one filter;" " section 3.10 carries the identifier then at least one topic filter")
    packet_id, offset, filters = struct.unpack_from("!H", body, 0)[0], 2, []
    check_packet_id(packet_id, name)
    while offset < len(body):
        pattern, offset = decode_text(body, offset, "UNSUBSCRIBE filter")
        validate_topic_filter(pattern)
        filters.append(pattern)
    require(1 <= len(filters) <= MAX_SUBSCRIPTIONS, "UNSUBSCRIBE_COUNT_INVALID",
        f"UNSUBSCRIBE with packet identifier {packet_id} lists {len(filters)} filters: invalid" f" removal packet; section 3.10 requires at least one and ZARC bounds {MAX_SUBSCRIPTIONS}")
    return {"type": "UNSUBSCRIBE", "packet_id": packet_id, "filters": filters}


DECODERS = {CONNECT: _decode_connect, CONNACK: _decode_connack, PUBLISH: _decode_publish, SUBSCRIBE:
    _decode_subscribe, SUBACK: _decode_suback, UNSUBSCRIBE: _decode_unsubscribe, PINGREQ: _decode_empty,
    PINGRESP: _decode_empty, DISCONNECT: _decode_empty}


class PacketStream:
    """Reassemble control packets from a byte source that splits anywhere.

    A socket hands back whatever the peer's writes happened to coalesce, so :meth:`feed` is a
    state machine over (a) no header yet, (b) header with an unfinished varint, (c) declared body
    not yet arrived. It consumes only bytes it can fully account for, and a refusal poisons the
    stream instead of being retried against fresh input.
    """

    def __init__(self, *, limit=MAX_PACKET_BYTES):
        require(type(limit) is int and 1 <= limit <= MAX_PACKET_BYTES, "STREAM_LIMIT_INVALID",
            f"PacketStream limit {limit!r}: invalid bound; expected an int in 1..{MAX_PACKET_BYTES}")
        self.limit = limit
        self.buffer = bytearray()
        self.poisoned = None

    def pending(self):
        """Bytes held so far, so a caller can prove a partial delivery stayed partial."""
        return len(self.buffer)

    def feed(self, raw):
        """Append ``raw`` and return every packet that is now complete, oldest first."""
        require(is_buffer(raw), "STREAM_INPUT_TYPE_INVALID",
            f"PacketStream.feed input is {type(raw).__name__}: invalid bytes; expected bytes")
        require(self.poisoned is None, "STREAM_POISONED",
            f"this stream already refused with {self.poisoned}: ZARC does not resynchronize a" " transport after a malformed packet, because picking a new boundary invents framing")
        self.buffer += raw
        packets = []
        try:
            require(len(self.buffer) <= self.limit, "STREAM_OVERFLOW",
                f"stream holds {len(self.buffer)} bytes against a bound of {self.limit}: unbounded" " buffering refused; the reader will not grow without limit on a header that" " promises more than the bound")
            while len(self.buffer) >= 2:
                try:
                    length, offset = decode_length(bytes(self.buffer), 1)
                except MqttTransportRefusal as error:
                    if error.reason != "PACKET_TRUNCATED":
                        raise
                    break
                if len(self.buffer) < offset + length:
                    break
                consumed = offset + length
                packet, rest = _decode_one(bytes(self.buffer[:consumed]))
                require(not rest, "PACKET_TRAILER",
                    f"stream boundary disagrees with the packet header by {len(rest)} bytes;" " the reader refuses to guess where the next packet starts")
                del self.buffer[:consumed]
                packets.append(packet)
        except MqttTransportRefusal as error:
            self.poisoned = error.reason
            raise
        return packets


#: The Edition 6 mapping-row keys this codec needs. A ledger row carries more than this and is
#: accepted; a dict missing any of them cannot be resolved to a topic and a payload width.
MAPPING_KEYS = frozenset({"target", "edition", "member", "selector", "datatype", "meaning",
                          "unit", "loss", "mandatory"})
#: The obligations one PUBLISH under this codec can be said to carry.
MAPPING_OBLIGATIONS = frozenset({"meaning", "unit"})


def require_mapping_row(row):
    """Resolve an Edition 6 row into the shape this codec can publish, or refuse.

    Everything the wire carries comes out of the row: the topic is built from target, edition and
    selector, the payload width from datatype, and the record echoes unit and meaning so a reader
    sees that the mapping decided them, not this module. Three laws are enforced here.

    * ``member`` must be ``event``: this codec publishes, it does not answer a read.
    * ``unit`` must be the dimensionless placeholder ``"1"``. Edition 6 admits exactly one implicit
      conversion, km/h to m/s at 5/18, and the MQTT row's own ``unit_convention`` states that no
      conversion is admissible from a unit of ``1``, so ZARC ships the raw member value with a
      scaling step of one and says so instead of inventing a factor.
    * ``mandatory`` must stay inside ``meaning``/``unit`` and ``loss`` must be exactly
      ``["delivery"]``: an obligation the row says must survive but this payload cannot carry would
      turn the packet into a silent loss, which is a refusal and not a warning.
    """
    require(type(row) is dict, "MAPPING_ROW_SHAPE_INVALID",
        f"mapping row is {type(row).__name__}: invalid Edition 6 row; expected the mapping object" " read from the pinned ledger")
    missing = sorted(MAPPING_KEYS - set(row))
    require(not missing, "MAPPING_ROW_INCOMPLETE",
        f"mapping row lacks {missing}: unresolvable row; an Edition 6 mapping must state target," " edition, selector, member, datatype, meaning, unit, loss and mandatory")
    require(row["member"] == "event", "MAPPING_MEMBER_UNSUPPORTED",
        f"mapping row member {row['member']!r}: unsupported member kind; this codec publishes an" " event member and refuses a property or operation row it has no request path for")
    require(row["datatype"] in PAYWIDTH or row["datatype"] in PAYLOAD_OTHER, "PAYLOAD_DATATYPE_UNSUPPORTED",
        f"mapping row datatype {row['datatype']!r}: unencodable datatype; ZARC carries" f" {sorted(PAYWIDTH)} plus {list(PAYLOAD_OTHER)} under {PAYLOAD_LAW}")
    require(row["unit"] == "1", "UNIT_CONVERSION_UNSUPPORTED",
        f"mapping row unit {row['unit']!r}: no admissible conversion; Edition 6 permits only" " km/h to m/s at 5/18 and this row states that a unit of '1' admits none, so a scaled" " payload would be ZARC inventing a factor")
    require(set(row["mandatory"]) <= MAPPING_OBLIGATIONS, "MAPPING_OBLIGATION_UNSUPPORTED",
        f"mapping row mandatory {sorted(row['mandatory'])}: uncarryable obligation; a PUBLISH" f" under this codec preserves {sorted(MAPPING_OBLIGATIONS)} and refuses to claim the rest")
    require(list(row["loss"]) == ["delivery"], "MAPPING_LOSS_UNSUPPORTED",
        f"mapping row loss {list(row['loss'])}: unsupported declared loss; the MQTT row permits" " ['delivery'] and any further loss means this packet is not that row's projection")
    for axis in ("target", "edition", "selector", "meaning", "datatype"):
        require(type(row[axis]) is str and row[axis], "MAPPING_AXIS_INVALID",
            f"mapping row {axis} {row[axis]!r}: invalid mapping axis; expected a non-empty str")
    return row


def encode_event_payload(datatype, value):
    """Encode one Edition 6 member value under :data:`PAYLOAD_LAW`.

    ZARC law, restated from the module docstring and pinned by tests: big-endian fixed width for
    every numeric datatype with no padding, a bool as exactly 0x00 or 0x01, a string as bare UTF-8
    because the packet framing already carries its length, and bytes verbatim. MQTT 3.1.1 section
    2.3.3 prescribes no payload encoding at all, so nothing in this table is normative.
    """
    if datatype == "bool":
        require(type(value) is bool, "PAYLOAD_TYPE_INVALID",
            f"bool payload carries {type(value).__name__} {value!r}: invalid member value; ZARC's" " law spells a bool as one byte of 0x00 or 0x01")
        return bytes([int(value)])
    if datatype == "bytes":
        require(type(value) is bytes, "PAYLOAD_TYPE_INVALID",
            f"bytes payload carries {type(value).__name__}: invalid member value; expected bytes")
        return value
    if datatype == "string":
        return string_bytes(value, "string payload")
    require(datatype in PAYWIDTH, "PAYLOAD_DATATYPE_UNSUPPORTED",
        f"payload datatype {datatype!r}: unencodable datatype; expected one of {sorted(PAYWIDTH)}" f" plus {list(PAYLOAD_OTHER)}")
    width, code = PAYWIDTH[datatype]
    if code in "fd":
        require(type(value) in (int, float) and not isinstance(value, bool), "PAYLOAD_TYPE_INVALID",
            f"{datatype} payload carries {type(value).__name__}: invalid member value; expected" " int or float")
        require(math.isfinite(value) if type(value) is float else True, "PAYLOAD_NOT_REPRESENTABLE",
            f"{datatype} payload {value!r}: non-finite value; ZARC refuses to put an infinity or" " a NaN on a wire it cannot read back as a number")
        try:
            raw = struct.pack("!" + code, value)
        except (OverflowError, struct.error) as error:
            raise MqttTransportRefusal("PAYLOAD_NOT_REPRESENTABLE",
                f"{datatype} payload {value!r}: outside the storage of the" f" declared {width}-byte width; ZARC refuses to round it" f" ({error})") from error
        actual, = struct.unpack("!" + code, raw)
        require(actual == value, "PAYLOAD_NOT_REPRESENTABLE",
            f"{datatype} payload {value!r} reads back as {actual!r}: lossy encoding; ZARC's" " payload law requires the value to be exactly representable in the declared width")
        return raw
    require(type(value) is int and not isinstance(value, bool), "PAYLOAD_TYPE_INVALID",
        f"{datatype} payload carries {type(value).__name__}: invalid member value; ZARC's law" f" spells {datatype} as a {width}-byte big-endian integer")
    bits = width * 8
    low, high = (-1 << (bits - 1), (1 << (bits - 1)) - 1) if code.islower() else (0, (1 << bits) - 1)
    require(low <= value <= high, "PAYLOAD_RANGE",
        f"{datatype} payload {value!r}: out of range; the declared width holds {low}..{high} and" " ZARC refuses a wrapped value instead of transmitting it")
    return struct.pack("!" + code, value)


def decode_event_payload(datatype, raw):
    """Read :func:`encode_event_payload` bytes back, refusing any width disagreement.

    Exact width is the point: three bytes for a uint16 is not a uint16 that happens to be short,
    and silently taking the first two would report a value the sender never sent.
    """
    require(type(raw) is bytes, "PAYLOAD_TYPE_INVALID",
        f"payload is {type(raw).__name__}: invalid bytes; expected bytes")
    if datatype == "bool":
        require(len(raw) == 1, "PAYLOAD_WIDTH",
            f"bool payload is {len(raw)} bytes: wrong width; ZARC's law is exactly one byte")
        require(raw[0] in (0, 1), "PAYLOAD_BOOL_INVALID",
            f"bool payload byte 0x{raw[0]:02X}: not a bool; ZARC's law allows only 0x00 and 0x01," " so 0x02 is refused instead of being read as true")
        return bool(raw[0])
    if datatype == "bytes":
        return raw
    if datatype == "string":
        try:
            value = raw.decode("utf-8")
        except UnicodeError as error:
            raise MqttTransportRefusal("PAYLOAD_STRING_NOT_UTF8",
                f"string payload {raw!r} is not well-formed UTF-8" f" ({error})") from error
        banned = sorted({ord(c) for c in value} & FORBIDDEN_CODE_POINTS)
        require(not banned, "STRING_CODE_POINT_FORBIDDEN",
            f"string payload contains code points {['U+%04X' % c for c in banned]}: forbidden" " content; section 1.2.4 rejects NUL, surrogates and U+FFFE/FFFF")
        return value
    require(datatype in PAYWIDTH, "PAYLOAD_DATATYPE_UNSUPPORTED",
        f"payload datatype {datatype!r}: undecodable datatype; expected one of {sorted(PAYWIDTH)}")
    width, code = PAYWIDTH[datatype]
    require(len(raw) == width, "PAYLOAD_WIDTH",
        f"{datatype} payload is {len(raw)} bytes: wrong width; ZARC's payload law spells it as" f" exactly {width} big-endian bytes")
    return struct.unpack_from("!" + code, raw, 0)[0]


def event_filter(row):
    """The Edition 6 topic for one mapping row, built from the row's own triple."""
    row = require_mapping_row(row)
    return selector_to_topic(row["selector"], target=row["target"], edition=row["edition"])


def event_publish_packet(row, value, *, packet_id=None, qos=1, dup=False, retain=False):
    """Build the Edition 6 PUBLISH for ``row`` carrying ``value``, refusing on any disagreement.

    The returned record names the bytes, the topic and the payload law, and it also names what the
    packet cannot promise: ``delivery`` is ``NOT RUN`` because no broker exists to acknowledge the
    publish, and ``meaning`` survives only because the selector sits inside the topic, not because
    the payload says anything about it.
    """
    row = require_mapping_row(row)
    topic = event_filter(row)
    payload = encode_event_payload(row["datatype"], value)
    packet = {"type": "PUBLISH", "topic": topic, "payload": payload, "qos": qos, "dup": dup, "retain": retain}
    if qos:
        packet["packet_id"] = check_packet_id(packet_id, f"Edition 6 publish {topic!r}")
    elif packet_id is not None:
        raise MqttTransportRefusal("PACKET_ID_UNEXPECTED",
            f"QoS 0 Edition 6 publish carries packet identifier" f" {packet_id!r}: stray identifier; section 2.3.1 has no variable" " header at QoS 0, so ZARC refuses instead of letting the bytes" " land in the payload")
    return {"schema": "zarc.oaif6-mqtt-publish/1", "payload_law": PAYLOAD_LAW, "protocol": PROTOCOL_VERSION,
        "target": row["target"], "edition": row["edition"], "selector": row["selector"], "member": row
        ["member"], "datatype": row["datatype"], "unit": row["unit"], "meaning": row["meaning"], "topic": topic
        , "qos": qos, "packet_id": packet.get("packet_id"), "dup": dup, "retain": retain, "payload_hex":
        payload.hex(), "frame_hex": encode_frame(packet).hex(), "unit_conversion": "NONE_ADMISSIBLE",
        "meaning_carrier": "SELECTOR_IN_TOPIC", "declared_loss": list(row["loss"]), "delivery": "NOT RUN",
        "scope": "ZARC_ENCODED_MQTT_BYTES_NO_BROKER_PRESENT", "acceptance": "NOT RUN"}


def read_event_publish(row, raw):
    """Decode one Edition 6 PUBLISH frame back to its value and check it against ``row``.

    The topic must map back onto the same (target, edition, selector) triple the row states, so a
    foreign or mis-namespaced packet is refused rather than adopted, and the payload must be exactly
    the width the row's datatype declares.
    """
    row = require_mapping_row(row)
    require(type(raw) is bytes, "PACKET_TYPE_INVALID",
        f"read_event_publish input is {type(raw).__name__}: invalid bytes; expected one whole" " encoded frame")
    packet = decode_frame(raw)
    require(packet["type"] == "PUBLISH", "PACKET_TYPE_UNSUPPORTED",
        f"expected a PUBLISH but read a {packet['type']}: wrong control packet; an Edition 6" " event arrives in a publish, not in an acknowledgment")
    mapped = topic_to_selector(packet["topic"])
    triple = (normalize_level(row["target"], "target"), normalize_level(row["edition"], "edition"), row
        ["selector"])
    require((mapped["target_level"], mapped["edition_level"], mapped["selector"]) == triple,
        "MAPPING_DISAGREEMENT",
        f"packet topic {packet['topic']!r} maps to {mapped} against the row triple {triple}:" " topic and mapping disagree; ZARC refuses to report a value for a row it did not address")
    return {"schema": "zarc.oaif6-mqtt-observation/1", "payload_law": PAYLOAD_LAW, "protocol": PROTOCOL_VERSION,
        "target": row["target"], "edition": row["edition"], "selector": row["selector"], "member": row
        ["member"], "datatype": row["datatype"], "unit": row["unit"], "meaning": row["meaning"], "topic":
        packet["topic"], "qos": packet["qos"], "packet_id": packet["packet_id"], "dup": packet["dup"],
        "retain": packet["retain"], "value": decode_event_payload(row["datatype"], packet["payload"]),
        "payload_hex": packet["payload"].hex(), "unit_conversion": "NONE_ADMISSIBLE", "meaning_carrier":
        "SELECTOR_IN_TOPIC", "declared_loss": list(row["loss"]), "delivery": "NOT RUN", "source_authenticity":
        "NOT_ESTABLISHED", "scope": "ZARC_DECODED_ZARC_BYTES_NO_BROKER_PRESENT", "acceptance": "NOT RUN"}
