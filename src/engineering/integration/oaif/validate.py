# SPDX-License-Identifier: Apache-2.0
"""Structural validation of OAIF 2.0.0 documents against the pinned schemas.

ZARC does not depend on `jsonschema` (`pyproject.toml` declares no runtime
dependencies; `jsonschema` appears only in the CI verification environment
files, which must not leak into product code). Rather than add a dependency,
this module implements exactly the draft 2020-12 keyword subset the six pinned
schema artifacts actually use, plus the in-place applicators OAIF's wider record
grammars rely on, and refuses any schema reaching for a keyword outside it, so an
unimplemented keyword is a loud error instead of a silently unenforced constraint:

    $comment, $defs, $id, $ref, $schema, additionalProperties, allOf, anyOf,
    const, default, description, else, enum, if, items, maxItems, maxLength,
    maxProperties, maximum, minItems, minLength, minProperties, minimum, not,
    oneOf, pattern, properties, propertyNames, required, then, title, type,
    uniqueItems

Explicitly unsupported, because no schema this repository verifies against needs
them and an unimplemented assertion must stay a loud error rather than a silent
pass: dependentSchemas, dependentRequired, contains, format, multipleOf,
exclusiveMinimum, exclusiveMaximum, unevaluated*, patternProperties, draft-07
array-form `items` and type `number`.

Cross-document `$ref` is supported only through the pinned corpus: a caller that
wants it passes `registry`, an alias-to-document mapping built from the digest
verified vendored schemas (`contracts.schema_registry`). With no registry the
resolver still refuses any reference that leaves the document, exactly as it
always did, so a caller that has not pinned a corpus cannot silently validate
against bytes it did not hash. The vendored `review-payload.schema.json`
references `value.schema.json` whole rather than restating it, which is why a
bare sibling reference has to resolve rather than become a refusal of the
document that carries it.

`allOf`, `anyOf`, `not` and `if`/`then`/`else` are implemented because OAIF does
publish record grammars that use them: the vendored `oaif200-candidate/schemas/`
tree carries `binding-catalog.schema.json` and `qualification.schema.json`, and
four of the schemas OAIF publishes at 4.0.0 use these keywords. Until this module
implemented them, `check_schema` refused those files, so a document in any of
those families could not be structurally validated at all: ZARC carried the bytes
of eight of its thirteen vendored schema families with no enforcement behind them.
`$comment` and `default` are accepted as pure annotations, which is what draft
2020-12 makes them; they constrain nothing and `tests/test_oaif2_validate_keywords.py`
asserts that accepting them cannot turn an invalid document valid.

Validation is structural only. The profile obligations in `schemas/profiles.json`
cannot be expressed in this subset, so `model.py` enforces them separately.
"""
from __future__ import annotations

import re
from typing import Any, Mapping
from urllib.parse import urljoin

from engineering.integration.oaif.canonical import canonical

SUPPORTED_KEYWORDS = frozenset(
    {
        "$defs", "$id", "$comment", "$ref", "$schema", "additionalProperties", "allOf",
        "anyOf", "const", "default", "description", "else", "enum", "if", "items",
        "maxItems", "maxLength", "maxProperties", "maximum", "minItems", "minLength",
        "minProperties", "minimum", "not", "oneOf", "pattern", "properties",
        "propertyNames", "required", "then", "title", "type", "uniqueItems",
    }
)

#: Keywords draft 2020-12 defines as annotations. They are accepted, carried and
#: never asserted; a schema that relies on one for a constraint is not being
#: weakened by this module, it is using a keyword that means nothing to any
#: validator.
ANNOTATION_KEYWORDS = frozenset({"$comment", "default", "description", "title"})

#: Vendor-extension members the pinned OAIF 6.0.0 schemas actually declare. Draft 2020-12
#: assigns an unrecognised keyword no assertion meaning, so these carry the same posture as
#: `ANNOTATION_KEYWORDS`: accepted, carried, never enforced.
#:
#: They are enumerated one by one rather than matched on the `x-` prefix deliberately. A prefix
#: rule would silently admit any future `x-oaif-*` member, which is exactly the failure this
#: module was written to refuse — a schema reaching for a keyword this validator does not
#: implement. With an explicit list, an added extension keyword fails closed as a `SchemaError`
#: and has to be read before it is carried.
#: `tests/test_oaif_validate_keywords.py` re-derives this set from the vendored schema bytes and
#: fails on drift in both directions, so the list cannot quietly grow stale in either direction.
#: Measured at the pinned commit: both appear once, at the root of
#: `schemas/interface.schema.json`, and no 6.0.0 specification text gives either a constraint.
UPSTREAM_EXTENSION_KEYWORDS = frozenset({"x-oaif-grammar-identity", "x-oaif-normative-status"})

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

    The pinned-schema gate asserts the result is a subset of `SUPPORTED_KEYWORDS` plus the
    declared `UPSTREAM_EXTENSION_KEYWORDS`; walking the containers a real schema can hide
    subschemas in is what makes an unimplemented keyword impossible to smuggle past that
    assertion.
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
        if keyword not in SUPPORTED_KEYWORDS and keyword not in UPSTREAM_EXTENSION_KEYWORDS:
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
    for keyword in ("allOf", "anyOf", "oneOf"):
        if keyword in schema:
            branches = schema[keyword]
            if not isinstance(branches, list) or not branches:
                raise SchemaError(f"{location}: {keyword} must be a non-empty array")
            for position, branch in enumerate(branches):
                check_schema(branch, f"{location}.{keyword}[{position}]")
    if "not" in schema:
        check_schema(schema["not"], f"{location}.not")
    for keyword in ("if", "then", "else"):
        if keyword in schema:
            check_schema(schema[keyword], f"{location}.{keyword}")
    if "if" not in schema and ("then" in schema or "else" in schema):
        raise SchemaError(f"{location}: then/else without if has no meaning in this subset")
    if "$comment" in schema and not isinstance(schema["$comment"], str):
        raise SchemaError(f"{location}: $comment must be a string")
    if "pattern" in schema:
        try:
            re.compile(schema["pattern"])
        except re.error as exc:
            raise SchemaError(f"{location}.pattern: {exc}") from None


def _pointer(document: dict, target: str, ref: str, location: str) -> dict:
    """Follow a JSON Pointer, given without its leading slash, inside `document`."""
    node: Any = document
    for token in target.split("/"):
        key = token.replace("~1", "/").replace("~0", "~")
        if not token or not isinstance(node, dict) or key not in node:
            raise SchemaError(f"{location}: unresolved $ref {ref!r}")
        node = node[key]
    if not isinstance(node, dict):
        raise SchemaError(f"{location}: $ref {ref!r} does not select a schema object")
    return node


def _anchored(fragment: str) -> str:
    """The pointer part of a `$ref`, stripped of the leading slash draft 2020-12 writes."""
    if not fragment:
        return ""
    return fragment[1:] if fragment.startswith("/") else fragment


def _lookup_document(root: dict, base: str, ref: str, location: str,
                     registry: Mapping[str, Any]) -> tuple[dict, str]:
    """The pinned document a relative `$ref` names, and the alias it was found under.

    The reference is resolved against the referencing document's own `$id`, which is what
    draft 2020-12 makes a base URI mean, and the bare leaf name is tried first so a corpus
    that ships `schemas/a.json` and `schemas/b.json` still resolves `b.json` when a vendored
    copy carries an `$id` host that differs from the one the reference was written against.
    Nothing is fetched: an alias that is not in the registry is a refusal, so a reference can
    only ever land on bytes the caller hashed.
    """
    identifier = root.get("$id") if isinstance(root, dict) else None
    for alias in filter(None, (base, urljoin(identifier, base) if isinstance(identifier, str) else None)):
        document = registry.get(alias)
        if document is not None:
            if not isinstance(document, dict):
                raise SchemaError(f"{location}: $ref {ref!r} resolves to {alias!r}, which is not a schema object")
            return document, alias
    raise SchemaError(f"{location}: $ref {ref!r} resolves to {base!r}, which is not a document in the "
                      f"pinned corpus registry ({len(registry)} aliases offered)")


def resolve_target(root: dict, ref: str, location: str, *, registry: Mapping[str, Any] | None = None,
                   stack: tuple[str, ...] = ()) -> tuple[dict, dict, tuple[str, ...]]:
    """The referenced schema, the document that declares it, and the stack that reached it.

    The document travels with the target because a pointer inside a referenced schema is
    relative to *that* schema's root: carrying the original root across the hop would read a
    `#/...` in the referenced file against the wrong document and answer from whatever
    coincidentally shares a name.
    """
    if not isinstance(ref, str) or not ref:
        raise SchemaError(f"{location}: $ref must be a non-empty string")
    base, _, fragment = ref.partition("#")
    if not base:
        if not fragment.startswith("/"):
            # A bare `#` re-selects the schema that declares it, which recurses forever on a
            # `$ref`-only subschema. It has never been honoured here and still is not.
            raise SchemaError(f"{location}: only a local $ref pointer is supported, got {ref!r}")
        return _pointer(root, fragment[1:], ref, location), root, stack
    if registry is None:
        raise SchemaError(f"{location}: $ref {ref!r} leaves the document and no pinned corpus "
                          f"registry was supplied")
    document, alias = _lookup_document(root, base, ref, location, registry)
    if alias in stack:
        # Re-entry would recurse per instance node rather than per schema node, so it is a
        # refusal here, not a shared-subschema optimisation to be worked around.
        raise SchemaError(f"{location}: $ref {ref!r} revisits {alias!r}; a reference cycle in the "
                          f"pinned corpus is refused rather than followed")
    check_schema(document, f"{location}<{alias}>")
    node = document if not fragment else _pointer(document, _anchored(fragment), ref, location)
    return node, document, (*stack, alias)


def resolve_ref(root: dict, ref: str, location: str, *, registry: Mapping[str, Any] | None = None) -> dict:
    """Follow one reference to the schema it selects; `resolve_target` carries the full answer.

    With no `registry` this keeps the historical posture: a same-document `#/` pointer
    resolves and anything else is a loud `SchemaError`, never a silent pass.
    """
    return resolve_target(root, ref, location, registry=registry)[0]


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


def _satisfies(instance: Any, schema: Any, root: dict, location: str, *,
               registry: Mapping[str, Any] | None = None, stack: tuple[str, ...] = ()) -> bool:
    """Whether `instance` validates against `schema`, discarding the findings.

    The applicator keywords need a boolean judgement, and draft 2020-12 defines it
    as "no errors from that subschema", so an unsupported keyword inside an applied
    branch still reaches `check_schema` and refuses loudly rather than reading false.
    """
    probe: list[str] = []
    _validate(instance, schema, root, location, probe, registry=registry, stack=stack)
    return not probe


def _validate(instance: Any, schema: Any, root: dict, location: str, errors: list[str], *,
              registry: Mapping[str, Any] | None = None, stack: tuple[str, ...] = ()) -> None:
    # A boolean schema is legal in draft 2020-12 (`true` accepts anything, `false`
    # accepts nothing) and OAIF uses it for `additionalProperties`, so the in-place
    # applicators below have to carry the same meaning rather than crash on it.
    if schema is True:
        return
    if schema is False:
        _fail(errors, location, "schema", "the subschema is `false`, which refuses every instance")
        return
    if "$ref" in schema:
        target, target_root, target_stack = resolve_target(
            root, schema["$ref"], location, registry=registry, stack=stack)
        _validate(instance, target, target_root, location, errors,
                  registry=registry, stack=target_stack)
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
                _validate(instance[key], allowance, root, f"{location}.{key}", errors,
                          registry=registry, stack=stack)
        for key, child in instance.items():
            if key in declared:
                _validate(child, declared[key], root, f"{location}.{key}", errors,
                          registry=registry, stack=stack)
        names = schema.get("propertyNames")
        if isinstance(names, dict):
            for key in instance:
                _validate(key, names, root, f"{location}.<name {key}>", errors,
                          registry=registry, stack=stack)
        if "minProperties" in schema and len(instance) < schema["minProperties"]:
            _fail(errors, location, "minProperties", f"{len(instance)} < {schema['minProperties']}")
        if "maxProperties" in schema and len(instance) > schema["maxProperties"]:
            _fail(errors, location, "maxProperties", f"{len(instance)} > {schema['maxProperties']}")
    if isinstance(instance, list):
        items = schema.get("items")
        if isinstance(items, dict):
            for position, child in enumerate(instance):
                _validate(child, items, root, f"{location}[{position}]", errors,
                          registry=registry, stack=stack)
        elif items is False and instance:
            # `additionalProperties: false` is the form the pinned grammars use and is
            # handled above; `items: false` means the same thing for an array, and
            # without this branch a schema could say "no elements" and be ignored.
            _fail(errors, location, "items", "items is false, a non-empty array is refused")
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
    for position, branch in enumerate(schema.get("allOf", [])):
        _validate(instance, branch, root, location, errors, registry=registry, stack=stack)
    any_branches = schema.get("anyOf")
    if any_branches is not None:
        matched = [position for position, branch in enumerate(any_branches)
                   if _satisfies(instance, branch, root, location, registry=registry, stack=stack)]
        if not matched:
            _fail(errors, location, "anyOf", f"no branch of {len(any_branches)} matches")
    if "not" in schema and _satisfies(instance, schema["not"], root, location,
                                      registry=registry, stack=stack):
        _fail(errors, location, "not", "the instance satisfies the schema it must not satisfy")
    if "if" in schema:
        arm = "then" if _satisfies(instance, schema["if"], root, location,
                                   registry=registry, stack=stack) else "else"
        if arm in schema:
            _validate(instance, schema[arm], root, location, errors, registry=registry, stack=stack)
    branches = schema.get("oneOf")
    if branches is not None:
        passed = []
        for position, branch in enumerate(branches):
            probe: list[str] = []
            _validate(instance, branch, root, location, probe, registry=registry, stack=stack)
            if not probe:
                passed.append(position)
        if len(passed) != 1:
            _fail(errors, location, "oneOf",
                  f"branches {passed} match, expected exactly one of {len(branches)}")


def validate(instance: Any, schema: dict, *, location: str = "$",
             registry: Mapping[str, Any] | None = None) -> list[str]:
    """Return every structural finding; an empty list means the document is valid.

    `registry` is the pinned alias-to-document mapping that a cross-document `$ref` may land
    on; omitted, a reference that leaves `schema` is a `SchemaError` rather than a verdict.
    """
    check_schema(schema)
    errors: list[str] = []
    _validate(instance, schema, schema, location, errors, registry=registry)
    return errors


def validate_document(document: Any, schema: dict, path: str, *,
                      registry: Mapping[str, Any] | None = None) -> None:
    """Raise `ValidationError` unless `document` satisfies `schema`."""
    errors = validate(document, schema, registry=registry)
    if errors:
        raise ValidationError(path, errors)


__all__ = ["ANNOTATION_KEYWORDS", "LIST_CONTAINERS", "MAP_CONTAINERS", "SUB_CONTAINERS",
           "SUPPORTED_KEYWORDS", "TYPE_NAMES", "SchemaError", "ValidationError", "check_schema",
           "resolve_ref", "resolve_target", "schema_keywords", "validate", "validate_document"]
