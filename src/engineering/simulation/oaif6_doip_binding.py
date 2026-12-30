# SPDX-License-Identifier: Apache-2.0
"""ZARC DoIP Edition 6 binding seam: the keyed diagnostic legs, resolved against the register.

What this is. The Edition 6 half of the DoIP transport codec: the two keyed legs that put a
register tuple on the wire and take it back off. Every row these functions encode against is
**resolved** at call time from the pinned Edition 6 mapping register through the ledger authority
handed to :func:`bind_ledger_authority` — the tuple the wire carries is looked up in
``catalogue_rows()``, cross-checked against the caller's ledger row, and its mandatory/loss
obligations are enforced by the ledger's own ``assert_no_mandatory_loss``. A tuple the register does
not carry refuses with :data:`UNREGISTERED_REASON` rather than being encoded from an assumed copy.

What this is **not**. This is a ZARC-side synthetic exchange keyed to an Edition 6 row, not DoIP
conformance and not target behaviour: both wire ends are ZARC's own codec
(``src/engineering/simulation/oaif6_doip_transport.py``), the payload-type vocabulary there follows
the interoperability wave brief rather than the ISO 13400-2 normative table, and no independent
implementation has parsed these octets. The register row it resolves carries
``loss: ["routing"]``, which is exactly what a real gateway would have to restore and what nothing
here restores.

Why the authority is bound rather than imported. ``docs/architecture/package-layering.json`` is a
generated register that documents exactly eight ``simulation -> integration`` import statements for
this checkout, and a lane may not republish it; an undeclared statement is a layering finding
("count drift on simulation->integration"), not something to work around silently. So the caller
hands over :mod:`engineering.integration.oaif.edition6_interop_ledger` — the same shape
``oaif6_xcdr_codec.py`` uses — and nothing in this module restates a target, edition, selector,
member, datatype or unit from memory. An unbound seam refuses with ``LEDGER_UNBOUND`` instead of
falling back to a local table: there is no local table to fall back to.
"""
from __future__ import annotations

import struct

from .oaif6_doip_transport import (
    DoipRefusal,
    TYPE_DIAGNOSTIC_MESSAGE,
    _word_value,
    message_diagnostic,
    require,
)

#: The callables a module must expose to act as this seam's Edition 6 register authority.
AUTHORITY_CAPABILITIES = ("load_ledger", "catalogue_rows", "assert_no_mandatory_loss",
                          "resolve_named_type", "InteropRefusal")
#: The fields :func:`edition6_key` demands of a caller-supplied ledger row, unchanged from the
#: block this seam moved out of ``oaif6_doip_transport.py``.
LEDGER_FIELDS = ("id", "target", "edition", "selector", "member", "unit", "datatype")
#: The register columns the keyed leg treats as law, and the one datatype this leg can frame.
REGISTER_COLUMNS = ("member", "unit", "datatype")
KEYED_DATATYPE = "uint16"
#: What travels on the wire versus what stays on the ZARC-side record (DoIP headers have no field
#: for member or unit), so a consumer cannot read the record fields as observed on the wire.
KEYING_SCOPE = "SELECTOR_AND_DATATYPE_ON_WIRE_MEMBER_UNIT_IN_RECORD"
#: The machine token a ledger row cites for "this tuple is not in the register".
UNREGISTERED_REASON = "EDITION6_TUPLE_UNREGISTERED"

_AUTHORITY = None


def bind_ledger_authority(module):
    """Adopt the Edition 6 ledger module as this seam's register authority.

    A stand-in that cannot answer the register's own questions is refused here, at the boundary,
    rather than later being mistaken for an absent tuple.
    """
    for capability in AUTHORITY_CAPABILITIES:
        require(callable(getattr(module, capability, None)), "AUTHORITY_CAPABILITY_ABSENT",
                f"{module!r} exposes no callable {capability!r}: only the real Edition 6 ledger "
                f"authority may back a keyed DoIP leg (required: {list(AUTHORITY_CAPABILITIES)})")
    global _AUTHORITY
    _AUTHORITY = module
    return module


def unbind_ledger_authority():
    """Drop the bound authority; the fixture that must prove the unbound refusal uses this."""
    global _AUTHORITY
    previous, _AUTHORITY = _AUTHORITY, None
    return previous


def ledger_authority():
    """The bound authority, or a refusal that names the missing binding. Never a local fallback."""
    require(_AUTHORITY is not None, "LEDGER_UNBOUND",
            "no Edition 6 ledger authority is bound: call bind_ledger_authority with "
            "engineering.integration.oaif.edition6_interop_ledger so the tuple is resolved against "
            "the pinned register instead of assumed")
    return _AUTHORITY


def register_row(target, edition, selector):
    """The register's own row for exactly this tuple, or the fail-closed refusal naming it.

    The read is here, at one site: ``authority.catalogue_rows()`` is the pinned Edition 6 mapping
    register, and ``selector`` is its own spelling. A tuple the register does not declare never
    reaches the wire from this module, so a register edit that moves a DoIP selector moves this
    leg's behaviour with it instead of leaving a stale copy behind.
    """
    authority = ledger_authority()
    key = (target, edition, selector)
    try:
        rows = authority.catalogue_rows()
    except authority.InteropRefusal as exc:
        raise DoipRefusal("REGISTER_UNREADABLE",
                          f"the pinned Edition 6 catalogue could not be read: {exc}") from exc
    require(type(rows) is dict and bool(rows), "REGISTER_UNREADABLE",
            f"catalogue_rows() returned {type(rows).__name__} of "
            f"{len(rows) if type(rows) is dict else '?'} entries: a non-empty mapping keyed by "
            "(target, edition, selector) is required")
    row = rows.get(key)
    require(row is not None, UNREGISTERED_REASON,
            f"the pinned Edition 6 register declares no mapping row for {key}: the keyed DoIP leg "
            "refuses rather than encoding a tuple the authority does not carry")
    return row


def edition6_key(row):
    """Extract the Edition 6 tuple a caller claims to key to. Shape law only, never authority.

    A dict with the right field names is not a registered tuple: the resolution against the
    register happens in :func:`keyed_binding`, which is what the keyed legs call.
    """
    require(type(row) is dict, "LEDGER_ROW",
            f"row is {type(row).__name__}: expected the ledger row dict")
    key = {}
    for field in LEDGER_FIELDS:
        value = row.get(field)
        require(type(value) is str and value != "", "LEDGER_FIELD",
                f"ledger row field {field!r} is {value!r}: expected a non-empty str")
        key[field] = value
    return key


def register_selector(register):
    """The uint16 the register's own ``selector`` spelling renders to.

    This is the transport's single width law (``_word_value`` -> ``ADDRESS_RANGE``) applied to the
    register's value, so a register selector that is not a decimal uint16 refuses here instead of
    being silently truncated by the packer.
    """
    spelling = register.get("selector")
    require(type(spelling) is str and spelling.isdigit(), "REGISTER_SELECTOR_SHAPE",
            f"register selector {spelling!r}: this keyed leg needs a decimal uint16 spelling")
    return _word_value(int(spelling), "register selector")


def keyed_binding(row):
    """Resolve a claimed row against the register and return ``(key, register_row)``.

    Refusals, in order: the tuple is not in the register (``EDITION6_TUPLE_UNREGISTERED``); the
    register's row does not carry the member/unit/datatype the caller claims
    (``REGISTER_FIELD_DISAGREES``); the register's selector is not frameable by this leg
    (``REGISTER_SELECTOR_SHAPE`` / ``ADDRESS_RANGE``); or the register refuses its own row, in which
    case the authority's own token (``MANDATORY_LOSS``, ``TYPE_UNSUPPORTED``) surfaces unchanged on
    the :class:`~engineering.simulation.oaif6_doip_transport.DoipRefusal` rather than being
    translated into a pass.
    """
    key = edition6_key(row)
    register = register_row(key["target"], key["edition"], key["selector"])
    for column in REGISTER_COLUMNS:
        require(register.get(column) == key[column], "REGISTER_FIELD_DISAGREES",
                f"ledger row {key['id']!r} declares {column} {key[column]!r} but the pinned register "
                f"row for {(key['target'], key['edition'], key['selector'])} declares "
                f"{register.get(column)!r}")
    register_selector(register)
    authority = ledger_authority()
    where = f"{key['target']} {key['edition']} {key['selector']}"
    try:
        authority.assert_no_mandatory_loss(register, where)
        authority.resolve_named_type({}, register["datatype"], where=where)
    except authority.InteropRefusal as exc:
        raise DoipRefusal(str(exc.reason) if getattr(exc, "reason", "") else "REGISTER_OBLIGATION",
                          f"the register refused its own row for {where}: {exc}") from exc
    return key, register


def encode_keyed_diagnostic(row, keying_selector_value, user_data, source, target, **kwargs):
    """Encode the register's selector as the register's datatype inside opaque user data.

    The tuple is resolved by :func:`keyed_binding` before a single byte is written, so the selector
    on the wire is the register's ``selector`` rendered through the register's ``datatype``, not a
    value this module remembers. ``member`` and ``unit`` have no DoIP header field and are carried
    verbatim on the returned key for the decode-side comparison.
    """
    key, register = keyed_binding(row)
    require(register["datatype"] == KEYED_DATATYPE, "KEY_DATATYPE_UNSUPPORTED",
            f"the register row for {(key['target'], key['edition'], key['selector'])} declares "
            f"datatype {register['datatype']!r}: this keyed leg frames {KEYED_DATATYPE} only")
    require(type(keying_selector_value) is int and 0 <= keying_selector_value <= 0xFFFF,
            "KEY_VALUE", f"keying value {keying_selector_value!r}: expected uint16 for datatype "
            f"{key['datatype']!r}")
    require(str(keying_selector_value) == key["selector"], "KEY_SELECTOR",
            f"keying value {keying_selector_value} does not spell register selector {key['selector']!r}")
    framed = struct.pack(">H", keying_selector_value) + user_data
    raw = message_diagnostic(source, target, framed, **kwargs)
    return raw, key


def decode_keyed_diagnostic(row, message):
    """Recover the Edition 6 tuple from a decoded diagnostic message, or refuse fail-closed."""
    key, register = keyed_binding(row)
    require(message["payload_type"] == TYPE_DIAGNOSTIC_MESSAGE, "KEY_PAYLOAD_TYPE",
            f"decoded message is {message['payload_type_name']!r}: the keyed leg is a diagnostic message")
    framed = message["user_data"]
    require(len(framed) >= 2, "KEY_VALUE", "framed user data shorter than the uint16 selector")
    selector_value = struct.unpack(">H", framed[:2])[0]
    recovered = {"selector": str(selector_value), "member": key["member"], "unit": key["unit"],
                 "target": key["target"], "edition": key["edition"],
                 "datatype": register["datatype"], "authority": "EDITION6_REGISTER",
                 "user_data_remainder": framed[2:], "keying_scope": KEYING_SCOPE}
    require(recovered["selector"] == key["selector"], "KEY_SELECTOR",
            f"wire selector {recovered['selector']!r} vs register selector {key['selector']!r}")
    return recovered


def ledger_row(row_id):
    """The committed ledger row with this id, read from the bound authority at call time.

    Provided so a caller cannot hand this seam a row dict it assembled itself without ever
    reading the ledger; the register cross-check in :func:`keyed_binding` still applies.
    """
    authority = ledger_authority()
    try:
        record = authority.load_ledger()
    except authority.InteropRefusal as exc:
        raise DoipRefusal("LEDGER_UNAVAILABLE",
                          f"the interoperability ledger cannot be read: {exc}") from exc
    matches = [row for row in record["rows"] if row.get("id") == row_id]
    require(len(matches) == 1, "LEDGER_ROW_UNRESOLVED",
            f"the ledger carries {len(matches)} rows with id {row_id!r}: exactly one is required")
    return matches[0]
