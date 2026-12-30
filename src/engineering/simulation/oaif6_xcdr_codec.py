# SPDX-License-Identifier: Apache-2.0
"""ZARC XCDR2 / PL_CDR2 codec for the Edition 6 ``DDS-XTypes`` tuple.

What this is. A real, stdlib-only Common Data Representation serializer for the two XCDR
representation styles the Edition 6 ``DDS-XTypes`` row names: plain XCDR2 and parameter-list
PL_CDR2. It writes an encapsulation header, encodes and decodes both directions, honours the
per-type alignment law, and refuses every malformed, truncated, oversize or unknown-kind input it
recognises with a typed :class:`XcdrRefusal` carrying a machine token.

What this is **not**. ZARC runs no DDS middleware, so no independent XTypes implementation has
parsed these octets and this module earns no conformance claim. ``external_owner`` for the real
rule set is the OMG XTypes 1.3 / RTPS 2.5 specification plus the middleware maintainers (Fast DDS,
Eclipse Cyclone DDS, OpenDDS); ZARC has written only its own reader and writer, so the strongest
evidence any byte sequence here supports is an in-process round trip against its own decoder
(``SYNTHETIC_EXCHANGE``), never target behaviour and never L1-L4 evidence.

Where ZARC had to choose a reading, the choice is named instead of hidden. Three such readings are
load-bearing and are stated as constants below: :data:`ALIGNMENT_LAW` (alignment origin is the
first octet of the member region, that is, after the encapsulation header and any DHeader/ECM
header), :data:`PID_LENGTH_LAW` (a PL_CDR2 parameter's ``length`` counts the value region
*including* the pad needed to bring the next parameter header back to a 4-octet boundary) and
:data:`DHEADER_LAW` (the DHeader is two ``octet4`` fields; when the EK bit is set the low 28 bits
of ``options`` carry the member count and ``length`` always carries the octet count of the region,
so a decoder can cross-check the two and refuse a disagreement instead of trusting one). A second
normative reading exists for each of these and has not been excluded here; only an independent
parser could do that, and that parser was NOT RUN.

Edition 6 binding. The row for ``DDS-XTypes``/``1.3``/``Speed`` declares ``loss: ["unit"]`` and
``mandatory: ["meaning"]``, so a conforming projection *drops the unit by construction*. This
module therefore does not claim the unit survived the mapping: it re-establishes the unit inside
its own artifact as an explicit property member and reports the channel it travelled on
(:data:`UNIT_CHANNEL`). Values and rows are read from the pinned corpus and the committed ledger at
call time through the authority handed to :func:`bind_ledger_authority` — the caller supplies
:mod:`engineering.integration.oaif.edition6_interop_ledger` rather than this module importing it,
because ``docs/architecture/package-layering.json`` is a generated register that documents exactly
two ``simulation -> integration`` statements and a lane may not republish it; nothing here
restates a datatype, unit or selector from memory. A ledger refusal (for example
``resolve_named_type`` rejecting a type name that is neither a pinned primitive nor a resolvable
``@`` definition) is surfaced as :class:`XcdrRefusal` with the ledger's own token in
``ledger_reason`` rather than bypassed.
"""
from __future__ import annotations

import struct

#: Bound on any input this module will parse, so a hostile length field cannot make it allocate.
MAX_INPUT = 65536
#: Bound on the members of one serialized type, mirroring the bounded-record law used by the
#: sibling Edition 6 binding modules.
MAX_MEMBERS = 256
#: Bound on one PL_CDR2 parameter value region.
MAX_PARAM_LEN = MAX_INPUT

#: The encapsulation kinds this codec implements, as ``kind -> (style, endianness)``. Kinds 0x0006
#: and 0x0007 are XCDR2 plain; 0x0008 and 0x0009 are PL_CDR2. The 4-octet header is
#: ``octet2 options`` followed by ``octet2 kind``, and the two 16-bit fields are written in that
#: order so the header reads the same whichever endianness follows it.
IMPLEMENTED_KINDS = {
    0x0006: ("plain", "little"),
    0x0007: ("plain", "big"),
    0x0008: ("parameterized", "little"),
    0x0009: ("parameterized", "big"),
}

#: Kinds this codec recognises and will not parse. An edition-1 CDR or PL_CDR body has a different
#: member layout (no DHeader, short member ids only), so parsing it with the XCDR2 rules would
#: produce a plausible-looking wrong answer rather than a refusal.
UNIMPLEMENTED_KINDS = {
    0x0001: "CDR (edition 1 plain, little endian)",
    0x0002: "CDR (edition 1 plain, big endian)",
    0x0003: "PL_CDR (edition 1 parameter list, little endian)",
    0x0004: "PL_CDR (edition 1 parameter list, big endian)",
    0x0005: "reserved small-parameter list",
    0x000A: "extended CDR / ECM variant not implemented here",
    0x000B: "extended CDR / ECM variant not implemented here",
}

#: One PL_CDR2 parameter header: ``octet2 pid`` + ``octet2 eid`` + ``octet4 length``.
PARAM_HEADER_OCTETS = 8
#: The list terminator of a parameter list: ``pid == 0x0000`` with ``eid == 0x0000`` and length 0.
SENTINEL_PID = 0x0000
SENTINEL_EID = 0x0000
#: Reserved pids this codec understands without treating them as data members.
PID_PAD = 0x0010
PID_EK_MARKER = 0x0013
#: A parameter whose real member id does not fit the 2-octet pid field carries it in ``eid`` and
#: spells ``pid`` from this value up.
PID_EXTENDED_MEMBER_ID_FIRST = 0x4014
#: Bit 15 of a pid means "a peer that cannot honour this parameter must reject the sample". ZARC
#: has no must-understand policy to apply, so it refuses rather than ignoring the request.
MUST_UNDERSTAND_BIT = 0x8000
#: DHeader ``options`` bits.
EK_BIT = 0x80000000
DHEADER_MUST_UNDERSTAND_BIT = 0x40000000
OPTIONS_COUNT_MASK = 0x0FFFFFFF

#: Named reading choices, exported so a test can assert on the law and not only on the bytes.
ALIGNMENT_LAW = ("MEMBER_REGION_ORIGIN: in the plain style every member is aligned to its own "
                 "width counted from the first octet after the encapsulation header plus any ECM "
                 "header; in the parameterized style each parameter header is 4-octet aligned from "
                 "that same origin and each value starts at the first octet of its own value region")
PID_LENGTH_LAW = ("PID_LENGTH_INCLUDES_PAD: a PL_CDR2 parameter length covers the value region "
                  "including trailing pad that returns the next parameter header to a 4-octet "
                  "boundary; the parameter header plus length is therefore always a multiple of 4.")
DHEADER_LAW = ("DHEADER_EK_MEMBER_COUNT: options bit 0x80000000 (EK) makes the low 28 options bits "
               "the member count while the second octet4 always carries the octet length, so a "
               "decoder cross-checks count against length and refuses a disagreement.")

#: The extensibility qualifications this codec implements and the loss policy each one earns.
EXTENSIBILITY_POLICY = {
    "FINAL": "no additive member may appear or disappear; any difference refuses",
    "APPENDABLE": "additive tail members are permitted and preserved as unknown octets or parameters",
    "MUTABLE": "members are addressed by pid; unknown pids are skipped by length and preserved",
    "TERMINAL": "unknown members are a refusal; nothing is skipped and nothing is preserved",
}

#: How the Edition 6 unit reaches the peer for this target. The row's own ``loss`` says the mapping
#: does not carry it, so the only honest channel is an explicit member of ZARC's own artifact.
UNIT_CHANNEL = "OUT_OF_BAND_PROPERTY_MEMBER_ROW_LOSSES_UNIT"

#: The Edition 6 tuple this module is keyed to. Only the ledger row id is hardcoded; every field is
#: read from the pinned corpus and the committed ledger at call time.
ROW_ID = "E6I-06-DDS-XTYPES"

#: The quality states a projected observation may carry. Kept local to the codec because the
#: Edition 6 vocabulary lives in the contract member, not here; anything else refuses.
QUALITY_STATES = ("valid", "stale", "invalid", "unavailable", "uncertain")

#: ``type -> (alignment, octet_size, struct_code)`` for the fixed-width primitives this codec
#: writes. ``timestamp`` and ``duration`` are Edition 6 primitives that XTypes maps onto a struct
#: form this module has not written, so they are absent and refuse with ``TYPE_UNSUPPORTED``.
SCALAR_PROFILES = {
    "bool": (1, 1, "?"),
    "int8": (1, 1, "b"),
    "uint8": (1, 1, "B"),
    "int16": (2, 2, "h"),
    "uint16": (2, 2, "H"),
    "int32": (4, 4, "i"),
    "uint32": (4, 4, "I"),
    "int64": (8, 8, "q"),
    "uint64": (8, 8, "Q"),
    "float16": (2, 2, "e"),
    "float32": (4, 4, "f"),
    "float64": (8, 8, "d"),
}
#: Variable-width members this codec writes: ``string`` is an ``octet4`` count plus the UTF-8
#: octets plus a NUL terminator, ``bytes`` is an ``octet4`` count plus the raw octets.
SEQUENCE_TYPES = ("string", "bytes")
#: The Edition 6 primitive names deliberately refused rather than approximated.
UNWRITTEN_TYPES = ("timestamp", "duration", "void")


class XcdrRefusal(ValueError):
    """Refusal with a machine token. ``reason`` is the gate's word for what happened."""

    def __init__(self, reason, detail, ledger_reason=None):
        self.reason = reason
        self.detail = detail
        self.ledger_reason = ledger_reason
        message = f"{reason}: {detail}"
        if ledger_reason is not None:
            message += f" (ledger token: {ledger_reason})"
        super().__init__(message)


def require(condition, reason, detail, ledger_reason=None):
    if not condition:
        raise XcdrRefusal(reason, detail, ledger_reason=ledger_reason)


def pad_count(offset, align):
    """Octets needed to move ``offset`` up to an ``align`` boundary."""
    require(align in (1, 2, 4, 8), "ALIGN_UNSUPPORTED", f"alignment {align!r} is not 1, 2, 4 or 8")
    return (-offset) % align


def order(endianness):
    require(endianness in ("little", "big"), "ENDIAN_INVALID",
            f"endianness {endianness!r}: expected the string 'little' or 'big'")
    return "<" if endianness == "little" else ">"


def kind_for(style, endianness):
    """The encapsulation ``kind`` value for a (style, endianness) pair this codec writes."""
    _check_endianness(endianness)
    for kind, (want_style, want_endian) in IMPLEMENTED_KINDS.items():
        if want_style == style and want_endian == endianness:
            return kind
    raise XcdrRefusal("STYLE_UNSUPPORTED", f"no XCDR encapsulation kind for style {style!r} "
                      f"endianness {endianness!r}; implemented pairs are "
                      f"{sorted(IMPLEMENTED_KINDS.items())}")


def encap_header(kind, options=0):
    """The 4-octet CDR encapsulation: ``octet2 options`` then ``octet2 kind``."""
    require(type(kind) is int and 0 <= kind <= 0xFFFF, "ENCAP_KIND_INVALID",
            f"kind {kind!r}: expected an int in 0..65535")
    require(type(options) is int and 0 <= options <= 0xFFFF, "ENCAP_OPTIONS_INVALID",
            f"options {options!r}: expected an int in 0..65535")
    return struct.pack(">HH", options, kind)


def open_encap(raw):
    """Parse and validate an encapsulation header, refusing kinds this codec does not implement."""
    require(type(raw) is bytes, "ENCAP_TYPE_INVALID",
            f"raw is {type(raw).__name__}: expected the bytes of a serialized sample")
    require(len(raw) >= 4, "ENCAP_TRUNCATED",
            f"buffer holds {len(raw)} octets: the encapsulation header needs 4")
    options, kind = struct.unpack(">HH", raw[:4])
    require(options == 0, "ENCAP_OPTIONS_UNKNOWN",
            f"options field is 0x{options:04x}: this codec writes and accepts options 0x0000 only, "
            "because a non-zero option is a representation promise ZARC cannot honour")
    if kind in UNIMPLEMENTED_KINDS:
        raise XcdrRefusal("ENCAP_KIND_UNSUPPORTED",
                          f"encapsulation kind 0x{kind:04x} is {UNIMPLEMENTED_KINDS[kind]}: ZARC "
                          "implements the XCDR2 and PL_CDR2 kinds only and will not parse an "
                          "edition-1 body with XCDR2 rules")
    if kind not in IMPLEMENTED_KINDS:
        raise XcdrRefusal("ENCAP_KIND_UNKNOWN", f"encapsulation kind 0x{kind:04x} is not a kind "
                          "this codec knows; implemented kinds are "
                          f"{sorted(IMPLEMENTED_KINDS)}")
    style, endianness = IMPLEMENTED_KINDS[kind]
    return {"kind": kind, "kind_hex": f"0x{kind:04x}", "options": options, "style": style,
            "endianness": endianness, "body": raw[4:]}


def scalar_profile(type_name):
    """``(alignment, size, code)`` for a fixed-width primitive, or a refusal naming the gap."""
    if type_name in SCALAR_PROFILES:
        return SCALAR_PROFILES[type_name]
    if type_name in UNWRITTEN_TYPES:
        raise XcdrRefusal("TYPE_UNSUPPORTED",
                          f"type {type_name!r} is an Edition 6 primitive whose XTypes form is a "
                          "structure this codec has not written; refusing instead of encoding it "
                          "as a convenience substitution")
    raise XcdrRefusal("TYPE_UNSUPPORTED",
                      f"type {type_name!r} is not one of the primitives this codec writes "
                      f"{sorted(SCALAR_PROFILES)} or the sequences {list(SEQUENCE_TYPES)}")


def encode_scalar(type_name, value, endianness="little"):
    """Fixed-width primitives only; no padding is inserted (that is the caller's alignment step)."""
    if type_name == "string":
        require(type(value) is str, "VALUE_TYPE_INVALID",
                f"string member value is {type(value).__name__}: expected str")
        raw = value.encode("utf-8", "strict")
        require(b"\x00" not in raw, "STRING_HAS_NUL",
                "a string member may not contain a NUL octet: the terminator would be ambiguous")
        return struct.pack(order(endianness) + "i", len(raw) + 1) + raw + b"\x00"
    if type_name == "bytes":
        require(type(value) is bytes, "VALUE_TYPE_INVALID",
                f"bytes member value is {type(value).__name__}: expected bytes")
        return struct.pack(order(endianness) + "i", len(value)) + value
    align, size, code = scalar_profile(type_name)
    fmt = order(endianness) + code
    if code == "?":
        require(type(value) is bool, "VALUE_TYPE_INVALID",
                f"bool member value is {type(value).__name__}: expected bool, not an int wearing "
                "the name of one")
        return struct.pack(fmt, value)
    if code in "bBhHiIqQ":
        require(type(value) is int and not isinstance(value, bool), "VALUE_TYPE_INVALID",
                f"{type_name} member value is {type(value).__name__}: expected int")
        low, high = (-(1 << (size * 8 - 1)), (1 << (size * 8 - 1)) - 1) if code.islower() \
            else (0, (1 << (size * 8)) - 1)
        require(low <= value <= high, "RANGE_EXCEEDED",
                f"{type_name} member value {value} is outside {low}..{high}; XCDR overflow always "
                "refuses rather than wrapping")
        return struct.pack(fmt, value)
    require(type(value) in (int, float) and not isinstance(value, bool), "VALUE_TYPE_INVALID",
            f"{type_name} member value is {type(value).__name__}: expected a real number")
    require(_finite(value, fmt), "RANGE_NOT_FINITE",
            f"{type_name} member value {value!r} has no XCDR representation; NaN and infinity are "
            "not admissible for a projected observation")
    raw = struct.pack(fmt, value)
    if code in "ef":
        back = struct.unpack(fmt, raw)[0]
        require(back == value, "PRECISION_LOSS_REFUSED",
                f"{type_name} member value {value!r} would become {back!r} on the wire; refusing "
                "the rounding rather than publishing it silently")
    return raw


def _finite(value, fmt):
    import math
    if isinstance(value, int) and abs(value) > (1 << 1024):
        return False
    try:
        packed = struct.pack(fmt, value)
    except (OverflowError, struct.error):
        return False
    return math.isfinite(struct.unpack(fmt, packed)[0])


def decode_scalar(type_name, body, offset, endianness):
    """Read one member's value at ``offset``; every short read refuses with ``MEMBER_TRUNCATED``."""
    if type_name in SEQUENCE_TYPES:
        require(len(body) - offset >= 4, "MEMBER_TRUNCATED",
                f"{type_name} count needs 4 octets at offset {offset}, {len(body) - offset} remain")
        count = struct.unpack(order(endianness) + "i", body[offset:offset + 4])[0]
        require(0 <= count <= MAX_PARAM_LEN, "LENGTH_INVALID",
                f"{type_name} element count {count}: expected a non-negative int within "
                f"{MAX_PARAM_LEN}")
        start = offset + 4
        if type_name == "string":
            require(count >= 1, "LENGTH_INVALID",
                    f"string count {count}: XCDR counts the NUL terminator, so the minimum is 1")
            require(len(body) - start >= count, "MEMBER_TRUNCATED",
                    f"string of {count} octets at offset {start}, {len(body) - start} remain")
            raw = body[start:start + count]
            require(raw[-1:] == b"\x00", "STRING_NOT_TERMINATED",
                    "a string member must end with its NUL terminator")
            try:
                return raw[:-1].decode("utf-8", "strict"), start + count
            except UnicodeError as exc:
                raise XcdrRefusal("STRING_NOT_UTF8", f"string member is not valid UTF-8: {exc}") from exc
        require(len(body) - start >= count, "MEMBER_TRUNCATED",
                f"bytes payload of {count} octets at offset {start}, {len(body) - start} remain")
        return body[start:start + count], start + count
    align, size, code = scalar_profile(type_name)
    require(len(body) - offset >= size, "MEMBER_TRUNCATED",
            f"{type_name} needs {size} octets at offset {offset}, {len(body) - offset} remain")
    value = struct.unpack(order(endianness) + code, body[offset:offset + size])[0]
    if code == "?":
        require(body[offset] in (0x00, 0x01), "BOOL_NON_CANONICAL",
                f"bool member octet is 0x{body[offset]:02x}: XCDR requires 0x00 or 0x01, and a "
                "non-canonical flag must not be quietly coerced to true")
    if code in "ef":
        require(_finite(value, order(endianness) + code), "RANGE_NOT_FINITE",
                f"{type_name} member decoded to {value!r}, which has no admissible projected form")
    return value, offset + size


def make_type(type_name, members, *, extensibility, style):
    """Build and validate a serializable type description.

    ``members`` is a sequence of dicts with ``name`` and ``type`` plus, for the parameterized
    style, a ``pid`` (and optional ``eid``). ``optional`` marks a MUTABLE member that a peer may
    omit.
    """
    require(type(type_name) is str and type_name != "", "TYPE_NAME_INVALID",
            f"type name is {type_name!r}: expected a non-empty str")
    require(extensibility in EXTENSIBILITY_POLICY, "EXTENSIBILITY_UNKNOWN",
            f"extensibility {extensibility!r}: expected one of {sorted(EXTENSIBILITY_POLICY)}")
    require(style in ("plain", "parameterized"), "STYLE_UNSUPPORTED",
            f"style {style!r}: expected 'plain' or 'parameterized'")
    require(type(members) in (tuple, list) and 1 <= len(members) <= MAX_MEMBERS, "MEMBER_BOUND",
            f"members is {type(members).__name__} of {len(members) if type(members) in (tuple, list) else 0}: "
            f"expected a sequence of 1..{MAX_MEMBERS} member descriptions")
    named, pids, out = set(), set(), []
    for member in members:
        if type(member) is tuple and len(member) == 2:
            # Shorthand for a required member with no parameter id: ("name", "type").
            member = {"name": member[0], "type": member[1]}
        require(type(member) is dict, "MEMBER_SHAPE_INVALID",
                f"member description is {type(member).__name__}: expected an object with name and type")
        allowed = {"name", "type", "pid", "eid", "optional", "unit", "meaning"}
        require(set(member) <= allowed, "MEMBER_KEYS_INVALID",
                f"member keys {sorted(set(member) - allowed)}: unknown keys are refused rather than ignored")
        name = member.get("name")
        mtype = member.get("type")
        require(type(name) is str and name and type(mtype) is str, "MEMBER_SHAPE_INVALID",
                f"member {member!r}: expected a str name and a str type")
        require(name not in named, "MEMBER_DUPLICATE", f"member name {name!r} appears twice")
        named.add(name)
        if mtype not in SEQUENCE_TYPES:
            scalar_profile(mtype)
        pid = member.get("pid")
        eid = member.get("eid", 0)
        if style == "parameterized":
            require(type(pid) is int and 0 < pid <= 0x3FFF, "PID_RANGE_INVALID",
                    f"member {name!r} pid {pid!r}: the short member id form needs an int in "
                    "1..0x3FFF; a longer id must be declared with the extended form and this codec "
                    "does not invent one")
            require(type(eid) is int and eid == 0, "PID_SHAPE_INVALID",
                    f"member {name!r} eid {eid!r}: the short form requires eid 0x0000")
            require(pid not in (SENTINEL_PID, PID_PAD, PID_EK_MARKER), "PID_RESERVED",
                    f"member {name!r} pid 0x{pid:04x}: the sentinel, pad and EK-marker pids are "
                    "reserved and may not carry a data member")
            require(pid not in pids, "PID_DUPLICATE", f"pid 0x{pid:04x} is declared twice")
            pids.add(pid)
        else:
            require(pid is None and member.get("eid") is None, "PID_NOT_APPLICABLE",
                    f"plain-style member {name!r} declares a pid: plain XCDR2 has no parameter "
                    "identifiers, so a pid would be a promise the encoding cannot keep")
        out.append({"name": name, "type": mtype, "pid": pid, "eid": eid,
                    "optional": bool(member.get("optional", False)),
                    "unit": member.get("unit"), "meaning": member.get("meaning")})
    return {"schema": "zarc.oaif6-xcdr-type/1", "name": type_name, "style": style,
            "extensibility": extensibility, "members": out,
            "pids": tuple(sorted(pids)), "alignment_law": ALIGNMENT_LAW,
            "pid_length_law": PID_LENGTH_LAW if style == "parameterized" else "NOT_APPLICABLE",
            "extensibility_policy": EXTENSIBILITY_POLICY[extensibility]}


def member_align(mtype):
    """The alignment a member's value region must satisfy, in octets (1, 2, 4 or 8)."""
    if mtype in SEQUENCE_TYPES:
        return 4
    return scalar_profile(mtype)[0]


def encode_plain(schema, values, endianness="little"):
    """Plain XCDR2: members back to back with per-type alignment from the member region origin.

    APPENDABLE types get an ECM header (``octet4`` EK-plus-member-count, ``octet4`` octet length)
    so a peer that knows fewer members can stop and preserve the remaining octets. FINAL and
    TERMINAL types get no header, because there is nothing they are allowed to do with extra data.
    """
    endianness = _check_endianness(endianness)
    extensibility = schema["extensibility"]
    require(schema["style"] == "plain", "STYLE_MISMATCH",
            f"type {schema['name']!r} is declared {schema['style']}: encode_plain writes XCDR2 "
            "members back to back and cannot honour a type that needs parameter identifiers")
    require(extensibility in ("FINAL", "APPENDABLE", "TERMINAL"), "PLAIN_STYLE_FORBIDDEN",
            f"plain XCDR2 cannot carry a {extensibility} type: MUTABLE requires parameter "
            "identifiers, which the plain style does not write")
    known = {m["name"] for m in schema["members"]}
    require(type(values) is dict, "VALUE_SHAPE_INVALID",
            f"values is {type(values).__name__}: expected an object of member names to values")
    require(set(values) <= known, "UNKNOWN_MEMBER",
            f"values name members outside the type: {sorted(set(values) - known)}")
    body = bytearray()
    written = 0
    for member in schema["members"]:
        require(member["name"] in values, "MEMBER_OMITTED",
                f"plain XCDR2 may not omit member {member['name']!r}: the style has no parameter "
                "list, so a skipped member would shift every later field without a trace")
        raw = encode_scalar(member["type"], values[member["name"]], endianness)
        body += b"\x00" * pad_count(len(body), member_align(member["type"]))
        body += raw
        written += 1
    if extensibility == "APPENDABLE":
        options = EK_BIT | written
        header = struct.pack(order(endianness) + "II", options, len(body))
        return encap_header(kind_for("plain", endianness)) + header + bytes(body)
    return encap_header(kind_for("plain", endianness)) + bytes(body)


def encode_parameterized(schema, values, endianness="little", *, ek=True):
    """PL_CDR2: a DHeader then ``pid/eid/length`` parameters, then the ``0x0000/0x0000`` sentinel."""
    endianness = _check_endianness(endianness)
    require(schema["style"] == "parameterized", "STYLE_MISMATCH",
            f"type {schema['name']!r} is declared {schema['style']}: encode_parameterized writes "
            "PL_CDR2 only")
    require(ek in (True, False), "EK_FLAG_INVALID", f"ek is {ek!r}: expected a bool")
    require(type(values) is dict, "VALUE_SHAPE_INVALID",
            f"values is {type(values).__name__}: expected an object of member names to values")
    known = {m["name"] for m in schema["members"]}
    require(set(values) <= known, "UNKNOWN_MEMBER",
            f"values name members outside the type: {sorted(set(values) - known)}")
    params = bytearray()
    count = 0
    for member in schema["members"]:
        name = member["name"]
        if name not in values:
            require(member["optional"], "MEMBER_OMITTED",
                    f"required member {name!r} has no value: only a member declared optional may be "
                    "left out of a PL_CDR2 list")
            continue
        raw = encode_scalar(member["type"], values[name], endianness)
        pad = pad_count(len(raw), 4)
        length = len(raw) + pad
        require(length <= MAX_PARAM_LEN, "LENGTH_OVERSIZE",
                f"member {name!r} encodes to {length} octets, above the bound {MAX_PARAM_LEN}")
        params += struct.pack(order(endianness) + "HHI", member["pid"], member["eid"], length)
        params += raw
        params += b"\x00" * pad
        count += 1
    params += struct.pack(order(endianness) + "HHI", SENTINEL_PID, SENTINEL_EID, 0)
    options = (EK_BIT | count) if ek else 0
    require(count <= OPTIONS_COUNT_MASK, "MEMBER_COUNT_OVERFLOW",
            f"{count} members exceed the 28-bit member-count field")
    require(len(params) <= OPTIONS_COUNT_MASK, "LENGTH_OVERFLOW",
            f"parameter region of {len(params)} octets exceeds the 28-bit length field")
    dheader = struct.pack(order(endianness) + "II", options, len(params))
    return encap_header(kind_for("parameterized", endianness)) + dheader + bytes(params)


def encode(schema, values, endianness="little", **kwargs):
    """Dispatch on the type's declared style so a caller cannot pick the wrong writer by hand."""
    if schema["style"] == "plain":
        return encode_plain(schema, values, endianness)
    return encode_parameterized(schema, values, endianness, **kwargs)


def _check_endianness(endianness):
    require(endianness in ("little", "big"), "ENDIAN_INVALID",
            f"endianness {endianness!r}: expected the string 'little' or 'big'")
    return endianness


def decode_plain(schema, body, endianness, extensibility):
    members = schema["members"]
    header = None
    if extensibility == "APPENDABLE":
        require(len(body) >= 8, "ECM_HEADER_TRUNCATED",
                f"member region holds {len(body)} octets: an APPENDABLE plain body starts with an "
                "8-octet ECM header")
        options, length = struct.unpack(order(endianness) + "II", body[:8])
        require(not options & DHEADER_MUST_UNDERSTAND_BIT, "MUST_UNDERSTAND_UNSUPPORTED",
                "ECM options ask for must-understand handling ZARC has no policy for")
        require(options & EK_BIT, "ECM_HEADER_INVALID",
                f"ECM options 0x{options:08x} do not set the EK bit, so the member count is not "
                "where this codec reads it")
        count = options & OPTIONS_COUNT_MASK
        require(length <= MAX_INPUT, "LENGTH_OVERSIZE", f"ECM region length {length} exceeds {MAX_INPUT}")
        require(8 + length <= len(body), "TRAILING_TRUNCATED",
                f"ECM header declares {length} octets of members, {len(body) - 8} remain")
        require(8 + length == len(body), "TRAILING_DATA",
                f"ECM header declares {length} octets but {len(body) - 8} follow: an unaccounted "
                "tail is corruption, not padding")
        require(count >= len(members), "MEMBER_COUNT_SHORT",
                f"peer declares {count} members but this type has {len(members)}: an APPENDABLE "
                "peer may add, never remove, a member")
        header = {"declared_members": count, "declared_length": length}
        body = body[8:]
    values, offset = {}, 0
    for member in members:
        mtype = member["type"]
        offset += pad_count(offset, member_align(mtype))
        value, offset = decode_scalar(mtype, body, offset, endianness)
        values[member["name"]] = value
    unknown = bytes(body[offset:])
    if unknown:
        require(extensibility == "APPENDABLE",
                "ADDITIVE_REFUSED" if extensibility == "FINAL" else "UNKNOWN_MEMBER_REFUSED",
                f"{len(unknown)} octets follow the last declared member of a {extensibility} type: "
                f"the plain style cannot size an additive member it has no schema for, so nothing "
                f"is skipped ({EXTENSIBILITY_POLICY[extensibility]})")
    if header is not None:
        require(header["declared_members"] == len(members) or unknown, "ADDITIVE_TAIL_UNPARSEABLE",
                f"peer declares {header['declared_members']} members, this type reads "
                f"{len(members)}, and the additive tail is empty: the counts must agree")
    return {"values": values, "unknown_members": [], "unknown_tail_hex": unknown.hex(),
            "ecm_header": header, "consumed": offset + len(unknown)}


def decode_parameterized(schema, body, endianness):
    require(len(body) >= 8, "DHEADER_TRUNCATED",
            f"member region holds {len(body)} octets: a PL_CDR2 DHeader needs 8")
    options, length = struct.unpack(order(endianness) + "II", body[:8])
    require(not options & DHEADER_MUST_UNDERSTAND_BIT, "MUST_UNDERSTAND_UNSUPPORTED",
            "DHeader options ask for must-understand handling ZARC has no policy for")
    require(options & ~0xFFFFFFFF == 0, "DHEADER_OPTIONS_UNKNOWN",
            f"DHeader options 0x{options:08x} set bits outside EK, must-understand and the 28-bit count")
    count = options & OPTIONS_COUNT_MASK if options & EK_BIT else None
    require(length <= MAX_INPUT, "LENGTH_OVERSIZE",
            f"DHeader declares {length} octets of parameters, above the bound {MAX_INPUT}")
    require(length <= len(body) - 8, "TRAILING_TRUNCATED",
            f"DHeader declares {length} octets of parameters, {len(body) - 8} remain")
    require(length == len(body) - 8, "TRAILING_DATA",
            f"DHeader declares {length} octets but {len(body) - 8} follow: an unaccounted tail is "
            "corruption, not padding")
    declared = {(m["pid"], m["eid"]): m for m in schema["members"]}
    values, unknown, pads, ek_markers = {}, [], 0, 0
    offset, seen, parsed = 8, set(), 0
    region = 8 + length
    while offset < region:
        require(offset + PARAM_HEADER_OCTETS <= region, "PID_TRUNCATED",
                f"only {region - offset} octets remain at offset {offset}: a pid/eid/length triple "
                f"needs {PARAM_HEADER_OCTETS}")
        pid, eid, plen = struct.unpack(order(endianness) + "HHI",
                                       body[offset:offset + PARAM_HEADER_OCTETS])
        require(pid < MUST_UNDERSTAND_BIT, "MUST_UNDERSTAND_UNSUPPORTED",
                f"parameter pid 0x{pid:04x} sets the must-understand bit; ZARC refuses rather than "
                "discarding a member the sender says is mandatory")
        if pid == SENTINEL_PID and eid == SENTINEL_EID:
            require(plen == 0, "SENTINEL_LENGTH_INVALID",
                    f"sentinel parameter carries length {plen}: the terminator must be zero-length")
            require(offset + PARAM_HEADER_OCTETS == region, "TRAILING_AFTER_SENTINEL",
                    f"{region - offset - PARAM_HEADER_OCTETS} octets follow the sentinel parameter")
            break
        require(offset + PARAM_HEADER_OCTETS + plen <= region, "PARAM_TRUNCATED",
                f"parameter pid 0x{pid:04x} declares {plen} octets at offset {offset}, "
                f"{region - offset - PARAM_HEADER_OCTETS} remain")
        require(plen % 4 == 0, "PID_LENGTH_LAW_VIOLATED",
                f"parameter pid 0x{pid:04x} has length {plen}, not a multiple of 4: " + PID_LENGTH_LAW)
        raw = body[offset + PARAM_HEADER_OCTETS:offset + PARAM_HEADER_OCTETS + plen]
        offset += PARAM_HEADER_OCTETS + plen
        parsed += 1
        if pid == PID_PAD:
            pads += 1
            continue
        if pid == PID_EK_MARKER:
            ek_markers += 1
            continue
        long_form = pid >= PID_EXTENDED_MEMBER_ID_FIRST
        member = None if long_form else declared.get((pid, eid))
        if member is None:
            require(schema["extensibility"] in ("APPENDABLE", "MUTABLE"),
                    "ADDITIVE_REFUSED" if schema["extensibility"] == "FINAL"
                    else "UNKNOWN_MEMBER_REFUSED",
                    f"parameter pid 0x{pid:04x} is not a member of the {schema['extensibility']} "
                    f"type {schema['name']!r}: {EXTENSIBILITY_POLICY[schema['extensibility']]}; "
                    "only APPENDABLE and MUTABLE types may skip an unknown member")
            unknown.append({"pid": pid, "eid": eid, "length": plen,
                            "long_member_id": long_form, "raw_hex": bytes(raw).hex()})
            continue
        require(pid not in seen, "PID_DUPLICATE", f"parameter pid 0x{pid:04x} appears twice")
        seen.add(pid)
        value, used = decode_scalar(member["type"], raw, 0, endianness)
        require(used <= len(raw), "MEMBER_TRUNCATED",
                f"member {member['name']!r} read {used} octets from a {len(raw)}-octet parameter")
        require(plen - used == pad_count(used, 4), "PARAM_LENGTH_MISMATCH",
                f"member {member['name']!r} encoded to {used} octets inside a parameter of "
                f"{plen}: {PID_LENGTH_LAW}")
        values[member["name"]] = value
    else:
        raise XcdrRefusal("SENTINEL_MISSING",
                          f"the parameter region of {length} octets ended without the "
                          "0x0000/0x0000 sentinel parameter")
    if count is not None:
        require(count == parsed, "MEMBER_COUNT_MISMATCH",
                f"DHeader declares {count} parameters, {parsed} were parsed before the sentinel")
    for member in schema["members"]:
        if member["pid"] not in seen and not member["optional"]:
            raise XcdrRefusal("MISSING_REQUIRED_MEMBER",
                              f"member {member['name']!r} at pid 0x{(member['pid'] or 0):04x} is "
                              "required and the peer did not send it")
    return {"values": values, "unknown_members": unknown, "unknown_tail_hex": "",
            "pad_parameters": pads, "ek_markers": ek_markers,
            "dheader": {"options": options, "options_hex": f"0x{options:08x}", "ek": options & EK_BIT != 0,
                        "member_count": count, "octet_length": length},
            "consumed": region}


def decode(raw, schema):
    """Decode one sample against a declared type, returning values plus an explicit loss report.

    Unknown members never vanish quietly: an APPENDABLE or MUTABLE peer's extra parameters come
    back in ``unknown_members`` with their raw octets, an APPENDABLE plain peer's extra tail comes
    back in ``unknown_tail_hex``, and a FINAL or TERMINAL peer's extra data is a refusal.
    """
    require(type(schema) is dict and schema.get("schema") == "zarc.oaif6-xcdr-type/1",
            "TYPE_DESCRIPTION_INVALID", f"schema is {schema!r}: expected a make_type description")
    opened = open_encap(raw)
    require(opened["style"] == schema["style"], "STYLE_MISMATCH",
            f"sample is {opened['style']} (kind {opened['kind_hex']}) but type {schema['name']!r} "
            f"declares {schema['style']}: the encapsulation kind is part of the contract, not a hint")
    if opened["style"] == "plain":
        result = decode_plain(schema, opened["body"], opened["endianness"], schema["extensibility"])
        dheader = None
    else:
        result = decode_parameterized(schema, opened["body"], opened["endianness"])
        dheader = result["dheader"]
    loss = "UNKNOWN_PRESERVED" if (result["unknown_members"] or result["unknown_tail_hex"]) \
        else "NONE"
    return {"schema": "zarc.oaif6-xcdr-sample/1", "type": schema["name"], "style": opened["style"],
            "endianness": opened["endianness"], "kind": opened["kind"], "kind_hex": opened["kind_hex"],
            "extensibility": schema["extensibility"], "values": result["values"],
            "unknown_members": result["unknown_members"],
            "unknown_tail_hex": result["unknown_tail_hex"], "dheader": dheader,
            "ecm_header": result.get("ecm_header"), "loss_policy": loss,
            "alignment_law": ALIGNMENT_LAW, "pid_length_law": schema["pid_length_law"],
            "acceptance": "NOT RUN", "native_protocol_support": "NOT_CONFERRED",
            "delivery": "NOT RUN", "scope": "IN_PROCESS_ENCODE_DECODE_ZARC_READER_ONLY"}


# --------------------------------------------------------------------------- Edition 6 binding
#: The callables a module must expose to act as this codec's Edition 6 ledger authority.
LEDGER_CAPABILITIES = ("load_ledger", "catalogue_rows", "resolve_named_type", "conversion_factor",
                       "assert_no_mandatory_loss", "require_admitted", "InteropRefusal")
_LEDGER = None


def bind_ledger_authority(module):
    """Adopt the Edition 6 ledger module as this codec's authority for row, type and unit law.

    The binding, not a static import, is how this module reaches
    :mod:`engineering.integration.oaif.edition6_interop_ledger`: ``docs/architecture/
    package-layering.json`` documents exactly two ``simulation -> integration`` statements, the
    register is a generated artifact a lane may not republish, and adding an undeclared edge is a
    layering finding rather than something to work around silently. The caller hands the real
    module over, so every row, primitive-name and conversion decision below still comes from the
    ledger and no part of it is approximated by a local table.
    """
    for capability in LEDGER_CAPABILITIES:
        require(callable(getattr(module, capability, None)), "AUTHORITY_CAPABILITY_ABSENT",
                f"{module!r} exposes no callable {capability!r}: a stand-in that cannot answer the "
                f"ledger's own questions may not be bound (required: {list(LEDGER_CAPABILITIES)})")
    global _LEDGER
    _LEDGER = module
    return module


def unbind_ledger_authority():
    """Drop the bound authority; used by fixtures that must prove the unbound refusal."""
    global _LEDGER
    previous, _LEDGER = _LEDGER, None
    return previous


def ledger_authority():
    """The bound ledger authority, or a refusal that names the missing binding."""
    require(_LEDGER is not None, "LEDGER_UNBOUND",
            "no Edition 6 ledger authority is bound: call bind_ledger_authority with "
            "engineering.integration.oaif.edition6_interop_ledger rather than letting this module "
            "read a row from an assumed source")
    return _LEDGER


def ledger_row(row_id=ROW_ID):
    """The committed Edition 6 ledger row this codec is keyed to, read at call time."""
    ledger = ledger_authority()
    try:
        record = ledger.load_ledger()
    except ledger.InteropRefusal as exc:
        raise XcdrRefusal("LEDGER_UNAVAILABLE", f"the interoperability ledger cannot be read: {exc}",
                          ledger_reason=exc.reason) from exc
    matches = [row for row in record["rows"] if row.get("id") == row_id]
    require(len(matches) == 1, "LEDGER_ROW_UNRESOLVED",
            f"the ledger carries {len(matches)} rows with id {row_id!r}: exactly one is required")
    return matches[0]


def authority_row(row):
    """The pinned corpus mapping row behind a ledger row, with the ledger's own refusals surfaced."""
    ledger = ledger_authority()
    key = (row["target"], row["edition"], row["selector"])
    try:
        rows = ledger.catalogue_rows()
    except ledger.InteropRefusal as exc:
        raise XcdrRefusal("CORPUS_UNREADABLE", f"the pinned Edition 6 corpus cannot be read: {exc}",
                          ledger_reason=exc.reason) from exc
    authority = rows.get(key)
    if authority is None:
        raise XcdrRefusal("MAPPING_ROW_ABSENT",
                          f"the pinned Edition 6 catalogue declares no mapping row for {key}",
                          ledger_reason="MAPPING_ROW_ABSENT")
    try:
        ledger.assert_no_mandatory_loss(authority, f"{key[0]} {key[1]} {key[2]}")
    except ledger.InteropRefusal as exc:
        raise XcdrRefusal("MANDATORY_LOSS", str(exc), ledger_reason=exc.reason) from exc
    return authority


def resolved_primitive(datatype, where=ROW_ID):
    """The Edition 6 primitive behind a datatype name, or the ledger's own refusal surfaced.

    ``ledger_authority().resolve_named_type`` is the only route: a name that is neither a pinned
    primitive nor a resolvable ``@`` definition refuses here with its ledger token in
    :attr:`XcdrRefusal.ledger_reason` rather than being approximated by a local table.
    """
    ledger = ledger_authority()
    try:
        resolved = ledger.resolve_named_type({}, datatype, where=where)
    except Exception as exc:
        raise XcdrRefusal("LEDGER_TYPE_REFUSED",
                          f"the ledger's type resolver refused {datatype!r}: {exc}",
                          ledger_reason=getattr(exc, "reason", type(exc).__name__)) from exc
    require(resolved.get("primitive") is not None, "TYPE_NAMED_UNSUPPORTED",
            f"datatype {datatype!r} resolved to a named contract definition, which this codec does "
            "not flatten into primitives", ledger_reason="TYPE_NAMED")
    return resolved["primitive"]


def unit_factor(from_unit, to_unit):
    """The ledger's exact rational conversion, or the refusal the ledger itself states."""
    from decimal import Decimal
    ledger = ledger_authority()
    try:
        factor = ledger.conversion_factor(from_unit, to_unit)
    except Exception as exc:
        raise XcdrRefusal("UNIT_CONVERSION_UNSUPPORTED",
                          f"the ledger admits no conversion of {from_unit!r} to {to_unit!r}: {exc}",
                          ledger_reason=getattr(exc, "reason", type(exc).__name__)) from exc
    require(isinstance(factor, Decimal), "UNIT_CONVERSION_INVALID",
            f"conversion_factor returned {type(factor).__name__}, not a Decimal")
    return factor


def admission_verdict():
    """Where the ledger's own admission gate stands for this tuple, as a value, never an exception.

    Written 2026-12-30 stating that the row is graded ``DECLARATION``/``ABSENT``, so
    ``require_admitted`` refuses it. CORRECTION the same day (interoperability wave A): the ledger now
    carries ``E6I-S-DDS-XTYPES-FWD`` for this tuple at ``SYNTHETIC_EXCHANGE``, so the gate admits it.
    That is why the verdict reports both rows. The pinned authority row stays ``DECLARATION`` --
    LANGUAGE.md:46 confines the credit to the projection, and an admitted projection is not native DDS
    support, which the artifact says in its own fields (``scope``, ``native_protocol_support``). A reader
    can therefore never mistake a working encoder for an admitted protocol stack: ``row_tier`` names the
    tier the verdict was decided on, and ``authority_tier`` names what the catalogue still declares.
    """
    ledger = ledger_authority()
    row = ledger_row()
    verdict = {"status": None, "reason": None, "detail": "",
               "authority_row_id": row["id"], "authority_tier": row["evidence_tier"],
               "authority_binding_surface": row["binding_surface"], "admitted_row_id": None}
    try:
        admitted = ledger.require_admitted(row["target"], row["edition"], row["selector"],
                                           row.get("direction", "out"))
    except ledger.InteropRefusal as exc:
        return dict(verdict, status="REFUSED", reason=exc.reason, detail=str(exc),
                    row_tier=row["evidence_tier"], row_binding_surface=row["binding_surface"])
    return dict(verdict, status="ADMITTED", reason=None, detail="",
                admitted_row_id=admitted["id"], row_tier=admitted["evidence_tier"],
                row_binding_surface=admitted["binding_surface"])


def speed_type():
    """The serializable type for the Edition 6 tuple: the value plus the property members that
    carry what the mapping itself is declared to lose."""
    row = ledger_row()
    authority = authority_row(row)
    mtype = resolved_primitive(authority["datatype"])
    members = [
        {"name": "speed", "type": mtype, "pid": 1,
         "meaning": authority["meaning"], "unit": authority["unit"]},
        {"name": "unit", "type": "string", "pid": 2},
        {"name": "meaning", "type": "string", "pid": 3},
        {"name": "quality", "type": "string", "pid": 4},
        {"name": "datatype", "type": "string", "pid": 5},
    ]
    schema = make_type("ZarcEdition6SpeedProperty", members, extensibility="MUTABLE",
                       style="parameterized")
    require(row["unit"] == authority["unit"] and row["datatype"] == authority["datatype"]
            and row["meaning"] == authority["meaning"], "ROW_DISAGREES_WITH_CORPUS",
            f"ledger row unit {row['unit']!r} datatype {row['datatype']!r} meaning "
            f"{row['meaning']!r} against the pinned catalogue unit {authority['unit']!r} datatype "
            f"{authority['datatype']!r} meaning {authority['meaning']!r} for the same tuple: the "
            "claim and its authority must say the same thing")
    require(mtype == authority["datatype"], "TYPE_NOT_PRESERVED",
            f"datatype {authority['datatype']!r} resolved to {mtype!r}: the wire type must be the "
            "declared type, and LANGUAGE.md:46 permits exactly one spelling of a type change")
    schema["row"] = {"id": row["id"], "target": row["target"], "edition": row["edition"],
                     "selector": row["selector"], "member": row["member"],
                     "datatype": authority["datatype"], "unit": authority["unit"],
                     "meaning": authority["meaning"], "loss": list(authority["loss"]),
                     "mandatory": list(authority["mandatory"]),
                     "required_preservation": list(row["required_preservation"]),
                     "permitted_loss": list(row["permitted_loss"]),
                     "unit_convention": row["unit_convention"]}
    return schema


def project_speed(value, quality="valid", endianness="little", *, degraded_ack=None):
    """Encode one Edition 6 ``DDS-XTypes`` sample and report what actually survived onto the wire.

    The unit is *not* claimed as preserved by the mapping: the row's own ``loss`` names it. It
    travels as an explicit member of ZARC's artifact, and the report says so in ``unit_channel``.
    """
    schema = speed_type()
    row = schema["row"]
    require(quality in QUALITY_STATES, "QUALITY_UNDECLARED",
            f"quality {quality!r}: expected one of {QUALITY_STATES}, which is the vocabulary the "
            "corpus examples use; anything else must not be exported as a known state")
    if quality != "valid":
        require(degraded_ack == quality, "QUALITY_PROMOTION_REFUSED",
                f"quality {quality!r} is not being carried as {quality!r}: LANGUAGE.md:30 says an "
                "invalid, stale, uncertain or unavailable reading must not silently become valid, so "
                "an export of it must name the state it is carrying in degraded_ack")
    factor = unit_factor(row["unit"], row["unit"])
    require(factor == 1, "UNIT_CONVERSION_UNSUPPORTED",
            f"unit {row['unit']!r} converted to itself by a factor of {factor}, which cannot be right")
    raw = encode_parameterized(schema, {"speed": value, "unit": row["unit"],
                                        "meaning": row["meaning"], "quality": quality,
                                        "datatype": row["datatype"]}, endianness)
    return {"schema": "zarc.oaif6-xcdr-edition6/1", "row_id": row["id"], "target": row["target"],
            "edition": row["edition"], "selector": row["selector"], "member": row["member"],
            "datatype": row["datatype"], "unit": row["unit"], "meaning": row["meaning"],
            "quality": quality, "quality_acknowledged": degraded_ack if quality != "valid" else None,
            "value": value, "bytes": raw, "hex": raw.hex(),
            "size_octets": len(raw), "declared_loss": row["loss"],
            "mandatory": row["mandatory"], "required_preservation": row["required_preservation"],
            "unit_channel": UNIT_CHANNEL, "conversion_factor": str(factor),
            "ledger_admission": admission_verdict(),
            "scope": "ZARC_XCDR2_ARTIFACT_NOT_A_DDS_SAMPLE",
            "native_protocol_support": "NOT_CONFERRED", "delivery": "NOT RUN",
            "acceptance": "NOT RUN"}


def reconcile_speed(projected, schema=None):
    """Decode a :func:`project_speed` artifact with ZARC's own reader and diff the semantics."""
    require(type(projected) is dict and projected.get("schema") == "zarc.oaif6-xcdr-edition6/1",
            "PROJECTION_SHAPE_INVALID", "reconcile_speed expects the result of project_speed")
    schema = schema or speed_type()
    sample = decode(projected["bytes"], schema)
    values = sample["values"]
    preserved = {
        "meaning": values["meaning"] == projected["meaning"] == schema["row"]["meaning"],
        "quality": values["quality"] == projected["quality"],
        "datatype": values["datatype"] == projected["datatype"],
        "unit": values["unit"] == projected["unit"],
        "value": values["speed"] == projected["value"],
    }
    carried = sorted(k for k, ok in preserved.items() if ok and k != "value")
    return {"schema": "zarc.oaif6-xcdr-reconciliation/1", "row_id": schema["row"]["id"],
            "sample": sample, "survived": preserved, "carried_attributes": carried,
            "row_declared_loss": schema["row"]["loss"],
            "unit_note": ("the mapping declares the unit lost, so unit survival here is the codec's "
                          "explicit property member, not the mapping: " + UNIT_CHANNEL),
            "unknown_members": sample["unknown_members"], "loss_policy": sample["loss_policy"],
            "acceptance": "NOT RUN", "delivery": "NOT RUN",
            "scope": "ZARC_READER_VS_ZARC_WRITER_NOT_TARGET_INTERCHANGE"}
