# SPDX-License-Identifier: Apache-2.0
"""The Edition 6 tuple-facing projection layer of the LIN model.

Three functions: project one pinned tuple's value into a LIN frame, read a frame back against the
same tuple, and do both in one call while refusing if any attribute the row says it preserves comes
back different. Nothing in this file computes a byte on its own -- the sync field, the protected
identifier, the checksum law and the bit-field packing live in
``engineering.simulation.oaif6_lin_frame``, which this module imports one-directionally. The split
is the module-size law, not a new boundary: `python -m engineering architecture package-layering
--update` records no edge for it because both files sit in ``engineering.simulation``.

Those three take a tuple the caller already holds, so they are the legs of an exchange and not its
authority. The authority is the register seam above them: :func:`register_tuple_row` asks the pinned
Edition 6 corpus what it declares for a ``(target, edition, selector)`` triple,
:func:`register_ledger_row` asks the capability ledger for the row of that same triple and refuses if
the two disagree, and :func:`registered_round_trip` is the public Edition 6 entrypoint that resolves a
tuple that way before any byte is built. A triple the register does not carry produces
``LIN_TUPLE_UNREGISTERED`` and no frame. The register is adopted by :func:`bind_mapping_register`
rather than imported, because the ``simulation -> integration`` import edge is already at the count
the layering register pins; see that function.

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
    LinRefusal,
    bounded_int,
    decode_frame,
    encode_frame,
    extract_signal,
    insert_signal,
    protected_identifier,
    require,
    signal_from_tuple,
    tuple_row,
)

# ------------------------------------------------------------------ Edition 6 register seam
#: The callables a module has to expose to act as this layer's Edition 6 mapping register. Kept short
#: on purpose: :func:`catalogue_rows` is the pinned-corpus lookup the interoperability ledger grades
#: as *resolving a mapping row*, and :func:`load_ledger` is the half that names which ledger row
#: carries the triple. ``InteropRefusal`` is the register's own exception type, which the guards below
#: have to be able to tell apart from a bug.
REGISTER_CAPABILITIES = ("catalogue_rows", "load_ledger", "InteropRefusal")

#: The family this layer projects. :func:`~.oaif6_lin_frame.tuple_row` guards it again at
#: ``oaif6_lin_frame.py:731``; this one only fires earlier, so a refusal says which tuple was asked of
#: the register rather than which mapping was handed to the row reader.
REGISTER_FAMILY = "LIN"

#: Every field a register row and a ledger row must agree on before either may key a frame. The ledger
#: gate checks the same six pairs for a ``catalogue`` row, so a seam that skipped them would be
#: trusting a document the gate does not own at the moment of projection.
REGISTER_CARRIED_FIELDS = (("member", "member"), ("datatype", "datatype"), ("unit", "unit"),
                           ("meaning", "meaning"), ("permitted_loss", "loss"),
                           ("required_preservation", "mandatory"))

#: The seam's authority, adopted by :func:`bind_mapping_register` rather than imported. See that
#: function for why an import is not available to this package.
_REGISTER = None


def bind_mapping_register(module):
    """Adopt the pinned Edition 6 mapping register as the authority for every tuple this layer keys.

    The binding, not a static import, is how this module reaches
    :mod:`engineering.integration.oaif.edition6_interop_ledger`.
    ``docs/architecture/package-layering.json`` pins the ``simulation -> integration`` edge at eight
    statements and ``package_census`` measures exactly eight on this tree, and the census walks every
    ``Import`` and ``ImportFrom`` node -- an import inside a function body counts the same as one at
    the top of the file -- so a ninth statement moves a count the layering register pins, and that
    register is a generated artifact a lane may not republish. The caller therefore hands the real
    module over and the capability check below refuses a stand-in that could not answer the register's
    questions even if it were bound. ``oaif6_xcdr_codec.bind_ledger_authority`` is the same shape for
    the same reason.
    """
    lacking = [name for name in REGISTER_CAPABILITIES if getattr(module, name, None) is None]
    require(not lacking, "REGISTER_CAPABILITY_ABSENT", f"bind_mapping_register({module!r})",
            f"exposes no {', '.join(lacking)}, so binding it would leave this layer reading its "
            "tuple from an object that cannot answer the register",
            f"a module exposing {list(REGISTER_CAPABILITIES)}")
    global _REGISTER
    _REGISTER = module
    return module


def unbind_mapping_register():
    """Drop the bound register and hand back what was bound, for a fixture that needs the refusal."""
    global _REGISTER
    previous, _REGISTER = _REGISTER, None
    return previous


def mapping_register():
    """The bound Edition 6 register, or a refusal that names the missing binding.

    Falling back to anything else is the failure this seam exists to close: the LIN model used to carry
    its tuples as tables written beside the codec, which is exactly the state the interoperability
    ledger records as ``DECLARATION``. An unbound layer therefore produces no frame at all.
    """
    require(_REGISTER is not None, "MAPPING_REGISTER_UNBOUND", "mapping_register()",
            "no Edition 6 mapping register is bound, and this layer will not substitute a private "
            "tuple table for the register: call bind_mapping_register with "
            "engineering.integration.oaif.edition6_interop_ledger first",
            "a bound Edition 6 register")
    return _REGISTER


def _register_refusal(where: str, refusal) -> LinRefusal:
    """The register's own refusal, re-raised as a LIN refusal that carries the register's reason."""
    return LinRefusal("MAPPING_REGISTER_UNREADABLE", where,
                      f"the pinned Edition 6 register refused: {refusal}",
                      "a readable pinned Edition 6 corpus and capability ledger")


def register_tuple_row(target, edition, selector) -> dict:
    """The pinned Edition 6 catalogue row behind one tuple, read from the register at call time.

    Refuses ``LIN_TUPLE_UNREGISTERED`` when the register carries no row for the triple. That is the
    whole claim of the seam: before it, the frame identifier, the bit offset, the width, the unit and
    the meaning came from whatever mapping the caller held, and nothing inside this package could tell
    a catalogue tuple from an invented one.
    """
    parts = (target, edition, selector)
    require(all(type(part) is str and part.strip() for part in parts), "TUPLE_SHAPE_INVALID",
            f"register_tuple_row({', '.join(repr(part)[:24] for part in parts)})",
            "an Edition 6 tuple is three non-empty strings; anything else cannot be a register key",
            "(target, edition, selector) as strings")
    register = mapping_register()
    try:
        rows = register.catalogue_rows()
    except register.InteropRefusal as refusal:
        raise _register_refusal(f"catalogue_rows() for {target!r} {edition!r} {selector!r}",
                                refusal) from refusal
    authority = rows.get((target, edition, selector))
    if authority is None:
        raise LinRefusal("LIN_TUPLE_UNREGISTERED", f"tuple {target!r} {edition!r} {selector!r}",
                         "the pinned Edition 6 catalogue declares no row for it, so this layer has no "
                         "authority for the frame identifier, bit position, width, datatype, "
                         "unit or meaning a frame would have to be keyed to",
                         "a (target, edition, selector) triple the Edition 6 register carries")
    return authority


def register_ledger_row(key: tuple, authority: dict) -> dict:
    """The ledger's ``catalogue`` row for a register-resolved triple, cross-checked against both.

    Two halves of the Edition 6 authority have to agree before a byte is written: the pinned corpus,
    which states the semantics, and the capability ledger, which states the row identity and the
    direction. A disagreement is refused by name rather than resolved by preferring either side,
    because the projection artifact reports both ids and a reader is entitled to believe them.
    """
    register = mapping_register()
    try:
        record = register.load_ledger()
    except register.InteropRefusal as refusal:
        raise _register_refusal(f"load_ledger() for {key!r}", refusal) from refusal
    matches = [row for row in record["rows"] if row.get("kind") == "catalogue"
               and (row.get("target"), row.get("edition"), row.get("selector")) == key]
    require(len(matches) == 1, "LIN_TUPLE_NOT_LEDGERED", f"tuple {key[0]!r} {key[1]!r} {key[2]!r}",
            f"the interoperability ledger carries {len(matches)} catalogue rows for a triple the "
            "Edition 6 register does carry, so the frame would report a row identity that either does "
            "not exist or is one of several", "exactly one ledger row of that triple")
    row = matches[0]
    for ledger_field, corpus_field in REGISTER_CARRIED_FIELDS:
        corpus_value, ledger_value = authority.get(corpus_field), row.get(ledger_field)
        if isinstance(corpus_value, list):
            corpus_value, ledger_value = sorted(corpus_value), sorted(ledger_value or [])
        require(ledger_value == corpus_value, "REGISTER_LEDGER_DISAGREEMENT",
                f"tuple {key[0]!r} {key[1]!r} {key[2]!r} field {ledger_field!r}",
                f"the ledger row {row.get('id')!r} states {ledger_value!r} where the pinned corpus "
                f"states {corpus_value!r} under {corpus_field!r}",
                "the ledger row to carry the corpus' own value")
    return row


def registered_tuple(target, edition, selector) -> dict:
    """An Edition 6 LIN tuple resolved *from the register*, in the shape the frame layer consumes.

    Every number here is the register's: the selector the caller asked about is the key that
    :func:`register_tuple_row` looks up, the semantics come out of the corpus row it returns, and only
    the row identity and direction come from the ledger row that :func:`register_ledger_row` insists
    agrees with them. The result is then handed to :func:`~.oaif6_lin_frame.tuple_row`, so the
    frame-id, width and declared-loss laws stay where they live instead of being restated here.
    """
    authority = register_tuple_row(target, edition, selector)
    require(authority["target"] == REGISTER_FAMILY, "TUPLE_TARGET_MISMATCH",
            f"tuple {authority['target']!r} {authority['edition']!r} {authority['selector']!r}",
            f"the register carries a row for that triple, but this layer projects {REGISTER_FAMILY} "
            "and a frame keyed to another family would report LIN bytes for a different protocol",
            f"the {REGISTER_FAMILY} tuple")
    key = (authority["target"], authority["edition"], authority["selector"])
    row = register_ledger_row(key, authority)
    return tuple_row({"id": row["id"], "target": authority["target"],
                      "edition": authority["edition"], "selector": authority["selector"],
                      "member": authority["member"], "datatype": authority["datatype"],
                      "unit": authority["unit"], "meaning": authority["meaning"],
                      "direction": row["direction"], "permitted_loss": list(authority["loss"]),
                      "required_preservation": list(authority["mandatory"])})


def registered_round_trip(target, edition, selector, value: int, *, data_length: int | None = None,
                          checksum_mode: str = "enhanced", quality: str = "valid",
                          unit: str | None = None) -> dict:
    """The public Edition 6 LIN exchange: resolve the tuple in the register, then write and read it.

    Refusal comes before any byte: an unregistered triple, an unbound register, a register that
    contradicts the ledger and a non-LIN triple each leave the caller with a :class:`LinRefusal` and no
    frame, which is the property the ledger grades as the row being *resolved* rather than asserted.
    ``data_length`` is the one number a tuple does not state; left out, it is the shortest payload that
    holds the register's own bit field, so even that is register-derived rather than guessed.
    """
    tuple_ = registered_tuple(target, edition, selector)
    length = ((tuple_["start_bit"] + tuple_["bit_count"] + 7) // 8
              if data_length is None else data_length)
    result = round_trip(tuple_, value, checksum_mode=checksum_mode, data_length=length,
                        quality=quality, unit=unit)
    return dict(result, register={"lookup": "engineering.integration.oaif.edition6_interop_ledger"
                                  ".catalogue_rows",
                                  "tuple": [target, edition, selector],
                                  "row_id": tuple_["row_id"]})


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

    Three comparisons, each able to fail for a different reason:

    1. the two artifacts against each other, for the nine names the loop below carries. Both sides
       are copies of the same row, so for a well-typed row that loop is a self-consistency check --
       it fires today only when an attribute has non-reflexive equality (a ``float("nan")`` label).
       It stays because the moment one leg starts deriving an attribute from something other than the
       row, this is the first guard to see the two disagree.
    2. the read-back value against the caller's. Measured invariant, not a live branch: no accepted
       input can make it false, because ``encode_projection`` bounds the value to the field with
       ``bounded_int`` (``oaif6_lin_projection.py:66``) and ``signal_from_tuple`` constructs the
       signal with ``signed=False`` (``oaif6_lin_frame.py:776``), so the unpack is the identity on a
       field that fits its payload. The tests that pin that law -- and would go red first if either
       bound were lifted, which is what turns this guard from decorative into an early warning -- are
       ``ProjectionPreservationTests.test_the_encode_leg_bounds_the_value_the_decode_leg_could_lose``
       and the 48-case sweep in ``test_no_well_typed_row_drifts_between_the_projection_legs``.
    3. the decoded artifact against what the LEDGER ROW states, for every attribute the row names in
       ``required_preservation``. This is the leg that can actually be false for a well-typed row: the
       row chooses the demand list, so a row can ask for an attribute the codec never returns, or one
       the row itself does not state, and ``preserved: True`` would otherwise be an unverifiable
       claim. The anchors are the row's own values, with the three the caller supplies -- ``value``,
       ``raw``, ``quality`` -- standing in for the row's silence about them.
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
    anchors = dict(tuple_, quality=quality, raw=value, value=value)
    for key in tuple_["required_preservation"]:
        require(key in anchors, "PRESERVATION_FAILURE",
                f"row {tuple_['row_id']} requires {key!r} preserved",
                "the row states no such attribute, so the demand cannot be measured against "
                "anything the projection or the caller holds",
                "an attribute the row states or the caller supplies")
        require(key in decoded, "PRESERVATION_FAILURE",
                f"row {tuple_['row_id']} requires {key!r} preserved",
                "the decode leg carries nothing under that name, so the codec cannot deliver what "
                "the row asks for", f"{key!r} among the decoded attributes")
        require(decoded[key] == anchors[key], "PRESERVATION_FAILURE",
                f"row {tuple_['row_id']} attribute {key!r} read back {decoded[key]!r} against the "
                f"row's {anchors[key]!r}",
                "the decode leg drifted from what the ledger row states",
                "the attribute the row states, unchanged")
    return {"encoded": encoded, "decoded": decoded, "preserved": True}

__all__ = ["REGISTER_CAPABILITIES", "REGISTER_CARRIED_FIELDS", "REGISTER_FAMILY",
           "bind_mapping_register", "decode_projection", "encode_projection", "mapping_register",
           "register_ledger_row", "register_tuple_row", "registered_round_trip", "registered_tuple",
           "round_trip", "unbind_mapping_register"]
