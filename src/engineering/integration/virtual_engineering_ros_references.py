# SPDX-License-Identifier: Apache-2.0
"""ROS 2 descriptive .msg field inventory with named message references.

References are retained as declarations, never resolved or used to generate
bindings. Existing primitive-only schema API remains unchanged.
"""
import re
from .virtual_engineering_project import MAX_BYTES, ProjectError, _fields, _require, _size
from .virtual_engineering_ros_schema import FIELD, _type

FORMAT = "zarc.ros2-message-reference-schema/1"
NAMED = re.compile(r"(?:(?:[a-z][a-z0-9_]{0,127})/)?[A-Z][A-Za-z0-9]{0,127}(?:\[(?:<=)?[1-9][0-9]{0,8}\]|\[\])?")


def _token(token):
    _require(type(token) is str and len(token) <= 300, "type token")
    if NAMED.fullmatch(token):
        return "named"
    _type(token)
    return "primitive"


def import_msg_reference_schema(data):
    _require(type(data) is bytes and len(data) <= MAX_BYTES, "schema bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeError as exc:
        raise ProjectError("schema encoding") from exc
    rows = []
    names = set()
    for line in text.splitlines():
        content = line.split("#", 1)[0].split()
        if not content:
            continue
        _require(len(content) == 2, "unsupported constants/defaults")
        token, name = content
        _require(len(name) <= 128 and FIELD.fullmatch(name) and name not in names, "schema field name")
        names.add(name)
        _require(len(rows) < 4096, "schema field count")
        rows.append({"name": name, "typeToken": token, "kind": _token(token)})
    _require(bool(rows), "empty schema")
    doc = {"format": FORMAT, "fields": rows, "referenceResolution": "NOT RUN", "runtimeCompatibility": "NOT ASSESSED"}
    _size(doc)
    return doc


def export_msg_reference_schema(doc):
    _fields(doc, "format fields referenceResolution runtimeCompatibility", "schema")
    _require(doc["format"] == FORMAT and doc["referenceResolution"] == "NOT RUN"
             and doc["runtimeCompatibility"] == "NOT ASSESSED", "schema metadata")
    _require(type(doc["fields"]) is list and 1 <= len(doc["fields"]) <= 4096, "schema fields")
    lines = []
    for row in doc["fields"]:
        _fields(row, "name typeToken kind", "schema field")
        _require(type(row["name"]) is str and len(row["name"]) <= 128 and FIELD.fullmatch(row["name"])
                 and row["kind"] == _token(row["typeToken"]), "schema field")
        lines.append(row["typeToken"] + " " + row["name"])
    data = ("\n".join(lines) + "\n").encode("utf-8")
    _require(import_msg_reference_schema(data) == doc, "schema round-trip mismatch")
    return data
