# SPDX-License-Identifier: Apache-2.0
"""Offline ROS 2 .msg declaration inventory for a bounded primitive subset.

This module only reads and writes descriptive schema text. It does not generate
bindings, serialize messages, create ROS entities, or establish runtime or wire
compatibility. Named external types, services, actions, constants and default
values are outside the admitted subset.
"""
from __future__ import annotations

import re

from ..local_exchange.serialization import sha256_object
from .virtual_engineering_project import MAX_BYTES, ProjectError, _fields, _require, _size

FORMAT = "zarc.ros2-message-schema/1"
SOURCE = "ROS 2 .msg primitive declaration subset"
PRIMITIVES = ("bool", "byte", "char", "float32", "float64", "int8", "uint8", "int16", "uint16",
              "int32", "uint32", "int64", "uint64", "string")
TYPE = re.compile(r"([a-z][a-z0-9]*)(?:<=([1-9][0-9]{0,8}))?(?:\[(?:(<=)?([1-9][0-9]{0,8}))?\])?")
FIELD = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


def _type(token):
    match = TYPE.fullmatch(token)
    _require(match is not None, "unsupported field type")
    primitive, string_limit, bounded, array_limit = match.groups()
    _require(primitive in PRIMITIVES, "unsupported field primitive")
    _require(string_limit is None or primitive == "string", "unsupported string bound")
    array = "scalar"
    if token.endswith("]"):
        array = "unbounded" if array_limit is None else "bounded" if bounded else "fixed"
    return {"primitive": primitive, "stringLimit": int(string_limit) if string_limit else None,
            "array": array, "arrayLimit": int(array_limit) if array_limit else None}


def import_msg_schema(data):
    """Normalize primitive field declarations, retaining declared order and bounds."""
    _require(type(data) is bytes and len(data) <= MAX_BYTES, "schema bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeError as exc:
        raise ProjectError("schema encoding") from exc
    rows = []
    names = set()
    for source_line in text.splitlines():
        line = source_line.split("#", 1)[0].strip()
        if not line:
            continue
        tokens = line.split()
        _require(len(tokens) == 2, "unsupported field declaration (constant or default)")
        token, name = tokens
        _require(len(name) <= 128 and FIELD.fullmatch(name) is not None, "invalid field name")
        _require(name not in names, "duplicate field name")
        names.add(name)
        _require(len(rows) < 4096, "schema field count")
        rows.append({"name": name, **_type(token)})
    _require(bool(rows), "empty schema outside admitted subset")
    document = {"format": FORMAT, "source": SOURCE, "fields": rows, "runtimeCompatibility": "NOT ASSESSED"}
    _size(document)
    return document


def _bound(value):
    _require(type(value) is int and 1 <= value <= 999999999, "schema bound")
    return str(value)


def export_msg_schema(document):
    """Export canonical .msg text in the admitted descriptive subset."""
    _fields(document, "format source fields runtimeCompatibility", "message schema")
    _require(document["format"] == FORMAT and document["source"] == SOURCE and
             document["runtimeCompatibility"] == "NOT ASSESSED", "schema edition or qualification")
    rows = document["fields"]
    _require(type(rows) is list and 1 <= len(rows) <= 4096, "schema fields")
    text = []
    for field in rows:
        _fields(field, "name primitive stringLimit array arrayLimit", "schema field")
        name, primitive = field["name"], field["primitive"]
        _require(type(name) is str and len(name) <= 128 and FIELD.fullmatch(name), "schema name")
        _require(type(primitive) is str and primitive in PRIMITIVES, "schema primitive")
        token = primitive
        if field["stringLimit"] is not None:
            _require(primitive == "string", "schema string bound")
            token += "<=" + _bound(field["stringLimit"])
        kind = field["array"]
        if kind in ("fixed", "bounded"):
            token += "[" + ("<=" if kind == "bounded" else "") + _bound(field["arrayLimit"]) + "]"
        else:
            _require(kind in ("scalar", "unbounded") and field["arrayLimit"] is None, "schema array kind")
            if kind == "unbounded":
                token += "[]"
        text.append(token + " " + name)
    output = ("\n".join(text) + "\n").encode("utf-8")
    _require(import_msg_schema(output) == document, "schema round-trip mismatch")
    return output


def compare_msg_schemas(before, after):
    """Describe declared schema differences without inferring peer compatibility."""
    left = import_msg_schema(export_msg_schema(before))
    right = import_msg_schema(export_msg_schema(after))
    a = {x["name"]: x for x in left["fields"]}
    b = {x["name"]: x for x in right["fields"]}
    return {"format": "zarc.ros2-message-schema-comparison/1", "beforeDigest": sha256_object(left),
            "afterDigest": sha256_object(right), "added": sorted(b.keys() - a.keys()),
            "removed": sorted(a.keys() - b.keys()), "changed": sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
            "orderChanged": list(a) != list(b), "runtimeCompatibility": "NOT ASSESSED"}
