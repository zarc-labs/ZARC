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


__all__ = [
    "NANOSECONDS_PER_MICROSECOND", "NANOSECONDS_PER_MILLISECOND",
    "MICROSECONDS_PER_MILLISECOND", "UINT32_MAX", "INT64_MAX", "SAFE_NS_LIMIT", "UNITS",
    "TimeUnitError", "convert", "convert_with_remainder",
    "ns_to_us", "ns_to_ms", "us_to_ns", "ms_to_ns", "us_to_ms", "ms_to_us",
    "monotonic_ms", "monotonic_us", "within_limit",
]
