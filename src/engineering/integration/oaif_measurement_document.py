# SPDX-License-Identifier: Apache-2.0
"""Exact numerical admission of fictional or declared physical measurements."""
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
import json
from .oaif_native import ContractValueError, convert_measurement_wire, decode_document
from .oaif_semantics import admit_semantic_library
from .oaif_timing import admit_timing_document


def _fail(code):
    raise ContractValueError(code, "Measurement declaration refused")


def _ratio(value, unsigned=False):
    n,d = int(value["numerator"]),int(value["denominator"])
    if not (1 <= d < 2**64 and
            (0 <= n < 2**64 if unsigned else -(2**63) <= n < 2**63)):
        _fail("MEAS_BOUND")
    ratio = Fraction(n,d)
    if (ratio.numerator,ratio.denominator) != (n,d):
        _fail("MEAS_RATIONAL")
    return ratio


def _admitted_ratio(value):
    return Fraction(int(value["numerator"]),int(value["denominator"]))


def _lookup(table, identity, code):
    if identity not in table:
        _fail(code)
    return table[identity]


def admit_measurement_document(document, schemas):
    """Apply supplied frozen schemas and exact declared measurement semantics."""
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource

    registry = Registry().with_resources(
        (schema["$id"],Resource.from_contents(schema)) for schema in schemas.values()
    )
    if not Draft202012Validator(schemas["measurement-document"],registry=registry).is_valid(document):
        return "SCHEMA"
    library = document["semanticLibrary"]
    timing = document["timing"]
    for result in (admit_semantic_library(library,schemas["semantic-library"]),
                   admit_timing_document(timing,schemas["timing"])):
        if result != "ADMIT":
            return result
    units = {item["id"]:item for item in library["units"]}
    quantities = {item["id"]:item for item in library["quantities"]}
    frames = {item["id"] for item in library["frames"]}
    observations = {item["id"] for item in timing["observations"]}
    measurements = document["measurements"]
    if len({item["id"] for item in measurements}) != len(measurements):
        return "MEAS_DUPLICATE"
    try:
        for item in measurements:
            quantity = _lookup(quantities,item["quantity"],"MEAS_QUANTITY")
            unit = _lookup(units,item["unit"],"MEAS_UNIT")
            if quantity["dimension"] != unit["dimension"]:
                _fail("MEAS_DIMENSION")
            if item["referenceFrame"] is not None and item["referenceFrame"] not in frames:
                _fail("MEAS_FRAME")
            if item["observation"] not in observations:
                _fail("MEAS_OBSERVATION")
            if item["quality"] == "unavailable":
                continue
            value = _ratio(item["value"])
            uncertainty = _ratio(item["absoluteUncertainty"],True)
            canonical = _ratio(item["canonicalValue"])
            canonical_uncertainty = _ratio(item["canonicalUncertainty"],True)
            scale = _admitted_ratio(unit["scale"])
            offset = _admitted_ratio(unit["offset"])
            if value*scale+offset != canonical:
                _fail("MEAS_CANONICAL_VALUE")
            if uncertainty*scale != canonical_uncertainty:
                _fail("MEAS_CANONICAL_UNCERTAINTY")
        return "ADMIT"
    except ContractValueError as error:
        return error.code


def convert_measurement_document_unit(document, measurement_id, target_unit, schemas):
    """Return a new admitted parsed document with one measurement unit edited.

    Validate both the input and result with the supplied frozen schemas and
    semantic rules. Preserve canonical values, quality, source, frame, time,
    and unavailable reason. No unavailable sample or frame transformation
    is inferred. MEAS_EDIT_ID identifies an unresolved local edit selection.
    """
    outcome = admit_measurement_document(document, schemas)
    if outcome != "ADMIT":
        _fail(outcome)
    library = document["semanticLibrary"]
    measurements = {item["id"]: item for item in document["measurements"]}
    if not isinstance(measurement_id, str):
        _fail("MEAS_EDIT_ID")
    if not isinstance(target_unit, str):
        _fail("MEAS_UNIT")
    item = _lookup(measurements, measurement_id, "MEAS_EDIT_ID")
    unit = _lookup({row["id"]: row for row in library["units"]}, target_unit, "MEAS_UNIT")
    quantity = _lookup({row["id"]: row for row in library["quantities"]},
                       item["quantity"], "MEAS_QUANTITY")
    if quantity["dimension"] != unit["dimension"]:
        _fail("MEAS_DIMENSION")

    result = deepcopy(document)
    edited = next(row for row in result["measurements"] if row["id"] == measurement_id)
    if item["quality"] != "unavailable":
        frame = item["referenceFrame"]
        edited.update(convert_measurement_wire(
            item["value"], item["absoluteUncertainty"], library, item["quantity"],
            item["unit"], target_unit, source_frame=frame, target_frame=frame))
    edited["unit"] = target_unit
    outcome = admit_measurement_document(result, schemas)
    if outcome != "ADMIT":
        _fail(outcome)
    return result


def _json_measurement_value(value):
    """Normalize only exact, schema-compatible JSON declaration numbers."""
    if value is None or type(value) in (str, bool):
        return value
    if type(value) is int or isinstance(value, Decimal):
        if isinstance(value, Decimal) and not value.is_finite():
            _fail("SCHEMA")
        if not (-(2**53 - 1) <= value <= 2**53 - 1):
            _fail("SCHEMA")
        if isinstance(value, Decimal) and value != value.to_integral_value():
            _fail("SCHEMA")
        return int(value)
    if isinstance(value, list):
        return [_json_measurement_value(item) for item in value]
    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        return {key: _json_measurement_value(item) for key, item in value.items()}
    _fail("SCHEMA")


def _admitted_document(document, schemas):
    outcome = admit_measurement_document(document, schemas)
    if outcome != "ADMIT":
        _fail(outcome)
    return document


def create_measurement_document(library, timing, measurements, schemas):
    """Assemble admitted declarations and derive only missing canonical fields.

    Present observations must supply their exact value, uncertainty, source
    and references. Unavailable observations never receive numeric fields.
    Caller-owned records are not modified; supplied canonical fields are
    validated rather than overwritten.
    """
    document = _json_measurement_value({
        "format": "oaif.measurement-document/1", "semanticLibrary": library,
        "timing": timing, "measurements": measurements,
    })
    library = document["semanticLibrary"]
    for outcome in (admit_semantic_library(library, schemas["semantic-library"]),
                    admit_timing_document(document["timing"], schemas["timing"])):
        if outcome != "ADMIT":
            _fail(outcome)
    if not isinstance(document["measurements"], list):
        _fail("SCHEMA")
    quantities = {row["id"]: row for row in library["quantities"]}
    for item in document["measurements"]:
        if not isinstance(item, dict):
            _fail("SCHEMA")
        if item.get("quality") not in ("measured", "estimated"):
            continue
        if "canonicalValue" in item and "canonicalUncertainty" in item:
            continue
        if not all(key in item for key in ("quantity", "unit", "referenceFrame", "value",
                                           "absoluteUncertainty")):
            _fail("SCHEMA")
        if not isinstance(item["quantity"], str) or not isinstance(item["unit"], str):
            _fail("SCHEMA")
        quantity = _lookup(quantities, item["quantity"], "MEAS_QUANTITY")
        frame = item["referenceFrame"]
        converted = convert_measurement_wire(
            item["value"], item["absoluteUncertainty"], library, item["quantity"],
            item["unit"], quantity["unit"], source_frame=frame, target_frame=frame)
        item.setdefault("canonicalValue", converted["value"])
        item.setdefault("canonicalUncertainty", converted["absoluteUncertainty"])
    return _admitted_document(document, schemas)


def import_measurement_document(data, schemas):
    """Decode an offline OAIF JSON artifact and admit the complete document."""
    return _admitted_document(_json_measurement_value(decode_document(data)), schemas)


def export_measurement_document(document, schemas):
    """Return UTF-8 JSON bytes after admission; no canonical byte identity asserted."""
    document = _admitted_document(_json_measurement_value(document), schemas)
    data = (json.dumps(document, ensure_ascii=True, allow_nan=False, indent=2) + "\n").encode("utf-8")
    import_measurement_document(data, schemas)
    return data
