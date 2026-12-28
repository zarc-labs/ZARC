"""Aggregate metrics over typed measurement series, with units and quality kept explicit.

The statistical contract is the frontend's, read from source rather than from our own writer:
``Studio-parity-basis/lab/measurement.mjs:465-489`` declares the method
``"unweighted valid retained observations; population standard deviation"``, counts every one of
its eight quality states, and returns ``null`` — never ``0`` — when no valid sample exists.

ZARC sharpens one point of fidelity. The frontend reports mean/rms/std-dev as IEEE-754 doubles. A
ZARC aggregate reports the **exact rational** numerator and denominator for the mean and for the
population variance, and labels any float64 rendering as an explicit approximation. An integer
sum is therefore never presented as if it had been computed in floating point, and a caller who
needs the same digits the view shows can read the declared approximation without guessing how it
was produced.
"""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from fractions import Fraction
import math

from .measurement_evidence import require, reject
from .measurement_streams import QUALITY_STATES

AGGREGATE_SCHEMA = "zarc.measurement-aggregate/1"
DELTA_SCHEMA = "zarc.measurement-delta/1"
METHOD = "unweighted valid retained observations; population variance and standard deviation"
# The frontend's own method string, kept verbatim so a view can attribute the numbers correctly.
STUDIO_METHOD = "unweighted valid retained observations; population standard deviation"
_FLOATING = (float, Fraction)
# A declared period and a long span can demand an arbitrarily large grid. The walk is bounded and
# refuses past the bound rather than running uncounted, because a cadence report is read as evidence.
MAX_GRID_POSITIONS = 100000


def _rational(value):
    return value if isinstance(value, Fraction) else Fraction(value)


def _exact(pair):
    if pair is None:
        return {"value": None, "representation": "NONE", "numerator": None, "denominator": None,
                "approx_float64": None, "reason": "no valid sample retained"}
    fraction = Fraction(pair)
    return {"value": str(fraction), "representation": "EXACT_RATIONAL",
            "numerator": fraction.numerator, "denominator": fraction.denominator,
            "approx_float64": float(fraction), "reason": None}


def aggregate(series, *, require_evidence=None):
    """Aggregate one series. ``require_evidence`` is the slot rule enforced at read time."""
    require(isinstance(series, dict) and series.get("schema") == "zarc.measurement-series/1",
            "aggregate requires a typed series from a signal stream", constraint="aggregate-input")
    if require_evidence is not None:
        from .measurement_evidence import admit
        admit(require_evidence, series["evidence_class"])
    definition = series["definition"]
    require(definition["type"] in ("number", "integer"),
            "statistics require a numeric signal; the declared type is " + str(definition["type"]),
            constraint="aggregate-input")
    counts = {state: 0 for state in QUALITY_STATES}
    values = []
    for point in series["points"]:
        require(point["quality"] in counts, "unknown quality state in series",
                constraint="quality-states")
        counts[point["quality"]] += 1
        if point["quality"] == "valid":
            value = point["value"]
            require(value is not None, "a valid sample carries a value", constraint="quality-states")
            values.append(value)
    minimum = None if not values else min(values)
    maximum = None if not values else max(values)
    mean = variance = None
    if values:
        exact = [_rational(value) for value in values]
        mean = sum(exact) / len(exact)
        variance = sum((value - mean) ** 2 for value in exact) / len(exact)
    return {"schema": AGGREGATE_SCHEMA, "signal_key": series["signal_key"],
            "definition": deepcopy(definition), "unit": definition["unit"],
            "storage_bits": series["storage_bits"], "evidence_class": series["evidence_class"],
            "basis": series["basis"], "identity": deepcopy(series["identity"]),
            "provenance": deepcopy(series["provenance"]),
            "method": METHOD, "frontend_method": STUDIO_METHOD,
            "quality_counts": counts, "retained_samples": series["retained_samples"],
            "valid_samples": len(values), "dropped_events": series["dropped_events"],
            "dropped_signal_samples": series["dropped_signal_samples"],
            "min": minimum, "max": maximum, "mean": _exact(mean),
            "population_variance": _exact(variance),
            "population_std_dev": _std_dev(variance),
            "missing_is_zero": False,
            "interpretation": "Valid samples only. Missing, stale, unavailable and disconnected "
                              "samples are counted separately and never default to zero.",
            "physical_authority": False, "acceptance": "NOT RUN"}


def _std_dev(variance):
    """The square root is reported only as a declared approximation of the exact variance."""
    if variance is None:
        return {"value": None, "representation": "NONE", "approx_float64": None,
                "exact": False, "reason": "no valid sample retained"}
    rendered = math.sqrt(Fraction(variance))
    exact = isinstance(Fraction(variance), int) and rendered * rendered == float(variance)
    return {"value": None, "representation": "FLOAT64_OF_EXACT_VARIANCE",
            "approx_float64": float(rendered), "exact": bool(exact),
            "reason": None if exact else "the exact variance is rational and its root is not "
                                         "representable; this value is an approximation"}


def require_comparable(left, right, *, conversions=None):
    """Units must agree as declared; equivalence is never inferred from spelling.

    Identical spellings are admitted only when both definitions declare the same range, because
    two signals that share a string but disagree on their declared range are not the same
    quantity. Different spellings are refused outright unless the caller supplies an explicit
    conversion record, which states the factor and offset and names both units.
    """
    left_unit, right_unit = left["unit"], right["unit"]
    if left_unit == right_unit:
        require(left["min"] == right["min"] and left["max"] == right["max"],
                "signals share the unit string " + left_unit + " but declare different ranges; "
                "they are not the same quantity", constraint="units")
        return {"left_unit": left_unit, "right_unit": right_unit, "factor": 1, "offset": 0,
                "basis": "IDENTICAL_DECLARATION"}
    for entry in conversions or ():
        require(set(entry) == {"from", "to", "factor", "offset"},
                "a conversion record states from, to, factor and offset", constraint="units")
        if entry["from"] == left_unit and entry["to"] == right_unit:
            require(type(entry["factor"]) in (int, float) and entry["factor"] != 0
                    and type(entry["offset"]) in (int, float),
                    "conversion factor and offset must be finite numbers", constraint="units")
            return {"left_unit": left_unit, "right_unit": right_unit,
                    "factor": entry["factor"], "offset": entry["offset"],
                    "basis": "CALLER_DECLARED_CONVERSION"}
    reject("unit mismatch between " + left_unit + " and " + right_unit + ": equivalence is never "
           "inferred from spelling, and no explicit conversion record was supplied",
           constraint="units")


def delta_series(left, right, *, require_evidence=None, conversions=None):
    """Exact same-domain timestamp join, no interpolation (frontend compareRuns, ``:163-174``).

    Separate streams are never merged: identity, provenance and evidence class must agree, and a
    duplicate timestamp on either side is refused instead of being averaged or last-write-won.
    """
    require(left["signal_key"] != right["signal_key"] or left["identity"] == right["identity"],
            "stream identity mismatch", constraint="observation-identity")
    if require_evidence is not None:
        from .measurement_evidence import admit
        admit(require_evidence, left["evidence_class"])
        admit(require_evidence, right["evidence_class"])
    require(left["evidence_class"] == right["evidence_class"],
            "a " + left["evidence_class"] + " stream cannot be differenced against a "
            + right["evidence_class"] + " stream; recorded fixtures never satisfy live slots",
            constraint="evidence-class")
    require(left["identity"] == right["identity"], "comparison scope differs by execution identity",
            constraint="observation-identity")
    require(left["provenance"]["providerVersion"] == right["provenance"]["providerVersion"]
            and left["provenance"]["sourceRevision"] == right["provenance"]["sourceRevision"],
            "provenance differs; the two runs are not comparable as stated",
            constraint="provenance")
    basis = require_comparable(left["definition"], right["definition"], conversions=conversions)
    clock = left["definition"]["clockDomain"]
    require(clock == right["definition"]["clockDomain"], "clock domains differ",
            constraint="timestamps")

    def index(series):
        rows = {}
        for point in series["points"]:
            require(point["time_ms"] not in rows, "ambiguous duplicate timestamp",
                    constraint="timestamps")
            rows[point["time_ms"]] = point
        return rows

    first, second = index(left), index(right)
    rows = []
    for stamp in sorted(set(first) | set(second)):
        l, r = first.get(stamp), second.get(stamp)
        delta = None
        if (l and r and l["quality"] == "valid" and r["quality"] == "valid"):
            value = _rational(r["value"]) - _rational(l["value"])
            delta = value * Fraction(basis["factor"]) if basis["factor"] != 1 else value
        rows.append({"time_ms": stamp,
                     "left": None if l is None else {"quality": l["quality"], "value": l["value"]},
                     "right": None if r is None else {"quality": r["quality"], "value": r["value"]},
                     "delta": None if delta is None else _exact(delta)})
    return {"schema": DELTA_SCHEMA, "clock_domain": clock,
            "evidence_class": left["evidence_class"], "identity": deepcopy(left["identity"]),
            "provenance": deepcopy(left["provenance"]), "unit_basis": basis,
            "definition": deepcopy(left["definition"]),
            "alignment": "caller-declared same elapsed origin; not independently verified",
            "method": "exact timestamp join; no interpolation", "rows": rows,
            "physical_authority": False, "acceptance": "NOT RUN"}


def cadence(series, period_ms):
    """Periodic-grid inspection that reports gaps instead of inventing samples.

    The grid is walked from the first retained sample to the last, so a missing position is
    reported whether or not samples survive around it. Bounding the walk by the number of
    retained samples — as this function used to — stops it early precisely in the lossy case it
    exists to describe: samples at 10 and 70 on a 10 ms grid hid five of the six missing positions
    and reported one interval.
    """
    require(type(period_ms) is int and period_ms > 0, "invalid nominal period")
    points = [point for point in series["points"]]
    require(bool(points), "cadence requires retained samples", constraint="aggregate-input")
    clock = points[0]["clock_domain"]
    require(all(point["clock_domain"] == clock for point in points), "mixed clock domains")
    start = points[0]["time_ms"]
    end = points[-1]["time_ms"]
    require(start <= end, "retained samples are not in clock order", constraint="timestamps")
    positions = (end - start) // period_ms + 1
    require(positions <= MAX_GRID_POSITIONS, "cadence grid needs " + str(positions)
            + " positions against the bound of " + str(MAX_GRID_POSITIONS) + "; widen the declared "
            "period or shorten the span instead of walking it", constraint="aggregate-input")
    present = {point["time_ms"]: point for point in points}
    missing, intervals, previous = [], [], None
    for offset in range(positions):
        expected = start + offset * period_ms
        if expected not in present:
            missing.append(expected)
        if previous is not None:
            intervals.append({"from_ms": previous, "to_ms": expected,
                              "delta_ms": expected - previous})
        previous = expected
    return {"schema": "zarc.measurement-cadence/1", "signal_key": series["signal_key"],
            "clock_domain": clock, "period_ms": period_ms, "retained_samples": len(points),
            "missing_positions": missing, "intervals": intervals,
            "evidence_class": series["evidence_class"],
            "interpretation": "Caller-declared periodic grid over retained samples only; a "
                              "missing position is not proof of a transport loss.",
            "acceptance": "NOT RUN"}
