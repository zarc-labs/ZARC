# SPDX-License-Identifier: Apache-2.0
"""OAIF-style shared-memory stream layout for the Edition 6 ``SHM`` tuple.

Why this module exists. The pinned Edition 6 register declares the tuple
``("SHM", "OAIF SHM subset 1", "Speed")`` as a ``stream`` member carrying ``uint16`` samples with the
``ownership`` loss and the ``meaning`` preservation mandatory (mappings.json:503-515), and the
interoperability ledger row ``E6I-29-SHM`` records that nothing in ZARC resolves it: the existing
read-only local observation exchange in :mod:`.communication_ipc` shares memory with a peer but
"establishes no OAIF stream layout", which is precisely the missing piece this module supplies. That
module is not modified and not imported here; this file adds the layout, the coding law and the
register key, and nothing else.

What "OAIF-style" honestly means. The OAIF SHM subset in scope is an edition string in a mapping
register, not a byte-for-byte normative wire document ZARC holds. The header and slot arithmetic
below are ZARC's own synthetic layout, shaped to what the registered tuple demands (fixed-stride
element stream, ``uint16`` samples, unit ``1``, an explicit ownership-preserving sequence discipline
in the header) so that a future conformance case has something pinned to diff against. No OAIF
conformance is claimed; native protocol support is NOT_CONFERRED.

How the tuple is resolved. Exactly the way wave D's seam intends: :func:`stream_layout_for_tuple`
calls ``binding_seam.catalogue_row_for`` -- the register itself -- and refuses
``TUPLE_NOT_REGISTERED`` when the register holds no row, so a caller cannot obtain a layout for a
tuple the authority does not declare. The seam's :func:`~.oaif6_binding_seam.register_row` admits
only the AMQP and FMI families (``FAMILY_MEMBERS``, oaif6_binding_seam.py:51), so the SHM family law
-- member ``stream``, datatype ``uint16``, unit ``1``, the declared loss set -- is enforced here, in
this module, against the register row the seam read. The seam stays unedited and is imported
same-package; no ``simulation -> integration`` edge is added.

The layout (header 24 octets, all multi-octet fields big-endian, 4-octet alignment law:
``header_size % 4 == 0`` and ``entry_stride % 4 == 0``)::

    offset  size  field
    0       4     magic  b"OAIF"
    4       2     layout_version (u16, == 1)
    6       2     entry_stride   (u16, == 12)
    8       2     element_count  (u16, slots in the stream)
    10      2     header_size    (u16, == 24)
    12      2     dtype_code     (u16, 6 == UINT16)
    14      2     flags          (u16, reserved, == 0)
    16      4     producer_sequence (u32)
    20      4     consumer_sequence (u32)

Slot ``i`` starts at ``header_size + i * entry_stride`` and is 12 octets::

    0   4  slot_sequence   (u32)
    4   2  value           (u16)  -- the registered uint16 sample, unit "1", unscaled
    6   1  quality         (u8, 0 == GOOD)
    7   1  reserved        (u8, 0)
    8   4  timestamp_us    (u32)

The buffer may be a ``bytearray`` or an ``mmap`` region -- ``mmap`` is the substrate this exchange
class actually uses locally; ``multiprocessing.shared_memory`` segments are the caller's resource and
must be unlinked by the caller. Nothing here contacts another process: cross-process delivery and
the ownership/lease discipline that ``loss: ["ownership"]`` names are NOT RUN, target behaviour is
NOT_ESTABLISHED, and every refusal below is fail-closed with a named reason token.
"""
from __future__ import annotations

import mmap
from struct import Struct
from typing import Any

from . import oaif6_binding_seam as binding_seam

__all__ = [
    "STREAM_MAGIC", "LAYOUT_VERSION", "HEADER_SIZE", "ENTRY_STRIDE", "DTYPE_UINT16",
    "QUALITY_GOOD", "SHM_TUPLE", "NOT_RUN", "ShmLayoutRefusal", "stream_layout_for_tuple",
    "encode_header", "decode_header", "allocate_stream", "slot_offset", "encode_sample",
    "decode_sample", "write_sample", "read_sample", "advance_sequences", "layout_report",
]

#: Registered tuple this layout is keyed to; read from the register at call time, never assumed.
SHM_TUPLE = ("SHM", "OAIF SHM subset 1", "Speed")

#: Carried in every binding, mirroring ``oaif6_binding_seam.NOT_RUN``: the register was read, no
#: peer process and no shared-memory attach was performed.
NOT_RUN = "NOT_RUN_LAYOUT_ENCODED_IN_PROCESS_NO_PEER_ATTACHED"

STREAM_MAGIC = b"OAIF"
LAYOUT_VERSION = 1
HEADER_SIZE = 24
ENTRY_STRIDE = 12
DTYPE_UINT16 = 6
QUALITY_GOOD = 0

_HEADER_STRUCT = Struct("!4sHHHHHH II".replace(" ", ""))
_SLOT_STRUCT = Struct("!IHBBI".replace(" ", ""))
_ALIGNMENT = 4

# The dtype code the layout is written for; the register row's datatype must agree before the
# layout is handed out, which is checked against the seam-read row in stream_layout_for_tuple.
_ROW_DATATYPE_BY_DTYPE = {DTYPE_UINT16: "uint16"}


class ShmLayoutRefusal(ValueError):
    """Every rejection this layout makes, carrying a machine-readable reason token."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        super().__init__(f"{reason}: {detail}")


def refuse(condition: bool, reason: str, detail: str) -> None:
    """Guard: fail closed with a named token, never with a bare struct.error or IndexError."""
    if not condition:
        raise ShmLayoutRefusal(reason, detail)


def _as_writable(buffer: Any, what: str) -> Any:
    if isinstance(buffer, (bytearray, memoryview)) or hasattr(buffer, "seek"):
        return buffer
    refuse(isinstance(buffer, (bytes, bytearray)), "ARG_TYPE",
           f"{what} must be a bytearray, memoryview or mmap region, not {type(buffer).__name__}")
    return buffer


# --------------------------------------------------------------------------- register key
def stream_layout_for_tuple(target: str, edition: str, selector: str, *, element_count: int,
                            direction: str = "out") -> dict[str, Any]:
    """Resolve the tuple through the Edition 6 register and return its pinned stream layout.

    This is the symbol the ledger row cites: the register read (``binding_seam.catalogue_row_for``)
    and the coding law (``encode_header``/``encode_sample`` pack the bytes) meet in one call path, so
    the layout a caller receives is the one the declared row authorises -- member, datatype and unit
    are the register's own values, and a row that states anything else refuses rather than being
    reinterpreted. The returned mapping carries the header template produced by :func:`encode_header`
    so callers can pin byte offsets without writing them first.
    """
    try:
        authority = binding_seam.catalogue_row_for(target, edition, selector)
    except binding_seam.SeamRefusal as caught:
        if caught.reason == "MAPPING_ROW_ABSENT":
            raise ShmLayoutRefusal(
                "TUPLE_NOT_REGISTERED",
                f"({target}, {edition}, {selector}): the pinned Edition 6 register holds no SHM "
                f"mapping row for this tuple, so no layout may be keyed to it "
                f"({binding_seam.authority_state()['authority']})") from caught
        raise
    refuse(authority.get("member") == "stream", "MEMBER_UNSUPPORTED",
           f"the register declares member {authority.get('member')!r} for {(target, edition, selector)};"
           " this layout codes fixed-stride element streams only")
    dtype_code = DTYPE_UINT16
    refuse(_ROW_DATATYPE_BY_DTYPE[dtype_code] == authority.get("datatype"), "DTYPE_MISMATCH",
           f"the register declares datatype {authority.get('datatype')!r} but this layout codes "
           f"{_ROW_DATATYPE_BY_DTYPE[dtype_code]!r}; dtype_code {dtype_code} would mislabel the slot")
    refuse(authority.get("unit") == "1", "UNIT_UNSUPPORTED",
           f"the register declares unit {authority.get('unit')!r}; this layout carries the value field"
           " unscaled and is only valid for the dimensionless unit '1'")
    refuse(direction == "out", "DIRECTION_UNSUPPORTED",
           f"direction {direction!r}: E6I-29-SHM registers the producer (outbound) leg; the inbound"
           " consumer leg needs its own registered row")
    obligations = binding_seam.obligations(authority)
    refuse("meaning" in obligations["mandatory"], "OBLIGATION_UNDECLARED",
           f"row for {(target, edition, selector)} does not make 'meaning' mandatory; a layout that"
           " encodes the sample without that obligation would overstate what the register admits")
    refuse(isinstance(element_count, int) and 1 <= element_count <= 0xFFFF, "ELEMENT_COUNT_INVALID",
           f"element_count {element_count!r}: the header field is a uint16, so the stream must hold"
           " between 1 and 65535 slots")
    header = encode_header(element_count=element_count, producer_sequence=0, consumer_sequence=0)
    return {"schema": "zarc.oaif6-shm-stream/1", "tuple": [target, edition, selector],
            "row_id_hint": authority.get("id"), "direction": direction, "header_template": header,
            "header_size": HEADER_SIZE, "entry_stride": ENTRY_STRIDE, "element_count": element_count,
            "dtype_code": dtype_code, "buffer_size": HEADER_SIZE + ENTRY_STRIDE * element_count,
            "alignment": _ALIGNMENT, "declared_loss": list(obligations["loss"]),
            "mandatory": sorted(obligations["mandatory"]),
            "authority": binding_seam.authority_state(),
            "admission": binding_seam.admission(target, edition, selector, direction),
            "native_protocol_support": "NOT_CONFERRED", "acceptance": NOT_RUN,
            "cross_process_delivery": "NOT_RUN", "lease_discipline": "NOT_RUN",
            "target_behaviour": "NOT_ESTABLISHED"}


# --------------------------------------------------------------------------- header coding
def encode_header(*, element_count: int, producer_sequence: int = 0,
                  consumer_sequence: int = 0, flags: int = 0) -> bytes:
    """Pack the 24-octet stream header; the alignment law is part of the encoder, not prose."""
    refuse(isinstance(element_count, int) and 1 <= element_count <= 0xFFFF, "ELEMENT_COUNT_INVALID",
           f"element_count {element_count!r} is not a uint16 slot count")
    for name, value in (("producer_sequence", producer_sequence),
                        ("consumer_sequence", consumer_sequence)):
        refuse(isinstance(value, int) and 0 <= value <= 0xFFFFFFFF, "SEQUENCE_OUT_OF_RANGE",
               f"{name} {value!r} does not fit the uint32 header field")
    refuse(isinstance(flags, int) and 0 <= flags <= 0xFFFF, "FLAGS_OUT_OF_RANGE",
           f"flags {flags!r} does not fit the uint16 header field")
    refuse(HEADER_SIZE % _ALIGNMENT == 0 and ENTRY_STRIDE % _ALIGNMENT == 0, "ALIGNMENT_LAW_BROKEN",
           f"header_size {HEADER_SIZE} or entry_stride {ENTRY_STRIDE} is not a multiple of"
           f" {_ALIGNMENT}: the layout's alignment law would not hold for slot addresses")
    return _HEADER_STRUCT.pack(STREAM_MAGIC, LAYOUT_VERSION, ENTRY_STRIDE, element_count,
                               HEADER_SIZE, DTYPE_UINT16, flags, producer_sequence,
                               consumer_sequence)


def decode_header(buffer: Any) -> dict[str, Any]:
    """Read and validate the header; every disagreement with the layout refuses by name."""
    _as_writable(buffer, "buffer")
    raw = bytes(buffer[:HEADER_SIZE] if len(buffer) >= HEADER_SIZE else buffer)
    refuse(len(raw) >= HEADER_SIZE, "BUFFER_TRUNCATED",
           f"buffer holds {len(raw)} octets, below the {HEADER_SIZE}-octet header: nothing about the"
           " stream can be inferred from a fragment, so this refuses rather than guesses")
    if raw[:4] != STREAM_MAGIC:
        raise ShmLayoutRefusal("BAD_MAGIC",
                               f"header magic {raw[:4]!r} is not {STREAM_MAGIC!r}: the region is not"
                               " an OAIF-style ZARC stream, and reading it as one would decode noise"
                               " as samples")
    (magic, layout_version, entry_stride, element_count, header_size, dtype_code, flags,
     producer_sequence, consumer_sequence) = _HEADER_STRUCT.unpack(raw)
    if layout_version != LAYOUT_VERSION:
        raise ShmLayoutRefusal("UNSUPPORTED_LAYOUT_VERSION",
                               f"header declares layout_version {layout_version}, this build codes"
                               f" {LAYOUT_VERSION}: an unknown layout's slot arithmetic is not this one")
    refuse(header_size == HEADER_SIZE, "HEADER_SIZE_MISMATCH",
           f"header declares header_size {header_size} but this layout pins {HEADER_SIZE}: slot"
           " offsets computed against a different header would read the wrong octets")
    refuse(entry_stride == ENTRY_STRIDE, "STRIDE_MISMATCH",
           f"header declares entry_stride {entry_stride} but this layout pins {ENTRY_STRIDE}:"
           " the region was written by a different element record, so every slot read would drift")
    refuse(dtype_code == DTYPE_UINT16, "DTYPE_MISMATCH",
           f"header declares dtype_code {dtype_code}, expected {DTYPE_UINT16} (uint16): the value"
           " field would not be the registered datatype")
    return {"magic": magic, "layout_version": layout_version, "entry_stride": entry_stride,
            "element_count": element_count, "header_size": header_size, "dtype_code": dtype_code,
            "flags": flags, "producer_sequence": producer_sequence,
            "consumer_sequence": consumer_sequence, "stream_bytes": header_size + entry_stride * element_count}


# --------------------------------------------------------------------------- stream buffer
def allocate_stream(element_count: int, *, use_mmap: bool = False) -> Any:
    """Return a zeroed stream buffer with a valid header: a bytearray, or an anonymous mmap region.

    ``mmap.mmap(-1, n)`` is the same allocation class the local observation exchange uses, kept
    in-process; no named shared-memory segment is created, so there is no OS resource for a caller
    to leak. Buffers from other sources are accepted by every other function in this module.
    """
    refuse(isinstance(element_count, int) and 1 <= element_count <= 0xFFFF, "ELEMENT_COUNT_INVALID",
           f"element_count {element_count!r} is not a uint16 slot count")
    total = HEADER_SIZE + ENTRY_STRIDE * element_count
    if use_mmap:
        region = mmap.mmap(-1, total)
        region.seek(0)
        region.write(encode_header(element_count=element_count))
        region.seek(0)
        return region
    buffer = bytearray(total)
    buffer[0:HEADER_SIZE] = encode_header(element_count=element_count)
    return buffer


def slot_offset(header: dict[str, Any], slot: int) -> int:
    """The absolute byte offset of slot ``i``; out-of-range indexes refuse, they do not clamp."""
    refuse(isinstance(slot, int), "SLOT_OUT_OF_RANGE", f"slot index {slot!r} is not an integer")
    refuse(0 <= slot < header["element_count"], "SLOT_OUT_OF_RANGE",
           f"slot index {slot} is outside 0..{header['element_count'] - 1}: this stream declares"
           f" {header['element_count']} elements, and wrapping or clamping would silently overwrite"
           " or misread another element's storage")
    return header["header_size"] + slot * header["entry_stride"]


def encode_sample(*, value: int, slot_sequence: int = 0, quality: int = QUALITY_GOOD,
                  timestamp_us: int = 0) -> bytes:
    """Pack one 12-octet element record for a uint16 sample, unscaled (the register's unit law)."""
    refuse(isinstance(value, int) and 0 <= value <= 0xFFFF, "VALUE_OUT_OF_RANGE",
           f"value {value!r} does not fit the registered uint16 datatype; the layout has no field to"
           " carry a truncated or scaled sample, so it refuses instead of wrapping")
    refuse(isinstance(slot_sequence, int) and 0 <= slot_sequence <= 0xFFFFFFFF,
           "SEQUENCE_OUT_OF_RANGE", f"slot_sequence {slot_sequence!r} is not a uint32")
    refuse(isinstance(quality, int) and 0 <= quality <= 0xFF, "QUALITY_OUT_OF_RANGE",
           f"quality {quality!r} is not a uint8")
    refuse(isinstance(timestamp_us, int) and 0 <= timestamp_us <= 0xFFFFFFFF,
           "TIMESTAMP_OUT_OF_RANGE", f"timestamp_us {timestamp_us!r} is not a uint32")
    return _SLOT_STRUCT.pack(slot_sequence, value, quality, 0, timestamp_us)


def decode_sample(entry: Any) -> dict[str, Any]:
    """Unpack one 12-octet element record; a short fragment refuses, never zero-pads."""
    raw = bytes(entry)
    refuse(len(raw) >= ENTRY_STRIDE, "BUFFER_TRUNCATED",
           f"element record is {len(raw)} octets, below the {ENTRY_STRIDE}-octet stride: a partial"
           " sample would be published as if it were complete")
    slot_sequence, value, quality, _reserved, timestamp_us = _SLOT_STRUCT.unpack(raw[:ENTRY_STRIDE])
    return {"slot_sequence": slot_sequence, "value": value, "quality": quality,
            "timestamp_us": timestamp_us, "dtype": "uint16", "unit": "1"}


# --------------------------------------------------------------------------- in-buffer ops
def write_sample(buffer: Any, slot: int, value: int, *, slot_sequence: int = 0,
                 quality: int = QUALITY_GOOD, timestamp_us: int = 0,
                 bump_producer: bool = True) -> dict[str, Any]:
    """Encode one sample into ``slot`` and advance the producer sequence, header-validated first."""
    _as_writable(buffer, "buffer")
    header = decode_header(buffer)
    offset = slot_offset(header, slot)
    entry = encode_sample(value=value, slot_sequence=slot_sequence, quality=quality,
                          timestamp_us=timestamp_us)
    refuse(offset + ENTRY_STRIDE <= len(buffer), "BUFFER_TRUNCATED",
           f"buffer holds {len(buffer)} octets but slot {slot} needs octets"
           f" {offset}..{offset + ENTRY_STRIDE}: the header promises {header['element_count']}"
           " elements the allocation does not contain, so this refuses instead of extending the view")
    buffer[offset:offset + ENTRY_STRIDE] = entry
    if bump_producer:
        producer = header["producer_sequence"] + 1
        buffer[16:20] = Struct("!I").pack(producer)
        return {"slot": slot, "offset": offset, "producer_sequence": producer,
                "bytes_written": ENTRY_STRIDE, "acceptance": NOT_RUN}
    return {"slot": slot, "offset": offset, "producer_sequence": header["producer_sequence"],
            "bytes_written": ENTRY_STRIDE, "acceptance": NOT_RUN}


def read_sample(buffer: Any, slot: int) -> dict[str, Any]:
    """Decode the element at ``slot``, or refuse with the named reason the layout gives."""
    _as_writable(buffer, "buffer")
    header = decode_header(buffer)
    offset = slot_offset(header, slot)
    refuse(offset + ENTRY_STRIDE <= len(buffer), "BUFFER_TRUNCATED",
           f"buffer holds {len(buffer)} octets but slot {slot} ends at"
           f" {offset + ENTRY_STRIDE}: the stream region is shorter than its own header claims")
    sample = decode_sample(buffer[offset:offset + ENTRY_STRIDE])
    sample["slot"] = slot
    sample["offset"] = offset
    return sample


def advance_sequences(buffer: Any, *, producer: int | None = None,
                      consumer: int | None = None) -> dict[str, int]:
    """Set the header sequence counters; ownership of these counters is the declared loss.

    The register declares ``loss: ["ownership"]`` for this tuple: a projection through this layout
    carries the sample meaning, but who owns the region and who may move which counter is lending/
    borrowing semantics the tree does not enforce (LANGUAGE.md:36, quoted by the ledger row). This
    function only writes the two uint32 counters; establishing the discipline is NOT RUN here.
    """
    _as_writable(buffer, "buffer")
    header = decode_header(buffer)
    for name, value, lo, hi in (("producer", producer, 0, 0xFFFFFFFF),
                                ("consumer", consumer, 0, 0xFFFFFFFF)):
        if value is None:
            continue
        refuse(isinstance(value, int) and lo <= value <= hi, "SEQUENCE_OUT_OF_RANGE",
               f"{name}_sequence {value!r} does not fit the uint32 header field")
    if producer is not None:
        buffer[16:20] = Struct("!I").pack(producer)
    if consumer is not None:
        buffer[20:24] = Struct("!I").pack(consumer)
    fresh = decode_header(buffer)
    return {"producer_sequence": fresh["producer_sequence"],
            "consumer_sequence": fresh["consumer_sequence"], "ownership_enforced": "NOT_RUN"}


def layout_report(target: str = SHM_TUPLE[0], edition: str = SHM_TUPLE[1],
                  selector: str = SHM_TUPLE[2], *, element_count: int = 4) -> dict[str, Any]:
    """Register-keyed description of the layout: offsets, alignment and honest scope tokens."""
    binding = stream_layout_for_tuple(target, edition, selector, element_count=element_count)
    binding["slots"] = [{"slot": i, "offset": HEADER_SIZE + i * ENTRY_STRIDE}
                        for i in range(element_count)]
    binding["cross_process_delivery"] = "NOT_RUN"
    binding["lease_discipline"] = "NOT_RUN"
    binding["observed_on"] = "NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET"
    return binding
