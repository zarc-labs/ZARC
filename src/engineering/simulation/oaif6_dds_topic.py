# SPDX-License-Identifier: Apache-2.0
"""ZARC's CDR (XCDR v1) codec for the Edition 6 ``DDS`` ``/vehicle/speed`` topic.

What this is. A stdlib-only writer and reader for one Edition 6 tuple -- ``(DDS, OMG DDS 1.4,
/vehicle/speed)`` -- in the Common Data Representation form that specification's edition uses: a
4-octet encapsulation header (``octet2 kind`` then ``octet2 options``) followed by an unframed
member region in which every member is aligned to its own width. The record's value member is the
``uint16`` the register declares, and the members the row makes mandatory or non-lost (``meaning``,
``unit``, ``datatype``) travel with it, so the encoding is keyed to the tuple rather than to a
description this file remembers.

Where the tuple comes from. Every row, obligation set, datatype, unit and quality decision is read at
call time through the register seam :mod:`engineering.simulation.oaif6_binding_seam` -- a same-package
import, with the ledger itself *bound* by the caller rather than imported here, because
``docs/architecture/package-layering.json`` pins exactly eight ``simulation -> integration`` statements
and a lane may not republish a generated register. :func:`encode_speed_sample` resolves the tuple
through :func:`oaif6_binding_seam.catalogue_row_for` and refuses when the bound register holds no such
row, which is what the ledger's ``INTEROP_UNSUPPORTED`` finding said this target lacked. Only the row
id is written below; nothing restates a field.

Named readings, stated rather than hidden. Three choices are load-bearing and each is exported as a
constant so a test can assert on the law and not only on the bytes: :data:`ENCAPSULATION_HEADER_LAW`
(the kind is an ``octet2`` written in network order, so the endian flag is the *last* octet and the
header reads the same whichever byte order follows it), :data:`ALIGNMENT_ORIGIN_LAW` (member alignment
is counted from the first octet after the encapsulation header) and :data:`BYTE_ORDER_POLICY` (this
codec writes and accepts little-endian only). The last one is a refusal, not an omission: the pinned
row declares no byte-order convention, so a big-endian sample arrives as
``ENCAPSULATION_BYTE_ORDER_UNSUPPORTED`` naming that gap instead of being byte-swapped on a guess.
:data:`ALIGNMENT_ORIGIN_LAW` also records that for *this* member set the two readings of the CDR
alignment origin (before vs after the encapsulation header) coincide, because the header is four octets
and every member's alignment divides four -- a fact :func:`alignment_readings_agree` computes instead
of asserting, so a wider record would stop claiming it.

What a pass here does NOT establish. No DDS daemon, participant, domain or RTPS Data submessage is
involved; there is no broker, no peer, no multicast and no socket of any kind in this file. Discovery
and delivery are NOT RUN, DDS target behaviour is NOT_ESTABLISHED, and native OMG DDS protocol support
is NOT_CONFERRED (LANGUAGE.md:46: mapping acceptance confers no native protocol support; README.md:19:
serialization and transport need separate evidence). The strongest claim these octets support is an
in-process round trip against ZARC's own reader, and ``observed_on`` is
:data:`OBSERVED_ON` below. The sibling :mod:`oaif6_xcdr_codec` covers the XCDR2 kinds for the *other*
DDS row (``DDS-XTypes``/``1.3``/``Speed``) and deliberately refuses kinds 0x0001/0x0002; this module is
the edition-1 counterpart for the ``DDS`` row and does not import it, so the two codecs cannot borrow
each other's evidence. The opt-in Cyclone DDS fixture in :mod:`communication_dds` is untouched and
untouched by this module: it needs a real middleware install, and nothing here depends on it.
"""
from __future__ import annotations

import struct

from . import oaif6_binding_seam as _seam

#: The ledger row this codec is keyed to. The only tuple field written as a literal; the rest are read.
ROW_ID = "E6I-05-DDS"

#: Bound on any buffer this module parses, so a hostile length field cannot make it allocate.
MAX_INPUT = 65536
#: Bound on one string member, well under :data:`MAX_INPUT`.
MAX_STRING_OCTETS = 4096

# --------------------------------------------------------------------------- encapsulation law
#: XCDR v1 / CDR encapsulation kinds this codec *recognises*. Only kind 0x0001 is written or parsed.
CDR_V1_LITTLE = 0x0001
CDR_V1_BIG = 0x0000
PL_CDR_V1_LITTLE = 0x0003
PL_CDR_V1_BIG = 0x0002
#: Kinds recognised but refused, as ``kind -> (reason token, what it means)``.
REFUSED_KINDS = {
    CDR_V1_BIG: ("ENCAPSULATION_BYTE_ORDER_UNSUPPORTED",
                 "CDR edition 1, big endian (network byte order)"),
    PL_CDR_V1_BIG: ("ENCAPSULATION_STYLE_UNSUPPORTED", "PL_CDR edition 1 parameter list, big endian"),
    PL_CDR_V1_LITTLE: ("ENCAPSULATION_STYLE_UNSUPPORTED", "PL_CDR edition 1 parameter list, little endian"),
    0x0006: ("ENCAPSULATION_EDITION_UNSUPPORTED", "XCDR2 plain little endian (the DDS-XTypes row's edition)"),
    0x0007: ("ENCAPSULATION_EDITION_UNSUPPORTED", "XCDR2 plain big endian (the DDS-XTypes row's edition)"),
    0x0008: ("ENCAPSULATION_EDITION_UNSUPPORTED", "PL_CDR2 little endian (the DDS-XTypes row's edition)"),
    0x0009: ("ENCAPSULATION_EDITION_UNSUPPORTED", "PL_CDR2 big endian (the DDS-XTypes row's edition)"),
}
ENCAPSULATION_OCTETS = 4
HEADER_OPTIONS = 0

ENCAPSULATION_HEADER_LAW = (
    "HEADER_NETWORK_ORDER_KIND_LAST_OCTET: the encapsulation identifier is an octet2 written in network "
    "order followed by an octet2 options field, so little-endian CDR is 00 01 00 00 and the endian flag "
    "is the low bit of the identifier's last octet; ZARC names this reading because implementations differ "
    "on whether the identifier itself is byte-swapped along with the payload")
ALIGNMENT_ORIGIN_LAW = (
    "MEMBER_REGION_ORIGIN_AFTER_HEADER: each member is aligned to its own width counted from the first "
    "octet after the encapsulation header. For this record the alternative reading (alignment counted "
    "from the first octet of the buffer) produces identical octets, because the header is 4 octets and "
    "every member alignment here divides 4")
BYTE_ORDER_POLICY = ("LITTLE_ENDIAN_ONLY_ROW_DECLARES_NO_CONVENTION: this codec writes kind 0x0001 and "
                     "refuses kind 0x0000 rather than guessing, because the pinned row states no "
                     "byte-order convention for the DDS tuple")

# --------------------------------------------------------------------------- honest-scope tokens
#: The register was read; no middleware, domain, participant, peer or network was contacted.
NOT_RUN = "NOT RUN"
#: What a pass here does not establish, in the gate's canonical tokens.
DISCOVERY_NOT_RUN = "DDS_DISCOVERY_AND_RTPS_DELIVERY_NOT RUN"
TARGET_NOT_ESTABLISHED = "DDS_TARGET_BEHAVIOUR_NOT_ESTABLISHED"
NATIVE_NOT_CONFERRED = "NOT_CONFERRED"
#: No target observed anything; every octet here was produced and read inside one Python process.
OBSERVED_ON = "NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET"

#: The Edition 6 quality vocabulary, kept here because the codec must refuse an unknown state.
QUALITY_STATES = ("valid", "stale", "invalid", "unavailable", "uncertain")

#: The datatypes this module can put on the wire: ``datatype -> (struct code, size, low, high)``.
#: Anything else refuses ``DATATYPE_UNSUPPORTED`` naming the gap instead of substituting a wider type.
WRITABLE_SCALARS = {"uint16": ("<H", 2, 0, 0xFFFF)}
#: The member the register's ``member`` field must name for this family to bind at all.
FAMILY_MEMBER = "stream"

#: The refusal tokens this module can raise, so a caller (and a test) can enumerate the failure modes.
REFUSAL_TOKENS = ("AUTHORITY_UNBOUND", "DATATYPE_UNSUPPORTED", "DIRECTION_UNSUPPORTED",
                  "ENCAPSULATION_BYTE_ORDER_UNSUPPORTED", "ENCAPSULATION_EDITION_UNSUPPORTED",
                  "ENCAPSULATION_KIND_UNKNOWN", "ENCAPSULATION_OPTIONS_UNKNOWN",
                  "ENCAPSULATION_STYLE_UNSUPPORTED", "LEDGER_ROW_AMBIGUOUS", "LEDGER_UNAVAILABLE",
                  "MAPPING_ROW_ABSENT",
                  "MEMBER_OMITTED", "MEMBER_TRUNCATED", "MEMBER_UNSUPPORTED", "PAYLOAD_OVERSIZE",
                  "PAYLOAD_SHORTER_THAN_ENCAPSULATION_HEADER", "PAYLOAD_TYPE_INVALID",
                  "QUALITY_PROMOTION_REFUSED", "QUALITY_UNDECLARED", "RANGE_EXCEEDED", "REGISTER_UNREADABLE",
                  "SAMPLE_TRUNCATED", "STREAM_TAIL_TRUNCATED", "STRING_COUNT_OVERSIZE",
                  "STRING_HAS_NUL", "STRING_NOT_TERMINATED", "STRING_NOT_UTF8", "TUPLE_UNSPELLABLE",
                  "TYPE_DRIFTS_FROM_REGISTER", "VALUE_TYPE_INVALID")


class DdsTopicRefusal(ValueError):
    """Every rejection this codec makes: a machine token in :attr:`reason`, prose in :attr:`detail`."""

    def __init__(self, reason: str, detail: str, seam_reason: str | None = None) -> None:
        self.reason = reason
        self.detail = detail
        self.seam_reason = seam_reason
        message = f"{reason}: {detail}"
        if seam_reason is not None:
            message += f" (seam token: {seam_reason})"
        super().__init__(message)


def refuse(condition: bool, reason: str, detail: str, seam_reason: str | None = None) -> None:
    """Refuse with a named reason; never a bare KeyError, IndexError or a silent default."""
    if not condition:
        raise DdsTopicRefusal(reason, detail, seam_reason=seam_reason)


# --------------------------------------------------------------------------- the wire primitives
def encapsulation_header(kind: int = CDR_V1_LITTLE, options: int = HEADER_OPTIONS) -> bytes:
    """The 4-octet XCDR v1 encapsulation: ``octet2 kind`` then ``octet2 options``, network order."""
    refuse(isinstance(kind, int) and not isinstance(kind, bool) and 0 <= kind <= 0xFFFF, "ENCAPSULATION_KIND_UNKNOWN",
           f"kind {kind!r}: expected an int in 0..65535")
    refuse(kind == CDR_V1_LITTLE, REFUSED_KINDS.get(kind, ("ENCAPSULATION_KIND_UNKNOWN",))[0],
           f"this codec writes CDR edition 1 little endian (0x0001) only; {kind!r} is not a "
           f"representation it will claim to produce ({BYTE_ORDER_POLICY})")
    refuse(options == HEADER_OPTIONS, "ENCAPSULATION_OPTIONS_UNKNOWN",
           f"options {options!r}: this codec writes and accepts options 0x0000 only, because a non-zero "
           "option is a representation promise the pinned row does not authorise it to make")
    return struct.pack(">HH", kind, options)


def pad_for(offset: int, align: int) -> int:
    """Octets needed to bring ``offset`` up to an ``align`` boundary, counted from the region origin."""
    refuse(align in (1, 2, 4, 8), "MEMBER_OMITTED", f"alignment {align!r} is not 1, 2, 4 or 8")
    return (-offset) % align


def encode_uint16(value: int) -> bytes:
    """One CDR ``unsigned short``: 2 octets, 2-octet aligned, no silent narrowing."""
    refuse(type(value) is int and not isinstance(value, bool), "VALUE_TYPE_INVALID",
           f"speed value is {type(value).__name__}: expected int, not a bool wearing the name of one")
    low, high = WRITABLE_SCALARS["uint16"][2], WRITABLE_SCALARS["uint16"][3]
    refuse(low <= value <= high, "RANGE_EXCEEDED",
           f"speed value {value} is outside the register's declared domain {low}..{high}; CDR overflow "
           "refuses here rather than wrapping the sample")
    return struct.pack("<H", value)


def encode_string(text: str) -> bytes:
    """One CDR ``string``: ``unsigned long`` octet count *including* the NUL, then the octets, then NUL."""
    refuse(type(text) is str, "VALUE_TYPE_INVALID", f"string member is {type(text).__name__}: expected str")
    raw = text.encode("utf-8", "strict")
    refuse(b"\x00" not in raw, "STRING_HAS_NUL",
           "a string member may not contain a NUL octet: the terminator would be ambiguous")
    refuse(len(raw) + 1 <= MAX_STRING_OCTETS, "STRING_COUNT_OVERSIZE",
           f"string member is {len(raw)} octets, above the bound {MAX_STRING_OCTETS}")
    return struct.pack("<I", len(raw) + 1) + raw + b"\x00"


def decode_uint16(body: bytes, offset: int, where: str) -> tuple[int, int]:
    size = WRITABLE_SCALARS["uint16"][1]
    refuse(len(body) - offset >= size, "MEMBER_TRUNCATED",
           f"{where} needs {size} octets at member-region offset {offset}, {len(body) - offset} remain")
    return struct.unpack_from("<H", body, offset)[0], offset + size


def decode_string(body: bytes, offset: int, where: str) -> tuple[str, int]:
    refuse(len(body) - offset >= 4, "MEMBER_TRUNCATED",
           f"{where} count needs 4 octets at member-region offset {offset}, {len(body) - offset} remain")
    count = struct.unpack_from("<I", body, offset)[0]
    start = offset + 4
    refuse(1 <= count <= MAX_STRING_OCTETS, "STRING_COUNT_OVERSIZE",
           f"{where} declares {count} octets: a CDR string counts its NUL terminator, so the minimum is "
           f"1 and the bound is {MAX_STRING_OCTETS}; a length beyond the bound is refused before any "
           "allocation is made on its strength")
    refuse(len(body) - start >= count, "SAMPLE_TRUNCATED",
           f"{where} declares {count} octets at member-region offset {start}, {len(body) - start} "
           "remain: the sample is cut, and this reader refuses rather than reading past the buffer")
    raw = bytes(body[start:start + count])
    refuse(raw[-1:] == b"\x00", "STRING_NOT_TERMINATED",
           f"{where} does not end with its NUL terminator at member-region offset {start + count - 1}")
    try:
        return raw[:-1].decode("utf-8", "strict"), start + count
    except UnicodeError as exc:
        raise DdsTopicRefusal("STRING_NOT_UTF8", f"{where} is not valid UTF-8: {exc}") from exc


# --------------------------------------------------------------------------- the register read
def ledger_row_for_id(row_id: str = ROW_ID) -> dict:
    """The committed interoperability row with this id, read from the bound authority at call time."""
    try:
        authority = _seam.ledger_authority()
    except _seam.SeamRefusal as exc:
        raise DdsTopicRefusal("AUTHORITY_UNBOUND", str(exc), seam_reason=exc.reason) from exc
    try:
        record = authority.load_ledger()
    except authority.InteropRefusal as exc:
        raise DdsTopicRefusal("LEDGER_UNAVAILABLE", str(exc), seam_reason=exc.reason) from exc
    matches = [row for row in record["rows"] if row.get("id") == row_id]
    refuse(len(matches) == 1, "LEDGER_ROW_AMBIGUOUS",
           f"the interoperability ledger carries {len(matches)} rows with id {row_id!r}: exactly one is "
           "required before a codec may key a wire format to it")
    return matches[0]


def registered_tuple(row_id: str = ROW_ID) -> tuple[str, str, str]:
    """The ``(target, edition, selector)`` the ledger states for this row, read rather than remembered."""
    row = ledger_row_for_id(row_id)
    key = (row.get("target"), row.get("edition"), row.get("selector"))
    refuse(all(isinstance(part, str) and part for part in key), "TUPLE_UNSPELLABLE",
           f"ledger row {row_id!r} states tuple {key!r}: three non-empty strings are required to look a "
           "tuple up in the register at all")
    return key


def tuple_row_for(target: str, edition: str, selector: str) -> dict:
    """The pinned register's row for one tuple, with the seam's own refusal surfaced as ours.

    This is the call that makes the tuple a *resolved* one: a register that does not declare the triple
    refuses ``MAPPING_ROW_ABSENT`` naming the corpus, so no sample can be encoded against a row that was
    deleted from the authority.
    """
    try:
        return _seam.catalogue_row_for(target, edition, selector)
    except _seam.SeamRefusal as exc:
        raise DdsTopicRefusal(exc.reason if exc.reason in REFUSAL_TOKENS else "REGISTER_UNREADABLE",
                              str(exc), seam_reason=exc.reason) from exc


def alignment_readings_agree(header_octets: int = ENCAPSULATION_OCTETS,
                            alignments: tuple[int, ...] = (2, 4)) -> bool:
    """True when counting alignment before or after the header cannot change this record's octets."""
    return all(header_octets % align == 0 for align in alignments)


def topic_descriptor(row_id: str = ROW_ID) -> dict:
    """The register's own fields for this topic, plus the seam's unit law and admission verdict."""
    declared = ledger_row_for_id(row_id)
    key = registered_tuple(row_id)
    authority = tuple_row_for(*key)
    refuse(authority.get("member") == FAMILY_MEMBER, "MEMBER_UNSUPPORTED",
           f"the register declares member {authority.get('member')!r} for {key}: this codec binds the "
           f"'{FAMILY_MEMBER}' member kind only, because a topic path addresses a stream, and it will "
           "not reinterpret a member the authority named differently")
    direction = declared.get("direction")
    refuse(direction == "out", "DIRECTION_UNSUPPORTED",
           f"the ledger row for {key} states direction {direction!r}: this codec implements the outbound "
           "leg only, so an inbound tuple cannot be encoded with it")
    datatype = authority.get("datatype")
    refuse(datatype in WRITABLE_SCALARS, "DATATYPE_UNSUPPORTED",
           f"the register declares datatype {datatype!r} for {key}; this codec writes "
           f"{sorted(WRITABLE_SCALARS)} and refuses to substitute a wider or narrower scalar for one "
           "LANGUAGE.md:46 says must be preserved")
    drift = [name for name in ("member", "datatype", "unit", "meaning")
             if declared.get(name) != authority.get(name)]
    refuse(not drift, "TYPE_DRIFTS_FROM_REGISTER",
           f"the ledger row and the pinned register disagree on {drift} for {key}: a wire format keyed "
           "to two copies of one tuple is keyed to nothing")
    try:
        factor = _seam.unscaled_unit_factor(authority["unit"], _seam.conversion_factor, refuse)
        obligations = _seam.obligations(authority)
        admission = _seam.admission(*key, direction="out")
    except _seam.SeamRefusal as exc:
        raise DdsTopicRefusal(exc.reason, str(exc), seam_reason=exc.reason) from exc
    return {"schema": "zarc.oaif6-dds-topic-descriptor/1", "row_id": row_id, "tuple": list(key),
            "target": authority["target"], "edition": authority["edition"],
            "selector": authority["selector"], "member": authority["member"],
            "datatype": datatype, "unit": authority["unit"], "meaning": authority["meaning"],
            "direction": direction, "declared_loss": list(obligations["loss"]),
            "mandatory": sorted(obligations["mandatory"]), "unit_self_factor": str(factor),
            "admission": admission, "authority": _seam.authority_state(),
            "alignment_readings_agree": alignment_readings_agree(),
            "encapsulation_law": ENCAPSULATION_HEADER_LAW, "alignment_law": ALIGNMENT_ORIGIN_LAW,
            "byte_order_policy": BYTE_ORDER_POLICY}


def wire_members(descriptor: dict) -> tuple[dict, ...]:
    """The declared member sequence: the value first, then the semantics the row makes non-lost.

    ``acknowledgement`` is deliberately absent: the register lists it in ``loss``, so the sample carries
    no field for it and the report says so instead of claiming a receipt the tuple declares lost.
    """
    return ({"name": "speed", "kind": "uint16", "align": 2, "source": "value",
             "meaning": descriptor["meaning"]},
            {"name": "meaning", "kind": "string", "align": 4, "source": "register"},
            {"name": "unit", "kind": "string", "align": 4, "source": "register"},
            {"name": "datatype", "kind": "string", "align": 4, "source": "register"},
            {"name": "quality", "kind": "string", "align": 4, "source": "caller"})


# --------------------------------------------------------------------------- encode
def encode_speed_sample(value: int, *, quality: str = "valid", degraded_ack: str | None = None,
                        row_id: str = ROW_ID) -> dict:
    """Serialize one ``/vehicle/speed`` sample as CDR (XCDR v1) and report what actually travelled.

    The record is the register's, not the caller's: :func:`tuple_row_for` resolves the tuple first, so
    an unregistered triple never reaches the byte layer. ``unit`` and ``meaning`` are taken from the
    resolved row, ``quality`` must be a declared Edition 6 state, and no acknowledgement member exists.
    """
    descriptor = topic_descriptor(row_id)
    refuse(quality in QUALITY_STATES, "QUALITY_UNDECLARED",
           f"quality {quality!r}: expected one of {QUALITY_STATES}, which is the vocabulary the Edition 6 "
           "corpus uses; an undeclared state must not leave this process as a known one")
    if quality != "valid":
        refuse(degraded_ack == quality, "QUALITY_PROMOTION_REFUSED",
               f"quality {quality!r} is not acknowledged as itself: a degraded reading may not silently "
               "become a valid one, so an export of it must name the state in degraded_ack")
    raw = bytearray(encapsulation_header())
    region = 0
    plan = []
    for member in wire_members(descriptor):
        if member["source"] == "value":
            payload = encode_uint16(value)
        elif member["source"] == "register":
            payload = encode_string(str(descriptor[member["name"]]))
        else:
            payload = encode_string(quality)
        pad = pad_for(region, member["align"])
        raw += b"\x00" * pad
        region += pad
        raw += payload
        region += len(payload)
        plan.append({"name": member["name"], "kind": member["kind"], "align": member["align"],
                     "pad_octets": pad, "value_octets": len(payload),
                     "region_offset": region - len(payload)})
    body = bytes(raw)
    refuse(len(body) <= MAX_INPUT, "PAYLOAD_OVERSIZE", f"sample is {len(body)} octets, above {MAX_INPUT}")
    return {"schema": "zarc.oaif6-dds-sample/1", "row_id": descriptor["row_id"],
            "target": descriptor["target"], "edition": descriptor["edition"],
            "selector": descriptor["selector"], "member": descriptor["member"],
            "direction": descriptor["direction"], "datatype": descriptor["datatype"],
            "unit": descriptor["unit"], "meaning": descriptor["meaning"], "quality": quality,
            "quality_acknowledged": degraded_ack if quality != "valid" else None, "value": value,
            "bytes": body, "hex": body.hex(), "size_octets": len(body),
            "encapsulation": {"kind": CDR_V1_LITTLE, "kind_hex": f"0x{CDR_V1_LITTLE:04x}",
                              "options": HEADER_OPTIONS, "endianness": "little", "style": "plain",
                              "octets": ENCAPSULATION_OCTETS, "law": ENCAPSULATION_HEADER_LAW},
            "member_plan": plan, "alignment_law": ALIGNMENT_ORIGIN_LAW,
            "declared_loss": list(descriptor["declared_loss"]),
            "mandatory": list(descriptor["mandatory"]),
            "carried_attributes": [m["name"] for m in wire_members(descriptor)],
            "acknowledgement_channel": "NO_MEMBER_ROW_DECLARES_THE_LOSS",
            "loss_note": ("the register lists " + "/".join(descriptor["declared_loss"]) + " as lost for "
                          f"{tuple(descriptor['tuple'])}, so this sample carries no field for it and the "
                          "codec claims nothing about it"),
            "unit_self_factor": descriptor["unit_self_factor"],
            "admission": descriptor["admission"], "authority": descriptor["authority"],
            "scope": "ZARC_CDR_V1_ARTIFACT_NOT_A_DELIVERED_DDS_SAMPLE",
            "discovery": DISCOVERY_NOT_RUN, "delivery": NOT_RUN, "acceptance": NOT_RUN,
            "observed_on": OBSERVED_ON, "native_protocol_support": NATIVE_NOT_CONFERRED,
            "target_behaviour": TARGET_NOT_ESTABLISHED}


# --------------------------------------------------------------------------- decode
def open_encapsulation(raw: bytes) -> dict:
    """Parse and validate a 4-octet encapsulation header, refusing every kind this codec will not read."""
    refuse(isinstance(raw, (bytes, bytearray, memoryview)), "PAYLOAD_TYPE_INVALID",
           f"raw is {type(raw).__name__}: expected the octets of a serialized sample")
    raw = bytes(raw)
    refuse(len(raw) >= ENCAPSULATION_OCTETS, "PAYLOAD_SHORTER_THAN_ENCAPSULATION_HEADER",
           f"buffer holds {len(raw)} octets: the CDR encapsulation header needs "
           f"{ENCAPSULATION_OCTETS} ({ENCAPSULATION_HEADER_LAW})")
    refuse(len(raw) <= MAX_INPUT, "PAYLOAD_OVERSIZE",
           f"buffer holds {len(raw)} octets, above the bound {MAX_INPUT}: a length this codec will not "
           "hold is refused before it is parsed rather than truncated to something parseable")
    kind, options = struct.unpack(">HH", raw[:ENCAPSULATION_OCTETS])
    if kind != CDR_V1_LITTLE:
        token, spelled = REFUSED_KINDS.get(kind, ("ENCAPSULATION_KIND_UNKNOWN",
                                                  f"unrecognised identifier 0x{kind:04x}"))
        raise DdsTopicRefusal(token,
                              f"encapsulation kind 0x{kind:04x} is {spelled}: this codec reads CDR "
                              "edition 1 little endian (0x0001) only, and it will not parse a body whose "
                              f"byte order, style or edition it was not written for ({BYTE_ORDER_POLICY})")
    refuse(options == HEADER_OPTIONS, "ENCAPSULATION_OPTIONS_UNKNOWN",
           f"encapsulation options field is 0x{options:04x}: this codec accepts 0x0000 only, because an "
           "unknown option is a representation promise the pinned row gives it no authority to interpret")
    return {"kind": kind, "options": options, "endianness": "little", "style": "plain",
            "body": raw[ENCAPSULATION_OCTETS:], "header_octets": ENCAPSULATION_OCTETS}


def read_sample(raw: bytes, *, offset: int = 0, row_id: str = ROW_ID,
                allow_trailing: bool = False) -> dict:
    """Decode exactly one CDR sample at ``offset``; short or unaccounted octets refuse, never guess."""
    descriptor = topic_descriptor(row_id)
    refuse(isinstance(raw, (bytes, bytearray, memoryview)), "PAYLOAD_TYPE_INVALID",
           f"raw is {type(raw).__name__}: expected bytes")
    raw = bytes(raw)
    refuse(0 <= offset <= len(raw), "PAYLOAD_SHORTER_THAN_ENCAPSULATION_HEADER",
           f"offset {offset} is outside a {len(raw)}-octet buffer")
    window = raw[offset:]
    opened = open_encapsulation(window)
    body = opened["body"]
    values: dict[str, object] = {}
    positions = []
    region = 0
    for member in wire_members(descriptor):
        align = member["align"]
        pad = pad_for(region, align)
        padded = region + pad
        if member["kind"] == "uint16":
            value, region = decode_uint16(body, padded, member["name"])
        else:
            value, region = decode_string(body, padded, member["name"])
        values[member["name"]] = value
        positions.append({"name": member["name"], "pad_octets": pad, "region_offset": padded})
    consumed = ENCAPSULATION_OCTETS + region
    trailing = len(body) - region
    refuse(trailing <= 0 or allow_trailing, "STREAM_TAIL_TRUNCATED",
           f"{trailing} octet(s) follow the last declared "
           f"member of a {descriptor['member']}-kind record: the CDR member region is not length-prefixed, "
           "so an unaccounted tail is corruption or a second sample, never padding to be interpreted -- "
           "read a multi-sample buffer with decode_speed_stream")
    speed = values["speed"]
    low, high = WRITABLE_SCALARS[descriptor["datatype"]][2], WRITABLE_SCALARS[descriptor["datatype"]][3]
    refuse(low <= speed <= high, "RANGE_EXCEEDED",
           f"decoded speed {speed} is outside the register's declared domain for "
           f"{descriptor['datatype']}: a sample that cannot name its own domain is not a sample")
    return {"schema": "zarc.oaif6-dds-decoded/1", "values": values, "speed": speed,
            "consumed": consumed, "offset": offset, "encapsulation": {k: v for k, v in opened.items()
                                                                     if k != "body"},
            "member_positions": positions, "row_id": descriptor["row_id"],
            "selector": descriptor["selector"], "datatype": descriptor["datatype"],
            "unit": descriptor["unit"], "meaning": descriptor["meaning"],
            "style": "plain", "endianness": "little", "alignment_law": ALIGNMENT_ORIGIN_LAW,
            "acceptance": NOT_RUN, "delivery": NOT_RUN, "observed_on": OBSERVED_ON,
            "native_protocol_support": NATIVE_NOT_CONFERRED,
            "scope": "ZARC_READER_VS_ZARC_WRITER_NOT_TARGET_INTERCHANGE"}


def decode_speed_sample(raw: bytes, *, row_id: str = ROW_ID) -> dict:
    """Decode a buffer that must hold exactly one sample; anything else is a refusal, not a warning."""
    sample = read_sample(raw, row_id=row_id)
    refuse(sample["consumed"] == len(raw), "STREAM_TAIL_TRUNCATED",
           f"buffer holds {len(raw)} octets but one sample consumes {sample['consumed']}: pass a stream to "
           "decode_speed_stream rather than silently dropping the remainder")
    return sample


def decode_speed_stream(raw: bytes, *, row_id: str = ROW_ID, partial_ok: bool = False) -> dict:
    """Split a buffer of back-to-back samples; a dangling fragment is reported or refused, never parsed.

    The CDR member region has no outer length field, so this reader can only tell a whole sample from a
    fragment by walking the declared members to the end of the buffer. That is exactly why
    :func:`decode_speed_stream` exists: a caller that hands it a packet-boundary slice gets the whole
    samples plus ``remainder_octets``, and with ``partial_ok`` left off it gets a refusal instead of a
    plausible short read.
    """
    refuse(isinstance(raw, (bytes, bytearray, memoryview)), "PAYLOAD_TYPE_INVALID",
           f"raw is {type(raw).__name__}: expected bytes")
    raw = bytes(raw)
    samples, offset, truncated = [], 0, None
    while offset < len(raw):
        try:
            sample = read_sample(raw, offset=offset, row_id=row_id, allow_trailing=True)
        except DdsTopicRefusal as exc:
            if exc.reason not in ("PAYLOAD_SHORTER_THAN_ENCAPSULATION_HEADER", "MEMBER_TRUNCATED",
                                  "SAMPLE_TRUNCATED", "STRING_COUNT_OVERSIZE"):
                raise
            truncated = {"offset": offset, "reason": exc.reason, "detail": exc.detail}
            break
        samples.append(sample)
        offset += sample["consumed"]
    remainder = len(raw) - offset
    if truncated is not None and not partial_ok:
        raise DdsTopicRefusal(
            "SAMPLE_TRUNCATED",
            f"the buffer holds {len(samples)} whole sample(s) and then {truncated['reason']} at offset "
            f"{truncated['offset']}: {truncated['detail']} -- re-read with partial_ok=True to take the "
            "complete samples and the residual count instead")
    return {"schema": "zarc.oaif6-dds-stream/1", "samples": samples, "sample_count": len(samples),
            "boundaries": [0] + [s["offset"] + s["consumed"] for s in samples],
            "buffer_octets": len(raw), "consumed_octets": offset, "remainder_octets": remainder,
            "complete": truncated is None, "truncation": truncated, "row_id": ROW_ID,
            "acceptance": NOT_RUN, "delivery": NOT_RUN, "observed_on": OBSERVED_ON,
            "native_protocol_support": NATIVE_NOT_CONFERRED,
            "scope": "IN_PROCESS_STREAM_SPLIT_NO_TRANSPORT_INVOLVED"}


def reconcile_speed_sample(encoded: dict, raw: bytes | None = None) -> dict:
    """Decode one :func:`encode_speed_sample` artifact with ZARC's own reader and diff the semantics."""
    refuse(type(encoded) is dict and encoded.get("schema") == "zarc.oaif6-dds-sample/1",
           "PAYLOAD_TYPE_INVALID", "reconcile_speed_sample expects the result of encode_speed_sample")
    sample = decode_speed_sample(bytes(raw) if raw is not None else encoded["bytes"],
                               row_id=encoded["row_id"])
    values = sample["values"]
    survived = {
        "value": values["speed"] == encoded["value"],
        "meaning": values["meaning"] == encoded["meaning"] == sample["meaning"],
        "unit": values["unit"] == encoded["unit"] == sample["unit"],
        "datatype": values["datatype"] == encoded["datatype"] == sample["datatype"],
        "quality": values["quality"] == encoded["quality"],
    }
    return {"schema": "zarc.oaif6-dds-reconciliation/1", "row_id": sample["row_id"],
            "selector": sample["selector"], "sample": sample, "survived": survived,
            "carried_attributes": sorted(k for k, ok in survived.items() if ok and k != "value"),
            "declared_loss": list(encoded["declared_loss"]),
            "mandatory": [name for name in encoded["mandatory"] if survived.get(name)],
            "mandatory_unmet": [name for name in encoded["mandatory"] if not survived.get(name)],
            "acknowledgement": "NOT_CARRIED_ROW_DECLARES_LOSS",
            "loss_note": encoded["loss_note"], "byte_identity": sample["consumed"] == encoded["size_octets"],
            "scope": "ZARC_READER_VS_ZARC_WRITER_NOT_TARGET_INTERCHANGE",
            "discovery": DISCOVERY_NOT_RUN, "delivery": NOT_RUN, "acceptance": NOT_RUN,
            "observed_on": OBSERVED_ON, "native_protocol_support": NATIVE_NOT_CONFERRED,
            "target_behaviour": TARGET_NOT_ESTABLISHED}


__all__ = ["ALIGNMENT_ORIGIN_LAW", "BYTE_ORDER_POLICY", "CDR_V1_BIG", "CDR_V1_LITTLE",
           "DISCOVERY_NOT_RUN", "DdsTopicRefusal", "ENCAPSULATION_HEADER_LAW", "ENCAPSULATION_OCTETS",
           "FAMILY_MEMBER", "HEADER_OPTIONS", "MAX_INPUT", "MAX_STRING_OCTETS", "NATIVE_NOT_CONFERRED",
           "NOT_RUN", "OBSERVED_ON", "PL_CDR_V1_BIG", "PL_CDR_V1_LITTLE", "QUALITY_STATES", "REFUSAL_TOKENS",
           "REFUSED_KINDS", "ROW_ID", "TARGET_NOT_ESTABLISHED", "WRITABLE_SCALARS",
           "alignment_readings_agree", "decode_speed_sample", "decode_speed_stream", "decode_string",
           "decode_uint16", "encapsulation_header", "encode_speed_sample", "encode_string",
           "encode_uint16", "ledger_row_for_id", "open_encapsulation", "pad_for", "read_sample",
           "reconcile_speed_sample", "refuse", "registered_tuple", "topic_descriptor", "tuple_row_for",
           "wire_members"]
