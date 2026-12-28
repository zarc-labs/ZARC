# SPDX-License-Identifier: Apache-2.0
"""The single place ZARC's timing quantities meet the Edition 6 timing law.

Why this module exists
----------------------
Review lane L2 (section 7) measured that of the 23 numeric nodes OAIF candidate
`154a7585881b06a0e45547a9b7536eec277e62d3` tightens, seven live in the bundle's `timing[]` and
`delivery[]` sections -- and **zero lines of ZARC read those sections**. Meanwhile 24 sites under
`src/engineering/` bound the same quantities to `(1 << 63) - 1`, about 1024x wider than the
contract's new maximum. So the declared budget was schema-validated and inert, and a measured
ZARC quantity was legal at home and inadmissible on arrival, with no assertion anywhere between
the two constant families. This module is that assertion.

What it does
------------
1. **Reads** the `timing[]` and `delivery[]` rows of an admitted :class:`CandidateBundle`, so the
   Edition 6 timing law has a real consumer and a reviewer can point at the code that executes it.
2. **Derives every bound from the vendored schema record** rather than restating a literal, the
   way `authority.schema_carriers()` derives the carrier set from the record. If upstream moves a
   maximum, or deletes one, this module changes or refuses; it cannot silently keep agreeing with
   a stale number. `contract_ceiling()` is the only route to 9007199254740991 in this package.
3. **Asserts every ZARC-produced ``*_ns`` value** against the derived bound *before* it is
   projected into any published structure, and refuses rather than clamping.

The honest exemptions (measured, and asserted in `tests/test_edition6_timing_boundary.py`)
----------------------------------------------------------------------------------------
- `edition6_data_projection.source_stamp()` carries `sequence` and `timestamp_ns` as **decimal
  strings** below 2**63. That is the channel the candidate's own `LANGUAGE.md` prescribes ("use
  decimal strings where the grammar specifies them"), so it is exempt from the JSON safe-integer
  ceiling by design and is not routed through here.
- `platform/chain_budget.py`, `platform/lock_order.py` and `local_exchange/studio_logical_clock.py`
  bound ns to `(1 << 63) - 1` deliberately: they are ZARC-internal interval domains, not Edition 6
  bundle surfaces, and widening or narrowing them would be a different change with its own gate.
  The exemption is enforced in the forward direction: nothing from those modules may be written
  into an Edition 6 timing field without passing `assert_ns` here.
- `integration/oaif/observation.py` already uses `2**53 - 1`, and `edition6_health_stream.py` caps
  `MAX_NS` at `60 * 10**9`, roughly 150x inside the contract maximum. Both are already inside.

Epoch nanoseconds, stated plainly
---------------------------------
The ceiling is a **duration** budget, not a date. 9007199254740991 ns is 9,007,199.3 s = 104.2
days. An epoch-ns reading for 2026-12-28 is about 1.798e18 ns -- roughly 199.66x the ceiling --
so an absolute wall-clock nanosecond instant is refused *always*, not eventually. No ZARC producer
in this repository emits one (measured: every `*_ns` clock source is `monotonic_ns()`,
`process_time_ns()` or a fixture counter), and `epoch_instant()` exists so that if one ever does,
it fails here with the ratio spelled out instead of at a reader.
"""
from __future__ import annotations

from typing import Any

TIMING_SECTION = "timing"
DELIVERY_SECTION = "delivery"
#: The vendored artifact every bound here is read from. A path, not a number: the record decides
#: whether it exists and what it says.
BOUND_SOURCE_ARTIFACT = "edition6/bundle.schema.json"
#: The sections this module exists to read, in the order a report lists them.
BOUNDED_SECTIONS = (TIMING_SECTION, DELIVERY_SECTION)

#: `bundle.schema.json` `$defs/timing` integer fields plus the array member of `stages_ns`.
TIMING_NS_FIELDS = ("uncertainty_ns", "deadline_ns", "freshness_ns", "age_ns")
STAGES_NS_FIELD = "stages_ns"
#: `bundle.schema.json` `$defs/delivery` integer fields.
DELIVERY_INT_FIELDS = ("next", "sequence")

#: Field -> the section that declares it. Derived bounds are looked up through this, never by name.
BOUND_BEARING_FIELDS = {
    **{name: TIMING_SECTION for name in TIMING_NS_FIELDS},
    STAGES_NS_FIELD: TIMING_SECTION,
    **{name: DELIVERY_SECTION for name in DELIVERY_INT_FIELDS},
}

#: Statuses this module may report. Every one is a fact about bytes it actually read.
ROWS_PRESENT = "ROWS_PRESENT"
NO_ROWS = "NO_ROWS_IN_ADMITTED_BUNDLE"
BOUNDS_DERIVED = "DERIVED_FROM_VENDORED_SCHEMA"

_REFUSAL_PREFIX = "edition 6 timing boundary:"


class TimingBoundaryRefusal(ValueError):
    """A ZARC-produced quantity cannot be stated in an Edition 6 timing or delivery field.

    `code` is a stable token. This is a ZARC refusal, never an OAIF conformance verdict.
    """

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


def _bounds_from_schema(schema: Any) -> dict[str, tuple[int, int]]:
    """Walk the declared sections and read each bound off the schema itself.

    Refuses on drift in either direction: a field that lost its `maximum`, a maximum that is not a
    plain integer, a field that gained a bound this module does not name, or a section that is no
    longer an array of objects. A reader must not get a silently looser number than upstream wrote.
    """
    if not isinstance(schema, dict):
        raise TimingBoundaryRefusal(
            "BOUND_SOURCE_UNREADABLE", f"schema is {type(schema).__name__}; expected an object")
    defs = schema.get("$defs")
    if not isinstance(defs, dict):
        raise TimingBoundaryRefusal("BOUND_SOURCE_UNREADABLE", "the schema declares no $defs")
    found: dict[str, tuple[int, int]] = {}
    for section in BOUNDED_SECTIONS:
        node = defs.get(section)
        if not isinstance(node, dict) or node.get("type") != "object":
            raise TimingBoundaryRefusal(
                "BOUND_SOURCE_UNREADABLE",
                f"$defs/{section} is not an object schema; this module reads {section}[]")
        properties = node.get("properties")
        if not isinstance(properties, dict):
            raise TimingBoundaryRefusal("BOUND_SOURCE_UNREADABLE",
                                        f"$defs/{section} declares no properties")
        for field in [name for name, where in BOUND_BEARING_FIELDS.items() if where == section]:
            spec = properties.get(field)
            if not isinstance(spec, dict):
                raise TimingBoundaryRefusal("BOUND_MISSING", f"$defs/{section}/{field} is gone")
            if field == STAGES_NS_FIELD:
                if spec.get("type") != "array" or not isinstance(spec.get("items"), dict):
                    raise TimingBoundaryRefusal(
                        "BOUND_SHAPE_CHANGED", f"{field} is no longer an array of bounded members")
                spec = spec["items"]
            if spec.get("type") != "integer":
                raise TimingBoundaryRefusal(
                    "BOUND_SHAPE_CHANGED", f"{field} is no longer declared type integer")
            ceiling = spec.get("maximum")
            floor = spec.get("minimum", 0)
            if type(ceiling) is not int:
                raise TimingBoundaryRefusal(
                    "BOUND_UNBOUNDED", f"{field} carries no integer maximum;"
                                        " refusing to assume one")
            if type(floor) is not int:
                raise TimingBoundaryRefusal("BOUND_UNBOUNDED",
                                           f"{field} carries a non-integer minimum")
            found[field] = (floor, ceiling)
    return found


def contract_bounds(*, schema: Any = None) -> dict[str, tuple[int, int]]:
    """Field -> (minimum, maximum), read off the vendored Edition 6 bundle schema.

    Goes through the schema-carrier route the authority record declares, so the numbers are
    upstream's bytes and not a copy of them made here. `schema` is an explicit seam for the drift
    tests in `tests/test_edition6_timing_boundary.py`; passing nothing reads the pinned corpus.
    """
    if schema is None:
        from engineering.integration.oaif import authority

        schema = authority.schema_carrier(BOUND_SOURCE_ARTIFACT)
    bounds = _bounds_from_schema(schema)
    if len(bounds) != len(BOUND_BEARING_FIELDS):
        raise TimingBoundaryRefusal(
            "BOUND_INCOMPLETE", f"derived {len(bounds)} of {len(BOUND_BEARING_FIELDS)} bounds")
    return bounds


def contract_ceiling(*, schema: Any = None) -> int:
    """The single maximum every bounded field shares. Derived, never restated.

    Refuses if the corpus ever gives the fields different maxima: that would mean this module's
    "one ceiling" premise is false and a caller must start asking per field.
    """
    maxima = {maximum for _, maximum in contract_bounds(schema=schema).values()}
    if len(maxima) != 1:
        raise TimingBoundaryRefusal("BOUND_DIVERGENT",
                                    f"the bounded fields no longer share one maximum: {sorted(maxima)}")
    return maxima.pop()


def bound_for(field: str, *, bounds: dict[str, tuple[int, int]] | None = None) -> tuple[int, int]:
    """(minimum, maximum) for one named field, derived from the record."""
    table = bounds if bounds is not None else contract_bounds()
    if field not in table:
        raise TimingBoundaryRefusal("BOUND_UNKNOWN_FIELD",
                                    f"{field!r} is not a field this boundary guards: "
                                    f"{sorted(table)}")
    return table[field]


def assert_ns(field: str, value: Any, *,
              bounds: dict[str, tuple[int, int]] | None = None,
              label: str = "") -> int:
    """Guard one ZARC-produced quantity before it is projected into an Edition 6 field.

    This is the assertion the mandate asks for: `0 <= v <= 9007199254740991`, with the lower bound
    read per field from the schema (upstream says `minimum: 1` for `deadline_ns` and
    `freshness_ns`), so it is never looser than the contract and never a second literal.
    """
    floor, ceiling = bound_for(field, bounds=bounds)
    tag = f" ({label})" if label else ""
    if type(value) is not int or isinstance(value, bool):
        raise TimingBoundaryRefusal(
            "TIMING_NOT_INTEGER",
            f"{_REFUSAL_PREFIX} {field}{tag} is {type(value).__name__}; expected an exact integer")
    if value < floor:
        raise TimingBoundaryRefusal(
            "TIMING_BELOW_MINIMUM",
            f"{_REFUSAL_PREFIX} {field}{tag} = {value} is below the declared minimum {floor}")
    if value > ceiling:
        raise TimingBoundaryRefusal("TIMING_ABOVE_MAXIMUM", _overrange(field, value, ceiling, tag))
    return value


def _overrange(field: str, value: int, ceiling: int, tag: str) -> str:
    detail = (f"{_REFUSAL_PREFIX} {field}{tag} = {value} exceeds the Edition 6 maximum {ceiling}"
              f" ({ceiling / 1_000_000_000:.1f} s = {ceiling / 86_400_000_000_000_000:.1f} days)")
    ratio = value / ceiling
    if field.endswith("_ns") and ratio >= 100:
        # Two orders of magnitude past a 104-day budget is not a long interval, it is a date.
        detail += (f"; at {ratio:.2f}x the ceiling this is epoch-nanosecond shaped (an epoch"
                   f" instant for 2026-12-28 is about 1.798e18 ns). These fields carry durations"
                   f" and relative ages only; route an instant through a decimal-string channel")
    return detail


def assert_row(row: Any, *, where: str = "", bounds: dict[str, tuple[int, int]] | None = None,
               ) -> dict[str, Any]:
    """Guard a whole timing-shaped declaration: the four scalar ns fields and every `stages_ns` item.

    Returns a copy. `row` is never mutated, and an absent `stages_ns` is an absent array, not an
    empty one -- this module does not complete a declaration it was handed.
    """
    table = bounds if bounds is not None else contract_bounds()
    if not isinstance(row, dict):
        raise TimingBoundaryRefusal("TIMING_ROW_SHAPE",
                                    f"{where or 'row'} is {type(row).__name__}; expected an object")
    checked: dict[str, Any] = {}
    for field in TIMING_NS_FIELDS:
        if field in row:
            checked[field] = assert_ns(field, row[field], bounds=table, label=where)
    if STAGES_NS_FIELD in row:
        stages = row[STAGES_NS_FIELD]
        if type(stages) is not list:
            raise TimingBoundaryRefusal(
                "TIMING_ROW_SHAPE", f"{where or 'row'}/{STAGES_NS_FIELD} is"
                                    f" {type(stages).__name__}; expected an array")
        checked[STAGES_NS_FIELD] = [
            assert_ns(STAGES_NS_FIELD, item, bounds=table,
                      label=f"{where or 'row'}/{STAGES_NS_FIELD}[{index}]")
            for index, item in enumerate(stages)]
    for field in DELIVERY_INT_FIELDS:
        if field in row:
            checked[field] = assert_ns(field, row[field], bounds=table, label=where)
    return checked


def epoch_instant(value: Any, *, label: str = "epoch instant") -> int:
    """Refuse to name an epoch-scale nanosecond value as an Edition 6 duration.

    Kept separate from `assert_ns` so a caller can state the *reason* a value is wrong: it is not
    too big for a duration by accident, it is a different kind of quantity.
    """
    ceiling = contract_ceiling()
    if type(value) is int and not isinstance(value, bool) and value > ceiling:
        raise TimingBoundaryRefusal(
            "EPOCH_INSTANT_NOT_A_DURATION",
            _overrange(label, value, ceiling, ""))
    return value


def _rows(bundle: Any, section: str) -> list[dict[str, Any]]:
    document = bundle.document()
    rows = document.get(section, [])
    if type(rows) is not list:
        raise TimingBoundaryRefusal("SECTION_SHAPE",
                                    f"admitted bundle /{section} is {type(rows).__name__}; expected an array")
    return rows


def declared(bundle: Any, *, bounds: dict[str, tuple[int, int]] | None = None,
             ) -> dict[str, Any]:
    """Read and re-assert the bounded sections of an admitted ``CandidateBundle``.

    Returns a report, never a verdict about conformance: `rows` counts what the bundle actually
    declares, `checked` counts what passed this boundary, and a bundle that declares no timing or
    delivery rows says so with `NO_ROWS_IN_ADMITTED_BUNDLE` instead of an empty pass.
    """
    table = bounds if bounds is not None else contract_bounds()
    per_section: dict[str, Any] = {}
    for section in BOUNDED_SECTIONS:
        rows = _rows(bundle, section)
        checked = [assert_row(row, where=f"{section}/{index}", bounds=table)
                   for index, row in enumerate(rows)]
        per_section[section] = {
            "rows": len(rows),
            "status": ROWS_PRESENT if rows else NO_ROWS,
            "checked": len(checked),
        }
    return {"schema": "zarc.oaif6-timing-boundary/1",
            "bounds_source": BOUNDS_DERIVED,
            "ceiling": contract_ceiling(),
            "bundle_digest": getattr(bundle, "bundle_digest", None),
            "sections": per_section}


def project_row(bundle: Any, row: Any, *, where: str = "zarc-produced") -> dict[str, Any]:
    """The one gate between a ZARC-computed timing quantity and a published structure.

    Callers hand over the row they intend to publish; this returns the same values only after each
    one has passed the derived per-field bound, and re-checks that the admitted bundle really is
    the one the caller is projecting against, so a row cannot be attributed to a different digest.
    """
    bundle_digest = getattr(bundle, "bundle_digest", None)
    if not isinstance(bundle_digest, str) or not bundle_digest.startswith("sha256:"):
        raise TimingBoundaryRefusal("BUNDLE_NOT_ADMITTED",
                                    "the bundle carries no admitted digest to project against")
    checked = assert_row(row, where=where)
    return {"schema": "zarc.oaif6-timing-boundary/1", "row": checked,
            "bundle_digest": bundle_digest, "bounds_source": BOUNDS_DERIVED,
            "acceptance": "NOT RUN"}


__all__ = [
    "TIMING_SECTION", "DELIVERY_SECTION", "BOUNDED_SECTIONS", "TIMING_NS_FIELDS",
    "STAGES_NS_FIELD", "DELIVERY_INT_FIELDS", "BOUND_BEARING_FIELDS",
    "ROWS_PRESENT", "NO_ROWS", "BOUNDS_DERIVED",
    "TimingBoundaryRefusal", "contract_bounds", "contract_ceiling", "bound_for",
    "assert_ns", "assert_row", "declared", "epoch_instant", "project_row",
]
