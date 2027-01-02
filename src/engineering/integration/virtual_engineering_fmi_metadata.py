# SPDX-License-Identifier: Apache-2.0
"""FMI 2.0 scalar-variable metadata fragment (not a complete modelDescription).

Exact attribute text is retained. No FMU loading, model execution, defaults,
unit resolution or reference resolution is performed.
"""
from xml.etree import ElementTree as ET
import re
from .virtual_engineering_project import MAX_BYTES, ProjectError, _fields, _require, _size

FORMAT = "zarc.fmi-scalar-metadata/1"
VARIABLE = {"name", "valueReference", "description", "causality", "variability", "initial"}
TYPES = {"Real": {"declaredType", "quantity", "unit", "displayUnit", "min", "max", "nominal", "start"},
         "Integer": {"declaredType", "quantity", "min", "max", "start"},
         "Boolean": {"declaredType", "start"},
         "String": {"declaredType", "start"},
         "Enumeration": {"declaredType", "quantity", "min", "max", "start"}}


def _attrs(attrs, allowed):
    _require(type(attrs) is dict and set(attrs) <= allowed, "FMI attributes")
    _require(all(type(v) is str and len(v) <= 4096 for v in attrs.values()), "FMI attribute value")


def _blank(element):
    return not (element.text or "").strip() and not (element.tail or "").strip()


def import_fmi_scalar_metadata(data, version):
    _require(version == "2.0" and type(data) is bytes and 0 < len(data) <= MAX_BYTES, "FMI version or bytes")
    try:
        text = data.decode("utf-8-sig")
        _require("<!DOCTYPE" not in text and "<!ENTITY" not in text, "unsupported XML declaration")
        root = ET.fromstring(text)
    except (UnicodeError, ValueError, ET.ParseError) as exc:
        raise ProjectError("invalid FMI XML") from exc
    _require(root.tag == "ModelVariables" and not root.attrib and _blank(root), "FMI ModelVariables fragment")
    rows, names = [], set()
    for node in root:
        _require(node.tag == "ScalarVariable" and len(node) == 1 and _blank(node), "FMI scalar variable")
        _attrs(node.attrib, VARIABLE)
        name, vr = node.get("name"), node.get("valueReference")
        _require(bool(name) and name not in names and vr is not None and re.fullmatch(r"[0-9]{1,10}", vr)
                 and int(vr) <= 4294967295, "FMI variable name/reference")
        names.add(name)
        child = node[0]
        _require(child.tag in TYPES and not len(child) and _blank(child), "FMI scalar type")
        _attrs(child.attrib, TYPES[child.tag])
        _require(len(rows) < 4096, "FMI variable count")
        rows.append({"attributes": dict(node.attrib), "type": child.tag, "typeAttributes": dict(child.attrib)})
    doc = {"format": FORMAT, "sourceVersion": version, "variables": rows,
           "semanticResolution": "NOT ASSESSED", "execution": "NOT RUN"}
    _size(doc)
    return doc


def export_fmi_scalar_metadata(doc):
    _fields(doc, "format sourceVersion variables semanticResolution execution", "FMI metadata")
    _require(doc["format"] == FORMAT and doc["sourceVersion"] == "2.0"
             and doc["semanticResolution"] == "NOT ASSESSED" and doc["execution"] == "NOT RUN", "FMI metadata")
    _require(type(doc["variables"]) is list and len(doc["variables"]) <= 4096, "FMI variable count")
    root = ET.Element("ModelVariables")
    for row in doc["variables"]:
        _fields(row, "attributes type typeAttributes", "FMI variable")
        _attrs(row["attributes"], VARIABLE)
        _require(type(row["type"]) is str and row["type"] in TYPES, "FMI type")
        _attrs(row["typeAttributes"], TYPES[row["type"]])
        ET.SubElement(ET.SubElement(root, "ScalarVariable", row["attributes"]), row["type"], row["typeAttributes"])
    data = ET.tostring(root, encoding="utf-8")
    _require(import_fmi_scalar_metadata(data, "2.0") == doc, "FMI metadata round-trip mismatch")
    return data
