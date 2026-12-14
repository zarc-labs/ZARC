"""A small, strict JSON Schema validator for the H0 contract surface.

Only the keywords used by ``interfaces/schemas/local-engineering`` are accepted. Unknown keywords fail
validation of the schema itself, which prevents silent typos in contracts.
This keeps the prototype dependency-free and offline.
"""

from __future__ import annotations

import math
import re
from datetime import date, datetime
from typing import Any, Iterable

from .serialization import canonical_bytes


class SchemaDefinitionError(ValueError):
    """The schema itself is malformed or uses an unsupported keyword."""


_ALLOWED = {
    "$schema",
    "$id",
    "$ref",
    "$defs",
    "definitions",
    "title",
    "description",
    "type",
    "required",
    "properties",
    "additionalProperties",
    "items",
    "enum",
    "const",
    "pattern",
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minItems",
    "maxItems",
    "uniqueItems",
    "oneOf",
    "anyOf",
    "allOf",
    "format",
    "default",
    "examples",
    "deprecated",
    "x-known-values",
    "x-note",
    "x-scope",
}


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    raise SchemaDefinitionError(f"unsupported instance type: {type(value)!r}")


def _matches_type(value: Any, expected: str) -> bool:
    actual = _json_type(value)
    if expected == "number":
        return actual in ("integer", "number")
    return actual == expected


def _resolve_pointer(root: Any, ref: str) -> Any:
    if not ref.startswith("#/"):
        raise SchemaDefinitionError(f"only local $ref values are supported: {ref}")
    node = root
    for token in ref[2:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or token not in node:
            raise SchemaDefinitionError(f"unresolvable $ref: {ref}")
        node = node[token]
    return node


def _check_schema_keywords(schema: Any, where: str = "$") -> None:
    if isinstance(schema, bool):
        return
    if not isinstance(schema, dict):
        raise SchemaDefinitionError(f"{where}: schema must be an object or boolean")
    unknown = set(schema) - _ALLOWED
    if unknown:
        raise SchemaDefinitionError(f"{where}: unsupported keywords {sorted(unknown)}")
    for key in ("exclusiveMinimum", "exclusiveMaximum"):
        if key in schema:
            bound = schema[key]
            if (isinstance(bound, bool) or not isinstance(bound, (int, float))
                    or (isinstance(bound, float) and not math.isfinite(bound))):
                raise SchemaDefinitionError(f"{where}/{key}: must be a finite number")
    for key in ("properties", "$defs", "definitions"):
        if key in schema:
            if not isinstance(schema[key], dict):
                raise SchemaDefinitionError(f"{where}/{key}: must be an object")
            for name, child in schema[key].items():
                _check_schema_keywords(child, f"{where}/{key}/{name}")
    if "additionalProperties" in schema and isinstance(schema["additionalProperties"], dict):
        _check_schema_keywords(schema["additionalProperties"], f"{where}/additionalProperties")
    if "items" in schema:
        _check_schema_keywords(schema["items"], f"{where}/items")
    for key in ("oneOf", "anyOf", "allOf"):
        if key in schema:
            if not isinstance(schema[key], list) or not schema[key]:
                raise SchemaDefinitionError(f"{where}/{key}: must be a non-empty array")
            for index, child in enumerate(schema[key]):
                _check_schema_keywords(child, f"{where}/{key}/{index}")


def _format_ok(value: str, fmt: str) -> bool:
    try:
        if fmt == "date":
            date.fromisoformat(value)
        elif fmt == "date-time":
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        else:
            return True
    except ValueError:
        return False
    return True


def _validate(
    value: Any,
    schema: Any,
    root: Any,
    path: str,
    errors: list[str],
) -> None:
    if schema is True:
        return
    if schema is False:
        errors.append(f"{path}: value is not permitted")
        return
    if "$ref" in schema:
        _validate(value, _resolve_pointer(root, schema["$ref"]), root, path, errors)
        # A $ref is exclusive in this subset.
        return

    if "type" in schema:
        expected = schema["type"]
        expected_list = expected if isinstance(expected, list) else [expected]
        if not any(_matches_type(value, item) for item in expected_list):
            errors.append(f"{path}: expected type {expected_list}, got {_json_type(value)}")
            return

    if "const" in schema and canonical_bytes(value) != canonical_bytes(schema["const"]):
        errors.append(f"{path}: expected constant {schema['const']!r}")
    if "enum" in schema:
        allowed = [canonical_bytes(item) for item in schema["enum"]]
        if canonical_bytes(value) not in allowed:
            errors.append(f"{path}: {value!r} is not one of {schema['enum']!r}")

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']} characters")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: longer than {schema['maxLength']} characters")
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            errors.append(f"{path}: does not match pattern {schema['pattern']!r}")
        if "format" in schema and not _format_ok(value, schema["format"]):
            errors.append(f"{path}: invalid {schema['format']} value")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: less than minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: greater than maximum {schema['maximum']}")
        if "exclusiveMinimum" in schema and not value > schema["exclusiveMinimum"]:
            errors.append(f"{path}: not above exclusive minimum {schema['exclusiveMinimum']}")
        if "exclusiveMaximum" in schema and not value < schema["exclusiveMaximum"]:
            errors.append(f"{path}: not below exclusive maximum {schema['exclusiveMaximum']}")

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: more than {schema['maxItems']} items")
        if schema.get("uniqueItems"):
            encoded = [canonical_bytes(item) for item in value]
            if len(set(encoded)) != len(encoded):
                errors.append(f"{path}: items are not unique")
        if "items" in schema:
            for index, item in enumerate(value):
                _validate(item, schema["items"], root, f"{path}[{index}]", errors)

    if isinstance(value, dict):
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        for name in required:
            if name not in value:
                errors.append(f"{path}: missing required property {name!r}")
        additional = schema.get("additionalProperties", True)
        for name, item in value.items():
            if name in properties:
                _validate(item, properties[name], root, f"{path}.{name}", errors)
            elif additional is False:
                errors.append(f"{path}: unexpected property {name!r}")
            elif isinstance(additional, dict):
                _validate(item, additional, root, f"{path}.{name}", errors)

    for key in ("allOf", "anyOf", "oneOf"):
        if key not in schema:
            continue
        branches = schema[key]
        branch_errors: list[list[str]] = []
        for branch in branches:
            local: list[str] = []
            _validate(value, branch, root, path, local)
            branch_errors.append(local)
        if key == "allOf":
            for local in branch_errors:
                errors.extend(local)
        elif key == "anyOf":
            if all(local for local in branch_errors):
                errors.append(f"{path}: does not satisfy anyOf")
        else:  # oneOf
            passing = [local for local in branch_errors if not local]
            if len(passing) != 1:
                errors.append(f"{path}: expected exactly one oneOf branch, {len(passing)} matched")


def validate(value: Any, schema: dict, path: str = "$") -> list[str]:
    """Return a list of human-readable validation errors; empty means valid."""
    _check_schema_keywords(schema)
    errors: list[str] = []
    _validate(value, schema, schema, path, errors)
    return errors


def known_values(schema: dict, property_name: str) -> Iterable[str] | None:
    """Read the ``x-known-values`` annotation for an optional property."""
    prop = schema.get("properties", {}).get(property_name)
    if isinstance(prop, dict):
        values = prop.get("x-known-values")
        if isinstance(values, list):
            return values
    return None
