# SPDX-License-Identifier: Apache-2.0
"""The record/data half of ZARC's ASAM MDF 4.x subset: channel specs, laws and packed records.

Which half lives where. This module is the record data layer of the subset -- the channel
descriptor (:func:`channel_spec`), the sample law (:func:`physical_value`, :func:`raw_for_physical`),
the record bit layout (:func:`assign_offsets`) and the record-bytes codec (:func:`pack_record`,
:func:`unpack_record`), plus the refusal surface (:class:`MDFRefusal`, :func:`require`) and the
dtype/law/dimensional-limit vocabulary both halves read. The block chain and the file -- ID block,
HDR, DG, CG, CN, CC and TX addresses, tags and link integrity, the reader that re-derives all of it
from disk, and the Edition 6 tuple binding -- live in :mod:`engineering.simulation.oaif6_mdf_records`,
which imports this module and re-exports every public name below, so an existing
``from engineering.simulation.oaif6_mdf_records import channel_spec`` resolves unchanged. The split is
an address change and nothing else: this code was one 980-line file that the size census in
``tests/test_module_size_ledger.py`` counted in the 900-1000 band.

What this is. The packed-record law of the subset, stated without a file: a record is a fixed byte
buffer, a channel is a ``(bit_offset, bit_count, dtype, byte_order, law)`` field inside it, and a
physical value is the declared law applied to the raw field. :func:`pack_record` and
:func:`unpack_record` are inverse by construction, which the hand-computed byte vectors in
``tests/simulation/test_oaif6_mdf_records.py`` pin.

What this is **not**, stated plainly because the ledger's ``tier_ceiling_law`` requires it: this is
ZARC's subset of MDF 4.x, not the ASAM specification, and no ASAM-authorized tool, vendor MDF library
or conformance suite has produced or consumed a record area these functions handle -- the only
consumer in any executed ZARC evidence is the reader in :mod:`.oaif6_mdf_records`. It claims no
Edition 6 target support: LANGUAGE.md:46 says mapping acceptance confers no native protocol support,
and README.md:19 says serialization and transport need separate evidence. This half carries no
cross-package import at all; the subset's single ``simulation -> integration`` statement stays in
:func:`engineering.simulation.oaif6_mdf_records.edition6_tuple`.
"""
from __future__ import annotations

import math
import re
import struct
from typing import Any

NAME_LIMIT, LONG_LIMIT, DESC_LIMIT, UNIT_LIMIT, PROGRAM_LIMIT = 32, 32, 32, 64, 20
CHANNEL_LIMIT, RECORD_BYTE_LIMIT, SAMPLE_LIMIT, TEXT_BLOCK_LIMIT = 128, 4096, 200_000, 4096

#: MDF 4.x channel data types ZARC encodes and decodes, using the specification's own dtype numbers.
DTYPE_UINT, DTYPE_INT, DTYPE_FLOAT, DTYPE_DOUBLE, DTYPE_BOOL, DTYPE_TEXT = 1, 2, 3, 4, 5, 6
SIGNED_TYPES = {DTYPE_UINT: "unsigned", DTYPE_INT: "signed"}
FLOAT_TYPES = {DTYPE_FLOAT: 32, DTYPE_DOUBLE: 64}
DTYPE_NAMES = {DTYPE_UINT: "uint", DTYPE_INT: "int", DTYPE_FLOAT: "float", DTYPE_DOUBLE: "double",
               DTYPE_BOOL: "bool", DTYPE_TEXT: "text"}
SUPPORTED_DTYPES = frozenset(DTYPE_NAMES)

#: Conversion laws: 0 is the "no conversion" identity, 1 is the interception law
#: ``physical = cc_p1 + cc_p2 * raw``. Every other MDF linear law refuses.
LAW_IDENTITY, LAW_AFFINE = 0, 1
SUPPORTED_LAWS = (LAW_IDENTITY, LAW_AFFINE)
LAW_NAMES = {LAW_IDENTITY: "identity", LAW_AFFINE: "affine"}
BYTE_ORDER_LITTLE, BYTE_ORDER_BIG = 0, 1

_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.\-]{0,31}")
_UNIT = re.compile(r"[\x20-\x7e]{0,63}")



class MDFRefusal(ValueError):
    """Refusal carrying a machine ``reason`` token plus the authority the request is missing."""

    def __init__(self, reason: str, detail: str, missing_authority: str = "") -> None:
        self.reason = reason
        self.missing_authority = missing_authority
        super().__init__(f"{reason}: {detail}"
                         + (f" Missing authority: {missing_authority}." if missing_authority else ""))


def require(condition: Any, reason: str, detail: str, missing_authority: str = "") -> None:
    if not condition:
        raise MDFRefusal(reason, detail, missing_authority)



def channel_spec(name: str, dtype: int, bit_count: int, values: list[Any], *,
                 unit: str = "", long_name: str = "", description: str = "",
                 byte_order: int = BYTE_ORDER_LITTLE, law: int = LAW_IDENTITY,
                 offset: float = 0.0, factor: float = 1.0, raw_min: Any = None, raw_max: Any = None,
                 phys_min: Any = None, phys_max: Any = None) -> dict[str, Any]:
    """One channel of the subset: identity, storage layout, conversion law and raw samples.

    ``values`` are raw storage values -- ``int`` for the integer types, finite numbers for
    float/double, ``bool``/0/1 for boolean, ASCII ``str`` for text. Physical values are always
    derived through :func:`physical_value`, never stored independently. A declared ``phys_min`` or
    ``phys_max`` is a law, not a label: every sample is checked against it here, so a channel that
    would make its own file unreadable cannot be built in the first place.
    """
    require(type(name) is str and _NAME.fullmatch(name) is not None, "NAME_INVALID",
            f"channel short name {name!r}: expected ASCII [A-Za-z_][A-Za-z0-9_.-] of 1..32 chars")
    require(type(dtype) is int and dtype in SUPPORTED_DTYPES, "DTYPE_UNSUPPORTED",
            f"channel {name!r} dtype {dtype!r}: ZARC encodes {sorted(SUPPORTED_DTYPES)} "
            "(unsigned, signed, float, double, boolean, fixed-length text) and no other MDF type",
            "a ZARC encoder for that MDF data type, which the subset does not carry")
    require(type(bit_count) is int and 0 < bit_count <= RECORD_BYTE_LIMIT * 8, "BIT_COUNT_INVALID",
            f"channel {name!r} bit count {bit_count!r}: expected a positive int")
    require(type(unit) is str and _UNIT.fullmatch(unit) is not None, "UNIT_INVALID",
            f"channel {name!r} unit {unit!r}: expected printable ASCII of at most 63 chars")
    require(byte_order in (BYTE_ORDER_LITTLE, BYTE_ORDER_BIG), "BYTE_ORDER_UNSUPPORTED",
            f"channel {name!r} byte order {byte_order!r}: expected 0 (little) or 1 (big)")
    require(law in SUPPORTED_LAWS, "LAW_UNSUPPORTED",
            f"channel {name!r} conversion law {law!r}: ZARC implements {list(SUPPORTED_LAWS)} "
            "(no-conversion identity and interception affine) and refuses every other MDF law",
            "a ZARC encoder for that MDF conversion law, which the subset does not carry")
    require(type(values) is list and 1 <= len(values) <= SAMPLE_LIMIT, "SAMPLES_INVALID",
            f"channel {name!r}: expected a list of 1..{SAMPLE_LIMIT} raw samples")
    for label, text in (("long name", long_name or name), ("description", description)):
        require(type(text) is str and len(text.encode("ascii", "replace")) <= (
            LONG_LIMIT if label == "long name" else DESC_LIMIT) - 1, "NAME_INVALID",
            f"channel {name!r} {label} exceeds its {LONG_LIMIT}-byte field")
    if dtype in SIGNED_TYPES:
        require(1 <= bit_count <= 64, "BIT_COUNT_INVALID",
                f"integer channel {name!r} bit count {bit_count}: MDF bit fields run 1..64 bits, "
                "and ZARC pins the Edition 6 widths at 8, 16, 32 and 64")
    elif dtype in FLOAT_TYPES:
        require(bit_count == FLOAT_TYPES[dtype], "BIT_COUNT_INVALID",
                f"channel {name!r} bit count {bit_count} for dtype {dtype}: "
                f"expected exactly {FLOAT_TYPES[dtype]}")
    elif dtype == DTYPE_BOOL:
        require(1 <= bit_count <= 8, "BIT_COUNT_INVALID",
                f"boolean channel {name!r} bit count {bit_count}: expected 1..8")
        require(law == LAW_IDENTITY, "LAW_UNSUPPORTED",
                f"boolean channel {name!r}: no conversion law is admissible on a boolean field")
    else:
        require(bit_count % 8 == 0 and bit_count >= 8, "BIT_COUNT_INVALID",
                f"text channel {name!r} bit count {bit_count}: text is whole bytes of at least one")
        require(law == LAW_IDENTITY, "LAW_UNSUPPORTED",
                f"text channel {name!r}: a conversion law cannot apply to text storage")
        require(byte_order == BYTE_ORDER_LITTLE, "BYTE_ORDER_UNSUPPORTED",
                f"text channel {name!r}: text is byte-ordered by declaration, big-endian is meaningless")
    for index, value in enumerate(values):
        _check_sample(name, dtype, bit_count, value, index)
    if law == LAW_AFFINE:
        require(type(offset) in (int, float) and type(factor) in (int, float)
                and not isinstance(offset, bool) and not isinstance(factor, bool)
                and math.isfinite(float(offset)) and math.isfinite(float(factor)) and factor != 0,
                "CONVERSION_INVALID",
                f"channel {name!r} needs a finite nonzero factor and finite offset for the affine "
                f"law, got offset={offset!r} factor={factor!r}")
    else:
        require(offset in (0, 0.0) and factor in (1, 1.0), "CONVERSION_INVALID",
                f"channel {name!r} uses the identity law, so offset must be 0 and factor 1, "
                f"got offset={offset!r} factor={factor!r}")
    lo, hi = _raw_domain(dtype, bit_count)
    if dtype == DTYPE_TEXT:
        lo, hi = 0, max(len(value.encode("ascii")) for value in values)
    elif dtype in FLOAT_TYPES:
        lo, hi = min(values), max(values)
    if raw_min is None:
        raw_min = lo
    if raw_max is None:
        raw_max = hi
    require(raw_min <= raw_max, "RAW_LIMIT_INVALID",
            f"channel {name!r} declares raw range {raw_min}..{raw_max}, which is inverted")
    if dtype in SIGNED_TYPES or dtype == DTYPE_BOOL:
        for value in values:
            require(raw_min <= value <= raw_max, "RAW_LIMIT_INVALID",
                    f"channel {name!r} sample {value!r} lies outside its declared raw range "
                    f"{raw_min}..{raw_max}")
    elif dtype in FLOAT_TYPES:
        for value in values:
            require(float(raw_min) <= float(value) <= float(raw_max), "RAW_LIMIT_INVALID",
                    f"channel {name!r} sample {value!r} lies outside its declared raw range "
                    f"{raw_min}..{raw_max}")
    spec = {"name": name, "dtype": dtype, "bit_count": bit_count, "unit": unit,
            "long_name": long_name or name, "description": description, "byte_order": byte_order,
            "law": law, "offset": float(offset), "factor": float(factor), "raw_min": raw_min,
            "raw_max": raw_max, "phys_min": phys_min, "phys_max": phys_max, "values": list(values),
            "bit_offset": 0}
    _check_physical_limits(spec)
    return spec


def _check_sample(name: str, dtype: int, bit_count: int, value: Any, index: int) -> None:
    where = f"channel {name!r} sample {index}"
    if dtype in SIGNED_TYPES:
        require(type(value) is int and not isinstance(value, bool), "SAMPLE_TYPE_INVALID",
                f"{where} is {type(value).__name__}: integer channels need int raw values")
        low, high = _raw_domain(dtype, bit_count)
        require(low <= value <= high, "RAW_OUT_OF_RANGE",
                f"{where} = {value} is outside {DTYPE_NAMES[dtype]}{bit_count} range {low}..{high}")
    elif dtype in FLOAT_TYPES:
        require(type(value) in (int, float) and not isinstance(value, bool) and math.isfinite(value),
                "SAMPLE_TYPE_INVALID", f"{where} is {value!r}: float storage needs a finite number")
        fmt = "<f" if dtype == DTYPE_FLOAT else "<d"
        try:
            packed = struct.pack(fmt, value)
        except (OverflowError, struct.error) as error:
            raise MDFRefusal("RAW_OUT_OF_RANGE", f"{where} = {value!r} is outside "
                             f"{'binary32' if dtype == DTYPE_FLOAT else 'binary64'} storage") from error
        require(struct.unpack(fmt, packed)[0] == float(value), "RAW_OUT_OF_RANGE",
                f"{where} = {value!r} is not exactly representable in "
                f"{'binary32' if dtype == DTYPE_FLOAT else 'binary64'} storage; ZARC refuses rather "
                "than store a silently rounded sample")
    elif dtype == DTYPE_BOOL:
        require(type(value) is bool or (type(value) is int and value in (0, 1)),
                "SAMPLE_TYPE_INVALID", f"{where} is {value!r}: boolean storage needs True/False or 0/1")
    elif dtype == DTYPE_TEXT:
        encoded = value.encode("ascii") if type(value) is str else None
        require(encoded is not None and len(encoded) <= bit_count // 8, "TEXT_TOO_LONG",
                f"{where} = {value!r} exceeds the {bit_count // 8}-byte fixed-length text field")
        require(b"\x00" not in encoded, "TEXT_TOO_LONG", f"{where} = {value!r} contains a NUL")


def _check_physical_limits(spec: dict[str, Any]) -> None:
    """Refuse a channel whose own samples fall outside the physical limits that channel declares.

    This is the write-time half of the law that :func:`engineering.simulation.oaif6_mdf_records.read_file`
    enforces on read under ``PHYSICAL_OUT_OF_RANGE``. Until now the law was one-sided: the writer
    stored ``cn_phys_min``/``cn_phys_max`` and every sample without ever comparing the two, so
    ``write_file`` returned a manifest for a document its own reader refused the moment it was opened
    (measured at the wave-C base: a 699-byte file accepted, then ``PHYSICAL_OUT_OF_RANGE: channel
    'Temp' physical 20.5 is outside 100.0..200.0``). Refusing on read is right for a file someone else
    handed ZARC and wrong for a file ZARC just reported as written, which is why the same token is
    checked here before any byte exists.

    The comparison is made on :func:`physical_value` output, in physical units, because that is what a
    declared limit denotes; comparing the raw storage instead would let an affine channel write a scale
    its own limits exclude. The caller's dtype restriction is why a text channel is refused outright:
    text has no numeric physical scale, so a limit on it is a claim the file could not keep, and
    ``_cn_block`` would have raised out of the serializer on it.
    """
    low, high = spec.get("phys_min"), spec.get("phys_max")
    if low is None and high is None:
        return
    name = spec["name"]
    require(spec["dtype"] != DTYPE_TEXT, "PHYS_LIMIT_INVALID",
            f"channel {name!r} declares physical limits {low!r}..{high!r}: text storage has no numeric "
            "physical scale, so the subset can neither honour nor record one, and ZARC refuses to "
            "write a limit no reader could check")
    for label, bound in (("phys_min", low), ("phys_max", high)):
        require(bound is None or (type(bound) in (int, float) and not isinstance(bound, bool)
                                  and math.isfinite(bound)), "PHYS_LIMIT_INVALID",
                f"channel {name!r} {label} {bound!r}: a declared physical limit is a finite number or "
                "absent; ZARC refuses it here rather than raise untyped from its own serializer")
    for index, raw in enumerate(spec["values"]):
        physical = physical_value(raw, spec)
        require((low is None or float(low) <= physical) and (high is None or physical <= float(high)),
                "PHYSICAL_OUT_OF_RANGE",
                f"channel {name!r} sample {index} = {raw!r} is physical {physical!r}, outside the "
                f"limits {low}..{high} the channel itself declares: ZARC refuses to write a file its "
                "own reader rejects")


def _raw_domain(dtype: int, bit_count: int) -> tuple[Any, Any]:
    if dtype == DTYPE_UINT:
        return 0, 2 ** bit_count - 1
    if dtype == DTYPE_INT:
        return -(2 ** (bit_count - 1)), 2 ** (bit_count - 1) - 1
    if dtype == DTYPE_BOOL:
        return 0, 1
    return 0, 0


def physical_value(raw: Any, spec: dict[str, Any]) -> Any:
    """Apply the channel's declared law to one raw storage value."""
    return raw if spec["law"] == LAW_IDENTITY else spec["offset"] + spec["factor"] * raw


def raw_for_physical(physical: Any, spec: dict[str, Any]) -> Any:
    """Invert the declared law, refusing a physical value with no exact raw preimage."""
    if spec["law"] == LAW_IDENTITY:
        return physical
    require(spec["factor"] != 0, "CONVERSION_INVALID", "affine law with a zero factor")
    raw = (physical - spec["offset"]) / spec["factor"]
    require(math.isfinite(raw), "PHYSICAL_NOT_REPRESENTABLE",
            f"physical {physical!r} has no finite raw preimage for channel {spec['name']!r}")
    if spec["dtype"] in SIGNED_TYPES or spec["dtype"] == DTYPE_BOOL:
        require(float(raw) == int(raw), "PHYSICAL_NOT_REPRESENTABLE",
                f"physical {physical!r} maps to raw {raw!r}, which is not an integer for the "
                f"{DTYPE_NAMES[spec['dtype']]} channel {spec['name']!r}")
        raw = int(raw)
        low, high = _raw_domain(spec["dtype"], spec["bit_count"])
        require(low <= raw <= high, "RAW_OUT_OF_RANGE",
                f"physical {physical!r} maps to raw {raw}, outside {spec['name']!r} range {low}..{high}")
    return raw


def assign_offsets(channels: list[dict[str, Any]]) -> int:
    """Pack channels back-to-back, aligning multi-byte fields, and return the record bit extent."""
    cursor = 0
    for spec in channels:
        if spec["dtype"] in FLOAT_TYPES or spec["dtype"] == DTYPE_TEXT or (
                spec["dtype"] in SIGNED_TYPES and spec["bit_count"] > 8) or (
                spec["dtype"] == DTYPE_BOOL and spec["bit_count"] > 8):
            cursor = (cursor + 7) // 8 * 8
        spec["bit_offset"] = cursor
        cursor += spec["bit_count"]
    require(cursor <= RECORD_BYTE_LIMIT * 8, "RECORD_LENGTH_MISMATCH",
            f"the channel layout needs {cursor} bits, past the {RECORD_BYTE_LIMIT}-byte record bound")
    return cursor


def pack_record(channels: list[dict[str, Any]], index: int, buffer_size: int) -> bytes:
    """Pack sample ``index`` of every channel into one fixed-length record."""
    record = bytearray(buffer_size)
    for spec in channels:
        bits, shift, dtype = spec["bit_count"], spec["bit_offset"], spec["dtype"]
        require(shift + bits <= buffer_size * 8, "RECORD_LENGTH_MISMATCH",
                f"channel {spec['name']!r} occupies bits {shift}..{shift + bits - 1} of a "
                f"{buffer_size * 8}-bit record")
        raw = spec["values"][index]
        if dtype == DTYPE_TEXT:
            width = bits // 8
            record[shift // 8:shift // 8 + width] = raw.encode("ascii").ljust(width, b"\x00")
            continue
        if dtype in FLOAT_TYPES:
            field = struct.pack("<f" if dtype == DTYPE_FLOAT else "<d", raw)
            if spec["byte_order"] == BYTE_ORDER_BIG:
                field = field[::-1]
            record[shift // 8:shift // 8 + len(field)] = field
            continue
        number = int(raw)
        if dtype == DTYPE_BOOL:
            number = 1 if raw in (True, 1) else 0
        mask = (1 << bits) - 1
        if spec["byte_order"] == BYTE_ORDER_BIG:
            require(bits % 8 == 0 and shift % 8 == 0, "ALIGNMENT_UNSUPPORTED",
                    f"channel {spec['name']!r}: a big-endian integer needs a byte-aligned, "
                    "whole-byte field")
            record[shift // 8:shift // 8 + bits // 8] = (number & mask).to_bytes(bits // 8, "big")
            continue
        current = int.from_bytes(record, "little")
        current = (current & ~(mask << shift)) | ((number & mask) << shift)
        record[:] = current.to_bytes(buffer_size, "little")
    return bytes(record)


def unpack_record(payload: bytes, channels: list[dict[str, Any]], buffer_size: int) -> dict[str, Any]:
    """Decode one record into raw storage values keyed by channel short name."""
    require(len(payload) == buffer_size, "RECORD_LENGTH_MISMATCH",
            f"a record is {len(payload)} bytes but the channel group declares {buffer_size}")
    whole = int.from_bytes(payload, "little")
    out: dict[str, Any] = {}
    for spec in channels:
        bits, shift, dtype = spec["bit_count"], spec["bit_offset"], spec["dtype"]
        name = spec["name"]
        require(shift + bits <= buffer_size * 8, "RECORD_LENGTH_MISMATCH",
                f"channel {name!r} extends past the record buffer")
        if dtype == DTYPE_TEXT:
            width = bits // 8
            field = payload[shift // 8:shift // 8 + width]
            require(b"\x00" not in field.rstrip(b"\x00"), "TEXT_MALFORMED",
                    f"channel {name!r} text field holds an interior NUL before its terminator")
            out[name] = field.rstrip(b"\x00").decode("ascii")
            continue
        if dtype in FLOAT_TYPES:
            field = bytearray(payload[shift // 8:shift // 8 + bits // 8])
            require(len(field) == bits // 8, "OFFSET_OUT_OF_RANGE",
                    f"channel {name!r} float field runs past the record")
            if spec["byte_order"] == BYTE_ORDER_BIG:
                field.reverse()
            out[name] = struct.unpack("<f" if dtype == DTYPE_FLOAT else "<d", bytes(field))[0]
            continue
        number = (whole >> shift) & ((1 << bits) - 1)
        if dtype == DTYPE_BOOL:
            require(number in (0, 1), "BOOL_OUT_OF_RANGE",
                    f"channel {name!r} boolean field of {bits} bits holds {number}, not 0 or 1")
            out[name] = bool(number)
            continue
        if spec["byte_order"] == BYTE_ORDER_BIG:
            number = int.from_bytes(int(number).to_bytes(bits // 8, "little"), "big")
        if dtype == DTYPE_INT and number >= (1 << (bits - 1)):
            number -= 1 << bits
        out[name] = number
    return out



__all__ = ["MDFRefusal", "require", "SUPPORTED_DTYPES", "SUPPORTED_LAWS", "LAW_IDENTITY",
           "LAW_AFFINE", "LAW_NAMES", "DTYPE_NAMES", "DTYPE_UINT", "DTYPE_INT", "DTYPE_FLOAT",
           "DTYPE_DOUBLE", "DTYPE_BOOL", "DTYPE_TEXT", "SIGNED_TYPES", "FLOAT_TYPES",
           "BYTE_ORDER_LITTLE", "BYTE_ORDER_BIG", "NAME_LIMIT", "LONG_LIMIT", "DESC_LIMIT",
           "UNIT_LIMIT", "PROGRAM_LIMIT", "CHANNEL_LIMIT", "RECORD_BYTE_LIMIT", "SAMPLE_LIMIT",
           "TEXT_BLOCK_LIMIT", "channel_spec", "assign_offsets", "pack_record", "unpack_record",
           "physical_value", "raw_for_physical"]
