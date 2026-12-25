# SPDX-License-Identifier: Apache-2.0
"""Compile the selected rational conversion contract into bounded native C data."""
from math import gcd, lcm

from .signal_conversion_contract import (
    require_int32 as _integer, require_ratio as _ratio, require_unit as _unit,
    validate_conversion_mapping,
)


def compile_mapping(mapping, unit_ids):
    """Refuse an unrepresentable affine transform rather than approximate it.

    Unit identities come from a caller-selected registry. This compiler does
    not establish that the registry or conversion allocation is approved.
    """
    if not isinstance(mapping, dict) or "source_unit" not in mapping:
        raise ValueError("invalid conversion mapping")
    # This called convert_observation on a fixed quality-0 fixture. That record is a constant the
    # observation validator accepts, and a quality-0 record short-circuits before any arithmetic,
    # so the probe could only ever surface the mapping refusals -- which is exactly what
    # validate_conversion_mapping performs, in the same order and with the same texts.
    validate_conversion_mapping(mapping, source_unit=mapping["source_unit"])
    if not isinstance(unit_ids, dict) or not 1 <= len(unit_ids) <= 256:
        raise ValueError("invalid unit registry")
    for name, identity in unit_ids.items():
        _unit(name)
        if type(identity) is not int or not 1 <= identity <= 2**32-1:
            raise ValueError("invalid unit identity")
    if len(set(unit_ids.values())) != len(unit_ids):
        raise ValueError("duplicate unit identity")
    if any(mapping[k] not in unit_ids for k in ("source_unit", "target_unit")):
        raise ValueError("unit not allocated")
    a, b = _ratio(mapping["source_scale"]), _ratio(mapping["target_scale"])
    gain = a * _ratio(mapping["unit_multiplier"]) / b
    offset = _ratio(mapping["unit_offset"]) / b
    denominator = lcm(gain.denominator, offset.denominator)
    numerator = gain.numerator * (denominator // gain.denominator)
    shift = offset.numerator * (denominator // offset.denominator)
    common = gcd(gcd(abs(numerator), abs(shift)), denominator)
    numerator, shift, denominator = map(_integer, (
        numerator // common, shift // common, denominator // common))
    def representation(key, scale):
        return dict(unit=unit_ids[mapping[key]],
                    scale_numerator=_integer(scale.numerator),
                    scale_denominator=_integer(scale.denominator))
    return dict(source=representation("source_unit", a),
                target=representation("target_unit", b),
                gain=numerator, offset=shift, denominator=denominator,
                minimum=mapping["minimum"], maximum=mapping["maximum"],
                saturate=mapping["overflow"] == "saturate")


def c_initializer(mapping, unit_ids):
    """Return a C99 designated initializer containing only validated numbers."""
    result = compile_mapping(mapping, unit_ids)
    def rep(value):
        return "{%du,%d,%d}" % (value["unit"], value["scale_numerator"],
                                value["scale_denominator"])
    def literal(value):
        return "(-2147483647-1)" if value == -(2**31) else str(value)
    return ("{.source=%s,.target=%s,.gain=%s,.offset=%s,.denominator=%s,"
            ".minimum=%s,.maximum=%s,.saturate=%s}" %
            (rep(result["source"]), rep(result["target"]),
             *(literal(result[k]) for k in ("gain", "offset", "denominator",
                                            "minimum", "maximum")),
             "true" if result["saturate"] else "false"))
