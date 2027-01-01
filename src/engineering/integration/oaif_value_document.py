# SPDX-License-Identifier: Apache-2.0
"""Native parsed typed engineering values against supplied frozen OAIF schemas."""
import re
from math import prod
from .oaif_native import (
    ContractValueError, bounded_text, integer_value, float_bits, rational_value,
)
from .oaif_semantics import admit_semantic_library
from .oaif_timing import admit_timing_document

INTEGER = ("int8","int16","int32","int64","uint8","uint16","uint32","uint64")


def _fail(code):
    raise ContractValueError(code, "Typed engineering value refused")


def _scalar(value):
    if not isinstance(value, str) or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
        _fail("VALUE_TYPE")


def _octets(value, bounded=False, maximum=None):
    if not isinstance(value, list) or any(type(item) is not int for item in value):
        _fail("VALUE_TYPE")
    if bounded and (len(value) > maximum or any(not 0 <= item <= 255 for item in value)):
        _fail("VALUE_LENGTH")
    if any(not 0 <= item <= 255 for item in value):
        _fail("VALUE_TYPE")


def _enum(value, declaration):
    code = "VALUE_ENUM" if declaration["kind"] == "enum" else "VALUE_FLAGS"
    if not isinstance(value, str) or re.fullmatch(r"0|[1-9][0-9]{0,19}", value) is None:
        _fail(code)
    n = int(value)
    if n >= 2**declaration["bits"]:
        _fail(code)
    symbols = [int(s["value"]) for s in declaration["symbols"]]
    if declaration["kind"] == "enum":
        if n not in symbols:
            _fail(code)
    else:
        mask = 0
        for bit in symbols:
            mask |= bit
        if n & ~mask:
            _fail(code)


def _values(token, value, types, clocks):
    tasks = [(token,value)]
    while tasks:
        token, value = tasks.pop()
        if token in INTEGER or token == "duration":
            integer_value(value, token)
        elif token in ("float16","float32","float64"):
            float_bits(value, token)
        elif token == "bool":
            if type(value) is not bool:
                _fail("VALUE_TYPE")
        elif token == "string":
            _scalar(value)
        elif token == "bytes":
            _octets(value)
        elif token == "timestamp":
            if not isinstance(value, dict) or set(value) != {"clock","ticks"}:
                _fail("VALUE_CLOCK")
            if not isinstance(value["clock"], str) or value["clock"] not in clocks:
                _fail("VALUE_CLOCK")
            try:
                integer_value(value["ticks"], "int64")
            except ContractValueError:
                _fail("VALUE_CLOCK")
        elif token.startswith("@") and token[1:] in types:
            declaration = types[token[1:]]
            kind = declaration["kind"]
            if kind in ("enum","flags"):
                _enum(value, declaration)
            elif kind == "fixed":
                integer_value(value, declaration["storage"])
            elif kind == "boundedText":
                if not isinstance(value, str):
                    _fail("VALUE_LENGTH")
                bounded_text(value, declaration["maxUtf8Bytes"])
            elif kind == "boundedBytes":
                _octets(value, True, declaration["maxBytes"])
            elif kind == "rational":
                rational_value(value)
            elif kind == "record":
                if not isinstance(value, dict):
                    _fail("VALUE_RECORD")
                fields = {f["name"]: f for f in declaration["fields"]}
                required = {name for name,f in fields.items() if not f["optional"]}
                if not required <= set(value) <= set(fields):
                    _fail("VALUE_RECORD")
                tasks.extend((fields[name]["type"], item) for name,item in value.items())
            elif kind in ("array","sequence","tensor"):
                if not isinstance(value, list):
                    _fail("VALUE_LENGTH")
                count = len(value)
                if (kind == "array" and count != declaration["length"] or
                    kind == "sequence" and count > declaration["maxLength"] or
                    kind == "tensor" and count != prod(declaration["shape"])):
                    _fail("VALUE_LENGTH")
                tasks.extend((declaration["element"], item) for item in value)
            elif kind == "optional":
                if value is not None:
                    tasks.append((declaration["element"],value))
            elif kind == "variant":
                if not isinstance(value, dict) or set(value) != {"tag","value"}:
                    _fail("VALUE_VARIANT")
                selected = next((a for a in declaration["alternatives"] if a["tag"] == value["tag"]),None)
                if selected is None:
                    _fail("VALUE_VARIANT")
                tasks.append((selected["type"],value["value"]))
            elif kind == "map":
                if not isinstance(value, dict) or len(value) > declaration["maxEntries"]:
                    _fail("VALUE_MAP")
                for key in value:
                    try:
                        if not key:
                            _fail("VALUE_MAP")
                        bounded_text(key,declaration["maxKeyUtf8Bytes"])
                    except ContractValueError:
                        _fail("VALUE_MAP")
                tasks.extend((declaration["valueType"],item) for item in value.values())
            else:
                _fail("VALUE_TYPE")
        else:
            _fail("VALUE_TYPE")


def admit_value_document(document, schemas):
    """Use only the supplied release schemas; original-byte admission is separate."""
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource

    registry = Registry().with_resources(
        (schema["$id"],Resource.from_contents(schema)) for schema in schemas.values()
    )
    if not Draft202012Validator(schemas["value-document"],registry=registry).is_valid(document):
        return "SCHEMA"
    library = document["semanticLibrary"]
    outcome = admit_semantic_library(library,schemas["semantic-library"])
    if outcome != "ADMIT":
        return outcome
    timing = document.get("timing")
    if timing is not None:
        outcome = admit_timing_document(timing,schemas["timing"])
        if outcome != "ADMIT":
            return outcome
    types = {item["id"]:item for item in library["types"]}
    clocks = {item["id"] for item in timing["clocks"]} if timing is not None else set()
    entries = document["entries"]
    if len({item["id"] for item in entries}) != len(entries):
        return "VALUE_DUPLICATE"
    try:
        for entry in entries:
            _values(entry["type"],entry["value"],types,clocks)
        return "ADMIT"
    except ContractValueError as error:
        return error.code
