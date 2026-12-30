# SPDX-License-Identifier: Apache-2.0
"""The Edition 6 register seam shared by the AMQP and FMI families.

Why this file exists. ``oaif6_amqp_frames``/``oaif6_amqp_session`` speak AMQP 0-9-1 and
``oaif6_fmi_description`` reads and writes FMI 2.0 model descriptions, and both families can bind a
projection to an Edition 6 tuple -- but until now neither *resolved* that tuple anywhere. The row was
handed in by the caller, and the caller was a test that read it out of ``load_ledger()`` itself. The
law that should have come from the pinned Edition 6 catalogue came from hand-copied module constants
instead: ``REQUIRED_ROW_LOSS = ("delivery",)`` and ``REQUIRED_ROW_PRESERVATION = ("meaning",)`` in
``oaif6_amqp_session.py`` restated, from memory, what
``src/engineering/integration/oaif/contract/edition6/mappings.json`` declares as ``loss`` and
``mandatory`` for ``(AMQP, 1.0, vehicle/speed)``. That is why both targets sit at DECLARATION in the
interoperability ledger: their entrypoints never consult the register the rest of the repository treats
as authority, so the interoperability claim was not anchored to the catalogue it claims to implement.

What this seam does. It is the one place in ``engineering.simulation`` that reads the Edition 6 mapping
register, and it reads it at call time: :func:`catalogue_rows` is the register's own keyed table,
:func:`register_row` resolves one ``(target, edition, selector)`` tuple through it and refuses
``MAPPING_ROW_ABSENT`` when the register holds no row, and :func:`admission` reports what the ledger will
admit for that tuple in the ledger's own words. The two families keep their wire and document law to
themselves -- this module imports neither of them, so there is no cycle and no family-specific byte
computation here.

How it reaches the authority without moving a pinned layering edge. The ledger lives in
``engineering.integration.oaif``, and ``docs/architecture/package-layering.json`` is a generated register
that documents exactly eight ``simulation -> integration`` import statements; a lane may not republish
it, and an undeclared edge is a layering finding rather than something to work around silently. So the
authority is *bound*, not imported -- the same shape ``oaif6_xcdr_codec.bind_ledger_authority`` uses.
A caller hands over the real module and :func:`bind_ledger_authority` refuses a stand-in that cannot
answer the register's questions; until a binding exists, every read here fails closed with
``LEDGER_SEAM_UNBOUND`` naming the module a caller has to supply. Nothing in this file approximates a
row from a local table, so an unbound seam is louder than a wrong row.

What a pass here does not establish. This seam reads metadata. It contacts no AMQP server, no broker,
no FMI toolchain and no co-simulation host: :data:`NOT_RUN` is carried in every binding it returns, and
:func:`admission` returns the ledger's own refusal rather than a tier. LANGUAGE.md:46 states that mapping
acceptance confers no native protocol support, and README.md:19 that serialization and transport need
separate evidence; neither statement is discharged by anything in this module.
"""
from __future__ import annotations

from typing import Any

#: The callables a module must expose to act as this seam's Edition 6 authority. Checked at binding
#: time so a stand-in that cannot answer the register's questions never becomes the source of a row.
CAPABILITIES = ("catalogue_rows", "bundle_mapping_rows", "load_ledger", "require_admitted",
                "assert_no_mandatory_loss", "conversion_factor", "InteropRefusal")

#: The member kinds each family can bind, per the register's own ``member`` field. A family whose
#: resolved row names anything else refuses rather than reinterpreting the catalogue.
FAMILY_MEMBERS = {"AMQP": ("event", "queue"), "FMI": ("property",)}

#: Carried in every binding: the register was read, no target was contacted.
NOT_RUN = "NOT_RUN_REGISTER_READ_NO_PEER"

#: The fields a ledger or catalogue row must state before a family may key a leg to it. The seam holds
#: it because the seam is what resolves the tuple: ``direction`` is included so a row that omits it
#: arrives as a typed ``ROW_FIELD_MISSING`` refusal rather than a bare ``KeyError`` escaping through the
#: ledger's own dict.
ROW_FIELDS = ("id", "target", "edition", "selector", "member", "datatype", "unit", "meaning",
              "direction")

#: The fields the register and the committed ledger must state identically before either is trusted.
SHARED_FIELDS = ("target", "edition", "selector", "member", "datatype", "unit", "meaning")

_LEDGER: Any = None


class SeamRefusal(ValueError):
    """Every rejection this seam makes, carrying a machine-readable reason token."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        super().__init__(f"{reason}: {detail}")


def require(condition: bool, reason: str, detail: str) -> None:
    """Refuse with a named reason, never with a bare KeyError, TypeError or a silent default."""
    if not condition:
        raise SeamRefusal(reason, detail)


# --------------------------------------------------------------------------- the bound authority
def bind_ledger_authority(module):
    """Adopt the Edition 6 ledger module as this seam's register authority.

    The binding, not a static import, is how ``engineering.simulation`` reaches
    ``engineering.integration.oaif.edition6_interop_ledger``; see the module docstring. The caller
    hands over the real module, so every row, obligation and unit decision below still comes from the
    register rather than from a copy this package keeps.
    """
    for name in CAPABILITIES:
        require(callable(getattr(module, name, None)), "AUTHORITY_CAPABILITY_ABSENT",
                f"{module!r} exposes no callable {name!r}: a stand-in that cannot answer the "
                f"register's questions may not be bound (required: {list(CAPABILITIES)})")
    global _LEDGER
    _LEDGER = module
    return module


def unbind_ledger_authority():
    """Drop the bound authority; the fixture that must prove the unbound refusal uses this."""
    global _LEDGER
    previous, _LEDGER = _LEDGER, None
    return previous


def ledger_authority():
    """The bound register authority, or a refusal that names the missing binding."""
    require(_LEDGER is not None, "LEDGER_SEAM_UNBOUND",
            "no Edition 6 ledger authority is bound: call bind_ledger_authority with "
            "engineering.integration.oaif.edition6_interop_ledger rather than letting this seam read a "
            "row from an assumed source")
    return _LEDGER


def authority_state() -> dict[str, Any]:
    """Provenance for the register this seam reads, taken from the bound module at call time."""
    ledger = ledger_authority()
    return {"schema": "zarc.oaif6-binding-seam/1", "authority": getattr(ledger, "__name__", repr(ledger)),
            "corpus": getattr(ledger, "CATALOGUE", "edition6/mappings.json"),
            "ledger_path": getattr(ledger, "LEDGER_RELPATH", "unread"),
            "capabilities": list(CAPABILITIES), "read_at_call": True,
            "native_protocol_support": "NOT_CONFERRED", "acceptance": NOT_RUN}


# --------------------------------------------------------------------------- the register read
def catalogue_rows() -> dict[tuple[str, str, str], dict[str, Any]]:
    """The pinned Edition 6 mapping register, keyed by ``(target, edition, selector)``.

    The ledger's own ``InteropRefusal`` (a duplicate tuple, or a catalogue that disagrees with its own
    bundle schema) is surfaced as a :class:`SeamRefusal` carrying the ledger's token, so a caller learns
    which authority failed instead of receiving an empty table it might mistake for "not registered".
    """
    ledger = ledger_authority()
    try:
        return ledger.catalogue_rows()
    except ledger.InteropRefusal as exc:
        raise SeamRefusal("REGISTER_UNREADABLE",
                          f"the pinned Edition 6 register could not be read: {exc}") from exc


def bundle_rows(relpath: str) -> dict[tuple[str, str, str], dict[str, Any]]:
    """Mapping rows of any other pinned Edition 6 bundle, keyed identically to the catalogue."""
    ledger = ledger_authority()
    try:
        return ledger.bundle_mapping_rows(relpath)
    except ledger.InteropRefusal as exc:
        raise SeamRefusal("BUNDLE_UNREADABLE",
                          f"the pinned Edition 6 bundle {relpath!r} could not be read: {exc}") from exc


def ledger_rows(target: str, edition: str, selector: str) -> list[dict[str, Any]]:
    """The committed interoperability rows that state this exact tuple, in ledger order."""
    ledger = ledger_authority()
    try:
        record = ledger.load_ledger()
    except ledger.InteropRefusal as exc:
        raise SeamRefusal("LEDGER_UNAVAILABLE",
                          f"the interoperability ledger cannot be read: {exc}") from exc
    return [row for row in record["rows"]
            if (row.get("target"), row.get("edition"), row.get("selector")) == (target, edition, selector)]


def catalogue_row_for(target: str, edition: str, selector: str) -> dict[str, Any]:
    """The register's row for one tuple, or a fail-closed refusal naming the tuple and the corpus.

    This is the predicate the two families were missing: a tuple the Edition 6 catalogue does not
    declare has no binding here, and the refusal says so by name rather than falling back to whatever
    copy the module happens to carry.
    """
    for name, value in (("target", target), ("edition", edition), ("selector", selector)):
        require(isinstance(value, str) and bool(value), "TUPLE_UNSPELLABLE",
                f"{name} {value!r}: the register is keyed by three non-empty strings, so a tuple that "
                "cannot be named cannot be looked up")
    key = (target, edition, selector)
    authority = catalogue_rows().get(key)
    if authority is None:
        raise SeamRefusal(
            "MAPPING_ROW_ABSENT",
            f"the pinned Edition 6 register ({getattr(_LEDGER, 'CATALOGUE', 'edition6/mappings.json')}) "
            f"declares no mapping row for {key}: LANGUAGE.md:46 makes that triple the key, and this seam "
            "resolves a tuple through the register or refuses -- it will not bind a projection to a tuple "
            "it cannot read")
    return authority


def admission(target: str, edition: str, selector: str, direction: str = "out") -> dict[str, Any]:
    """What the ledger itself admits for this tuple, in the ledger's own tokens.

    Recorded rather than assumed: an unregistered or unadmitted tuple still resolves to its register row
    (so the refusal can be checked), while the admission half says plainly that no projection is admitted
    at a tier, which is the state both targets are in until the ledger gains a scoped row for them.
    """
    ledger = ledger_authority()
    try:
        row = ledger.require_admitted(target, edition, selector, direction)
    except ledger.InteropRefusal as exc:
        return {"admitted": False, "reason": exc.reason, "direction": direction, "row_id": None,
                "evidence_tier": None, "detail": str(exc), "native_protocol_support": "NOT_CONFERRED"}
    return {"admitted": True, "reason": None, "direction": direction, "row_id": row["id"],
            "evidence_tier": row["evidence_tier"], "detail": f"admitted as {row['id']}",
            "native_protocol_support": "NOT_CONFERRED"}


def conversion_factor(from_unit: str, to_unit: str):
    """The authority's own unit conversion, so no unit rule is restated in ``engineering.simulation``."""
    ledger = ledger_authority()
    try:
        return ledger.conversion_factor(from_unit, to_unit)
    except ledger.InteropRefusal as exc:
        raise SeamRefusal("UNIT_CONVERSION_REFUSED",
                          f"the register's conversion authority refuses {from_unit!r} to {to_unit!r}: "
                          f"{exc}") from exc


def row_drift_from_register(row, other) -> tuple[str, ...]:
    """Names in :data:`SHARED_FIELDS` on which the two rows disagree; empty means they agree.

    A caller that keeps its own copy of a register row may pass it here instead of hand-listing the
    fields, so the identity of a tuple stays one table's business rather than two files' prose.
    """
    return tuple(name for name in SHARED_FIELDS if row.get(name) != other.get(name))


def assert_row_agrees_with_register(row, other, refuse,
                                   reason: str = "ROW_DISAGREES_WITH_CATALOGUE") -> None:
    """Refuse through the caller's own ``refuse(condition, reason, detail)`` when the copies drift.

    ``refuse`` is the calling module's guard, so the refusal keeps the caller's exception type and the
    token its tests and callers already know; this seam only owns the comparison.
    """
    drift = row_drift_from_register(row, other)
    refuse(not drift, reason,
           f"row fields {'/'.join(drift)} differ from the register copy for "
           f"{row.get('target')} {row.get('edition')} {row.get('selector')}: the codec may not restate"
           " what the authority says")


def obligations(row) -> dict[str, Any]:
    """The loss and obligation sets a row states, read from whichever spelling of them it uses.

    The pinned Edition 6 catalogue calls them ``loss`` and ``mandatory``; the interoperability ledger
    row calls them ``permitted_loss`` and ``required_preservation``. Both name the register's obligation
    law, so a caller may hand over either. A row stating neither pair refuses
    ``OBLIGATION_FIELDS_ABSENT`` rather than being read as a row that loses nothing.
    """
    loss = row.get("loss", row.get("permitted_loss"))
    mandatory = row.get("mandatory", row.get("required_preservation"))
    require(loss is not None and mandatory is not None, "OBLIGATION_FIELDS_ABSENT",
            f"row {row.get('id')!r} states neither loss/mandatory nor permitted_loss/"
            f"required_preservation: an obligation set this seam cannot read is not an empty one")
    return {"loss": tuple(loss), "mandatory": set(mandatory)}


# --------------------------------------------------------------------------- unit law
def conversion_probe_units(unit: str) -> tuple[str, ...]:
    """Every other unit this build's authority knows the name of, read rather than copied.

    Built from the register's own declared row units plus the endpoints of the authority's
    ``PERMITTED_CONVERSIONS`` table. The AMQP codec used to probe a hand-copied pair of unit strings;
    reading the vocabulary means a register that names a new unit extends the law automatically.
    """
    ledger = ledger_authority()
    known = {row.get("unit") for row in catalogue_rows().values()}
    known |= {endpoint for pair in getattr(ledger, "PERMITTED_CONVERSIONS", {}) for endpoint in pair}
    return tuple(sorted(name for name in known if name and name != unit))


def unscaled_unit_factor(unit, factor_for, refuse):
    """Apply the register's "no conversion is admissible" law through the caller's unit authority.

    Returns the row's self-conversion factor, or ``None`` when the caller supplied no authority. A
    binding that carries a projected value unscaled is only honest when the unit cannot move: the
    authority must map ``unit`` onto itself at exactly 1 and refuse every other unit it knows, which
    is what the register's ``unit_convention`` field says and this call checks. ``refuse`` is the
    caller's guard, so every refusal keeps the caller's exception type and token; that guard must raise.
    """
    if factor_for is None:
        return None
    refuse(callable(factor_for), "ARG_TYPE", "factor_for must be a callable unit-conversion authority")
    try:
        factor = factor_for(unit, unit)
    except ValueError as error:
        refuse(False, "UNIT_CONVERSION_REFUSED",
               f"the caller's conversion authority refuses even {unit!r} to {unit!r}: {error}")
        return None  # unreachable: a guard that reports a refusal raises
    refuse(str(factor) == "1", "UNIT_CONVERSION_REFUSED",
           f"unit {unit!r} to itself yields {factor}: a self-conversion must be exactly 1, or the row"
           " is describing a scaling step this framing does not carry")
    for other in conversion_probe_units(unit):
        try:
            foreign = factor_for(unit, other)
        except ValueError:
            foreign = None
        refuse(foreign is None, "UNIT_CONVERSION_REFUSED",
               f"unit {unit!r} converts to {other!r} at {foreign}: the register's unit convention says"
               " no conversion is admissible from it, so a projected value must pass through unscaled")
    return factor


# --------------------------------------------------------------------------- family resolution
def register_row(target: str, edition: str, selector: str, *, family: str,
                 direction: str = "out") -> dict[str, Any]:
    """Resolve one tuple through the register and return the row the named family may bind to.

    The returned row's semantic fields -- ``member``, ``datatype``, ``unit``, ``meaning`` and the
    obligation sets -- are the register's own, copied from the read row and checked against the
    committed ledger row for the same tuple. Disagreement between the two refuses
    ``ROW_DISAGREES_WITH_REGISTER`` rather than picking whichever copy was read first, which is the
    failure the hand-copied constants used to hide.
    """
    admitted_kinds = FAMILY_MEMBERS.get(family)
    require(admitted_kinds is not None, "FAMILY_UNSUPPORTED",
            f"{family!r} is not a family this seam resolves: {sorted(FAMILY_MEMBERS)}")
    require(direction == "out", "DIRECTION_UNSUPPORTED",
            f"{family} {target} {edition} {selector} direction {direction!r}: this seam resolves the "
            "outbound leg only, and LANGUAGE.md:46 admits a reverse lookup for no other shape")
    authority = catalogue_row_for(target, edition, selector)
    ledger = ledger_authority()
    ledger.assert_no_mandatory_loss(authority, f"{target} {edition} {selector}")
    members = ledger_rows(target, edition, selector)
    catalogue_rows_in_ledger = [row for row in members if row.get("kind") == "catalogue"]
    require(len(catalogue_rows_in_ledger) == 1, "LEDGER_ROW_ABSENT",
            f"the interoperability ledger carries {len(catalogue_rows_in_ledger)} catalogue rows for "
            f"{(target, edition, selector)}: exactly one is required before a family may bind to it")
    declared = catalogue_rows_in_ledger[0]
    drift = row_drift_from_register(authority, declared)
    require(not drift, "ROW_DISAGREES_WITH_REGISTER",
            f"the ledger row {declared.get('id')!r} and the pinned register disagree on {list(drift)}: a "
            "binding keyed to two copies of one tuple is keyed to nothing")
    require(sorted(declared.get("permitted_loss", [])) == sorted(authority["loss"]),
            "ROW_LOSS_DRIFTS_FROM_REGISTER",
            f"row {declared['id']} permits loss {declared.get('permitted_loss')} but the register "
            f"declares {authority['loss']} for {(target, edition, selector)}")
    require(sorted(declared.get("required_preservation", [])) == sorted(authority["mandatory"]),
            "ROW_PRESERVATION_DRIFTS_FROM_REGISTER",
            f"row {declared['id']} preserves {declared.get('required_preservation')} but the register "
            f"makes {authority['mandatory']} mandatory for {(target, edition, selector)}")
    member = authority["member"]
    require(member in admitted_kinds, "MEMBER_UNSUPPORTED",
            f"the register declares member {member!r} for {(target, edition, selector)}, which "
            f"{family} cannot bind: this family accepts {list(admitted_kinds)}")
    row = dict(authority)
    row.update({"id": declared["id"], "direction": declared["direction"],
                "permitted_loss": list(authority["loss"]),
                "required_preservation": list(authority["mandatory"]),
                "unit_convention": declared.get("unit_convention", ""),
                "scope_limitation": declared.get("scope_limitation", ""),
                "binding_surface": declared.get("binding_surface"),
                "evidence_tier": declared.get("evidence_tier"), "kind": declared["kind"]})
    return {"schema": "zarc.oaif6-tuple-binding/1", "family": family,
            "tuple": [target, edition, selector], "row": row, "authority_row": dict(authority),
            "unit_authority": ledger.conversion_factor,
            "declared_loss": list(authority["loss"]), "mandatory": list(authority["mandatory"]),
            "admission": admission(target, edition, selector, direction), "authority": authority_state(),
            "native_protocol_support": "NOT_CONFERRED", "acceptance": NOT_RUN,
            "scope": "REGISTER_ROW_RESOLUTION_ONLY_NO_TARGET_CONTACTED"}


def amqp_row_for(target: str, edition: str, selector: str, *, direction: str = "out") -> dict[str, Any]:
    """The Edition 6 row behind an AMQP tuple, resolved through the register or refused.

    ``bind_edition6_row`` turns this into frame-layer law; nothing in the AMQP modules restates the
    tuple's obligations, which is what ``REQUIRED_ROW_LOSS`` used to do from memory.
    """
    binding = register_row(target, edition, selector, family="AMQP", direction=direction)
    row = binding["row"]
    require(row["selector"], "SELECTOR_UNRESOLVED",
            f"register row for {(target, edition, selector)} names no selector to address: an AMQP "
            "exchange, queue and routing key are all derived from it")
    return binding


def fmi_row_for(target: str, edition: str, selector: str, *, direction: str = "out") -> dict[str, Any]:
    """The Edition 6 row behind an FMI tuple, resolved through the register or refused.

    The register's ``member`` field is what decides that an FMI leg may bind at all: a tuple whose
    member is not a property has no ScalarVariable spelling, and refusing here keeps that decision in
    the authority rather than in a local constant.
    """
    binding = register_row(target, edition, selector, family="FMI", direction=direction)
    authority = binding["authority_row"]
    require(bool(authority["loss"]), "OBLIGATION_UNDECLARED",
            f"the register declares no loss for {(target, edition, selector)}, yet an FMI co-simulation "
            "step is precisely a clock contract; a loss-free tuple would make this projection a claim "
            "about time it has no authority for")
    return binding


__all__ = ["CAPABILITIES", "FAMILY_MEMBERS", "NOT_RUN", "ROW_FIELDS", "SHARED_FIELDS", "SeamRefusal",
           "admission", "amqp_row_for", "assert_row_agrees_with_register", "authority_state",
           "bind_ledger_authority", "bundle_rows", "catalogue_row_for", "catalogue_rows",
           "conversion_factor", "conversion_probe_units", "fmi_row_for", "ledger_authority",
           "obligations",
           "ledger_rows", "register_row", "require", "row_drift_from_register", "unbind_ledger_authority",
           "unscaled_unit_factor"]
