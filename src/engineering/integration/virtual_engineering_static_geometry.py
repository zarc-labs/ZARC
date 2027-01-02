# SPDX-License-Identifier: Apache-2.0
"""OpenDRIVE 1.8.1 static line, arc and spiral geometry inventory.

Separate versioned format preserves the existing line-only API. No trajectory
evaluation, spatial continuity determination or simulation is performed.
"""
from fractions import Fraction
from xml.etree import ElementTree as ET
from .virtual_engineering_planview import VERSION, ATTRIBUTES, _decimal, _blank
from .virtual_engineering_project import MAX_BYTES, ProjectError, _fields, _require, _size

FORMAT = "zarc.static-planview/2"
PRIMITIVES = {"line": (), "arc": ("curvature",), "spiral": ("curvStart", "curvEnd")}


def _rows(rows):
    _require(type(rows) is list and 1 <= len(rows) <= 4096, "geometry count")
    result = []
    end = Fraction(0)
    for row in rows:
        _fields(row, "s x y hdg length primitive parameters", "geometry")
        primitive = row["primitive"]
        _require(type(primitive) is str and primitive in PRIMITIVES, "geometry primitive")
        _require(type(row["parameters"]) is dict and set(row["parameters"]) == set(PRIMITIVES[primitive]),
                 "geometry parameters")
        item = {key: _decimal(row[key]) for key in ATTRIBUTES}
        params = {key: _decimal(row["parameters"][key]) for key in PRIMITIVES[primitive]}
        length = Fraction(item["length"])
        _require(Fraction(item["s"]) == end and length > 0, "distance ordering or length")
        end += length
        if primitive == "arc":
            _require(Fraction(params["curvature"]) != 0, "zero arc curvature outside subset")
        if primitive == "spiral":
            _require(params["curvStart"] != params["curvEnd"], "constant spiral curvature outside subset")
        result.append({**item, "primitive": primitive, "parameters": params})
    return result


def import_static_geometry(data, version):
    _require(version == VERSION and type(data) is bytes and 0 < len(data) <= MAX_BYTES, "geometry version/bytes")
    try:
        text = data.decode("utf-8-sig")
        _require("<!DOCTYPE" not in text and "<!ENTITY" not in text, "unsupported XML declaration")
        root = ET.fromstring(text)
    except (UnicodeError, ValueError, ET.ParseError) as exc:
        raise ProjectError("invalid geometry XML") from exc
    _require(root.tag == "planView" and not root.attrib and _blank(root.text), "planView root")
    rows = []
    for node in root:
        _require(node.tag == "geometry" and set(node.attrib) == set(ATTRIBUTES) and len(node) == 1
                 and _blank(node.text) and _blank(node.tail), "geometry element")
        child = node[0]
        _require(not len(child) and _blank(child.text) and _blank(child.tail), "geometry primitive content")
        rows.append({**node.attrib, "primitive": child.tag, "parameters": dict(child.attrib)})
    doc = {"format": FORMAT, "sourceVersion": VERSION, "distanceUnit": "metre", "headingUnit": "radian",
           "curvatureUnit": "1/metre", "segments": _rows(rows), "spatialContinuity": "NOT ASSESSED"}
    _size(doc)
    return doc


def export_static_geometry(doc):
    _fields(doc, "format sourceVersion distanceUnit headingUnit curvatureUnit segments spatialContinuity", "geometry")
    _require(doc["format"] == FORMAT and doc["sourceVersion"] == VERSION and doc["distanceUnit"] == "metre"
             and doc["headingUnit"] == "radian" and doc["curvatureUnit"] == "1/metre"
             and doc["spatialContinuity"] == "NOT ASSESSED", "geometry metadata")
    rows = _rows(doc["segments"])
    _require(rows == doc["segments"], "noncanonical geometry")
    root = ET.Element("planView")
    for row in rows:
        node = ET.SubElement(root, "geometry", {key: row[key] for key in ATTRIBUTES})
        ET.SubElement(node, row["primitive"], row["parameters"])
    data = ET.tostring(root, encoding="utf-8")
    _require(import_static_geometry(data, VERSION) == doc, "geometry round-trip mismatch")
    return data
