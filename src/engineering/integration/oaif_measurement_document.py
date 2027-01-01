# SPDX-License-Identifier: Apache-2.0
"""Exact numerical admission of fictional or declared physical measurements."""
from fractions import Fraction
from .oaif_native import ContractValueError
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
