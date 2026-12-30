# SPDX-License-Identifier: Apache-2.0
"""ZARC's own ASAM MDF 4.x subset: a real binary measurement-file writer and reader.

What this is. A stdlib-only codec that emits an actual MDF-shaped byte stream -- ID block, header
block, one data group, one channel group, channel blocks, conversion blocks, TX text blocks and a
record data block linked by file offsets -- and reads it back from a real file, re-deriving every
value and every string from the bytes on disk. This is binary, not JSON relabelled: the record area
is a packed bit layout and the block links are absolute file addresses.

Subset layout (all links absolute from file start; the ID block is at 0; block sizes are the ones
:func:`serialize_document` writes and :func:`read_file` re-derives, pinned by
``tests/simulation/test_oaif6_mdf_records.py``): the ID block is 64 bytes of ``"MDF     "`` magic,
version, program id, date and time; the 32-byte header block carries the first data-group link; the
64-byte data group (DG) links the channel group, the record data block and the record-id width; the
72-byte channel group (CG) links the first channel, the record count and the record buffer size; each
264-byte channel block (CN) carries ``cn_tx_addr``, ``cn_conversion_addr``, the short/long/description
names, ``cn_unit``, ``cn_bit_offset``, ``cn_bit_count``, ``cn_byte_order``, ``cn_dtype``,
``cn_flags``, ``cn_precision``, the raw value range and the physical limits; each 140-byte conversion
block (CC) carries ``cc_unit``, the law in ``cc_flags`` and ``cc_p1``/``cc_p2``/``cc_p3``; TX text
blocks are 12 bytes of header plus NUL-terminated UTF-8. Each channel's TX chain is three blocks in
fixed order -- long name, description, unit string -- and the reader cross-checks them against the
inline mirrors in the CN block, so a broken or repointed link is caught rather than silently believed.

What this is **not**, stated plainly because the ledger's ``tier_ceiling_law`` requires it:

* This is ZARC's subset of MDF 4.x, not the ASAM specification. Only the fields the subset needs
  are encoded, and the two reserved bytes at offset 2 of every block carry a ZARC block-kind tag
  instead of zero -- a deliberate deviation from the ASAM reserved-field rule, and the reason a
  dangling link refuses instead of misparsing.
* It is **not validated against ASAM tooling**. No ASAM-authorized tool, vendor MDF library or
  conformance suite has opened a byte stream this module writes. The only consumer in any executed
  ZARC evidence is this module's own reader, so the honest tier is an in-process round-trip against
  itself; an external MDF consumer is the only thing that could raise it.
* It does not claim the Edition 6 target ``ASAM MDF`` is implemented, supported or interoperable.
  LANGUAGE.md:46 says mapping acceptance confers no native protocol support and README.md:19 says
  serialization and transport require separate evidence. Neither is supplied here.

Edition 6 binding. :func:`edition6_tuple` reads the ``("ASAM MDF", edition, selector)`` row through
:mod:`engineering.integration.oaif.edition6_interop_ledger` at call time -- target, edition,
selector, member, datatype, unit and meaning come from the pinned corpus, never from memory -- and
:func:`bind_edition6_channel` turns it into a channel block. That row's unit is the placeholder
``"1"`` whose own ``unit_convention`` says no conversion is admissible from it, so the bound channel
carries the identity law and the unit is reported as the placeholder it is rather than dressed up as
a physical unit. ``conversion_factor()`` is deliberately *not* used to manufacture a scale for it.

Compression refuses (:data:`COMPRESSION_REFUSAL`): ZARC has no way to test an encoder against ASAM's
LZ4 block law, so faking one would be the fixture-passed-off-as-implementation failure this wave
exists to remove.

Range law, both directions. A channel's declared ``phys_min``/``phys_max`` is enforced where it is
written and again where it is read: :func:`plan_document` refuses samples that violate the limits the
same channel declares (``PHYSICAL_OUT_OF_RANGE``, naming the channel, the sample index and the value),
and :func:`read_file` refuses a value it re-derived from the bytes under the same token. The write-time
half is the one that makes the pair mean anything: without it the writer reported success on a document
this module's own reader would not open, which is what wave B measured and wave C repaired.

Split surface. The record data layer this file writes and reads -- the channel descriptor,
the sample law, the record bit layout, the record codec and the refusal surface they share --
is :mod:`engineering.simulation.oaif6_mdf_record_data`, imported and re-exported below so every
existing import path resolves. This file keeps the block chain (ID, HDR, DG, CG, CN, CC, TX
sizes, tags, addresses and link integrity), the reader that re-derives them from disk, and the
Edition 6 tuple binding; the subset's only ``simulation -> integration`` import statement lives
here in :func:`edition6_tuple`, and the record-data half carries none.
"""
from __future__ import annotations

import datetime as _datetime
import hashlib
import math
import re
import struct
from typing import Any

from engineering.simulation.oaif6_mdf_record_data import (
    BYTE_ORDER_BIG, BYTE_ORDER_LITTLE, CHANNEL_LIMIT, DESC_LIMIT, DTYPE_BOOL, DTYPE_DOUBLE,
    DTYPE_FLOAT, DTYPE_INT, DTYPE_NAMES, DTYPE_TEXT, DTYPE_UINT, FLOAT_TYPES, LAW_AFFINE,
    LAW_IDENTITY, LAW_NAMES, LONG_LIMIT, MDFRefusal, NAME_LIMIT, PROGRAM_LIMIT, RECORD_BYTE_LIMIT, SAMPLE_LIMIT,
    SIGNED_TYPES, SUPPORTED_DTYPES, SUPPORTED_LAWS, TEXT_BLOCK_LIMIT, UNIT_LIMIT, _UNIT,
    _check_physical_limits, _raw_domain, assign_offsets, channel_spec, pack_record,
    physical_value, raw_for_physical, require, unpack_record)

#: The only MDF version strings this writer emits and this reader accepts. One release is claimed
#: because ZARC has validated no 4.x field table against ASAM tooling; broader support needs each
#: release's own table checked, which is outside a lane.
SUPPORTED_VERSIONS = ("4.20",)
COMPRESSION_REFUSAL = "COMPRESSION_UNSUPPORTED"

ID_SIZE = 64
FILE_MAGIC = b"MDF     "
HEADER_SIZE, DG_SIZE, CG_SIZE, CN_SIZE, CC_SIZE = 32, 64, 72, 264, 140
#: ZARC block-kind tags written into the ASAM reserved u16 at offset 2 of every block.
TAG_HEADER, TAG_DG, TAG_CG, TAG_CN, TAG_CC, TAG_TX = 0x4844, 0x4447, 0x4347, 0x434E, 0x4343, 0x5458
TAG_NAMES = {TAG_HEADER: "header", TAG_DG: "dg", TAG_CG: "cg", TAG_CN: "cn", TAG_CC: "cc",
             TAG_TX: "tx"}
TX_FIELDS = ("long_name", "description", "unit")

FLAG_COMPRESSED, FLAG_INVALID = 0x01, 0x02
REC_ID_SIZES = (0, 4, 8)
#: The Edition 6 datatype spellings this subset can carry, as (dtype, admissible bit counts).
E6_DATATYPES = {"uint8": (DTYPE_UINT, 8), "uint16": (DTYPE_UINT, 16), "uint32": (DTYPE_UINT, 32),
                "uint64": (DTYPE_UINT, 64), "int8": (DTYPE_INT, 8), "int16": (DTYPE_INT, 16),
                "int32": (DTYPE_INT, 32), "int64": (DTYPE_INT, 64), "float32": (DTYPE_FLOAT, 32),
                "float64": (DTYPE_DOUBLE, 64), "boolean": (DTYPE_BOOL, 1),
                "text": (DTYPE_TEXT, 0), "string": (DTYPE_TEXT, 0)}

_CN_FORMAT = "<HH6Q32s32s32s64sIHBBBBH4dII"
_CC_FORMAT = "<HHQ64s32sBBHBBBB3d"
_CG_FORMAT = "<HH3QIBBHQ"
_DG_FORMAT = "<HH4Q2I"
_HEADER_FORMAT = "<HH3QI"



def _fixed(text: str, width: int, label: str) -> bytes:
    raw = text.encode("ascii")
    require(len(raw) < width, "NAME_INVALID",
            f"{label} {text!r} is {len(raw)} bytes, which does not fit a {width}-byte NUL-padded field")
    return raw + b"\x00" * (width - len(raw))



def _tx_block(text: str, next_addr: int) -> bytes:
    body = text.encode("ascii", "replace") + b"\x00"
    require(len(body) + 12 <= TEXT_BLOCK_LIMIT, "NAME_INVALID",
            f"a TX text block would be {len(body) + 12} bytes, past the {TEXT_BLOCK_LIMIT}-byte bound")
    return struct.pack("<HHq", len(body) + 12, TAG_TX, next_addr) + body


def _cc_block(spec: dict[str, Any]) -> bytes:
    return struct.pack(
        _CC_FORMAT, CC_SIZE, TAG_CC, 0, _fixed(spec["unit"], UNIT_LIMIT, f"cc unit {spec['name']}"),
        _fixed("ZARC", 32, "cc reference"), 0, spec["law"] & 0x0F, 0, spec["dtype"], 0,
        spec["byte_order"], 0, spec["offset"], spec["factor"], 0.0)


def _cn_block(spec: dict[str, Any], *, next_addr: int, tx_addr: int, cc_addr: int, flags: int) -> bytes:
    lo, hi = _raw_domain(spec["dtype"], spec["bit_count"])
    return struct.pack(
        _CN_FORMAT, CN_SIZE, TAG_CN, next_addr, tx_addr, 0, 0, cc_addr, 0,
        _fixed(spec["name"], NAME_LIMIT, "cn short name"),
        _fixed(spec["long_name"], LONG_LIMIT, "cn long name"),
        _fixed(spec["description"] or "", DESC_LIMIT, "cn description"),
        _fixed(spec["unit"], UNIT_LIMIT, f"cn unit {spec['name']}"),
        spec["bit_offset"], spec["bit_count"], spec["byte_order"], spec["dtype"], flags, 0, 0,
        float(spec["raw_min"] if spec["raw_min"] is not None else lo),
        float(spec["raw_max"] if spec["raw_max"] is not None else hi),
        float(spec["phys_min"]) if spec["phys_min"] is not None else 0.0,
        float(spec["phys_max"]) if spec["phys_max"] is not None else 0.0,
        spec["law"], 0)


def plan_document(channels: list[dict[str, Any]], *, version: str = SUPPORTED_VERSIONS[0],
                  program: str = "ZARC OAIF6 MDF/1", clock: Any = None,
                  record_id_size: int = 4, buffer_size: int | None = None,
                  flags: int = 0) -> dict[str, Any]:
    """Build every block of one data group as bytes and cross-check the record layout.

    Returns the pieces with their planned addresses; :func:`serialize_document` asserts the plan
    against the bytes actually produced, and :func:`read_file` re-derives them from disk.
    """
    require(type(version) is str and version in SUPPORTED_VERSIONS, "VERSION_UNSUPPORTED",
            f"MDF version {version!r}: ZARC writes and reads {list(SUPPORTED_VERSIONS)} and has not "
            "validated any other 4.x release's field table",
            "a ZARC field table for that MDF release, which the subset does not carry")
    require(type(channels) is list and 1 <= len(channels) <= CHANNEL_LIMIT, "CHANNELS_INVALID",
            f"expected 1..{CHANNEL_LIMIT} channel specs, got "
            f"{len(channels) if type(channels) is list else type(channels).__name__}")
    require(record_id_size in REC_ID_SIZES, "REC_ID_UNSUPPORTED",
            f"record id size {record_id_size}: ZARC writes {list(REC_ID_SIZES)}")
    require(type(program) is str and 0 < len(program.encode("ascii")) <= PROGRAM_LIMIT,
            "NAME_INVALID", f"program id {program!r} must be 1..{PROGRAM_LIMIT} ASCII bytes")
    require(flags & FLAG_COMPRESSED == 0, COMPRESSION_REFUSAL,
            "ZARC writes no compressed block: the LZ4 law ASAM specifies has never been exercised "
            "against an external MDF consumer here, so a compression flag cannot be honoured or faked",
            "a ZARC encoder validated against ASAM's compression law")
    require(type(flags) is int and flags & ~(FLAG_COMPRESSED | FLAG_INVALID) == 0, "FLAGS_INVALID",
            f"channel-group flags {flags!r} sets bits ZARC does not define")
    clock = clock or _datetime.datetime(2026, 12, 30, 12, 0, 0)
    require(isinstance(clock, _datetime.datetime), "SAMPLES_INVALID",
            "measured date/time must be a datetime the caller controls")
    names = [spec["name"] for spec in channels]
    require(len(set(names)) == len(names), "NAME_INVALID",
            f"duplicate channel short names: {sorted(n for n in names if names.count(n) > 1)}")
    total_bits = assign_offsets(channels)
    computed = (total_bits + 7) // 8
    size = computed if buffer_size is None else buffer_size
    require(type(size) is int and computed <= size <= RECORD_BYTE_LIMIT, "RECORD_LENGTH_MISMATCH",
            f"declared record buffer {size} cannot hold the {total_bits}-bit channel layout "
            f"(needs at least {computed}, at most {RECORD_BYTE_LIMIT})")
    samples = len(channels[0]["values"])
    require(samples <= SAMPLE_LIMIT, "SAMPLES_INVALID", f"{samples} samples exceeds {SAMPLE_LIMIT}")
    for spec in channels:
        require(type(spec) is dict and set(spec) >= {"name", "dtype", "bit_count", "bit_offset",
                                                    "unit", "values", "law", "offset", "factor"},
                "CHANNELS_INVALID", f"channel entry {spec!r} is not a channel_spec result")
        require(len(spec["values"]) == samples, "SAMPLE_COUNT_MISMATCH",
                f"channel {spec['name']!r} carries {len(spec['values'])} samples while "
                f"{channels[0]['name']!r} carries {samples}; one channel group has one record count")
        # The physical-limit law binds the writer too, at the one point every write passes: a spec
        # that reaches here without going through channel_spec is still refused before a byte exists.
        _check_physical_limits(spec)
    ccs, texts, records = [], [], []
    for spec in channels:
        ccs.append(_cc_block(spec))
        texts.append([_tx_block(spec["long_name"], 0), _tx_block(spec["description"], 0),
                      _tx_block(spec["unit"], 0)])
    for index in range(samples):
        payload = pack_record(channels, index, size)
        require(len(payload) == size, "RECORD_LENGTH_MISMATCH",
                f"packed record {index} is {len(payload)} bytes, the layout needs {size}")
        records.append((0 if record_id_size == 0 else int(size).to_bytes(record_id_size, "little"))
                       + payload)
    data = b"".join(records)
    require(len(data) <= MAX_BYTES, "SAMPLES_INVALID",
            f"the data block is {len(data)} bytes, past the {MAX_BYTES}-byte file bound")
    return {"version": version, "program": program, "clock": clock, "channels": channels,
            "buffer_size": size, "record_id_size": record_id_size, "samples": samples,
            "total_bits": total_bits, "data": data, "ccs": ccs, "texts": texts, "flags": flags}


MAX_BYTES = 64 * 1024 * 1024


def serialize_document(plan: dict[str, Any]) -> bytes:
    """Lay the planned blocks out in file order, deriving every address from block sizes."""
    channels = plan["channels"]
    dg_addr = ID_SIZE + HEADER_SIZE
    cg_addr = dg_addr + DG_SIZE
    cn_base = cg_addr + CG_SIZE
    cn_addr = [cn_base + i * CN_SIZE for i in range(len(channels))]
    cc_base = cn_base + len(channels) * CN_SIZE
    cc_addr = [cc_base + i * CC_SIZE for i in range(len(channels))]
    tx_base = cc_base + len(channels) * CC_SIZE
    tx_addr, cursor = [], tx_base
    for row in plan["texts"]:
        spans = []
        for block in row:
            spans.append(cursor)
            cursor += len(block)
        tx_addr.append(spans)
    data_addr = cursor
    out = bytearray()
    stamp = plan["clock"]
    id_block = bytearray(ID_SIZE)
    id_block[0:8] = FILE_MAGIC
    id_block[8:16] = plan["version"].encode("ascii").ljust(8, b"\x00")
    id_block[16:36] = plan["program"].encode("ascii").ljust(PROGRAM_LIMIT, b"\x00")
    id_block[36:40] = b"\xff\xff\xff\xff"
    struct.pack_into("<H", id_block, 40, ID_SIZE)
    id_block[44:52] = stamp.strftime("%Y%m%d").encode("ascii")
    id_block[52:60] = stamp.strftime("%H:%M:%S").encode("ascii")
    id_block[60:64] = b"\xff\xff\xff\xff"
    out += id_block
    out += struct.pack(_HEADER_FORMAT, HEADER_SIZE, TAG_HEADER, dg_addr, 0, ID_SIZE, 0)
    dg = struct.pack(_DG_FORMAT, DG_SIZE, TAG_DG, cg_addr, 0, 0, data_addr,
                     plan["record_id_size"], 0)
    out += dg + b"\x00" * (DG_SIZE - len(dg))
    cg = struct.pack(_CG_FORMAT, CG_SIZE, TAG_CG, cn_addr[0], 0, plan["samples"],
                     plan["buffer_size"], plan["flags"] & 0xFF, 46, 0, cn_addr[0])
    out += cg + b"\x00" * (CG_SIZE - len(cg))
    for i, spec in enumerate(channels):
        out += _cn_block(spec, next_addr=(cn_addr[i + 1] if i + 1 < len(channels) else 0),
                         tx_addr=tx_addr[i][0], cc_addr=cc_addr[i], flags=spec.get("flags", 0))
    for block in plan["ccs"]:
        out += block
    for i, row in enumerate(plan["texts"]):
        for j, block in enumerate(row):
            patched = struct.pack("<HHq", len(block), TAG_TX,
                                  (tx_addr[i][j + 1] if j + 1 < len(tx_addr[i]) else 0)) + block[12:]
            require(len(patched) == len(block), "OFFSET_OUT_OF_RANGE", "TX patch changed the length")
            out += patched
    out += plan["data"]
    require(len(out) == data_addr + len(plan["data"]), "OFFSET_OUT_OF_RANGE",
            f"the address plan ended at {data_addr + len(plan['data'])} bytes but the writer "
            f"produced {len(out)}: a block size disagrees with its serializer")
    return bytes(out)


def write_file(path: Any, channels: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
    """Write a real MDF file to ``path`` and return a manifest naming the offsets ZARC produced."""
    plan = plan_document(channels, **kwargs)
    raw = serialize_document(plan)
    with open(str(path), "wb") as stream:
        stream.write(raw)
    with open(str(path), "rb") as stream:
        require(stream.read(len(raw) + 1) == raw, "WRITE_VERIFY_FAILED",
                "the bytes read back from disk differ from the bytes the writer produced")
    return {"schema": "zarc.oaif6-mdf/1", "path": str(path), "mdf_version": plan["version"],
            "byte_length": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "channels": [c["name"] for c in plan["channels"]], "records": plan["samples"],
            "record_bytes": plan["buffer_size"], "record_id_bytes": plan["record_id_size"],
            "acceptance": "NOT RUN", "conformance": "NOT ASSERTED"}


def _read(stream: Any, at: int, size: int, what: str) -> bytes:
    require(at >= 0 and at + size <= stream_size(stream), "OFFSET_OUT_OF_RANGE",
            f"{what} at offset {at} for {size} bytes lies outside the file")
    stream.seek(at)
    return stream.read(size)


def stream_size(stream: Any) -> int:
    cursor = stream.tell()
    stream.seek(0, 2)
    size = stream.tell()
    stream.seek(cursor)
    return size


def read_file(path: Any, *, expected_unit: str | None = None, channel_name: str | None = None,
             expect_law: int | None = None) -> dict[str, Any]:
    """Read a ZARC-written MDF file back, re-deriving blocks, metadata and values from the bytes.

    Every link is validated before it is trusted: file magic, version, block tag, block length,
    address bounds, chain termination, record length against the channel bit layout and sample count
    against the data block size. ``expected_unit``/``expect_law`` additionally refuse a channel whose
    unit string or conversion law conflicts with the Edition 6 tuple the caller is holding.
    """
    with open(str(path), "rb") as stream:
        size = stream_size(stream)
        require(size >= ID_SIZE, "ID_TRUNCATED",
                f"the file is {size} bytes, too short to hold a {ID_SIZE}-byte ID block")
        head = _read(stream, 0, ID_SIZE, "the ID block")
        require(head[0:8] == FILE_MAGIC, "SIGNATURE_MISMATCH",
                f"file type field is {head[0:8]!r}, expected {FILE_MAGIC!r}")
        version = head[8:16].split(b"\x00")[0].decode("ascii", "replace")
        require(version in SUPPORTED_VERSIONS, "VERSION_UNSUPPORTED",
                f"MDF version {version!r}: this reader claims {list(SUPPORTED_VERSIONS)} only and "
                "refuses a version whose field table ZARC has not checked")
        program = head[16:36].split(b"\x00")[0].decode("ascii", "replace")
        date = head[44:52].split(b"\x00")[0].decode("ascii", "replace")
        time = head[52:60].split(b"\x00")[0].decode("ascii", "replace")
        require(bool(_DATE.fullmatch(date)) and bool(_TIME.fullmatch(time)), "DATETIME_INVALID",
                f"ID block date/time {date!r} {time!r} is not YYYYMMDD and HH:MM:SS")
        header_addr = struct.unpack_from("<H", head, 40)[0]
        _tag(stream, header_addr, TAG_HEADER, size, "header")
        hdr_len, _, first_dg, fh_first, id_abs, _comment = struct.unpack_from(
            _HEADER_FORMAT, stream_peek(stream, header_addr, HEADER_SIZE), 0)
        require(hdr_len >= HEADER_SIZE, "BLOCK_TRUNCATED",
                f"the header block declares length {hdr_len}, below the {HEADER_SIZE} ZARC writes")
        require(id_abs in (0, ID_SIZE), "OFFSET_OUT_OF_RANGE",
                f"the header's ID-block address {id_abs} contradicts the ID block at {ID_SIZE}")
        require(fh_first == 0, "BLOCK_UNSUPPORTED",
                f"file hierarchy block at {fh_first}: ZARC writes none and cannot read one")
        require(first_dg != 0, "DG_MISSING", "the header block links to no data group")
        dg_addr = first_dg
        _tag(stream, dg_addr, TAG_DG, size, "dg")
        dg = stream_peek(stream, dg_addr, DG_SIZE)
        _, _, cg_addr, next_dg, trigger, data_addr, rec_id, dg_extra = struct.unpack_from(
            _DG_FORMAT, dg, 0)
        require(next_dg == 0, "BLOCK_UNSUPPORTED",
                f"a second data group at {next_dg}: ZARC's subset writes one data group per file")
        require(trigger == 0, "BLOCK_UNSUPPORTED",
                f"a trigger block at {trigger} is outside the subset ZARC encodes")
        require(rec_id in REC_ID_SIZES, "REC_ID_UNSUPPORTED",
                f"dg_rec_id_size {rec_id}: expected one of {list(REC_ID_SIZES)}")
        require(cg_addr != 0, "CN_CHAIN_INVALID", "the data group links to no channel group")
        _tag(stream, cg_addr, TAG_CG, size, "cg")
        cg = stream_peek(stream, cg_addr, CG_SIZE)
        cg_len, _, cn_first, next_cg, records, buf_size, cg_flags, path_sep, _cg_res, _cg_indep = \
            struct.unpack_from(_CG_FORMAT, cg, 0)
        require(cg_len == CG_SIZE, "BLOCK_TRUNCATED",
                f"the channel group declares length {cg_len}, ZARC writes {CG_SIZE}")
        require(next_cg == 0, "BLOCK_UNSUPPORTED",
                f"a second channel group at {next_cg}: ZARC's subset writes one per data group")
        require(cg_flags & FLAG_COMPRESSED == 0, COMPRESSION_REFUSAL,
                f"channel-group flags 0x{cg_flags:02x} mark a compressed record area, which ZARC "
                "refuses to decode because its LZ4 law is untested here")
        require(type(buf_size) is int and 0 < buf_size <= RECORD_BYTE_LIMIT, "RECORD_LENGTH_MISMATCH",
                f"cg_buf_size {buf_size} is outside the subset's 1..{RECORD_BYTE_LIMIT} bytes")
        require(records > 0, "SAMPLE_COUNT_MISMATCH",
                f"cg_no_rec is {records}: a channel group with no records cannot be read")
        require(cn_first != 0, "CN_CHAIN_INVALID", "the channel group links to no channel block")
        channels = []
        seen, at = set(), cn_first
        while at:
            require(at not in seen, "CN_CHAIN_INVALID",
                    f"the channel chain revisits offset {at}: a link cycle")
            require(len(seen) < CHANNEL_LIMIT, "CN_CHAIN_INVALID",
                    f"more than {CHANNEL_LIMIT} channel blocks in one chain")
            seen.add(at)
            _tag(stream, at, TAG_CN, size, "cn")
            block = stream_peek(stream, at, CN_SIZE)
            channels.append(_read_channel(stream, block, size, at, buf_size))
            at = struct.unpack_from("<Q", block, 4)[0]
        _check_layout(channels, buf_size, cg_len)
        stride = buf_size + rec_id
        need = records * stride
        require(data_addr >= ID_SIZE and data_addr + need <= size, "SAMPLE_COUNT_MISMATCH",
                f"cg_no_rec={records} records of {stride} bytes need {need} bytes at {data_addr}, "
                f"but the file is only {size} bytes")
        require(size - data_addr >= need, "SAMPLE_COUNT_MISMATCH", "the data block is truncated")
        require(size == data_addr + need, "SAMPLE_COUNT_MISMATCH",
                f"the data block holds {(size - data_addr) // stride} records of {stride} bytes, "
                f"which disagrees with cg_no_rec={records}")
        blob = _read(stream, data_addr, need, "the data block")
        stream.seek(0)
        digest = hashlib.sha256(stream.read()).hexdigest()
    parsed: list[dict[str, Any]] = []
    raw_rows: dict[str, list[Any]] = {c["name"]: [] for c in channels}
    phys_rows: dict[str, list[Any]] = {c["name"]: [] for c in channels}
    for index in range(records):
        start = index * stride
        if rec_id:
            declared = int.from_bytes(blob[start:start + rec_id], "little")
            require(declared == buf_size, "RECORD_LENGTH_MISMATCH",
                    f"record {index} declares its own length as {declared} bytes, "
                    f"the channel group says {buf_size}")
        payload = blob[start + rec_id:start + stride]
        decoded = unpack_record(payload, channels, buf_size)
        for spec in channels:
            raw = decoded[spec["name"]]
            low, high = spec["raw_min"], spec["raw_max"]
            if spec["dtype"] in SIGNED_TYPES or spec["dtype"] == DTYPE_FLOAT:
                require(low <= raw <= high, "RAW_OUT_OF_RANGE",
                        f"channel {spec['name']!r} decoded raw {raw!r} outside its declared "
                        f"{low}..{high}")
            physical = physical_value(raw, spec)
            # The narrower half of the range law: it can still fire on a file someone else produced,
            # and _read_channel can only report limits that survive the 0.0 "absent" sentinel, which is
            # why the writer checks every declared bound on every numeric dtype (see plan_document).
            if spec["phys_min"] is not None and spec["dtype"] in (DTYPE_FLOAT, DTYPE_DOUBLE):
                require(spec["phys_min"] <= physical <= (spec["phys_max"] or physical),
                        "PHYSICAL_OUT_OF_RANGE",
                        f"channel {spec['name']!r} physical {physical!r} is outside "
                        f"{spec['phys_min']}..{spec['phys_max']}")
            raw_rows[spec["name"]].append(raw)
            phys_rows[spec["name"]].append(physical)
    for spec in channels:
        if expected_unit is not None and channel_name is not None and spec["name"] == channel_name:
            require(spec["unit"] == expected_unit, "UNIT_CONFLICT",
                    f"channel {spec['name']!r} carries unit {spec['unit']!r}, the Edition 6 tuple "
                    f"for that selector says {expected_unit!r}")
            if expect_law is not None:
                require(spec["law"] == expect_law, "LAW_CONFLICT",
                        f"channel {spec['name']!r} carries conversion law {spec['law']}, the tuple's "
                        f"unit convention admits {expect_law}")
    return {"schema": "zarc.oaif6-mdf/1", "mdf_version": version, "program_id": program,
            "date": date, "time": time, "byte_length": size,
            "sha256": digest,
            "records": records, "record_bytes": buf_size, "record_id_bytes": rec_id,
            "path_separator": chr(path_sep), "block_map": {"id": 0, "header": header_addr,
                                                           "dg": dg_addr, "cg": cg_addr,
                                                           "cn": sorted(seen), "data": data_addr},
            "channels": [{"name": c["name"], "long_name": c["long_name"],
                          "description": c["description"], "unit": c["unit"], "dtype": c["dtype"],
                          "dtype_name": DTYPE_NAMES[c["dtype"]], "bit_count": c["bit_count"],
                          "bit_offset": c["bit_offset"], "byte_order": c["byte_order"],
                          "law": c["law"], "law_name": LAW_NAMES[c["law"]], "offset": c["offset"],
                          "factor": c["factor"], "raw_min": c["raw_min"], "raw_max": c["raw_max"],
                          "phys_min": c["phys_min"], "phys_max": c["phys_max"],
                          "raw_values": raw_rows[c["name"]], "physical_values": phys_rows[c["name"]]}
                         for c in channels],
            "acceptance": "NOT RUN", "conformance": "NOT ASSERTED",
            "consumer": "ZARC_OWN_READER_ONLY_NOT_ASAM_TOOLING"}


_DATE = re.compile(r"[0-9]{8}")
_TIME = re.compile(r"[0-9]{2}:[0-9]{2}:[0-9]{2}")


def stream_peek(stream: Any, at: int, size: int) -> bytes:
    return _read(stream, at, size, f"the block at {at}")


def _tag(stream: Any, at: int, expected: int, size: int, kind: str) -> None:
    require(at >= ID_SIZE, "OFFSET_OUT_OF_RANGE",
            f"a {kind} block link points at offset {at}, inside or before the ID block")
    require(at + 4 <= size, "OFFSET_OUT_OF_RANGE",
            f"a {kind} block link points at offset {at}, past the end of a {size}-byte file")
    tag = struct.unpack_from("<H", stream_peek(stream, at + 2, 2), 0)[0]
    require(tag == expected, "BLOCK_SIGNATURE_MISMATCH",
            f"the block at offset {at} carries tag 0x{tag:04x}, expected 0x{expected:04x} "
            f"({TAG_NAMES.get(expected, '?')})")


def _read_channel(stream: Any, block: bytes, size: int, at: int, buf_size: int) -> dict[str, Any]:
    cn_len, _, nxt, tx_addr, source, data_addr, cc_addr, data_org = struct.unpack_from("<HH6Q", block, 0)
    require(cn_len == CN_SIZE, "BLOCK_TRUNCATED",
            f"the channel block at {at} declares length {cn_len}, ZARC writes {CN_SIZE}")
    for label, addr in (("source", source), ("data", data_addr), ("data_org", data_org)):
        require(addr == 0, "BLOCK_UNSUPPORTED",
                f"cn_{label}_addr = {addr} points at a block the subset does not encode")
    name = _decode_fixed(block, 52, NAME_LIMIT, at, "short name")
    inline_long = _decode_fixed(block, 84, LONG_LIMIT, at, "long name")
    inline_desc = _decode_fixed(block, 116, DESC_LIMIT, at, "description")
    unit = _decode_fixed(block, 148, UNIT_LIMIT, at, "unit")
    bit_offset, bit_count = struct.unpack_from("<I", block, 212)[0], struct.unpack_from("<H", block, 216)[0]
    byte_order, dtype, flags = block[218], block[219], block[220]
    range_min, range_max, limit_min, limit_max = struct.unpack_from("<4d", block, 224)
    law = struct.unpack_from("<I", block, 256)[0]
    require(byte_order in (BYTE_ORDER_LITTLE, BYTE_ORDER_BIG), "BYTE_ORDER_UNSUPPORTED",
            f"channel {name!r} declares byte order {byte_order}")
    require(dtype in SUPPORTED_DTYPES, "DTYPE_UNSUPPORTED",
            f"channel {name!r} declares MDF dtype {dtype}, outside the subset ZARC encodes "
            f"{sorted(SUPPORTED_DTYPES)}",
            "a ZARC codec for that MDF data type")
    require(flags & FLAG_COMPRESSED == 0, COMPRESSION_REFUSAL,
            f"channel {name!r} sets the compression flag 0x{flags:02x}; ZARC refuses rather than "
            "run an untested LZ4 decoder")
    require(0 < bit_count <= buf_size * 8, "RECORD_LENGTH_MISMATCH",
            f"channel {name!r} declares {bit_count} bits in a {buf_size * 8}-bit record")
    require(bit_offset + bit_count <= buf_size * 8, "RECORD_LENGTH_MISMATCH",
            f"channel {name!r} occupies bits {bit_offset}..{bit_offset + bit_count - 1} of a "
            f"{buf_size * 8}-bit record; the record length disagrees with the channel bit layout")
    _validate_dtype_layout(name, dtype, bit_count, byte_order)
    require(law in SUPPORTED_LAWS, "LAW_UNSUPPORTED",
            f"channel {name!r} declares conversion law {law}, ZARC implements {list(SUPPORTED_LAWS)}")
    require(cc_addr != 0, "CC_MISSING", f"channel {name!r} links to no conversion block")
    _tag(stream, cc_addr, TAG_CC, size, "cc")
    cc = stream_peek(stream, cc_addr, CC_SIZE)
    cc_len, _, cc_tx, cc_unit, cc_ref, _cc_precision, cc_flags, _cc_res, cc_dtype, _cc_vtq, \
        cc_order, _cc_res2, p1, p2, p3 = struct.unpack_from(_CC_FORMAT, cc, 0)
    require(cc_len == CC_SIZE, "BLOCK_TRUNCATED",
            f"the conversion block at {cc_addr} declares length {cc_len}, ZARC writes {CC_SIZE}")
    cc_unit_text = cc_unit.split(b"\x00")[0].decode("ascii", "replace")
    require(cc_unit_text == unit, "UNIT_CONFLICT",
            f"channel {name!r} says unit {unit!r} but its conversion block says {cc_unit_text!r}")
    cc_law = cc_flags & 0x0F
    require(cc_law == law, "LAW_CONFLICT",
            f"channel {name!r} says law {law}, its conversion block says {cc_law}")
    require(cc_dtype == dtype, "DTYPE_UNSUPPORTED",
            f"channel {name!r} dtype {dtype} disagrees with its conversion block dtype {cc_dtype}")
    require(cc_order == byte_order, "BYTE_ORDER_UNSUPPORTED",
            f"channel {name!r} byte order {byte_order} disagrees with conversion block {cc_order}")
    if law == LAW_AFFINE:
        require(math.isfinite(p1) and math.isfinite(p2) and p2 != 0, "CONVERSION_INVALID",
                f"channel {name!r} affine law carries offset {p1!r} factor {p2!r}")
        require(p3 == 0.0, "LAW_UNSUPPORTED",
                f"channel {name!r} sets a third conversion parameter {p3!r}; the affine law ZARC "
                "implements uses exactly interception and factor")
    else:
        require(p1 == 0.0 and p2 == 1.0, "CONVERSION_INVALID",
                f"channel {name!r} claims the identity law but carries offset {p1!r} factor {p2!r}")
    texts = []
    walk, seen_tx = tx_addr, set()
    while walk and len(texts) < len(TX_FIELDS):
        require(walk not in seen_tx, "TX_CHAIN_INVALID", f"the TX chain from {tx_addr} revisits {walk}")
        seen_tx.add(walk)
        _tag(stream, walk, TAG_TX, size, "tx")
        span = stream_peek(stream, walk, 12)
        tx_len, _, tx_next = struct.unpack_from("<HHq", span, 0)
        require(tx_len >= 13 and walk + tx_len <= size, "TX_CHAIN_INVALID",
                f"the TX block at {walk} declares length {tx_len}, which does not fit the file")
        body = stream_peek(stream, walk + 12, tx_len - 12)
        require(body.endswith(b"\x00"), "TX_CHAIN_INVALID",
                f"the TX text at {walk} is not NUL-terminated")
        texts.append(body[:-1].decode("ascii", "replace"))
        walk = tx_next
    require(len(texts) == len(TX_FIELDS), "TX_CHAIN_INVALID",
            f"the TX chain from channel {name!r} yields {len(texts)} blocks, ZARC writes "
            f"{len(TX_FIELDS)} ({', '.join(TX_FIELDS)})")
    long_name, description, tx_unit = texts
    require(long_name == inline_long, "NAME_INVALID",
            f"channel {name!r} inline long name {inline_long!r} disagrees with its TX block "
            f"{long_name!r}")
    require(description == inline_desc, "NAME_INVALID",
            f"channel {name!r} inline description {inline_desc!r} disagrees with its TX block "
            f"{description!r}")
    require(tx_unit == unit, "UNIT_CONFLICT",
            f"channel {name!r} inline unit {unit!r} disagrees with its TX unit {tx_unit!r}")
    require(nxt < size or nxt == 0, "OFFSET_OUT_OF_RANGE",
            f"cn_next_addr {nxt} points outside a {size}-byte file")
    return {"name": name, "long_name": long_name, "description": description, "unit": unit,
            "dtype": dtype, "bit_count": bit_count, "bit_offset": bit_offset,
            "byte_order": byte_order, "law": law, "offset": p1, "factor": p2,
            "raw_min": range_min, "raw_max": range_max,
            "phys_min": limit_min if limit_max else None, "phys_max": limit_max if limit_max else None,
            "values": []}


def _decode_fixed(block: bytes, at: int, width: int, where: int, label: str) -> str:
    """Read one NUL-padded ASCII field out of a block buffer that must already contain it.

    Invariant, stated because wave B measured it: no file can make this requirement fail through
    :func:`read_file`. The only caller hands this helper the CN block taken by
    ``stream_peek(stream, at, CN_SIZE)``, and :func:`_read` refuses with ``OFFSET_OUT_OF_RANGE``
    unless ``at + size`` lies inside the file, so the buffer is always the full :data:`CN_SIZE` and a
    file truncated inside a channel block is reported by that guard, not here. It is kept because the
    four field spans decoded below (52/84/116/148 with widths 32/32/32/64) are only sound while they
    fit inside the block handed in, and slicing past the end of a buffer shrinks silently -- which is
    the exact failure being refused. The condition is therefore written against the *buffer*, so it
    can differ from true on its own terms for any caller; ``tests/simulation/test_oaif6_mdf_records.py
    ::BlockLengthInvariantTests`` pins both halves: the short-buffer refusal here, and
    ``OFFSET_OUT_OF_RANGE`` naming the address and the width on the public route.
    """
    require(len(block) >= at + width, "BLOCK_TRUNCATED",
            f"the {label} field of the block at {where} is truncated: it needs bytes "
            f"{at}..{at + width - 1}, and the block handed in is only {len(block)} bytes")
    raw = block[at:at + width]
    require(b"\x00" in raw, "NAME_INVALID",
            f"the {label} field at {where} is not NUL-terminated inside its {width}-byte span")
    cut = raw.find(b"\x00")
    text = raw[:cut].decode("ascii", "replace")
    require("\ufffd" not in text, "NAME_INVALID",
            f"the {label} {raw[:cut]!r} at {where} is not ASCII")
    return text


def _validate_dtype_layout(name: str, dtype: int, bit_count: int, byte_order: int) -> None:
    if dtype in SIGNED_TYPES:
        require(1 <= bit_count <= 64, "BIT_COUNT_INVALID",
                f"channel {name!r} integer field is {bit_count} bits; ZARC encodes 1..64-bit fields")
    elif dtype in FLOAT_TYPES:
        require(bit_count == FLOAT_TYPES[dtype], "BIT_COUNT_INVALID",
                f"channel {name!r} declares dtype {dtype} with {bit_count} bits, expected "
                f"{FLOAT_TYPES[dtype]}")
    elif dtype == DTYPE_BOOL:
        require(1 <= bit_count <= 8, "BIT_COUNT_INVALID",
                f"channel {name!r} boolean field is {bit_count} bits, expected 1..8")
    else:
        require(bit_count % 8 == 0 and bit_count >= 8, "BIT_COUNT_INVALID",
                f"channel {name!r} text field is {bit_count} bits, expected whole bytes")
        require(byte_order == BYTE_ORDER_LITTLE, "BYTE_ORDER_UNSUPPORTED",
                f"channel {name!r} text field declares big-endian byte order")


def _check_layout(channels: list[dict[str, Any]], buf_size: int, cg_len: int) -> None:
    """Refuse a record length that cannot be reconciled with the channel bit layout.

    Invariant, stated because wave B measured it and this lane does not disturb it: through
    :func:`read_file` the ``cg_len`` reaching this line is already *exactly* :data:`CG_SIZE`, because
    the reader requires ``cg_len == CG_SIZE`` (``BLOCK_TRUNCATED``, the live law its test pins by
    rewriting the length field of a real file) before it calls this helper. The weaker ``>=`` behind
    that stronger one can therefore never fail on the reader route. It is kept as this layout layer's
    own precondition -- the record extent, alignment and overlap arithmetic below reads CG fields up
    to offset 46, and a caller that hands it a short group would be describing a block ZARC has no
    layout for -- and ``BlockLengthInvariantTests`` falsifies it directly, so the branch is a guard
    with a test rather than a comment.
    """
    require(cg_len >= CG_SIZE, "BLOCK_TRUNCATED",
            f"the layout check was handed a channel group declaring {cg_len} bytes, shorter than the "
            f"{CG_SIZE}-byte block whose fields this layout reads; through :func:`read_file` the "
            "exact-length law there has already refused before this line is reached")
    extent = max(c["bit_offset"] + c["bit_count"] for c in channels)
    require(extent <= buf_size * 8, "RECORD_LENGTH_MISMATCH",
            f"the channels occupy {extent} bits but cg_buf_size says {buf_size * 8}; the record "
            "length is inconsistent with the channel bit layout")
    ints = [c for c in channels if c["dtype"] in SIGNED_TYPES and c["byte_order"] == BYTE_ORDER_BIG]
    for spec in ints:
        require(spec["bit_offset"] % 8 == 0, "ALIGNMENT_UNSUPPORTED",
                f"big-endian channel {spec['name']!r} sits at bit offset {spec['bit_offset']}")
    for spec in channels:
        if spec["dtype"] in (DTYPE_FLOAT, DTYPE_DOUBLE, DTYPE_TEXT):
            require(spec["bit_offset"] % 8 == 0, "ALIGNMENT_UNSUPPORTED",
                    f"channel {spec['name']!r} of type {DTYPE_NAMES[spec['dtype']]} is not "
                    "byte-aligned; the subset stores multi-byte fields at byte boundaries")
    packed: list[tuple[int, int]] = sorted((c["bit_offset"], c["bit_offset"] + c["bit_count"])
                                           for c in channels)
    for left, right in zip(packed, packed[1:]):
        require(left[1] <= right[0] or left[0] >= right[1], "BIT_OVERLAP",
                "two channel fields overlap in the record: "
                + ", ".join(c["name"] for c in channels))


def edition6_tuple(target: str = "ASAM MDF") -> dict[str, Any]:
    """The pinned Edition 6 catalogue row for ``target``, read through the interoperability ledger.

    Nothing is restated from memory: the edition, selector, member, datatype, unit and meaning come
    from ``catalogue_rows()``, which reads the digest-pinned corpus. ``unit_is_placeholder`` reports
    what the row's own ``unit_convention`` says instead of inventing a physical unit for it.
    """
    from engineering.integration.oaif.edition6_interop_ledger import (
        InteropRefusal, catalogue_rows, load_ledger)

    require(type(target) is str and target, "NAME_INVALID", f"target {target!r} is not a str")
    rows = [row for key, row in catalogue_rows().items() if key[0] == target]
    require(len(rows) == 1, "TUPLE_UNRESOLVED",
            f"the pinned catalogue carries {len(rows)} rows for target {target!r}; ZARC's MDF subset "
            "binds exactly one Edition 6 tuple",
            "one Edition 6 catalogue row for that target")
    row = rows[0]
    datatype = row["datatype"]
    require(datatype in E6_DATATYPES, "DTYPE_UNSUPPORTED",
            f"Edition 6 datatype {datatype!r} for {target}: the MDF subset encodes "
            f"{sorted(E6_DATATYPES)}", "a ZARC encoder for that Edition 6 datatype")
    edition = row["edition"]
    require(edition in SUPPORTED_VERSIONS, "EDITION_OUT_OF_SUBSET",
            f"the row names edition {edition!r}, outside the MDF versions this subset writes "
            f"({list(SUPPORTED_VERSIONS)}); claiming the row on a different release would conflate "
            "editions, which LANGUAGE.md:46 forbids",
            f"an Edition 6 row whose edition is inside ZARC's validated MDF subset")
    unit = row.get("unit")
    # The unit convention and the row identity live on the governance half of the ledger; the corpus
    # row only spells the tuple. Reading both keeps the placeholder honestly labelled.
    governance: dict[str, Any] = {}
    source = "LEDGER_UNREADABLE"
    try:
        record = load_ledger()
    except InteropRefusal:
        record = {"rows": []}
    else:
        # CORRECTION 2026-12-30 (interoperability wave A): this match was keyed on the tuple alone,
        # which stopped being unique the day the wave recorded E6I-S-ASAM-MDF-FWD -- an evidence row
        # for the same ("ASAM MDF", "4.20", "Speed"). Two rows matched, the "exactly one" guard fell
        # through, and row_id, evidence_tier, binding_surface, unit_convention and external_owner
        # silently came back empty: a tuple was projected while naming no authority. Selecting the
        # kind == "catalogue" row is what the tuple needs, because the convention and the identity
        # are properties of the declaration; the evidence row's tier is reported by the ledger gate.
        matches = [r for r in record.get("rows", [])
                   if (r.get("target"), r.get("edition"), r.get("selector"))
                   == (row["target"], edition, row["selector"])
                   and r.get("kind") == "catalogue"]
        require(len(matches) == 1, "TUPLE_AUTHORITY_AMBIGUOUS",
                f"the ledger carries {len(matches)} catalogue rows for "
                f"{(row['target'], edition, row['selector'])}; exactly one is required, and this "
                "module refuses to project a tuple whose identity it cannot name",
                "exactly one kind == \"catalogue\" row for that tuple in "
                "docs/governance/oaif6-interop-capability-ledger-2026-12-28.json")
        governance = matches[0]
        source = "LEDGER"
    return {"target": row["target"], "edition": edition, "selector": row["selector"],
            "member": row.get("member"), "datatype": datatype, "unit": unit,
            "meaning": row.get("meaning", governance.get("meaning")),
            "direction": governance.get("direction", row.get("direction")),
            "loss": list(row.get("loss", [])), "mandatory": list(row.get("mandatory", [])),
            "row_id": governance.get("id", ""), "evidence_tier": governance.get("evidence_tier", ""),
            "binding_surface": governance.get("binding_surface", ""),
            "unit_convention": governance.get("unit_convention", row.get("unit_convention", "")),
            "external_owner": governance.get("external_owner", ""),
            "governance_source": source,
            "unit_is_placeholder": str(unit) in ("1", "", "none", None)}


def bind_edition6_channel(values: list[Any], tuple_row: dict[str, Any], *,
                          unit: str | None = None, long_name: str = "",
                          description: str = "") -> dict[str, Any]:
    """Turn an Edition 6 tuple into one MDF channel block, refusing a unit or law that conflicts.

    The row's ``"1"`` unit is a placeholder that admits no conversion, so the bound channel is
    identity-law by construction; a caller asking for an affine scale on it is refused instead of
    quietly receiving a fabricated factor.
    """
    require(type(tuple_row) is dict and "selector" in tuple_row and "datatype" in tuple_row,
            "TUPLE_UNRESOLVED", "bind_edition6_channel needs an edition6_tuple() result")
    dtype, bits = E6_DATATYPES[tuple_row["datatype"]]
    declared = tuple_row["unit"]
    chosen = declared if unit is None else unit
    require(unit is None or chosen == declared, "UNIT_CONFLICT",
            f"caller unit {chosen!r} conflicts with the Edition 6 tuple's unit {declared!r} for "
            f"selector {tuple_row['selector']!r}; ZARC will not overwrite a pinned tuple unit")
    require(isinstance(chosen, str) and _UNIT.fullmatch(chosen) is not None, "UNIT_INVALID",
            f"tuple unit {chosen!r} is not encodable in a 64-byte MDF unit field")
    if dtype == DTYPE_BOOL:
        bits = 1
    if dtype == DTYPE_TEXT:
        longest = max(len(str(v).encode("ascii")) for v in values)
        bits = max(8, ((longest + 7) // 8) * 8)
    # The tuple's member kind has no dedicated MDF field, so it rides in the channel description --
    # a real text field the reader re-derives from the TX block -- rather than in an invented header.
    if not description and tuple_row.get("member"):
        description = f"oaif6 member={tuple_row['member']}"[:DESC_LIMIT - 1]
    return channel_spec(tuple_row["selector"], dtype, bits, list(values), unit=chosen,
                        long_name=long_name or tuple_row["selector"], description=description,
                        law=LAW_IDENTITY)


def write_edition6_file(path: Any, values: list[Any], *, target: str = "ASAM MDF",
                        extra: list[dict[str, Any]] | None = None, **kwargs: Any
                        ) -> dict[str, Any]:
    """Write an MDF file whose first channel is the Edition 6 tuple, and return its manifest."""
    row = edition6_tuple(target)
    first = bind_edition6_channel(values, row)
    return write_file(path, [first] + list(extra or []), version=row["edition"], **kwargs)


__all__ = ["MDFRefusal", "SUPPORTED_VERSIONS", "SUPPORTED_DTYPES", "SUPPORTED_LAWS", "LAW_IDENTITY",
           "LAW_AFFINE", "COMPRESSION_REFUSAL", "DTYPE_UINT", "DTYPE_INT", "DTYPE_FLOAT",
           "DTYPE_DOUBLE", "DTYPE_BOOL", "DTYPE_TEXT", "BYTE_ORDER_LITTLE", "BYTE_ORDER_BIG",
           "channel_spec", "plan_document", "serialize_document", "write_file", "read_file",
           "pack_record", "unpack_record", "physical_value", "raw_for_physical", "assign_offsets",
           "edition6_tuple", "bind_edition6_channel", "write_edition6_file", "require"]
