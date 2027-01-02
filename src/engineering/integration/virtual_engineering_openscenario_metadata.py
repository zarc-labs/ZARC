# SPDX-License-Identifier: Apache-2.0
"""ASAM OpenSCENARIO XML 1.2.0, descriptive empty-catalog metadata only.

No scenario behavior, actors, actions, references or execution are admitted.
The supported record preserves author-supplied metadata; it is not evidence of
execution, qualification, or schema-wide compatibility.
"""
from __future__ import annotations

from datetime import datetime
import re
from xml.etree import ElementTree as ET

from .virtual_engineering_project import MAX_BYTES, ProjectError, _fields, _require, _size

FORMAT = "zarc.openscenario-catalog-metadata/1"
VERSION = "1.2.0"


def _value(value, what):
    _require(type(value) is str and len(value) <= 4096 and all(
        ord(c) in (9, 10, 13) or 0x20 <= ord(c) <= 0xD7FF or
        0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF
        for c in value), what)


def _date(value):
    _require(type(value) is str and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-](?:0[0-9]|1[0-3]):[0-5][0-9]|[+-]14:00)?",
        value), "unsupported header date")
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ProjectError("invalid header date") from exc


def _blank(element):
    _require(not (element.text or "").strip(), "unexpected document text")


def _children(element):
    children = list(element)
    for child in children:
        _require(not (child.tail or "").strip(), "unexpected document text")
    return children


def _license(element):
    _require("name" in element.attrib and set(element.attrib) <= {"name", "resource", "spdxId"} and
             not list(element), "unsupported License metadata")
    result = {"name": element.get("name"), "resource": element.get("resource"),
              "spdxId": element.get("spdxId"), "text": element.text or ""}
    for key, val in result.items():
        if val is not None:
            _value(val, "License " + key)
    return result


def _properties(element):
    _require(not element.attrib, "unsupported Properties fields")
    _blank(element)
    children = _children(element)
    _require(len(children) <= 256, "too many properties")
    records = []
    names = set()
    for child in children:
        _require(child.tag == "Property" and set(child.attrib) == {"name", "value"} and not list(child),
                 "unsupported Property metadata")
        _blank(child)
        name, value = child.get("name"), child.get("value")
        _value(name, "Property name")
        _value(value, "Property value")
        _require(name not in names, "duplicate property name")
        names.add(name)
        records.append({"name": name, "value": value})
    return records


def import_openscenario_catalog_metadata(data):
    """Normalize an admitted metadata-only OpenSCENARIO XML 1.2 document."""
    _require(type(data) is bytes and len(data) <= MAX_BYTES, "unsupported XML size or representation")
    try:
        source = data.decode("utf-8-sig")
        _require("<!DOCTYPE" not in source and "<!ENTITY" not in source, "unsupported document declarations")
        root = ET.fromstring(source)
    except (UnicodeError, ValueError, ET.ParseError) as exc:
        raise ProjectError("invalid or unsupported XML") from exc
    _require(root.tag == "OpenSCENARIO" and not root.attrib, "unsupported OpenSCENARIO envelope")
    _blank(root)
    children = _children(root)
    _require([child.tag for child in children] == ["FileHeader", "Catalog"], "metadata-only Catalog required")
    header, catalog = children
    _require(set(header.attrib) == {"author", "description", "date", "revMajor", "revMinor"} and
             header.get("revMajor") == "1" and header.get("revMinor") == "2", "unsupported FileHeader or version")
    _blank(header)
    _value(header.get("author"), "header author")
    _value(header.get("description"), "header description")
    _date(header.get("date"))
    header_children = _children(header)
    _require([child.tag for child in header_children] in ([], ["License"], ["Properties"], ["License", "Properties"]),
             "unsupported FileHeader children")
    license_element = header.find("License")
    property_element = header.find("Properties")
    _require(set(catalog.attrib) <= {"name"} and not list(catalog), "only an empty descriptive Catalog is supported")
    _blank(catalog)
    if catalog.get("name") is not None:
        _value(catalog.get("name"), "Catalog name")
    document = {"format": FORMAT, "sourceVersion": VERSION, "header": {
        "author": header.get("author"), "date": header.get("date"), "description": header.get("description"),
        "license": _license(license_element) if license_element is not None else None,
        "properties": _properties(property_element) if property_element is not None else None,
    }, "catalogName": catalog.get("name")}
    _size(document)
    return document


def export_openscenario_catalog_metadata(document):
    """Export only the declared descriptive metadata with no inferred fields."""
    _fields(document, "format sourceVersion header catalogName", "OpenSCENARIO metadata")
    _require(document["format"] == FORMAT and document["sourceVersion"] == VERSION, "unsupported metadata version")
    header = document["header"]
    _fields(header, "author date description license properties", "FileHeader record")
    _value(header["author"], "header author")
    _value(header["description"], "header description")
    _date(header["date"])
    root = ET.Element("OpenSCENARIO")
    node = ET.SubElement(root, "FileHeader", {"revMajor": "1", "revMinor": "2", "author": header["author"],
                         "description": header["description"], "date": header["date"]})
    info = header["license"]
    if info is not None:
        _fields(info, "name resource spdxId text", "License metadata")
        _value(info["name"], "License name")
        _value(info["text"], "License text")
        attrs = {"name": info["name"]}
        for key in ("resource", "spdxId"):
            if info[key] is not None:
                _value(info[key], "License " + key)
                attrs[key] = info[key]
        ET.SubElement(node, "License", attrs).text = info["text"]
    records = header["properties"]
    if records is not None:
        _require(type(records) is list and len(records) <= 256, "Properties list")
        properties = ET.SubElement(node, "Properties")
        for record in records:
            _fields(record, "name value", "Property record")
            for key, value in record.items():
                _value(value, "Property " + key)
            ET.SubElement(properties, "Property", record)
    if document["catalogName"] is not None:
        _value(document["catalogName"], "Catalog name")
    ET.SubElement(root, "Catalog", {} if document["catalogName"] is None else {"name": document["catalogName"]})
    _size(document)
    # XML normalizes literal CR in character data to LF on parsing. Preserve
    # admitted character-reference CRs, including CRLF pairs, on output.
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True).replace(b"\r", b"&#13;")
    _require(import_openscenario_catalog_metadata(data) == document, "metadata conversion mismatch")
    return data
