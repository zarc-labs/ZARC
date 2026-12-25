"""Convert selected signed integer typed observations with an explicit scale contract."""
# SPDX-License-Identifier: Apache-2.0
from .typed_observation import validate
from engineering.platform.signal_conversion_contract import (
    MAX_I32, MIN_I32, validate_conversion_mapping,
)

# MIN_I32, MAX_I32 and the mapping law are re-exported from
# engineering.platform.signal_conversion_contract rather than restated here: the compiler in
# engineering.platform.native_conversion_mapping and this converter are governed by one contract,
# and the `platform` -> `simulation` statement it used to take is retired (row Z1-001).


def convert_observation(record, mapping, *, source_unit):
    """Preserve producer, epoch, generation, timestamp and quality.

    Integer representation and units are explicitly allocated by the external
    mapping; metadata is not inferred from a raw integer wire value. Quality
    0/2 retains its meaning and uses the selected zero placeholder rather than
    exposing an unavailable number. Conversion never grants output authority.
    """
    source = validate(record)
    unit,a,b,multiplier,offset,low,high = validate_conversion_mapping(
        mapping,source_unit=source_unit)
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
