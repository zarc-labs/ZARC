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
#: The report shape `assert_clock` / `apply_timing_law` emit. A new schema id, so a downstream reader
#: that pins the existing `zarc.oaif6-timing-boundary/1` shape cannot mistake a per-field range report
#: for a timing-law report or the other way round.
LAW_SCHEMA = "zarc.oaif6-timing-law/1"
#: The per-row shape `assert_clock` returns, kept distinct from the report above so a reader that
#: pins one cannot silently accept the other.
LAW_ROW_SCHEMA = "zarc.oaif6-timing-law-row/1"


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


#: The arithmetic the pinned edition actually specifies, transcribed rather than inferred.
#: Two independent upstream sources agree on it, and both are pinned by revision in
#: `edition6_candidate.py` (`SPECIFICATION` / `VERIFIER`), so this table is a reading of a record
#: and not a restatement of what ZARC does:
#:
#:   OAIF `154a75858`:edition6/README.md, admission rule 4 -- "For a single declared clock, sum
#:     nonempty stage budgets plus uncertainty and reject totals above the deadline. Reject age plus
#:     uncertainty above freshness. All values use nanoseconds. Equality passes."
#:   OAIF-verification `e3abfa19`:edition6/check.py:85-86 --
#:     `require(r["stages_ns"] and sum(r["stages_ns"]) + r["uncertainty_ns"] <= r["deadline_ns"], "DEADLINE")`
#:     `require(r["age_ns"] + r["uncertainty_ns"] <= r["freshness_ns"], "STALE")`
#:
#: Before this function, ZARC read each `timing[]` field's *range* and nothing read their
#: relationship: a bundle whose stages summed to ten times its deadline passed every existing gate.
def assert_clock(row: Any, *, bounds: dict[str, tuple[int, int]] | None = None,
                 label: str = "") -> dict[str, Any]:
    """Apply the Edition 6 timing law to one complete declared row, keeping every term separate.

    Returns the stage total and the two totals *beside* the operands, never in place of them: a
    reader must be able to see that 70 ms of stages plus 1 ms of uncertainty met a 100 ms deadline,
    not receive `71000000` and be asked to trust that it was compared to something. A row that is
    missing any operand is refused rather than completed -- an absent deadline is not an infinite
    one, and an empty `stages_ns` is the upstream `DEADLINE` refusal, not a trivial pass.
    """
    table = bounds if bounds is not None else contract_bounds()
    tag = label or "timing row"
    if not isinstance(row, dict):
        raise TimingBoundaryRefusal("TIMING_ROW_SHAPE",
                                    f"{_REFUSAL_PREFIX} {tag} is {type(row).__name__};"
                                    " expected an object of declared quantities")
    absent = [name for name in TIMING_NS_FIELDS if name not in row]
    if STAGES_NS_FIELD not in row:
        absent.append(STAGES_NS_FIELD)
    if absent:
        raise TimingBoundaryRefusal(
            "TIMING_LAW_INCOMPLETE",
            f"{_REFUSAL_PREFIX} {tag} declares no {', '.join(absent)};"
            " the timing law compares declared quantities, it does not supply them")
    checked = {name: assert_ns(name, row[name], bounds=table, label=tag)
               for name in TIMING_NS_FIELDS}
    stages = row[STAGES_NS_FIELD]
    if type(stages) is not list or not stages:
        raise TimingBoundaryRefusal(
            "TIMING_STAGE_EMPTY",
            f"{_REFUSAL_PREFIX} {tag}/{STAGES_NS_FIELD} is"
            f" {'an empty array' if type(stages) is list else type(stages).__name__};"
            " the pinned verifier refuses an empty stage inventory, so it is refused here")
    terms = [assert_ns(STAGES_NS_FIELD, item, bounds=table,
                       label=f"{tag}/{STAGES_NS_FIELD}[{i}]") for i, item in enumerate(stages)]
    stage_total = sum(terms)
    deadline_total = stage_total + checked["uncertainty_ns"]
    freshness_total = checked["age_ns"] + checked["uncertainty_ns"]
    if deadline_total > checked["deadline_ns"]:
        raise TimingBoundaryRefusal(
            "TIMING_DEADLINE",
            f"{_REFUSAL_PREFIX} {tag}: {len(terms)} stages total {stage_total} ns plus"
            f" uncertainty {checked['uncertainty_ns']} ns is {deadline_total} ns against a declared"
            f" deadline of {checked['deadline_ns']} ns; equality passes, this does not")
    if freshness_total > checked["freshness_ns"]:
        raise TimingBoundaryRefusal(
            "TIMING_STALE",
            f"{_REFUSAL_PREFIX} {tag}: age {checked['age_ns']} ns plus uncertainty"
            f" {checked['uncertainty_ns']} ns is {freshness_total} ns against a declared freshness"
            f" of {checked['freshness_ns']} ns; equality passes, this does not")
    return {"schema": LAW_ROW_SCHEMA, "row": tag, "clock": row.get("clock"),
            "member": row.get("member"), "stage_terms_ns": terms, "stage_total_ns": stage_total,
            "uncertainty_ns": checked["uncertainty_ns"], "deadline_total_ns": deadline_total,
            "deadline_ns": checked["deadline_ns"], "age_ns": checked["age_ns"],
            "freshness_total_ns": freshness_total, "freshness_ns": checked["freshness_ns"],
            "on_miss": row.get("on_miss"), "verdict": "WITHIN",
            "totals_merged_into_operands": False,
            "comparison_basis": "SINGLE_DECLARED_CLOCK", "acceptance": "NOT RUN"}


#: `edition6/profile.json#/OA-31` at the pinned specification revision, verbatim:
#: `{"source_ns": 100, "offset_ns": 10, "target_ns": 112, "uncertainty_ns": 3, "limit_ns": 5}`.
#: With the pinned verifier's arithmetic
#: (`OAIF-verification e3abfa19`:edition6/integrated.py:222,
#: `abs(source_ns + offset_ns - target_ns) + uncertainty_ns <= limit_ns`) that fixture lands on
#: |100+10-112| + 3 = 5 = limit_ns -- an exact-equality pass. It is the only cross-clock evidence the
#: edition supplies, so it is also the only cross-clock arithmetic ZARC may claim to have compared
#: against. `synchronize` is checked against these numbers by an authored case; it does not define
#: them.
OA31_FIXTURE = {"source_ns": 100, "offset_ns": 10, "target_ns": 112,
                "uncertainty_ns": 3, "limit_ns": 5}
#: `edition6/work.json` at the same revision records for OA-31: `status:
#: "profile-implemented"`, `externalEvidence: "unassessed"`, `remaining: "Cross-clock calibration"`,
#: `bench: []`. That is why an alignment between two *ZARC runtime* clocks is reported as a
#: limitation below rather than computed: the edition implements the rule, not the calibration.
OA31_REMAINING = "Cross-clock calibration"


def synchronize(source_ns: int, offset_ns: int, target_ns: int, uncertainty_ns: int,
                limit_ns: int) -> dict[str, Any]:
    """The OA-31 bounded synchronization error, over exact integers, kept term-by-term.

    Corrects `source_ns` by `offset_ns`, takes the magnitude of the residual against `target_ns`,
    adds the declared uncertainty and compares to the bound. Equality passes. The corrected instant,
    the raw residual and the error including uncertainty are all returned separately: merging the
    residual into the error would hide how much of the budget the uncertainty itself consumed.

    Every operand is a nonnegative integer below the derived ceiling. `offset_ns` is signed only in
    the sense that a correction may subtract, so it is taken as a magnitude here and a caller with a
    genuinely negative offset must say so at its own layer; nothing in the pinned edition declares a
    signed offset field.
    """
    ceiling = contract_ceiling()
    values = {}
    for name, value in (("source_ns", source_ns), ("offset_ns", offset_ns),
                        ("target_ns", target_ns), ("uncertainty_ns", uncertainty_ns),
                        ("limit_ns", limit_ns)):
        if type(value) is not int or isinstance(value, bool):
            raise TimingBoundaryRefusal(
                "SYNC_NOT_INTEGER", f"{_REFUSAL_PREFIX} {name} is {type(value).__name__};"
                                    " expected an exact integer")
        if value < 0:
            raise TimingBoundaryRefusal(
                "SYNC_NEGATIVE", f"{_REFUSAL_PREFIX} {name} = {value} is negative;"
                                 " the edition declares nonnegative nanosecond quantities")
        if value > ceiling:
            raise TimingBoundaryRefusal(
                "SYNC_ABOVE_MAXIMUM", f"{_REFUSAL_PREFIX} {name} = {value} exceeds the derived"
                                      f" Edition 6 maximum {ceiling}")
        values[name] = value
    corrected = values["source_ns"] + values["offset_ns"]
    residual = abs(corrected - values["target_ns"])
    error = residual + values["uncertainty_ns"]
    if error > values["limit_ns"]:
        raise TimingBoundaryRefusal(
            "TIMING_SYNC_OVER",
            f"{_REFUSAL_PREFIX} OA-31: corrected {corrected} ns against target"
            f" {values['target_ns']} ns leaves residual {residual} ns, plus uncertainty"
            f" {values['uncertainty_ns']} ns is {error} ns against a bound of"
            f" {values['limit_ns']} ns; equality passes, this does not")
    return {"schema": "zarc.oaif6-clock-alignment/1", "rule": "OA-31",
            "unit": "ns", "source_ns": values["source_ns"], "offset_ns": values["offset_ns"],
            "corrected_ns": corrected, "target_ns": values["target_ns"],
            "residual_ns": residual, "uncertainty_ns": values["uncertainty_ns"],
            "error_ns": error, "limit_ns": values["limit_ns"],
            "verdict": "WITHIN_AT_BOUND" if error == values["limit_ns"] else "WITHIN",
            "evidence_basis": "PINNED_PROFILE_FIXTURE_ARITHMETIC",
            "calibrated_for_measured_domains": False,
            "external_evidence": "unassessed", "remaining": OA31_REMAINING,
            "acceptance": "NOT RUN"}


def clock_domains(bundle: Any) -> dict[str, Any]:
    """Name the clock domains the admitted bundle declares, and what may be aligned across them.

    Alignment is permitted only inside a single declared domain, because that is the only case the
    pinned edition's timing law states ("For a single declared clock"). Two domains in one bundle
    with no declared offset between them is reported as
    `CROSS_CLOCK_ALIGNMENT_NOT_DOCUMENTED` and the caller must not produce an aligned record; an
    assumed offset is exactly the synthetic value that would later be read as an observation.
    """
    rows = _rows(bundle, TIMING_SECTION)
    declared: dict[str, list[int]] = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise TimingBoundaryRefusal("TIMING_ROW_SHAPE",
                                        f"timing/{index} is {type(row).__name__}; expected an object")
        clock = row.get("clock")
        if type(clock) is not str or not clock:
            raise TimingBoundaryRefusal(
                "CLOCK_UNDECLARED", f"timing/{index} carries no clock name; the law is stated per"
                                    " declared clock, so an unlabelled row cannot be placed in a domain")
        declared.setdefault(clock, []).append(index)
    names = sorted(declared)
    single = len(names) == 1
    return {"schema": "zarc.oaif6-clock-domains/1",
            "bundle_digest": getattr(bundle, "bundle_digest", None),
            "declared_clocks": names,
            "rows_per_clock": {name: len(declared[name]) for name in names},
            "alignment": "PERMITTED_WITHIN_DECLARED_DOMAIN" if single else "REFUSED",
            "cross_clock_alignment": ("NOT_APPLICABLE_SINGLE_DOMAIN" if single
                                       else "CROSS_CLOCK_ALIGNMENT_NOT_DOCUMENTED"),
            "offset_evidence": "NONE_IN_ADMITTED_BUNDLE",
            "rule_source": "OAIF 154a75858:edition6/README.md admission rule 4",
            "acceptance": "NOT RUN"}


def apply_timing_law(bundle: Any, *, bounds: dict[str, tuple[int, int]] | None = None,
                     ) -> dict[str, Any]:
    """Run the declared-clock timing law over every `timing[]` row of an admitted bundle.

    This is the consumer the vendored `timing[]` section previously lacked. Refusal is the first
    thing that happens for a row that cannot satisfy the law, so the report can only ever describe
    rows that passed; `checked` counts them against `rows`, and a bundle declaring nothing says
    `NO_ROWS_IN_ADMITTED_BUNDLE` instead of presenting an empty list as compliance.
    """
    table = bounds if bounds is not None else contract_bounds()
    rows = _rows(bundle, TIMING_SECTION)
    domains = clock_domains(bundle)
    results = [assert_clock(row, bounds=table, label=f"timing/{index}")
               for index, row in enumerate(rows)]
    return {"schema": LAW_SCHEMA, "bounds_source": BOUNDS_DERIVED,
            "ceiling": contract_ceiling(), "bundle_digest": getattr(bundle, "bundle_digest", None),
            "rows": len(rows), "checked": len(results),
            "status": ROWS_PRESENT if rows else NO_ROWS,
            "clock_domains": domains, "results": results, "acceptance": "NOT RUN"}


def resource_timing_report(bundle: Any, member: str, measured_ns: Any, *, pair: Any,
                           run_id: str, source_id: str, clock: str, epoch: int, sequence: int,
                           quality: str, basis: str, bounds: dict[str, tuple[int, int]] | None = None,
                           ) -> dict[str, Any]:
    """Pair one declared Edition 6 budget with one measured result, without ever merging them.

    This is the consumer Z-WP08 §9 asks a resource/timing report to have: the deadline comes out of the
    admitted bundle through :func:`assert_clock`, the number comes out of a run, and the verdict is a
    third thing computed by exact integer comparison. A caller cannot obtain a "met" verdict for a budget
    that was never measured -- an absent measurement stays :kbd:`NOT_COMPARABLE`, because turning
    unavailability into success is the specific failure this whole lane exists to prevent.

    ``pair`` is a **required argument rather than an import**, which is the same isolation discipline
    ``edition6_capture_projection`` states for the capture codec: this integration module imports nothing
    from ``engineering.simulation``, so the caller composes the two layers and the arithmetic stays in one
    place. Passing the host's own ``time_units.measurement_pair`` is the intended composition; a caller
    that brings a different primitive gets a different schema id reported back and the report says so
    rather than pretending.

    The ``clock`` argument is where time-domain awareness is enforced: a measured quantity taken on a
    clock other than the one the row declares is refused, not silently reinterpreted. The pinned edition
    states its law for a single declared clock, and the vendored Genesis bundle declares exactly one
    (``virtual-monotonic`` on all five rows), so cross-domain comparison has no documented basis here and
    is not performed.
    """
    if not callable(pair):
        raise TimingBoundaryRefusal(
            "PAIR_PRIMITIVE_REQUIRED",
            f"{_REFUSAL_PREFIX} pair is {type(pair).__name__}; the caller must inject the host's"
            " declared/measured pairing primitive rather than let this layer invent one")
    rows = _rows(bundle, TIMING_SECTION)
    matches = [(index, row) for index, row in enumerate(rows)
               if isinstance(row, dict) and row.get("member") == member]
    if not matches:
        raise TimingBoundaryRefusal(
            "NO_DECLARED_BUDGET",
            f"{_REFUSAL_PREFIX} admitted bundle /{TIMING_SECTION} declares no row for member"
            f" {member!r}; a report cannot measure a budget nobody declared, and an empty result here is"
            " a refusal rather than a pass")
    if len(matches) > 1:
        raise TimingBoundaryRefusal(
            "AMBIGUOUS_DECLARED_BUDGET",
            f"{_REFUSAL_PREFIX} member {member!r} matches {len(matches)} timing rows"
            f" {([index for index, _ in matches])}; the report names one budget, not the first of several")
    index, row = matches[0]
    declared_side = assert_clock(row, bounds=bounds, label=f"{TIMING_SECTION}/{index}")
    declared_clock = row.get("clock")
    if type(clock) is not str or not clock:
        raise TimingBoundaryRefusal("CLOCK_UNDECLARED",
                                    f"{_REFUSAL_PREFIX} a measured value names no clock domain")
    if clock != declared_clock:
        raise TimingBoundaryRefusal(
            "CROSS_CLOCK_COMPARISON_NOT_DOCUMENTED",
            f"{_REFUSAL_PREFIX} measured on {clock!r} against a budget declared on"
            f" {declared_clock!r}: the pinned law is stated for a single declared clock and no offset"
            " between these domains is evidenced in the admitted bundle, so comparing them would be"
            " arithmetic on an assumed relationship")
    paired = pair(declared_ns=declared_side["deadline_ns"], measured_ns=measured_ns, basis=basis,
                  member=member, source_id=source_id, run_id=run_id, clock=clock, epoch=epoch,
                  sequence=sequence, quality=quality, limit_ns=contract_ceiling())
    if type(paired) is not dict or paired.get("schema") != "zarc.timing-measurement/1":
        raise TimingBoundaryRefusal(
            "PAIR_SCHEMA_UNEXPECTED",
            f"{_REFUSAL_PREFIX} the injected pairing primitive returned"
            f" {paired.get('schema') if type(paired) is dict else type(paired).__name__!r}; expected"
            " zarc.timing-measurement/1, which is the shape whose two axes cannot be merged")
    if paired.get("merge_permitted") is not False:
        raise TimingBoundaryRefusal("PAIR_PERMITS_MERGE",
                                    f"{_REFUSAL_PREFIX} the pairing primitive permits merging the two"
                                    " quantities, which this report exists to forbid")
    verdict = paired.get("verdict")
    if verdict not in ("WITHIN", "OVER", "NOT_COMPARABLE"):
        raise TimingBoundaryRefusal("PAIR_VERDICT_UNKNOWN",
                                    f"{_REFUSAL_PREFIX} pairing verdict {verdict!r} is outside the"
                                    " closed set; an unknown verdict is not reported as a pass")
    return {"schema": "zarc.oaif6-resource-timing/1", "member": member,
            "bundle_digest": getattr(bundle, "bundle_digest", None),
            "declared": declared_side, "measurement": paired,
            "budget_axis": "DECLARED_IN_ADMITTED_BUNDLE",
            "result_axis": "MEASURED_ON_A_RUN_NOT_DECLARED_CONFIGURATION",
            "merged_into_one_quantity": False,
            "deadline_ns": declared_side["deadline_ns"],
            "measured_ns": paired["measured"]["value_ns"],
            "verdict": verdict,
            "measured_absent_is_not_success": measured_ns is None,
            "comparison_clock": clock,
            "cross_clock_comparison": False,
            "limitations": [
                "The declared budget and the measured result stay in separate objects; neither is"
                " overwritten by the other and no field of this report holds both.",
                "A NOT_COMPARABLE verdict means no measurement was supplied. It is not a failure of the"
                " budget and it is never a pass.",
                "Both quantities are asserted on a single declared clock, because that is the only case"
                " the pinned edition documents; cross-domain alignment remains unevidenced (OA-31"
                f" remaining: {OA31_REMAINING}).",
            ],
            "acceptance": "NOT RUN"}


__all__ = [
    "TIMING_SECTION", "DELIVERY_SECTION", "BOUNDED_SECTIONS", "TIMING_NS_FIELDS",
    "STAGES_NS_FIELD", "DELIVERY_INT_FIELDS", "BOUND_BEARING_FIELDS",
    "ROWS_PRESENT", "NO_ROWS", "BOUNDS_DERIVED", "LAW_SCHEMA", "LAW_ROW_SCHEMA",
    "OA31_FIXTURE", "OA31_REMAINING",
    "TimingBoundaryRefusal", "contract_bounds", "contract_ceiling", "bound_for",
    "assert_ns", "assert_row", "declared", "epoch_instant", "project_row",
    "assert_clock", "apply_timing_law", "clock_domains", "synchronize", "resource_timing_report",
]
