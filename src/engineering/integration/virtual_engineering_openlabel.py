# SPDX-License-Identifier: Apache-2.0
"""Offline OpenLABEL 1.0.0 static rectangular annotation subset.

This intentionally supports only named integer rectangles on fictional static
images, with no tracking, frames, attributes, calibration or runtime function.
It follows the public ASAM introductory object/bbox example shape, not the
entire normative schema. Unsupported fields are refused rather than dropped.
"""
from __future__ import annotations

import re

from ..local_exchange.serialization import canonical_bytes
from .virtual_engineering_project import _decode, _fields, _label, _require, _size

VERSION = "1.0.0"
ANNOTATIONS = "zarc.static-annotations/1"


def _object_id(value):
    _require(type(value) is str and re.fullmatch(r"(?:0|[1-9][0-9]{0,18})", value), "annotation object id")


def _boxes(boxes):
    _require(type(boxes) is list and 1 <= len(boxes) <= 256, "annotation boxes")
    names = set()
    for box in boxes:
        _fields(box, "name val", "annotation box")
        _label(box["name"], "annotation box name")
        _require(box["name"] not in names, "duplicate annotation box name")
        names.add(box["name"])
        values = box["val"]
        _require(type(values) is list and len(values) == 4 and
                 all(type(v) is int and 0 <= v <= 2**31 - 1 for v in values), "annotation rectangle values")
        _require(values[2] > 0 and values[3] > 0, "annotation rectangle size")


def import_openlabel_static_boxes(data):
    """Normalize an admitted OpenLABEL JSON static object subset, without loss."""
    raw = _decode(data)
    _fields(raw, "openlabel", "OpenLABEL envelope")
    root = raw["openlabel"]
    _fields(root, "metadata objects", "OpenLABEL subset")
    _fields(root["metadata"], "schema_version", "OpenLABEL metadata subset")
    _require(root["metadata"]["schema_version"] == VERSION, "unsupported OpenLABEL version")
    objects = root["objects"]
    _require(type(objects) is dict and len(objects) <= 4096, "OpenLABEL objects")
    records = []
    for identity, item in objects.items():
        _object_id(identity)
        _fields(item, "name type object_data", "OpenLABEL object subset")
        _label(item["name"], "object name")
        _label(item["type"], "object type")
        _fields(item["object_data"], "bbox", "OpenLABEL object_data subset")
        _boxes(item["object_data"]["bbox"])
        records.append({"id": identity, "name": item["name"], "type": item["type"], "boxes": item["object_data"]["bbox"]})
    records.sort(key=lambda item: int(item["id"]))
    normalized = {"format": ANNOTATIONS, "sourceVersion": VERSION, "objects": records}
    _size(normalized)
    return normalized


def export_openlabel_static_boxes(document):
    """Export the normalised static annotations with no inferred attributes."""
    _fields(document, "format sourceVersion objects", "static annotations")
    _require(document["format"] == ANNOTATIONS and document["sourceVersion"] == VERSION, "annotation version")
    records = document["objects"]
    _require(type(records) is list and len(records) <= 4096, "annotation objects")
    objects = {}
    previous = -1
    for record in records:
        _fields(record, "id name type boxes", "static object")
        identity = record["id"]
        _object_id(identity)
        _require(int(identity) > previous, "annotation object order or duplicate")
        previous = int(identity)
        _label(record["name"], "object name")
        _label(record["type"], "object type")
        _boxes(record["boxes"])
        objects[identity] = {"name": record["name"], "type": record["type"], "object_data": {"bbox": record["boxes"]}}
    raw = {"openlabel": {"metadata": {"schema_version": VERSION}, "objects": objects}}
    _size(raw)
    data = canonical_bytes(raw)
    _require(import_openlabel_static_boxes(data) == document, "annotation conversion mismatch")
    return data
