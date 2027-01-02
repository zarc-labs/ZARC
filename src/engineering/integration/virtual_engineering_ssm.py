# SPDX-License-Identifier: Apache-2.0
"""Standalone SSP 2.0 parameter mapping descriptions and offline data preview.

No target is bound or modified. The preview calculates exact authored numeric
metadata only under explicit no-unit-conversion declarations. It cannot infer
target existence, type, units, floating-point representation or acceptance.
"""
from fractions import Fraction
from xml.etree import ElementTree as ET

from .virtual_engineering_project import MAX_BYTES, ProjectError, _fields, _require, _size
from .virtual_engineering_planview import _decimal
from .virtual_engineering_ssv_parameters import export_ssv_parameters, NUMERIC

P = "{http://ssp-standard.org/SSP1/SystemStructureParameterMapping}"
C = "{http://ssp-standard.org/SSP1/SystemStructureCommon}"
FORMAT = "zarc.ssp-parameter-mapping/1"


def _label(value):
    _require(type(value) is str and 0 < len(value) <= 512 and value == value.strip(), "SSM parameter name")
    return value


def _blank(node):
    return not (node.text or "").strip() and not (node.tail or "").strip()


def _bool(value):
    if value is None:
        return None
    _require(value in ("true", "false", "1", "0"), "SSM unit-conversion declaration")
    return value in ("true", "1")


def _linear(node):
    _require(node.tag == C+"LinearTransformation" and node.attrib.keys() <= {"factor", "offset"}
             and not len(node) and _blank(node), "unsupported SSM transformation")
    return {"kind": "linear", **{key: _decimal(node.get(key)) if key in node.attrib else None
                                 for key in ("factor", "offset")}}


def import_ssm_mapping(data):
    _require(type(data) is bytes and 0 < len(data) <= MAX_BYTES, "SSM bytes")
    try:
        text = data.decode("utf-8-sig")
        _require("<!DOCTYPE" not in text and "<!ENTITY" not in text, "unsupported SSM XML declaration")
        root = ET.fromstring(text)
    except (UnicodeError, ValueError, ET.ParseError) as exc:
        raise ProjectError("invalid SSM XML") from exc
    _require(root.tag == P+"ParameterMapping" and root.attrib == {"version": "2.0"} and _blank(root), "SSM root/version")
    _require(len(root) <= 4096, "SSM mapping count")
    mappings, targets = [], set()
    for node in root:
        _require(node.tag == P+"MappingEntry" and {"source", "target"} <= node.attrib.keys() <=
                 {"source", "target", "suppressUnitConversion"} and len(node) <= 1 and _blank(node), "SSM mapping entry")
        source, target = _label(node.get("source")), _label(node.get("target"))
        _require(target not in targets, "duplicate SSM target")
        targets.add(target)
        mappings.append({"source": source, "target": target,
                         "suppressUnitConversion": _bool(node.get("suppressUnitConversion")),
                         "transformation": _linear(node[0]) if len(node) else None})
    doc = {"format": FORMAT, "sourceVersion": "2.0", "mappings": mappings, "binding": "NOT RUN"}
    _size(doc)
    return doc


def export_ssm_mapping(doc):
    _fields(doc, "format sourceVersion mappings binding", "SSM mapping")
    _require(doc["format"] == FORMAT and doc["sourceVersion"] == "2.0" and doc["binding"] == "NOT RUN", "SSM metadata")
    _require(type(doc["mappings"]) is list and len(doc["mappings"]) <= 4096, "SSM mapping count")
    _size(doc)
    root = ET.Element(P+"ParameterMapping", {"version": "2.0"})
    for row in doc["mappings"]:
        _fields(row, "source target suppressUnitConversion transformation", "SSM entry")
        attrs = {key: _label(row[key]) for key in ("source", "target")}
        declare = row["suppressUnitConversion"]
        _require(declare is None or type(declare) is bool, "SSM unit-conversion declaration")
        if declare is not None:
            attrs["suppressUnitConversion"] = "true" if declare else "false"
        node = ET.SubElement(root, P+"MappingEntry", attrs)
        transform = row["transformation"]
        if transform is not None:
            _fields(transform, "kind factor offset", "SSM transformation")
            _require(transform["kind"] == "linear", "unsupported SSM transformation")
            attrs = {}
            for key in ("factor", "offset"):
                if transform[key] is not None:
                    _require(_decimal(transform[key]) == transform[key], "noncanonical SSM decimal")
                    attrs[key] = transform[key]
            ET.SubElement(node, C+"LinearTransformation", attrs)
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    _require(import_ssm_mapping(data) == doc, "SSM round-trip mismatch")
    return data


def preview_ssm_mapping(parameters, mapping):
    """Produce a non-binding, exact offline mapping report from an SSV document.

    An absent/false suppression declaration leaves unit conversion dependent
    on target information not provided here, so no value is calculated. Missing
    source parameters and incompatible transformation types remain explicit.
    """
    export_ssv_parameters(parameters)
    export_ssm_mapping(mapping)
    inputs = {row["name"]: row for row in parameters["parameters"]}
    referenced = {row["source"] for row in mapping["mappings"]}
    rows = []
    for entry in mapping["mappings"]:
        source = inputs.get(entry["source"])
        row = {"source": entry["source"], "target": entry["target"],
               "sourceType": None if source is None else source["type"], "sourceValue": None if source is None else source["value"],
               "previewValue": None, "exactRational": None, "status": None}
        if source is None:
            row["status"] = "SOURCE ABSENT"
        elif entry["suppressUnitConversion"] is not True:
            row["status"] = "TARGET UNIT NOT ASSESSED"
        elif entry["transformation"] is None:
            row.update(status="DESCRIPTIVE COPY", previewValue=source["value"])
        elif source["type"] not in NUMERIC:
            row["status"] = "UNSUPPORTED SOURCE TYPE FOR LINEAR TRANSFORMATION"
        else:
            transform = entry["transformation"]
            value = Fraction(source["value"]) * Fraction(transform["factor"] if transform["factor"] is not None else "1") + Fraction(transform["offset"] if transform["offset"] is not None else "0")
            row.update(status="EXACT DECIMAL METADATA", exactRational={"numerator": str(value.numerator), "denominator": str(value.denominator)})
        rows.append(row)
    report = {"format": "zarc.ssp-parameter-mapping-preview/1", "parameterSet": parameters["name"],
              "rows": rows, "unmappedSources": [name for name in inputs if name not in referenced],
              "targetTypeAssessment": "NOT RUN", "binding": "NOT RUN", "peerQualification": "NOT RUN"}
    _size(report)
    return report
