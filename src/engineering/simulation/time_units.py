# SPDX-License-Identifier: Apache-2.0
"""One named conversion family for the three time units this estate produces.

The estate carries three clock widths and nobody declared the arithmetic between them
(review lane L2, section 11): the native runtime stamps **milliseconds** in a uint32
(`src/runtime/core/include/zarc/core.h:52`), the draft OAIF observation surface speaks
**milliseconds plus microseconds** (`integration/oaif/observation.py`), and the OAIF Edition 6
candidate contract speaks **nanoseconds** (`contract/edition6/bundle.schema.json` `$defs/timing`).
The only conversions that existed were inline, untyped and unnamed integer divisions at
`simulation/diagnostic_doip.py` and `simulation/diagnostic_session.py`, so nothing stopped a
nanosecond quantity reaching a millisecond field and being 1000x too small while still satisfying
every range check -- a contract bound cannot catch a unit error, only the naming can.

This module is that naming. It is deliberately dependency-free and lives in `engineering.simulation`
so the two callers use it without creating a package edge.

The law it enforces, in order:

1. **Exact by default.** An upward conversion that would exceed the caller's limit refuses instead
   of wrapping or saturating. `9007199254740991 // 1000000` in the other direction loses a
   remainder, so downward conversions report it rather than hide it.
2. **Refusal, never saturation.** Silently clamping a duration changes a measurement. Every refusal
   is a `TimeUnitError` naming the value, the unit pair and the limit.
3. **No implicit float.** Every operand is a nonnegative mathematical integer; booleans are not
   integers, and no conversion routes through `float`, which is exactly the representation the
   Edition 6 safe-integer bound exists to protect.

Domain note (measured, and the reason `limit` is a parameter): an *epoch* nanosecond instant for
2026-12-28 is about 1.798e18 ns, which is inside the native int64 width but roughly 199 times the
Edition 6 maximum of 9007199254740991 ns (= 104.2 days). The Edition 6 `*_ns` fields therefore carry
durations and relative ages only. A caller converting an epoch instant must pass the tighter limit
and take the refusal, or use a decimal-string channel; it must not widen this family's ceilings.
"""
from __future__ import annotations

from time import monotonic_ns

#: Ratios, stated once. Every conversion in this module is one of these two numbers.
NANOSECONDS_PER_MICROSECOND = 1000
NANOSECONDS_PER_MILLISECOND = 1000 * 1000
MICROSECONDS_PER_MILLISECOND = NANOSECONDS_PER_MILLISECOND // NANOSECONDS_PER_MICROSECOND

#: The widths the estate actually carries, named so a caller can ask for the right one.
UINT32_MAX = 2**32 - 1
"""`uint32_t timestamp_ms` / `uint32_t uncertainty_ms` in `zarc/core.h:52,` `observation_freshness.h:39`."""

INT64_MAX = (1 << 63) - 1
"""The native accumulation ceiling, and this module's default limit."""

#: The largest integer an IEEE-754 double represents exactly. `integration/oaif/
#: edition6_timing_boundary.py` derives the Edition 6 field maxima from the vendored schema; a
#: caller that is about to project into one of those fields passes this as `limit` and the test in
#: `tests/simulation/test_time_units.py` pins the two together so they cannot drift.
SAFE_NS_LIMIT = 2**53 - 1

UNITS = ("ns", "us", "ms")
_PER_NS = {"ns": 1, "us": NANOSECONDS_PER_MICROSECOND, "ms": NANOSECONDS_PER_MILLISECOND}


class TimeUnitError(ValueError):
    """A conversion this family refuses to perform. Never a silent clamp."""


def _count(value, unit: str) -> int:
    """Accept a nonnegative mathematical integer in `unit`."""
    if type(value) is not int or isinstance(value, bool):
        raise TimeUnitError(f"{unit} quantity is {type(value).__name__}; expected an integer count")
    if value < 0:
        raise TimeUnitError(f"{unit} quantity {value} is negative; a duration has no sign here")
    if value > INT64_MAX:
        raise TimeUnitError(f"{unit} quantity {value} exceeds the int64 domain {INT64_MAX}")
    return value


def _limit(limit: int, label: str) -> int:
    if type(limit) is not int or isinstance(limit, bool) or limit < 1:
        raise TimeUnitError(f"{label} {limit!r} is not an integer limit of at least 1")
    return limit


def convert(value: int, *, source: str, target: str, limit: int = INT64_MAX) -> int:
    """Convert an exact integer count between `ns`, `us` and `ms`, refusing on overflow.

    Downward conversions truncate toward zero, which is the conservative direction for an elapsed
    quantity; use `convert_with_remainder` when the lost part matters. Upward conversions refuse
    rather than wrap whenever the product passes `limit`.
    """
    return convert_with_remainder(value, source=source, target=target, limit=limit)[0]


def convert_with_remainder(value: int, *, source: str, target: str,
                           limit: int = INT64_MAX) -> tuple[int, int]:
    """`convert` plus the nanoseconds a downward conversion dropped, always >= 0."""
    if source not in _PER_NS or target not in _PER_NS:
        raise TimeUnitError(f"unknown unit pair {source}->{target}; expected any of {UNITS}")
    count = _count(value, source)
    ceiling = _limit(limit, f"{target} limit")
    total_ns = count * _PER_NS[source]
    quotient, dropped_ns = divmod(total_ns, _PER_NS[target])
    if quotient > ceiling:
        raise TimeUnitError(
            f"{count} {source} -> {quotient} {target} exceeds the {ceiling} {target} limit;"
            f" refusing instead of wrapping or saturating")
    return quotient, dropped_ns


def ns_to_us(ns: int, limit: int = INT64_MAX) -> int:
    """Exact-nanosecond count to whole microseconds, truncating toward zero."""
    return convert(ns, source="ns", target="us", limit=limit)


def ns_to_ms(ns: int, limit: int = INT64_MAX) -> int:
    """Exact-nanosecond count to whole milliseconds, truncating toward zero."""
    return convert(ns, source="ns", target="ms", limit=limit)


def us_to_ns(us: int, limit: int = INT64_MAX) -> int:
    """Whole microseconds to nanoseconds. Refuses rather than overflows the limit."""
    return convert(us, source="us", target="ns", limit=limit)


def ms_to_ns(ms: int, limit: int = INT64_MAX) -> int:
    """Whole milliseconds to nanoseconds. Refuses rather than overflows the limit."""
    return convert(ms, source="ms", target="ns", limit=limit)


def us_to_ms(us: int, limit: int = INT64_MAX) -> int:
    return convert(us, source="us", target="ms", limit=limit)


def ms_to_us(ms: int, limit: int = INT64_MAX) -> int:
    return convert(ms, source="ms", target="us", limit=limit)


def monotonic_ms() -> int:
    """The host monotonic clock in whole milliseconds -- the named form of the inline division.

    This is the single legal route from `monotonic_ns()` to an `ms` field. The previous spelling at
    `simulation/diagnostic_doip.py` and `simulation/diagnostic_session.py` was
    `monotonic_ns() // 1000000`, which is the same arithmetic with nothing to point at when a
    reviewer asks which unit a value carries.
    """
    return ns_to_ms(monotonic_ns())


def monotonic_us() -> int:
    """The host monotonic clock in whole microseconds."""
    return ns_to_us(monotonic_ns())


def within_limit(value: int, *, unit: str, limit: int, label: str) -> int:
    """Check an already-converted quantity against a domain limit, refusing on breach.

    Used by the callers that must stay inside a native field width: passing `UINT32_MAX` here is
    how a `timestamp_ms` budget says out loud that it will wrap at ~49.7 days.
    """
    if unit not in _PER_NS:
        raise TimeUnitError(f"unknown unit {unit}; expected any of {UNITS}")
    count = _count(value, unit)
    ceiling = _limit(limit, f"{unit} {label}")
    if count > ceiling:
        raise TimeUnitError(
            f"{label} is {count} {unit}, past the {ceiling} {unit} this domain carries")
    return count


#: The two axes a resource/timing report must keep apart. `declared` is a promise read out of a
#: configuration artifact; `measured` is what a run actually did. Z-WP08 §9: one number cannot be
#: both, and a report that merges them makes an unrun budget indistinguishable from a met one.
KINDS = ("declared", "measured")

#: What a `measured` quantity was taken on. `virtual` and `fixture` are synthetic; `host` is this
#: machine's monotonic clock; `recorded` is retained bytes from a prior run. There is deliberately
#: no token here that means "real target hardware" -- nothing in this repository evidences one, and
#: an absent token cannot be mistaken for a present claim.
BASES = ("virtual", "host", "recorded", "fixture")

#: Verdicts `measurement_pair` may return. Each names a comparison of two retained numbers; none
#: replaces them. `NOT_COMPARABLE` is a refusal to decide, not a negative result.
VERDICTS = ("WITHIN", "OVER", "NOT_COMPARABLE")


#: The observation qualities a measured result may carry. Deliberately the four the Edition 6
#: contract declares for a member's `quality` list, and the same words the retained Genesis capture
#: codec emits. A measurement is not "valid" because a number arrived.
QUALITIES = ("valid", "stale", "invalid", "unavailable")


def _count_token(value, label: str) -> int:
    """A positive count that is not a duration: sequence, epoch, generation."""
    if type(value) is not int or isinstance(value, bool):
        raise TimeUnitError(f"{label} {value!r} is not an integer count")
    if value < 1:
        raise TimeUnitError(f"{label} {value} must be a positive integer")
    if value > INT64_MAX:
        raise TimeUnitError(f"{label} {value} exceeds the int64 domain {INT64_MAX}")
    return value


def measurement_pair(*, declared_ns: int, measured_ns: int | None,
                     basis: str, member: str, source_id: str, run_id: str,
                     clock: str, epoch: int, sequence: int,
                     quality: str, limit_ns: int = INT64_MAX) -> dict:
    """State a budget and a result as two fields, with a verdict that is a third.

    This is the shape Z-WP08 §9 demands of every resource/timing report: the declared quantity and
    the measured quantity travel separately through the whole projection, so a reader can see that
    a budget was met without being handed a single number that silently encodes both. The verdict is
    computed by exact integer comparison and never written back into either field.

    `measured_ns` may be ``None``: that is the explicit missing value, and it yields
    `NOT_COMPARABLE` rather than zero. A caller who passes `0` here is asserting a measured
    duration of exactly zero nanoseconds, which is a different claim and is checked as one.

    Refusals, in the order they apply:
      * a non-integer or out-of-domain operand (booleans are not integers, floats are refused);
      * a `basis` outside :data:`BASES` -- an unknown substrate is not "probably virtual";
      * a `quality` outside the observation vocabulary this record is required to carry;
      * a magnitude past `limit_ns`, reported rather than clamped.
    """
    if basis not in BASES:
        raise TimeUnitError(
            f"measurement basis {basis!r} is not one of {BASES}; an unknown substrate is not a "
            f"virtual one, and no basis here evidences real hardware")
    if quality not in QUALITIES:
        raise TimeUnitError(
            f"measurement quality {quality!r} is not one of {QUALITIES}; a measurement result is "
            f"never 'valid' merely because a number was supplied")
    for label, value in (("epoch", epoch), ("sequence", sequence)):
        _count_token(value, label)
    for name, value in (("declared_ns", declared_ns), ("member", member), ("run_id", run_id)):
        if name == "declared_ns":
            _count(value, "ns")
        elif type(value) is not str or not value:
            raise TimeUnitError(f"{name} {value!r}: a timing report names its subject or it is anonymous")
    ceiling = _limit(limit_ns, "measurement limit")
    if declared_ns > ceiling:
        raise TimeUnitError(
            f"{member}: declared budget {declared_ns} ns exceeds the {ceiling} ns this domain "
            f"carries; refusing instead of clamping the promise")
    if measured_ns is None:
        verdict, measured = "NOT_COMPARABLE", None
    else:
        _count(measured_ns, "ns")
        if measured_ns > ceiling:
            raise TimeUnitError(
                f"{member}: measured result {measured_ns} ns exceeds the {ceiling} ns domain; the "
                f"quantity is outside the report, not over the budget")
        verdict, measured = ("WITHIN" if measured_ns <= declared_ns else "OVER"), measured_ns
    return {
        "schema": "zarc.timing-measurement/1",
        "member": member,
        "unit": "ns",
        "declared": {"kind": "declared", "value_ns": declared_ns, "identity": run_id},
        "measured": {"kind": "measured", "value_ns": measured, "basis": basis,
                     "quality": quality, "absent": measured is None},
        "verdict": verdict,
        "merge_permitted": False,
        "identity": {"source_id": source_id, "run_id": run_id, "sequence": sequence,
                     "clock": clock, "epoch": epoch},
        "hardware_inference": "NOT_PERMITTED",
        "acceptance": "NOT RUN",
    }


def assert_separate(record: dict) -> tuple[int | None, int]:
    """Recover (declared_ns, measured_ns) from a report, refusing a merged field.

    A projection that wants a single number must ask for it by name and accept the refusal. This is
    the check the authored cases drive: it proves the two quantities survive a round trip apart.
    """
    if type(record) is not dict or record.get("schema") != "zarc.timing-measurement/1":
        raise TimeUnitError("not a zarc.timing-measurement/1 record")
    if record.get("merge_permitted") is not False:
        raise TimeUnitError("a report that permits merging is not this family's product")
    declared = record["declared"]["value_ns"]
    measured = record["measured"]["value_ns"]
    if record["declared"]["kind"] != "declared" or record["measured"]["kind"] != "measured":
        raise TimeUnitError("the two axes of a timing report are not interchangeable")
    if measured is not None and record["measured"]["basis"] not in BASES:
        raise TimeUnitError("a measured value carries an unknown basis")
    return (declared if type(declared) is int and not isinstance(declared, bool) else None), \
           (measured if type(measured) is int and not isinstance(measured, bool) else None)


__all__ = [
    "NANOSECONDS_PER_MICROSECOND", "NANOSECONDS_PER_MILLISECOND",
    "MICROSECONDS_PER_MILLISECOND", "UINT32_MAX", "INT64_MAX", "SAFE_NS_LIMIT", "UNITS",
    "KINDS", "BASES", "VERDICTS", "QUALITIES",
    "TimeUnitError", "convert", "convert_with_remainder",
    "ns_to_us", "ns_to_ms", "us_to_ns", "ms_to_ns", "us_to_ms", "ms_to_us",
    "monotonic_ms", "monotonic_us", "within_limit", "measurement_pair", "assert_separate",
]
