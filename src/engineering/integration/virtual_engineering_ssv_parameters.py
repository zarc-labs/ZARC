# SPDX-License-Identifier: Apache-2.0
"""SSP 2.0 standalone unitless scalar SSV parameter set interchange.

No configuration is applied. Unit-bearing values, arrays, enumerations,
binary data, bindings and external component references are not accepted.
"""
import re
from xml.etree import ElementTree as ET
from .virtual_engineering_project import MAX_BYTES, ProjectError, _fields, _require, _size
from .virtual_engineering_planview import _decimal

NS = "http://ssp-standard.org/SSP1/SystemStructureParameterValues"
P = "{" + NS + "}"
FORMAT = "zarc.ssp-scalar-parameters/1"
INTS = {"Integer": (-(2**31), 2**31-1), **{f"Int{n}": (-(2**(n-1)), 2**(n-1)-1) for n in (8,16,32,64)},
        **{f"UInt{n}": (0, 2**n-1) for n in (8,16,32,64)}}
NUMERIC = {"Real", "Float64", "Float32"}


def _label(x):
    _require(type(x) is str and 0 < len(x) <= 512 and x == x.strip(), "SSV label")


def _value(kind, value):
    _require(type(value) is str and len(value) <= 4096, "SSV value")
    if kind in INTS:
        _require(re.fullmatch(r"[+-]?[0-9]{1,20}", value), "SSV integer")
        n = int(value)
        lo, hi = INTS[kind]
        _require(lo <= n <= hi, "SSV integer bounds")
        return str(n)
    if kind in NUMERIC:
        # Metadata retains the decimal declaration; no floating-point evaluation.
        return _decimal(value)
    if kind == "Boolean":
        _require(value in ("true", "false", "0", "1"), "SSV boolean")
        return "true" if value in ("true", "1") else "false"
    _require(kind == "String", "unsupported SSV type")
    return value


def _blank(element):
    return not (element.text or "").strip() and not (element.tail or "").strip()


def import_ssv_parameters(data):
    _require(type(data) is bytes and 0 < len(data) <= MAX_BYTES, "SSV bytes")
    try:
        text = data.decode("utf-8-sig")
        _require("<!DOCTYPE" not in text and "<!ENTITY" not in text, "unsupported XML declaration")
        root = ET.fromstring(text)
    except (UnicodeError, ValueError, ET.ParseError) as exc:
        raise ProjectError("invalid SSV XML") from exc
    _require(root.tag == P+"ParameterSet" and set(root.attrib) == {"name", "version"} and
             root.get("version") == "2.0" and len(root) == 1 and _blank(root), "SSV root/version")
    _label(root.get("name"))
    group = root[0]
    _require(group.tag == P+"Parameters" and not group.attrib and _blank(group), "SSV parameter group")
    rows, seen = [], set()
    for node in group:
        _require(node.tag == P+"Parameter" and set(node.attrib) == {"name"} and len(node) == 1
                 and _blank(node), "SSV parameter")
        name = node.get("name")
        _label(name)
        _require(name not in seen and len(rows) < 4096, "SSV duplicate or count")
        seen.add(name)
        child = node[0]
        _require(child.tag.startswith(P) and set(child.attrib) == {"value"} and not len(child) and _blank(child),
                 "SSV scalar value")
        kind = child.tag[len(P):]
        rows.append({"name": name, "type": kind, "value": _value(kind, child.get("value"))})
    doc = {"format": FORMAT, "sourceVersion": "2.0", "name": root.get("name"), "parameters": rows,
           "binding": "NOT RUN"}
    _size(doc)
    return doc


def export_ssv_parameters(doc):
    _fields(doc, "format sourceVersion name parameters binding", "SSV")
    _require(doc["format"] == FORMAT and doc["sourceVersion"] == "2.0" and doc["binding"] == "NOT RUN", "SSV metadata")
    _label(doc["name"])
    _require(type(doc["parameters"]) is list and len(doc["parameters"]) <= 4096, "SSV parameters")
    root = ET.Element(P+"ParameterSet", {"name": doc["name"], "version": "2.0"})
    group = ET.SubElement(root, P+"Parameters")
    for row in doc["parameters"]:
        _fields(row, "name type value", "SSV parameter")
        _label(row["name"])
        _require(type(row["type"]) is str and _value(row["type"], row["value"]) == row["value"],
                 "noncanonical SSV value")
        node = ET.SubElement(group, P+"Parameter", {"name": row["name"]})
        ET.SubElement(node, P+row["type"], {"value": row["value"]})
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    _require(import_ssv_parameters(data) == doc, "SSV round-trip mismatch")
    return data
