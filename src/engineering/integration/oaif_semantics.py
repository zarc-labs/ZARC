# SPDX-License-Identifier: Apache-2.0
"""Native parsed-object semantic-library admission against a supplied OAIF schema."""
from math import gcd, prod
from collections import deque
from .oaif_native import ContractValueError

NUMERIC = frozenset(("int8","int16","int32","int64","uint8","uint16","uint32","uint64",
                     "float16","float32","float64"))


def _fail(code):
    raise ContractValueError(code, "Semantic-library declaration refused")


def _unique(values, code):
    if len(set(values)) != len(values):
        _fail(code)


def _table(items):
    _unique([item["id"] for item in items], "SEM_DUPLICATE_ID")
    return {item["id"]: item for item in items}


def _lookup(table, identity, code):
    if identity not in table:
        _fail(code)
    return table[identity]


def _ratio(value, positive):
    n, d = int(value["numerator"]), int(value["denominator"])
    if not (1 <= d < 2**64 and
            (1 <= n < 2**64 if positive else -(2**63) <= n < 2**63)):
        _fail("SEM_RATIONAL_BOUND")
    if gcd(n, d) != 1:
        _fail("SEM_RATIONAL_REDUCED")
    return n, d


def _acyclic(graph, code):
    remaining = {node: len(deps) for node, deps in graph.items()}
    parents = {node: [] for node in graph}
    for node, deps in graph.items():
        for dep in deps:
            parents[dep].append(node)
    ready = deque(node for node, count in remaining.items() if count == 0)
    visited = 0
    while ready:
        node = ready.popleft()
        visited += 1
        for parent in parents[node]:
            remaining[parent] -= 1
            if remaining[parent] == 0:
                ready.append(parent)
    if visited != len(graph):
        _fail(code)


def admit_semantic_library(document, schema):
    """Apply released structural schema and SL declaration rules, not byte admission."""
    from jsonschema import Draft202012Validator

    if not Draft202012Validator(schema).is_valid(document):
        return "SCHEMA"
    try:
        units, quantities, frames, types = (
            _table(document[name]) for name in ("units", "quantities", "frames", "types")
        )
        for unit in units.values():
            _ratio(unit["scale"], True)
            _ratio(unit["offset"], False)
        for q in quantities.values():
            unit = _lookup(units, q["unit"], "SEM_UNRESOLVED_UNIT")
            if unit["dimension"] != q["dimension"]:
                _fail("SEM_QUANTITY_DIMENSION")
            if _ratio(unit["scale"], True) != (1, 1) or _ratio(unit["offset"], False) != (0, 1):
                _fail("SEM_CANONICAL_UNIT")
        frame_graph = {key: set() for key in frames}
        for key, frame in frames.items():
            _unique(frame["axes"], "SEM_DUPLICATE_AXIS")
            if "parent" in frame:
                _lookup(frames, frame["parent"], "SEM_UNRESOLVED_FRAME")
                frame_graph[key].add(frame["parent"])
        _acyclic(frame_graph, "SEM_FRAME_CYCLE")
        graph = {key: set() for key in types}
        field_type_failure = False

        def reference(owner, token):
            if token.startswith("@"):
                target = token[1:]
                _lookup(types, target, "SEM_UNRESOLVED_TYPE")
                graph[owner].add(target)

        def numeric(token):
            return token in NUMERIC or (token.startswith("@") and
                _lookup(types, token[1:], "SEM_UNRESOLVED_TYPE")["kind"] == "fixed")

        for key, declaration in types.items():
            kind = declaration["kind"]
            if kind in ("enum", "flags"):
                symbols = declaration["symbols"]
                values = [int(s["value"]) for s in symbols]
                _unique(values, "SEM_DUPLICATE_SYMBOL_VALUE")
                _unique([s["name"] for s in symbols], "SEM_DUPLICATE_SYMBOL_NAME")
                for value in values:
                    if not 0 <= value < 2**declaration["bits"]:
                        _fail("SEM_SYMBOL_BOUND")
                    if kind == "flags" and (value == 0 or value & (value - 1)):
                        _fail("SEM_FLAG_BIT")
            elif kind == "fixed":
                _ratio(declaration["scale"], True)
                _ratio(declaration["offset"], False)
            elif kind == "record":
                fields = declaration["fields"]
                _unique([field["name"] for field in fields], "SEM_DUPLICATE_FIELD")
                for field in fields:
                    reference(key, field["type"])
                    if ("quantity" in field) != ("unit" in field):
                        _fail("SEM_FIELD_QUANTITY_PAIR")
                    if "quantity" in field:
                        q = _lookup(quantities, field["quantity"], "SEM_UNRESOLVED_QUANTITY")
                        u = _lookup(units, field["unit"], "SEM_UNRESOLVED_UNIT")
                        if q["dimension"] != u["dimension"]:
                            _fail("SEM_FIELD_DIMENSION")
                        if not numeric(field["type"]):
                            field_type_failure = True
                    if "frame" in field:
                        _lookup(frames, field["frame"], "SEM_UNRESOLVED_FRAME")
            elif kind in ("array", "sequence", "optional", "tensor"):
                reference(key, declaration["element"])
                if kind == "tensor":
                    if not numeric(declaration["element"]):
                        _fail("SEM_TENSOR_ELEMENT")
                    if prod(declaration["shape"]) > 1048576:
                        _fail("SEM_TENSOR_SIZE")
            elif kind == "variant":
                _unique([alt["tag"] for alt in declaration["alternatives"]],
                        "SEM_DUPLICATE_ALTERNATIVE")
                for alt in declaration["alternatives"]:
                    reference(key, alt["type"])
            elif kind == "map":
                reference(key, declaration["valueType"])
        _acyclic(graph, "SEM_TYPE_CYCLE")
        if field_type_failure:
            _fail("SEM_FIELD_TYPE")
        return "ADMIT"
    except ContractValueError as error:
        return error.code
