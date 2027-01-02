# SPDX-License-Identifier: Apache-2.0
"""Offline OpenLABEL 1.0.0 named static object data subset.

Supports rectangular annotations and bounded scalar/vector labels on fictional
static specimens. It intentionally excludes temporal, spatial calibration and
runtime constructs. Unknown fields are refused, not silently discarded.
"""
from __future__ import annotations

from copy import deepcopy

from ..local_exchange.serialization import canonical_bytes
from .virtual_engineering_openlabel import VERSION, _boxes, _object_id
from .virtual_engineering_project import _decode, _fields, _label, _require, _size

FORMAT = "zarc.static-object-labels/1"
KINDS = {"num", "text", "boolean", "vec"}


def _integer(value):
    # Keep JSON integer values exact across common engineering JSON readers.
    return type(value) is int and -(2**53 - 1) <= value <= 2**53 - 1


def _text(value):
    return type(value) is str and len(value) <= 4096


def _generic(groups):
    _require(type(groups) is dict and bool(groups) and set(groups) <= KINDS,
             "unsupported static object data group")
    names = set()
    for kind, entries in groups.items():
        _require(type(entries) is list and 1 <= len(entries) <= 256, "object data entries")
        for entry in entries:
            _fields(entry, "name val", "static named object data")
            name, value = entry["name"], entry["val"]
            _label(name, "object data name")
            _require(name not in names, "duplicate static object data name")
            names.add(name)
            if kind == "num":
                _require(_integer(value), "unsupported exact integer data value")
            elif kind == "text":
                _require(_text(value), "unsupported text data value")
            elif kind == "boolean":
                _require(type(value) is bool, "unsupported boolean data value")
            else:
                _require(type(value) is list and 1 <= len(value) <= 256 and
                         (all(_integer(sample) for sample in value) or
                          all(_text(sample) for sample in value)), "unsupported homogeneous vector data")
    return names


def _object_data(groups):
    _require(type(groups) is dict and bool(groups) and set(groups) <= KINDS | {"bbox", "point2d", "point3d"},
             "unsupported static object data")
    generic_groups = {kind: entries for kind, entries in groups.items() if kind in KINDS}
    names = _generic(generic_groups) if generic_groups else set()
    for kind, dimension in (("point2d", 2), ("point3d", 3)):
        if kind not in groups:
            continue
        points = groups[kind]
        _require(type(points) is list and 1 <= len(points) <= 256, "static points")
        for entry in points:
            _fields(entry, "name val", "static point")
            _label(entry["name"], "point name")
            _require(entry["name"] not in names, "duplicate static object data name")
            names.add(entry["name"])
            values = entry["val"]
            _require(type(values) is list and len(values) == dimension and all(_integer(v) for v in values),
                     "unsupported exact integer point coordinates")
    if "bbox" not in groups:
        return
    entries = groups["bbox"]
    _require(type(entries) is list and 1 <= len(entries) <= 256, "object rectangles")
    rectangles = []
    for entry in entries:
        _require(type(entry) is dict and set(entry) in ({"name", "val"}, {"name", "val", "attributes"}),
                 "static rectangle fields")
        rectangles.append({"name": entry["name"], "val": entry["val"]})
        if "attributes" in entry:
            _generic(entry["attributes"])
    _boxes(rectangles)
    _require(not (names & {entry["name"] for entry in rectangles}), "duplicate static object data name")


def import_openlabel_static_object_data(data):
    """Normalize an admitted static object-data document without value loss."""
    raw = _decode(data)
    _fields(raw, "openlabel", "OpenLABEL envelope")
    root = raw["openlabel"]
    _fields(root, "metadata objects", "OpenLABEL static object data subset")
    _fields(root["metadata"], "schema_version", "OpenLABEL metadata subset")
    _require(root["metadata"]["schema_version"] == VERSION, "unsupported OpenLABEL version")
    objects = root["objects"]
    _require(type(objects) is dict and len(objects) <= 4096, "OpenLABEL objects")
    records = []
    for identity, item in objects.items():
        _object_id(identity)
        _fields(item, "name type object_data", "OpenLABEL static object")
        _label(item["name"], "object name")
        _label(item["type"], "object type")
        _object_data(item["object_data"])
        records.append({"id": identity, "name": item["name"], "type": item["type"],
                        "objectData": deepcopy(item["object_data"])})
    records.sort(key=lambda item: int(item["id"]))
    normalized = {"format": FORMAT, "sourceVersion": VERSION, "objects": records}
    _size(normalized)
    return normalized


def export_openlabel_static_object_data(document):
    """Export the normalized static labels, preserving each ordered value array."""
    _fields(document, "format sourceVersion objects", "static object labels")
    _require(document["format"] == FORMAT and document["sourceVersion"] == VERSION, "annotation version")
    records = document["objects"]
    _require(type(records) is list and len(records) <= 4096, "annotation objects")
    objects = {}
    previous = -1
    for record in records:
        _fields(record, "id name type objectData", "static object label")
        identity = record["id"]
        _object_id(identity)
        _require(int(identity) > previous, "annotation object order or duplicate")
        previous = int(identity)
        _label(record["name"], "object name")
        _label(record["type"], "object type")
        _object_data(record["objectData"])
        objects[identity] = {"name": record["name"], "type": record["type"],
                             "object_data": record["objectData"]}
    raw = {"openlabel": {"metadata": {"schema_version": VERSION}, "objects": objects}}
    _size(raw)
    data = canonical_bytes(raw)
    _require(import_openlabel_static_object_data(data) == document, "object data conversion mismatch")
    return data
