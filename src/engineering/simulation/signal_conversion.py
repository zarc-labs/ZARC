"""Convert selected signed integer typed observations with an explicit scale contract."""
# SPDX-License-Identifier: Apache-2.0
from fractions import Fraction
import re
from .typed_observation import validate
from ._utilities import require_bounded_integer

MIN_I32 = -(1 << 31)
MAX_I32 = (1 << 31) - 1


def _integer(value):
    return require_bounded_integer(value, MIN_I32, MAX_I32, 'integer outside signed 32-bit allocation')



def _unit(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_%./-]{1,32}", value):
        raise ValueError("invalid unit")
    return value


def _ratio(value):
    if not isinstance(value, (tuple,list)) or len(value) != 2:
        raise ValueError("invalid rational")
    n,d = map(_integer,value)
    if d <= 0:
        raise ValueError("positive denominator required")
    return Fraction(n,d)


def convert_observation(record, mapping, *, source_unit):
    """Preserve producer, epoch, generation, timestamp and quality.

    Integer representation and units are explicitly allocated by the external
    mapping; metadata is not inferred from a raw integer wire value. Quality
    0/2 retains its meaning and uses the selected zero placeholder rather than
    exposing an unavailable number. Conversion never grants output authority.
    """
    source = validate(record)
    fields = {"schema","source_unit","target_unit","source_scale","target_scale",
              "unit_multiplier","unit_offset","minimum","maximum","overflow"}
    if not isinstance(mapping,dict) or set(mapping)!=fields or mapping["schema"]!="zarc.signal-conversion/1":
        raise ValueError("invalid conversion mapping")
    if _unit(source_unit)!=_unit(mapping["source_unit"]):
        raise ValueError("source unit mismatch")
    unit = _unit(mapping["target_unit"])
    a,b = _ratio(mapping["source_scale"]),_ratio(mapping["target_scale"])
    multiplier,offset = _ratio(mapping["unit_multiplier"]),_ratio(mapping["unit_offset"])
    low,high = _integer(mapping["minimum"]),_integer(mapping["maximum"])
    if a<=0 or b<=0 or multiplier==0 or low>high or mapping["overflow"] not in ("reject","saturate"):
        raise ValueError("invalid scale, range or disposition")
    out = dict(source)
    status = "EXACT"
    if source["quality"]!=1:
        out["value"]=0
        status = "UNAVAILABLE" if source["quality"]==0 else "INVALID"
    else:
        exact = (source["value"]*a*multiplier+offset)/b
        magnitude = abs(exact)
        rounded = (2*magnitude.numerator+magnitude.denominator)//(2*magnitude.denominator)
        if exact<0:
            rounded=-rounded
        status = "EXACT" if exact==rounded else "ROUNDED"
        # Test the exact physical value, not just its rounded representation.
        if exact<low or exact>high:
            if mapping["overflow"]=="reject":
                out.update(value=0,quality=2)
                status="OUT_OF_RANGE"
            else:
                out["value"]=min(high,max(low,rounded))
                status="SATURATED"
        else:
            out["value"]=rounded
    return {"schema":"zarc.converted-observation/1","unit":unit,
            "scale":[b.numerator,b.denominator],"conversion":status,
            "observation":validate(out)}
