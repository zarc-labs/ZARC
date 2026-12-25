"""The rational signal-conversion mapping contract: units, ratios, signed-32 bounds, dispositions.

Extracted from :mod:`engineering.simulation.signal_conversion` so that
:mod:`engineering.platform.native_conversion_mapping` can compile the same contract without the
`platform` -> `simulation` package edge the census records as debt (row Z1-001,
docs/architecture/package-layering.md). :func:`validate_conversion_mapping` is the whole
mapping-only law that `convert_observation` used to run inline, in the same order, raising the
same texts; `convert_observation` now calls it, so one implementation of the law governs both the
converter and the compiler. Nothing here touches an observation record.
"""
# SPDX-License-Identifier: Apache-2.0
from fractions import Fraction
import re

from .bounded_values import require_bounded_integer

MIN_I32 = -(1 << 31)
MAX_I32 = (1 << 31) - 1

MAPPING_FIELDS = {"schema","source_unit","target_unit","source_scale","target_scale",
                  "unit_multiplier","unit_offset","minimum","maximum","overflow"}


def require_int32(value):
    return require_bounded_integer(value, MIN_I32, MAX_I32, 'integer outside signed 32-bit allocation')


def require_unit(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_%./-]{1,32}", value):
        raise ValueError("invalid unit")
    return value


def require_ratio(value):
    if not isinstance(value, (tuple,list)) or len(value) != 2:
        raise ValueError("invalid rational")
    n,d = map(require_int32,value)
    if d <= 0:
        raise ValueError("positive denominator required")
    return Fraction(n,d)


def validate_conversion_mapping(mapping, *, source_unit):
    """Refuse an unrepresentable scale contract, and return the parsed contract.

    Returns ``(unit, source_scale, target_scale, multiplier, offset, minimum, maximum)`` after
    every check has passed. The checks are exactly the mapping checks
    :func:`engineering.simulation.signal_conversion.convert_observation` performed before it
    looked at a record, which is why routing both callers through this one function changes no
    observable refusal: the field inventory and schema tag, the source-unit agreement, the
    target unit, the four ratios, the two bound fields, and then the sign, range and disposition
    rule that needs the parsed values.
    """
    if not isinstance(mapping,dict) or set(mapping)!=MAPPING_FIELDS or mapping["schema"]!="zarc.signal-conversion/1":
        raise ValueError("invalid conversion mapping")
    if require_unit(source_unit)!=require_unit(mapping["source_unit"]):
        raise ValueError("source unit mismatch")
    unit = require_unit(mapping["target_unit"])
    a,b = require_ratio(mapping["source_scale"]),require_ratio(mapping["target_scale"])
    multiplier,offset = require_ratio(mapping["unit_multiplier"]),require_ratio(mapping["unit_offset"])
    low,high = require_int32(mapping["minimum"]),require_int32(mapping["maximum"])
    if a<=0 or b<=0 or multiplier==0 or low>high or mapping["overflow"] not in ("reject","saturate"):
        raise ValueError("invalid scale, range or disposition")
    return unit,a,b,multiplier,offset,low,high
