# SPDX-License-Identifier: Apache-2.0
"""Exact numerical interpretation of already-admitted OAIF timing documents."""
from fractions import Fraction
import re

from .oaif_native import ContractValueError


def _fail(code, message):
    raise ContractValueError(code, message)


def _number(value, *, signed=False, positive=False):
    if not isinstance(value, str) or re.fullmatch(r"0|-?[1-9][0-9]*", value) is None:
        _fail("TIME_BOUND", "Expected canonical decimal integer")
    number = int(value)
    low = -(1 << 63) if signed else int(positive)
    high = (1 << (63 if signed else 64)) - 1
    if not low <= number <= high:
        _fail("TIME_BOUND", "Timing integer outside declared domain")
    return number


def _ratio(value, *, signed=False):
    n = _number(value["numerator"], signed=signed, positive=not signed)
    d = _number(value["denominator"], positive=True)
    ratio = Fraction(n, d)
    if ratio.numerator != n or ratio.denominator != d:
        _fail("TIME_RATIONAL", "Expected reduced rational")
    return ratio


def _wire(value):
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def _resolve(document, table, identifier, code="TIME_CLOCK"):
    matches = [item for item in document.get(table, []) if item["id"] == identifier]
    if len(matches) != 1:
        _fail(code, "Expected unique declared identity")
    return matches[0]


def _clock(document, observation):
    return _resolve(document, "clocks", observation["clock"])


def _epoch(document, observation):
    return _number(observation["ticks"], signed=True) * _ratio(_clock(document, observation)["tickNs"])


def _elapsed(document, start, finish):
    _clock(document, start)
    _clock(document, finish)
    if start["clock"] != finish["clock"]:
        _fail("TIME_CROSS_CLOCK", "Elapsed time requires the same declared clock")
    return _epoch(document, finish) - _epoch(document, start)


def evaluate_timing_value_case(document, case):
    """Interpret portable inputs without inspecting expected outcomes."""
    try:
        kind = case["kind"]
        if kind == "time-from-epoch":
            return _wire(_epoch(document, _resolve(document, "observations", case["observation"])))
        if kind in ("elapsed", "freshness"):
            start = _resolve(document, "observations", case["from"])
            finish = _resolve(document, "observations", case["to"])
            elapsed = _elapsed(document, start, finish)
            if kind == "elapsed":
                return _wire(elapsed)
            budget = _resolve(document, "budgets", case["budget"])
            _resolve(document, "clocks", budget["clock"])
            if budget["clock"] != start["clock"]:
                _fail("TIME_CROSS_CLOCK", "Freshness requires a common clock")
            if elapsed < 0:
                _fail("TIME_NEGATIVE_AGE", "Freshness cannot use negative elapsed time")
            limit = _number(case.get("freshnessNs", budget["freshnessNs"]), positive=True)
            age = elapsed + _number(start["uncertaintyNs"]) + _number(finish["uncertaintyNs"])
            return "ADMIT" if age <= limit else "TIME_STALE"
        if kind == "correspondence":
            alignment = _resolve(document, "correspondences", case["correspondence"], "TIME_CORRESPONDENCE")
            observation = _resolve(document, "observations", case["observation"])
            source = _resolve(document, "clocks", alignment["sourceClock"])
            target = _resolve(document, "clocks", alignment["targetClock"])
            if observation["clock"] != source["id"]:
                _fail("TIME_CROSS_CLOCK", "Observation must use correspondence source")
            ticks = _number(observation["ticks"], signed=True)
            low = _number(alignment["minimumSourceTick"], signed=True)
            high = _number(alignment["maximumSourceTick"], signed=True)
            if not low <= ticks <= high:
                _fail("TIME_INTERVAL", "Observation outside declared interval")
            rate = _ratio(alignment["rate"])
            offset = _ratio(alignment["offsetNs"], signed=True)
            target_ticks = (ticks * _ratio(source["tickNs"]) * rate + offset) / _ratio(target["tickNs"])
            uncertainty = _number(observation["uncertaintyNs"]) * rate + _number(alignment["uncertaintyNs"])
            return {"targetTicks": _wire(target_ticks), "uncertaintyNs": _wire(uncertainty)}
        return "UNSUPPORTED_CASE"
    except ContractValueError as error:
        return error.code
