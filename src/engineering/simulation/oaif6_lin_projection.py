# SPDX-License-Identifier: Apache-2.0
"""The Edition 6 tuple-facing projection layer of the LIN model.

Three functions: project one pinned tuple's value into a LIN frame, read a frame back against the
same tuple, and do both in one call while refusing if any attribute the row says it preserves comes
back different. Nothing in this file computes a byte on its own -- the sync field, the protected
identifier, the checksum law and the bit-field packing live in
``engineering.simulation.oaif6_lin_frame``, which this module imports one-directionally. The split
is the module-size law, not a new boundary: `python -m engineering architecture package-layering
--update` records no edge for it because both files sit in ``engineering.simulation``.

The scope sentence is inherited verbatim from the frame model. A projection here is ZARC writing and
reading ZARC's own bytes; no LIN transceiver, clock, bit timing or bus is involved, no peer
implementation participates, and the artifact states
``ZARC_BYTE_MODEL_NOT_LIN_TARGET_BEHAVIOR`` so a reader cannot mistake it for target behaviour.
``engineering.simulation.lin`` implements a different checksum law by construction, and the tests in
``tests/simulation/test_oaif6_lin_frame.py`` assert that the two disagree.
"""
from __future__ import annotations

from .oaif6_lin_frame import (
    BIT_NUMBERING_ZARC,
    CHECKSUM_LAW,
    CHECKSUM_MODES,
    DIAGNOSTIC_FRAME_IDS,
    MAX_DATA_BYTES,
    NON_PROJECTABLE_QUALITIES,
    PROJECTABLE_QUALITIES,
    SYNC_FIELD,
    bounded_int,
    decode_frame,
    encode_frame,
    extract_signal,
    insert_signal,
    protected_identifier,
    require,
    signal_from_tuple,
)

def encode_projection(tuple_: dict, value: int, *, checksum_mode: str = "enhanced",
                      data_length: int, quality: str = "valid", unit: str | None = None,
                      meaning: str | None = None) -> dict:
    """Project one Edition 6 tuple value into a LIN frame, or refuse before any byte is written.

    The row states ``required_preservation``; the returned artifact repeats meaning, unit,
    data type and quality so a reader can compare them against the row without recomputing.
    A caller that names a ``unit`` at all is asserting what its reading carries, and a unit
    that disagrees with the row refuses instead of being quietly relabelled.
    """
    require(quality in PROJECTABLE_QUALITIES, "QUALITY_NOT_PROJECTABLE",
            f"reading quality {quality!r} for row {tuple_['row_id']}",
            f"a quality that may not be transmitted as fresh (declared non-projectable: "
            f"{list(NON_PROJECTABLE_QUALITIES)})", f"one of {PROJECTABLE_QUALITIES}")
    require(unit is None or unit == tuple_["unit"], "UNIT_MISMATCH",
            f"reading unit {repr(unit)[:32]} against row {tuple_['row_id']} unit "
            f"{tuple_['unit']!r}", "the reading claims a unit the tuple does not state",
            f"unit {tuple_['unit']!r} or no unit at all")
    require(meaning is None or meaning == tuple_["meaning"], "MEANING_MISMATCH",
            f"caller meaning {repr(meaning)[:32]} against row meaning {tuple_['meaning']!r}",
            "the two disagree, which would put an unverified label on the bus",
            "the meaning the row states")
    require(checksum_mode in CHECKSUM_MODES, "CHECKSUM_MODE_UNSUPPORTED",
            f"encode_projection checksum_mode {checksum_mode!r}",
            "not a checksum law this model implements", f"one of {CHECKSUM_MODES}")
    signal = signal_from_tuple(tuple_)
    bounded_int(value, 0, (1 << signal.bit_count) - 1, "SIGNAL_VALUE_OUT_OF_RANGE",
                f"encode_projection({signal.name}) value")
    frame = tuple_["frame_id"]
    require(frame not in DIAGNOSTIC_FRAME_IDS or data_length == MAX_DATA_BYTES,
            "DATA_LENGTH_OUT_OF_RANGE",
            f"diagnostic frame identifier {frame} with data length {data_length}",
            "the eight-byte diagnostic payload", f"{MAX_DATA_BYTES}")
    payload = insert_signal(bytes(data_length), signal, value)
    raw = encode_frame(frame, payload, checksum_mode)
    return {"schema": "zarc.oaif6-lin-projection/1", "row_id": tuple_["row_id"],
            "target": tuple_["target"], "edition": tuple_["edition"],
            "selector": tuple_["selector"], "member": tuple_["member"],
            "frame_id": frame, "protected_identifier": f"0x{protected_identifier(frame):02X}",
            "sync_field": f"0x{SYNC_FIELD:02X}", "data_length": data_length,
            "checksum_mode": checksum_mode, "checksum_law": CHECKSUM_LAW,
            "frame_hex": raw.hex(), "payload_hex": payload.hex(),
            "signal": signal.name, "raw": value, "value": value, "unit": signal.unit,
            "datatype": tuple_["datatype"], "meaning": tuple_["meaning"], "quality": quality,
            "bit_numbering": BIT_NUMBERING_ZARC, "byte_order": signal.byte_order,
            "declared_loss": list(tuple_["permitted_loss"]),
            "required_preservation": list(tuple_["required_preservation"]),
            "scope": "ZARC_BYTE_MODEL_NOT_LIN_TARGET_BEHAVIOR",
            "observed_on": "NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET",
            "acceptance": "NOT RUN", "electrical_layer": "NOT RUN"}


def decode_projection(tuple_: dict, raw: bytes, *, checksum_mode: str = "enhanced",
                      data_length: int | None = None) -> dict:
    """Read a projected frame back: unpack the signal and re-assert the row's identity."""
    signal = signal_from_tuple(tuple_)
    frame = tuple_["frame_id"]
    declared = None if data_length is None else data_length + 3
    require(type(raw) is bytes and (declared is None or len(raw) == declared), "FRAME_TRUNCATED",
            f"frame of {len(raw) if type(raw) is bytes else type(raw).__name__} byte(s) for row "
            f"{tuple_['row_id']}",
            f"{declared} byte(s) so the checksum covers every byte of the declared length"
            if declared else "bytes", "a complete frame")
    payload = decode_frame(raw, frame_id=frame, mode=checksum_mode, data_length=data_length)
    extracted = extract_signal(payload, signal)
    require(extracted["unit"] == tuple_["unit"], "UNIT_MISMATCH",
            f"unpack unit {extracted['unit']!r} against row unit {tuple_['unit']!r}",
            "the signal and the row disagree about the unit", "the row's own unit")
    return {"schema": "zarc.oaif6-lin-projection/1", "row_id": tuple_["row_id"],
            "target": tuple_["target"], "edition": tuple_["edition"],
            "selector": tuple_["selector"], "member": tuple_["member"],
            "frame_id": frame, "value": extracted["value"], "raw": extracted["raw"],
            "unit": extracted["unit"], "datatype": tuple_["datatype"],
            "meaning": tuple_["meaning"], "quality": "valid",
            "checksum_mode": checksum_mode, "checksum_law": CHECKSUM_LAW,
            "bit_numbering": BIT_NUMBERING_ZARC, "byte_order": signal.byte_order,
            "payload_hex": payload.hex(),
            "scope": "ZARC_BYTE_MODEL_NOT_LIN_TARGET_BEHAVIOR",
            "observed_on": "NONE_SYNTHETIC_INPUT_NOT_OBSERVED_ON_ANY_TARGET"}


def round_trip(tuple_: dict, value: int, *, checksum_mode: str = "enhanced",
               data_length: int, quality: str = "valid", unit: str | None = None) -> dict:
    """Encode, checksum, decode and unpack one value, then refuse if identity drifted.

    This is the whole claim of the module in one call: the four attributes the row says it
    preserves come back unchanged, or the call refuses.
    """
    encoded = encode_projection(tuple_, value, checksum_mode=checksum_mode, unit=unit,
                                data_length=data_length, quality=quality)
    decoded = decode_projection(tuple_, bytes.fromhex(encoded["frame_hex"]),
                                checksum_mode=checksum_mode, data_length=data_length)
    for key in ("value", "unit", "datatype", "meaning", "quality", "selector", "member",
                "edition", "target"):
        require(decoded[key] == encoded[key], "PRESERVATION_FAILURE",
                f"row {tuple_['row_id']} attribute {key!r} read back {decoded[key]!r} "
                f"against {encoded[key]!r} across the frame",
                "the encode and decode legs disagree", "identical attributes")
    require(decoded["value"] == value, "PRESERVATION_FAILURE",
            f"row {tuple_['row_id']} value {value} read back {decoded['value']}",
            "the frame did not carry the projected value", f"{value}")
    return {"encoded": encoded, "decoded": decoded, "preserved": True}

__all__ = ["decode_projection", "encode_projection", "round_trip"]
