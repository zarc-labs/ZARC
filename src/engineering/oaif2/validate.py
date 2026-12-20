# SPDX-License-Identifier: Apache-2.0
"""Structural validation of OAIF 2.0.0 documents against the pinned schemas.

ZARC does not depend on `jsonschema` (`pyproject.toml` declares no runtime
dependencies; `jsonschema` appears only in the CI verification environment
files, which must not leak into product code). Rather than add a dependency,
this module implements exactly the draft 2020-12 keyword subset the six pinned
schema artifacts actually use, and refuses any schema reaching for a keyword
outside it, so an unimplemented keyword is a loud error instead of a silently
unenforced constraint:

    $defs, $id, $ref, $schema, additionalProperties, const, description, enum,
    items, maxItems, maxLength, maxProperties, maximum, minItems, minLength,
    minProperties, minimum, oneOf, pattern, properties, propertyNames, required,
    title, type, uniqueItems

Explicitly unsupported, because the pinned schemas never use them: allOf,
anyOf, not, if/then/else, dependentSchemas, dependentRequired, prefixItems,
contains, format, multipleOf, exclusiveMinimum, exclusiveMaximum, unevaluated*,
patternProperties, draft-07 array-form `items`, type `number`, and remote
`$ref` resolution (only same-document `#/$defs/...` pointers are honoured).

Validation is structural only. The profile obligations in `schemas/profiles.json`
cannot be expressed in this subset, so `model.py` enforces them separately.
"""
from __future__ import annotations

import re
from typing import Any

from engineering.oaif2.canonical import canonical

SUPPORTED_KEYWORDS = frozenset(
    {
        "$defs", "$id", "$ref", "$schema", "additionalProperties", "const",
        "description", "enum", "items", "maxItems", "maxLength", "maxProperties",
        "maximum", "minItems", "minLength", "minProperties", "minimum", "oneOf",
        "pattern", "properties", "propertyNames", "required", "title", "type",
        "uniqueItems",
    }
)

_PRIMITIVES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}

#: `integer` sits on top of the Python-mapped primitives; `number` is
#: deliberately absent because OAIF structural numbers are integers only.
TYPE_NAMES = frozenset(_PRIMITIVES) | {"integer"}


class SchemaError(ValueError):
    """The schema itself is outside what this validator implements."""


class ValidationError(ValueError):
    """The document is structurally invalid; `errors` carries every finding."""

    def __init__(self, path: str, errors: list[str]) -> None:
        self.path = path
        self.errors = list(errors)
        summary = "; ".join(self.errors[:8])
        if len(self.errors) > 8:
            summary += f"; (+{len(self.errors) - 8} more)"
        super().__init__(f"{path}: {summary}")


def _schema_type(schema: Any, location: str) -> None:
    label = schema.get("type")
    if label is None:
        return
    labels = [label] if isinstance(label, str) else label
    if not isinstance(labels, list) or not labels:
        raise SchemaError(f"{location}: type must be a name or non-empty list")
    for name in labels:
        if not isinstance(name, str) or name not in TYPE_NAMES:
            raise SchemaError(f"{location}: unsupported type {name!r}")


#: Containers whose values are subschemas keyed by name, and those that are
#: themselves subschemas. A keyword outside these and `LIST_CONTAINERS` is a
#: plain constraint, so `schema_keywords` can report a schema's true footprint.
MAP_CONTAINERS = ("properties", "patternProperties", "$defs", "definitions", "dependentSchemas")
LIST_CONTAINERS = ("allOf", "anyOf", "oneOf", "prefixItems")
SUB_CONTAINERS = ("items", "additionalProperties", "additionalItems", "contains",
                  "propertyNames", "if", "then", "else", "not", "unevaluatedItems",
                  "unevaluatedProperties")


def schema_keywords(schema: Any) -> set[str]:
    """Every keyword used anywhere in `schema`, including inside unsupported containers.

    The pinned-schema gate asserts the result is a subset of `SUPPORTED_KEYWORDS`;
    walking the containers a real schema can hide subschemas in is what makes an
    unimplemented keyword impossible to smuggle past that assertion.
    """
    found: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, bool) or not isinstance(node, dict):
            return
        found.update(key for key in node if isinstance(key, str))
        for key in MAP_CONTAINERS:
            child = node.get(key)
            if isinstance(child, dict):
                for sub in child.values():
                    walk(sub)
        for key in LIST_CONTAINERS:
            child = node.get(key)
            if isinstance(child, list):
                for sub in child:
                    walk(sub)
        for key in SUB_CONTAINERS:
            walk(node.get(key))

    walk(schema)
    return found


def check_schema(schema: Any, location: str = "$") -> None:
    """Refuse a schema that uses a keyword or form this validator lacks."""
    if isinstance(schema, bool):
        return
    if not isinstance(schema, dict):
        raise SchemaError(f"{location}: schema must be an object or boolean")
    for keyword in sorted(schema):
        if keyword not in SUPPORTED_KEYWORDS:
            raise SchemaError(f"{location}: unsupported keyword {keyword!r}")
    _schema_type(schema, location)
    if "items" in schema:
        if isinstance(schema["items"], list):
            raise SchemaError(f"{location}: tuple-form items is not in the OAIF subset")
        check_schema(schema["items"], f"{location}.items")
    if "properties" in schema:
        if not isinstance(schema["properties"], dict):
            raise SchemaError(f"{location}: properties must be an object")
        for name, child in schema["properties"].items():
            check_schema(child, f"{location}.properties.{name}")
    if "$defs" in schema:
        if not isinstance(schema["$defs"], dict):
            raise SchemaError(f"{location}: $defs must be an object")
        for name, child in schema["$defs"].items():
            check_schema(child, f"{location}.$defs.{name}")
    if "additionalProperties" in schema and isinstance(schema["additionalProperties"], dict):
        check_schema(schema["additionalProperties"], f"{location}.additionalProperties")
    if "propertyNames" in schema:
        check_schema(schema["propertyNames"], f"{location}.propertyNames")
    for branch in schema.get("oneOf", []):
        check_schema(branch, f"{location}.oneOf")
    if "pattern" in schema:
        try:
            re.compile(schema["pattern"])
        except re.error as exc:
            raise SchemaError(f"{location}.pattern: {exc}") from None


def resolve_ref(root: dict, ref: str, location: str) -> dict:
    """Follow a same-document pointer; remote references are out of scope."""
    if not ref.startswith("#/"):
        raise SchemaError(f"{location}: only local $ref is supported, got {ref!r}")
    node: Any = root
    for token in ref[2:].split("/"):
        key = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or key not in node:
            raise SchemaError(f"{location}: unresolved $ref {ref!r}")
        node = node[key]
    if not isinstance(node, dict):
        raise SchemaError(f"{location}: $ref {ref!r} does not select a schema object")
    return node


def _kind(instance: Any) -> str:
    if instance is None:
        return "null"
    if isinstance(instance, bool):
        return "boolean"
    if isinstance(instance, int):
        return "integer"
    return type(instance).__name__


def _literal(instance: Any) -> str:
    if isinstance(instance, str):
        shown = instance if len(instance) <= 40 else instance[:37] + "..."
        return f"{shown!r}"
    return f"{_kind(instance)} {instance!r}"


def _matches(label: str, instance: Any) -> bool:
    if label == "integer":
        return isinstance(instance, int) and not isinstance(instance, bool)
    if label == "boolean":
        return isinstance(instance, bool)
    return isinstance(instance, _PRIMITIVES[label])


def _same_value(instance: Any, expected: Any) -> bool:
    """Equality for const/enum with JSON Schema's type discrimination.

    Python's `==` makes `True` satisfy `{"const": 1}`; draft 2020-12 treats
    booleans and numbers as type-distinct, so a bool is never equal to a
    non-bool and vice versa.
    """
    if isinstance(instance, bool) != isinstance(expected, bool):
        return False
    return instance == expected


def _fail(errors: list[str], location: str, keyword: str, message: str) -> None:
    errors.append(f"{location}: {keyword}: {message}")


def _validate(instance: Any, schema: dict, root: dict, location: str, errors: list[str]) -> None:
    if "$ref" in schema:
        _validate(instance, resolve_ref(root, schema["$ref"], location), root, location, errors)
    label = schema.get("type")
    if label is not None:
        labels = [label] if isinstance(label, str) else label
        if not any(_matches(name, instance) for name in labels):
            _fail(errors, location, "type",
                  f"expected {'|'.join(labels)}, got {_kind(instance)}")
            return
    if "const" in schema and not _same_value(instance, schema["const"]):
        _fail(errors, location, "const", f"expected {schema['const']!r}, got {_kind(instance)}")
    if "enum" in schema and not any(_same_value(instance, option) for option in schema["enum"]):
        _fail(errors, location, "enum", f"{_literal(instance)} is not declared")
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            _fail(errors, location, "minLength", f"{len(instance)} < {schema['minLength']}")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            _fail(errors, location, "maxLength", f"{len(instance)} > {schema['maxLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            _fail(errors, location, "pattern", f"{_literal(instance)} does not match")
    elif isinstance(instance, int) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            _fail(errors, location, "minimum", f"{instance} < {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            _fail(errors, location, "maximum", f"{instance} > {schema['maximum']}")
    if isinstance(instance, dict):
        for name in schema.get("required", []):
            if name not in instance:
                _fail(errors, location, "required", f"missing {name!r}")
        declared = schema.get("properties", {})
        extras = sorted(key for key in instance if key not in declared)
        allowance = schema.get("additionalProperties")
        if allowance is False and extras:
            _fail(errors, location, "additionalProperties", "undeclared " + ", ".join(extras))
        elif isinstance(allowance, dict):
            for key in extras:
                _validate(instance[key], allowance, root, f"{location}.{key}", errors)
        for key, child in instance.items():
            if key in declared:
                _validate(child, declared[key], root, f"{location}.{key}", errors)
        names = schema.get("propertyNames")
        if isinstance(names, dict):
            for key in instance:
                _validate(key, names, root, f"{location}.<name {key}>", errors)
        if "minProperties" in schema and len(instance) < schema["minProperties"]:
            _fail(errors, location, "minProperties", f"{len(instance)} < {schema['minProperties']}")
        if "maxProperties" in schema and len(instance) > schema["maxProperties"]:
            _fail(errors, location, "maxProperties", f"{len(instance)} > {schema['maxProperties']}")
    if isinstance(instance, list):
        items = schema.get("items")
        if isinstance(items, dict):
            for position, child in enumerate(instance):
                _validate(child, items, root, f"{location}[{position}]", errors)
        if "minItems" in schema and len(instance) < schema["minItems"]:
            _fail(errors, location, "minItems", f"{len(instance)} < {schema['minItems']}")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            _fail(errors, location, "maxItems", f"{len(instance)} > {schema['maxItems']}")
        if schema.get("uniqueItems"):
            seen: set[str] = set()
            for position, child in enumerate(instance):
                token = canonical(child).decode("utf-8")
                if token in seen:
                    _fail(errors, location, "uniqueItems", f"position {position} repeats an entry")
                    break
                seen.add(token)
    branches = schema.get("oneOf")
    if branches is not None:
        passed = []
        for position, branch in enumerate(branches):
            probe: list[str] = []
            _validate(instance, branch, root, location, probe)
            if not probe:
                passed.append(position)
        if len(passed) != 1:
            _fail(errors, location, "oneOf",
                  f"branches {passed} match, expected exactly one of {len(branches)}")


def validate(instance: Any, schema: dict, *, location: str = "$") -> list[str]:
    """Return every structural finding; an empty list means the document is valid."""
    check_schema(schema)
    errors: list[str] = []
    _validate(instance, schema, schema, location, errors)
    return errors


def validate_document(document: Any, schema: dict, path: str) -> None:
    """Raise `ValidationError` unless `document` satisfies `schema`."""
    errors = validate(document, schema)
    if errors:
        raise ValidationError(path, errors)


__all__ = ["LIST_CONTAINERS", "MAP_CONTAINERS", "SUB_CONTAINERS", "SUPPORTED_KEYWORDS",
           "TYPE_NAMES", "SchemaError", "ValidationError", "check_schema", "resolve_ref",
           "schema_keywords", "validate", "validate_document"]
