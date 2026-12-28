# SPDX-License-Identifier: Apache-2.0
"""Project pinned OAIF contract members onto the CAN FD / LIN bus plan ZARC actually encodes.

This is the join between the contract and the one automotive stack this repository carries. OAIF
6.0.0 ships the law but no runtime: `contract/bindings/projections.json` is classified **normative**
in `governance/artifact-status.json`, and `governance/enforcement.json` marks `OAIF2-025` and
`OAIF2-069` against its rows. Each row carries a real JSON Schema in `metadata_schema` plus the
conformance cases it must satisfy, and `contract/conformance/projection-cases.json` publishes the
verdict for each of them. Neither target ships any executable check upstream, so this module is the
consumer-side enforcement those rows ask for.

Nothing here is a stand-in for a bus. For CAN FD the encoded frame is a genuine Linux `canfd_frame`
ABI record -- the same 72-byte layout `engineering.simulation.can_observation` decodes -- so a plan
is accepted only when it survives a real round trip: pack the bits, build the ABI bytes, decode with
ZARC's own decoder, re-extract the field from the decoded payload and compare. For LIN no CAN record
is built, because a LIN frame is not a CAN frame; the LIN leg grades the allocation and says plainly
that the scheduler is not represented.

Two facts the contract states that this module reports verbatim from the pinned row instead of
paraphrasing:

* `loss` for CAN FD is *"Frame ID omits contract identity"*. A frame carries no contract identity, so
  the plan keeps the identity beside the frame and the report says the frame does not.
* `classification` is `LOSSY` for both rows. A successfully packed frame is therefore evidence that
  the declared subset is representable, never evidence that the contract was preserved.

Bit numbering is ZARC's own, because the CAN FD row declares `byte_order` with `enum: [little, big]`
and no convention, and the LIN row declares no byte order at all. The rule is stated in `positions()`
and the convention is carried into every report as `bit_numbering`.
"""
from __future__ import annotations

import json
import re
from typing import Any

from engineering.integration.oaif.conformance import CorpusError, authority, source_text

#: The only two targets this repository projects onto, by the pinned rows' own `target` text.
TARGETS = ("CAN FD", "LIN")

#: Per target, the row's own field names for (field start, field width, frame size). The rule those
#: three obey is published by `projection-cases.json` as PROJECTION-003-inconsistent and
#: PROJECTION-004-inconsistent; reading the names from the row keeps this module honest if a future
#: release renames one.
GEOMETRY = {"CAN FD": ("start_bit", "bit_width", "payload_bytes"),
            "LIN": ("signal_offset", "signal_width", "payload_bytes")}

#: The LIN row states no byte order, so ZARC states one and reports it. `little` means the field's
#: least significant bit sits at `signal_offset` and the field ascends within and across bytes.
LIN_BIT_ORDER = "little"

#: CAN FD data length codes from the Linux ABI. `payload_bytes` is schema-legal for any 1..64, but a
#: length absent from this table has no DLC and cannot be put on a bus.
CAN_FD_DLC_LENGTHS = (1, 2, 3, 4, 5, 6, 7, 8, 12, 16, 20, 24, 32, 48, 64)

#: Schema keywords the pinned rows actually use. `assert_supported_schema` refuses anything else, so a
#: vendored row that grows a new constraint can never be quietly skipped by this consumer.
SUPPORTED_SCHEMA_KEYWORDS = frozenset({
    "type", "properties", "required", "additionalProperties", "const", "enum",
    "minimum", "maximum", "minLength", "maxLength", "pattern",
})

#: Keywords that carry no constraint for this consumer and are therefore skipped knowingly.
_SKIPPABLE = frozenset({"$schema", "$id", "title", "description", "$defs", "definitions"})


def projections() -> dict[str, dict[str, Any]]:
    """The normative projection rows, keyed by target, read from the pinned bytes."""
    document = json.loads(source_text("bindings/projections.json"))
    rows = document if isinstance(document, list) else document["projections"]
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row.get("target") in TARGETS:
            out[row["target"]] = row
    missing = [t for t in TARGETS if t not in out]
    if missing:
        raise CorpusError(f"the pinned release carries no projection row for {missing}")
    return out


def projection_cases(target: str) -> list[dict[str, Any]]:
    """The published conformance cases for one target, from the pinned corpus."""
    document = json.loads(source_text("conformance/projection-cases.json"))
    if document.get("format") != "oaif.projection-cases/1":
        raise CorpusError(f"unexpected projection case corpus format {document.get('format')!r}")
    return [c for c in document["cases"] if c.get("target") == target]


def row_for(target: str) -> dict[str, Any]:
    """One pinned projection row, refused by name when the release carries none."""
    rows = projections()
    if target not in rows:
        raise CorpusError(f"{target}: this consumer projects only {list(TARGETS)}; the pinned "
                          "release offers no row for the requested target")
    return rows[target]


def assert_supported_schema(schema: dict[str, Any], where: str) -> None:
    """Refuse a row whose schema uses a keyword this consumer does not implement."""
    unknown = set(schema) - SUPPORTED_SCHEMA_KEYWORDS - _SKIPPABLE
    if unknown:
        raise CorpusError(f"{where}: unhandled schema keywords {sorted(unknown)}; the pinned row "
                          "declares a constraint this consumer would silently skip")
    for name, sub in (schema.get("properties") or {}).items():
        if isinstance(sub, dict):
            assert_supported_schema(sub, f"{where}.{name}")


def _check_field(name: str, rule: dict[str, Any], value: Any, out: list[str]) -> None:
    kind = rule.get("type")
    if kind == "integer" and (type(value) is not int or isinstance(value, bool)):
        out.append(f"{name}: expected an integer")
        return
    if kind == "string" and type(value) is not str:
        out.append(f"{name}: expected a string")
        return
    if kind == "boolean" and type(value) is not bool:
        out.append(f"{name}: expected a boolean")
        return
    if kind not in (None, "integer", "string", "boolean"):
        out.append(f"{name}: schema type {kind!r} is not graded by this consumer")
        return
    if "const" in rule and value != rule["const"]:
        out.append(f"{name}: {value!r} is not the declared constant {rule['const']!r}")
    if "enum" in rule and value not in rule["enum"]:
        out.append(f"{name}: {value!r} is outside {list(rule['enum'])}")
    if kind == "integer":
        if "minimum" in rule and value < rule["minimum"]:
            out.append(f"{name}: {value} is below the declared minimum {rule['minimum']}")
        if "maximum" in rule and value > rule["maximum"]:
            out.append(f"{name}: {value} exceeds the declared maximum {rule['maximum']}")
    if kind == "string":
        if "minLength" in rule and len(value) < rule["minLength"]:
            out.append(f"{name}: shorter than the declared minimum length {rule['minLength']}")
        if "maxLength" in rule and len(value) > rule["maxLength"]:
            out.append(f"{name}: longer than the declared maximum length {rule['maxLength']}")
        if "pattern" in rule and re.search(rule["pattern"], value) is None:
            out.append(f"{name}: does not match the declared pattern {rule['pattern']!r}")


def validate_allocation(target: str, metadata: dict[str, Any]) -> list[str]:
    """Grade one proposed bus allocation against the pinned row's own schema and field set."""
    row = row_for(target)
    schema = row["metadata_schema"]
    assert_supported_schema(schema, target)
    required = list(row["required_metadata"])
    if sorted(required) != sorted(schema.get("required") or []):
        raise CorpusError(f"{target}: the row's required_metadata disagrees with its own schema "
                          "`required`, which is the inconsistency PROJECTION-*-inconsistent exists "
                          "to catch")
    out: list[str] = []
    fields = schema.get("properties") or {}
    extra = sorted(set(metadata) - set(fields))
    absent = sorted(set(required) - set(metadata))
    if extra:
        out.append(f"{target}: declares metadata the schema does not allow {extra}")
    if absent:
        out.append(f"{target}: omits required metadata {absent}")
    for name, rule in fields.items():
        if name in metadata:
            _check_field(f"{target}.{name}", rule, metadata[name], out)
    if metadata.get("overlap") is True:
        out.append(f"{target}: the row fixes overlap to false ({row['refuse']})")
    out += _check_geometry(target, metadata, row)
    return out


def _check_geometry(target: str, metadata: dict[str, Any], row: dict[str, Any]) -> list[str]:
    """Refuse a field that lies outside the frame it is declared in, even if each field is valid."""
    start_name, width_name, size_name = GEOMETRY[target]
    if not all(n in metadata for n in (start_name, width_name, size_name)):
        return []
    start, width, size = metadata[start_name], metadata[width_name], metadata[size_name]
    if not all(type(v) is int for v in (start, width, size)):
        return []
    order = metadata.get("byte_order", LIN_BIT_ORDER)
    if order not in ("little", "big"):
        return []
    reached = max((b for b, _ in positions(start, width, order)), default=0)
    if reached >= size:
        return [f"{target}.{start_name}: a {width}-bit field at {start} reaches byte {reached} of a "
                f"{size}-byte frame; the individual fields are valid but the allocation is not"]
    return out_of_band(target, metadata, row)


def out_of_band(target: str, metadata: dict[str, Any], row: dict[str, Any]) -> list[str]:
    """Refusals the row states in prose that its schema cannot express.

    The CAN FD row allows any `payload_bytes` in 1..64, but the Linux ABI has no data length code for
    e.g. 10 or 63 bytes. A plan that passes the schema and cannot be transmitted is refused here, and
    the refusal says which of the two documents narrowed it.
    """
    if target != "CAN FD" or "payload_bytes" not in metadata:
        return []
    size = metadata["payload_bytes"]
    if type(size) is int and size not in CAN_FD_DLC_LENGTHS:
        return [f"CAN FD.payload_bytes: {size} has no CAN FD data length code; the projection row "
                "allows the size but the frame is not transmissible"]
    return []


def bit_order(target: str, metadata: dict[str, Any]) -> str:
    """The order actually used, which for LIN is ZARC's declared convention, not the row's."""
    return metadata["byte_order"] if "byte_order" in metadata else LIN_BIT_ORDER


def positions(start_bit: int, width: int, byte_order: str) -> list[tuple[int, int]]:
    """The (byte, bit-in-byte) cells a field occupies.

    Position `p` is byte `p // 8`, bit `p % 8`, and bit 0 of a byte is its least significant bit.
    `little` puts the field's least significant bit at `start_bit` and ascends, continuing at bit 0 of
    the next byte. `big` puts the field's most significant bit at `start_bit` and descends within the
    byte, continuing at bit 7 of the next byte -- so the field runs toward higher addresses while its
    bits run toward significance: an 8-bit field at bit 7 is exactly byte 0, a 16-bit field at bit 7
    is bytes 0 then 1 with byte 0 holding the most significant 8 bits, and that same field at bit 15
    is bytes 1 then 2. The returned list is ordered from the field's most
    significant cell to its least significant one.
    """
    cells: list[tuple[int, int]] = []
    byte, bit = divmod(start_bit, 8)
    for _ in range(width):
        cells.append((byte, bit))
        if byte_order == "little":
            bit += 1
            if bit == 8:
                bit, byte = 0, byte + 1
        elif bit == 0:
            bit, byte = 7, byte + 1
        else:
            bit -= 1
    return cells


def _source_bit(byte_order: str, offset: int, count: int) -> int:
    """Which bit of the field's value the cell at `offset` carries."""
    return offset if byte_order == "little" else count - 1 - offset


def pack(size_bytes: int, fields: list[dict[str, Any]]) -> tuple[
        bytearray, list[str], dict[str, list[tuple[int, int]]]]:
    """Bit-pack declared fields into one frame; refuse any cell claimed twice.

    Each field is `{name, start_bit, bit_width, byte_order, value}`. Returns the payload, every
    refusal, and the cells claimed per field so the extraction can reuse exactly what packing used.
    """
    bad: list[str] = []
    owner: dict[tuple[int, int], str] = {}
    data = bytearray(size_bytes)
    placed: dict[str, list[tuple[int, int]]] = {}
    for field in fields:
        name = str(field["name"])
        width = field["bit_width"]
        order = field["byte_order"]
        if order not in ("little", "big"):
            bad.append(f"{name}: byte_order {order!r} is not one the row declares")
            continue
        if type(field["start_bit"]) is not int or type(width) is not int or width < 1:
            bad.append(f"{name}: start_bit and a positive bit_width are required to place a field")
            continue
        if name in placed:
            bad.append(f"{name}: a member of this name was already placed; the cells would be "
                       "indistinguishable")
            continue
        cells = positions(field["start_bit"], width, order)
        clashing = sorted({owner[c] for c in cells if c in owner})
        if clashing:
            bad.append(f"{name}: overlaps {clashing}, which the row refuses")
        if max((b for b, _ in cells), default=0) >= size_bytes:
            bad.append(f"{name}: reaches outside a {size_bytes}-byte frame")
        value = field["value"]
        if type(value) is not int or not 0 <= value < (1 << width):
            bad.append(f"{name}: {value!r} does not fit {width} bits unsigned")
            continue
        for offset, cell in enumerate(cells):
            if value >> _source_bit(order, offset, len(cells)) & 1:
                data[cell[0]] |= 1 << cell[1]
            owner.setdefault(cell, name)
        placed[name] = cells
    return data, bad, placed


def extract(payload: bytes, cells: list[tuple[int, int]], byte_order: str) -> int:
    """Read a field back out of a payload by the same cell list that wrote it."""
    value = 0
    for offset, (byte, bit) in enumerate(cells):
        if payload[byte] >> bit & 1:
            value |= 1 << _source_bit(byte_order, offset, len(cells))
    return value


def to_abi_record(frame_id: int, payload: bytes, *, bitrate_switch: bool = True,
                  error_state_indicator: bool = False) -> bytes:
    """Build the 72-byte Linux `canfd_frame` record ZARC's own decoder reads.

    The word is the 29-bit identifier with the `EFF` bit set only when the identifier does not fit in
    11 bits, which is what `decode_observation` requires before it accepts a standard frame. The two
    reserved bytes are written zero; `len8_dlc` is meaningful only for classical 8-byte frames.
    """
    from struct import Struct

    if len(payload) not in CAN_FD_DLC_LENGTHS:
        raise CorpusError(f"{len(payload)} bytes has no CAN FD data length code; the frame is not "
                          "transmissible even though the projection row allows the size")
    extended = frame_id > 0x7FF
    word = (frame_id & 0x1FFFFFFF) | (0x80000000 if extended else 0)
    flags = 4 | (1 if bitrate_switch else 0) | (2 if error_state_indicator else 0)
    return Struct("=IBBBB64s").pack(word, len(payload), flags, 0, 0,
                                    payload + bytes(64 - len(payload)))


def project(target: str, metadata: dict[str, Any], value: int,
            name: str = "member") -> dict[str, Any]:
    """Validate, encode and round-trip one contract member; report the row's declared loss with it.

    `metadata` is the allocation the pinned row describes and `value` is the unsigned integer the
    field carries. A refusal never stops the report: the reasons are returned, and the verdict fields
    stay capped.
    """
    row = row_for(target)
    start_name, width_name, size_name = GEOMETRY[target]
    refusals = validate_allocation(target, metadata)
    order = bit_order(target, metadata)
    fields = [{"name": name, "start_bit": metadata.get(start_name, 0),
               "bit_width": metadata.get(width_name, 0), "byte_order": order, "value": value}]
    return _finish(target, row, metadata, order, fields, refusals)


def compose(target: str, metadata: dict[str, Any],
            members: list[dict[str, Any]]) -> dict[str, Any]:
    """Project several contract members into one frame.

    Each member is `{name, start_bit, bit_width, value}` for CAN FD. The LIN row models exactly one
    fixed-width signal in an unconditional frame, so composing more than one LIN member is refused
    with the row's own words rather than quietly reinterpreting `publisher_count`.
    """
    row = row_for(target)
    start_name, width_name, _ = GEOMETRY[target]
    refusals = validate_allocation(target, metadata)
    order = bit_order(target, metadata)
    if target == "LIN" and len(members) != 1:
        return _report(target, row, metadata, order, [], refusals + [
            f"LIN: the row projects one fixed-width signal with one publisher ({row['refuse']}); "
            f"{len(members)} members are not representable"], None)
    fields, member_bad = [], []
    for member in members:
        if "value" not in member:
            member_bad.append(f"{target}: member {member.get('name')!r} declares no value to carry")
            continue
        fields.append({"name": str(member["name"]),
                       "start_bit": member.get("start_bit", metadata.get(start_name, 0)),
                       "bit_width": member.get("bit_width", metadata.get(width_name, 0)),
                       "byte_order": order, "value": member["value"]})
    return _finish(target, row, metadata, order, fields, refusals + member_bad)


def _finish(target: str, row: dict[str, Any], metadata: dict[str, Any], order: str,
            fields: list[dict[str, Any]], refusals: list[str]) -> dict[str, Any]:
    size = metadata.get(GEOMETRY[target][2], 0)
    data, pack_bad, placed = pack(size if type(size) is int else 0, fields)
    refusals = refusals + pack_bad
    if not refusals:
        for field in fields:
            again = extract(bytes(data), placed[field["name"]], field["byte_order"])
            if again != field["value"]:
                refusals.append(f"{target}: re-extracting {field['name']} from its own cells yields "
                                f"{again}, not the declared {field['value']}")
    return _report(target, row, metadata, order, fields, refusals, data if not refusals else None)


def _report(target: str, row: dict[str, Any], metadata: dict[str, Any], order: str,
            fields: list[dict[str, Any]], refusals: list[str],
            data: Any) -> dict[str, Any]:
    round_trip = None if refusals or data is None or target != "CAN FD" else _abi_round_trip(
        metadata, bytes(data))
    if isinstance(round_trip, str):
        refusals = refusals + [round_trip]
        round_trip = None
    payload = bytes(data) if data is not None else b""
    return {
        "schema": "zarc.oaif-bus-projection/1",
        "target": target,
        "edition": row["edition"],
        "source_kind": row["source"],
        "direction": row["direction"],
        "projection": row["projection"],
        "declared_refusal": row["refuse"],
        "classification": row["classification"],
        "declared_loss": row["loss"],
        "fidelity_basis": row["fidelity_basis"],
        "assessment": row["assessment"],
        "semantic_obligations": list(row["semantic_obligations"]),
        "conformance_cases": list(row["conformance_cases"]),
        "applicable_profiles": list(row["applicable_profiles"]),
        "metadata": metadata,
        "bit_numbering": ("declared by the pinned row" if "byte_order" in metadata else
                          "ZARC convention; the pinned row declares none"),
        "byte_order": order,
        "members": [_member_row(field) for field in fields],
        "payload_hex": payload.hex(),
        "octets": len(payload),
        "refusals": refusals,
        "round_trip": round_trip,
        "contract_release": authority()["release"],
        "contract_format": authority()["format"],
        "frame_carries_contract_identity": False,
        "scope": ("Declared offline projection of contract members onto one frame. No bus was opened, "
                  "no frame was transmitted, no timing was measured and no target device was "
                  "contacted."),
        "projection_qualified": "NOT_QUALIFIED",
        "consumer_cutover": "NOT_AUTHORIZED",
        "acceptance": "NOT RUN",
    }


def _member_row(field: dict[str, Any]) -> dict[str, Any]:
    """What this consumer actually placed, refusing to invent geometry for a member it skipped."""
    start, width, order = field["start_bit"], field["bit_width"], field["byte_order"]
    row = {"name": field["name"], "start_bit": start, "bit_width": width, "byte_order": order,
           "value": field["value"], "placed": False}
    if type(start) is int and type(width) is int and width >= 1 and order in ("little", "big"):
        row["placed"] = True
        row["bytes"] = sorted({byte for byte, _ in positions(start, width, order)})
    return row


def _abi_round_trip(metadata: dict[str, Any], payload: bytes) -> Any:
    """Encode as the Linux ABI, decode with ZARC's own decoder, read every field back."""
    from engineering.simulation.can_observation import decode_observation

    raw = to_abi_record(metadata["frame_id"], payload, bitrate_switch=True)
    observation = decode_observation(raw, timestamp_ns=0, clock_id="zarc-mono")
    if observation.payload != payload[:observation.length]:
        return "CAN FD: the decoded ABI payload does not match the packed bytes"
    if observation.kind.value != "fd_data":
        return "CAN FD: the ABI record did not decode as a CAN FD data frame"
    return {"raw_octets": len(raw), "abi_struct": "canfd_frame",
            "identifier": observation.identifier,
            "identifier_form": "extended" if observation.extended else "standard",
            "kind": observation.kind.value, "dlc": observation.dlc,
            "length": observation.length, "fd_format_flag": observation.fd_format_flag,
            "bitrate_switch": observation.bitrate_switch,
            "length_matches_octets": observation.length == len(payload)}


def replay(target: str) -> dict[str, Any]:
    """Grade every published conformance case for one target against this module's own verdict.

    This is the contract's evidence, not mine: the inputs and the expected result both come from the
    pinned corpus, and a mismatch is reported per case rather than averaged away.
    """
    rows = []
    for case in projection_cases(target):
        verdict = validate_allocation(target, case["input"])
        rows.append({"case": case["id"], "kind": case["kind"],
                     "published": case["result"],
                     "measured": "ACCEPT_METADATA" if not verdict else "REFUSE_METADATA",
                     "reasons": verdict, "expected": case["expected"]})
    return {"schema": "zarc.oaif-projection-replay/1", "target": target,
            "corpus_format": json.loads(source_text("conformance/projection-cases.json"))["format"],
            "rows": rows,
            "agreements": [r for r in rows if r["published"] == r["measured"]],
            "disagreements": [r for r in rows if r["published"] != r["measured"]],
            "contract_release": authority()["release"]}


__all__ = ["CAN_FD_DLC_LENGTHS", "GEOMETRY", "LIN_BIT_ORDER", "SUPPORTED_SCHEMA_KEYWORDS", "TARGETS",
           "bit_order", "compose", "extract", "pack", "positions", "project", "projections",
           "projection_cases", "replay", "row_for", "to_abi_record", "validate_allocation"]
