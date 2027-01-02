# SPDX-License-Identifier: Apache-2.0
"""Standalone SSP 2.0 descriptive system structure exchange.

No referenced artifact is opened and no configuration or model is executed.
Only nested systems, atomic component descriptions, explicitly typed unitless
scalar input/output connectors and simple connections are admitted.
"""
from xml.etree import ElementTree as ET

from .virtual_engineering_project import MAX_BYTES, ProjectError, _fields, _require, _size

SSD = "{http://ssp-standard.org/SSP1/SystemStructureDescription}"
SSC = "{http://ssp-standard.org/SSP1/SystemStructureCommon}"
FORMAT = "zarc.ssp-system-description/1"
TYPES = frozenset(("Real", "Float32", "Float64", "Integer", "Int8", "UInt8", "Int16", "UInt16",
                   "Int32", "UInt32", "Int64", "UInt64", "Boolean", "String"))
MAX_DEPTH = 32
MAX_ITEMS = 4096


def _label(value):
    _require(type(value) is str and 0 < len(value) <= 512 and value == value.strip(), "SSD label")
    return value


def _shape(node, tag, required=(), optional=()):
    _require(node.tag == SSD + tag and set(required) <= node.attrib.keys() <= set(required) | set(optional),
             "unsupported SSD " + tag + " element/attributes")
    _require(not (node.text or "").strip() and not (node.tail or "").strip(), "SSD text content")


def _containers(node, allowed):
    result = {}
    positions = []
    for child in node:
        name = child.tag[len(SSD):] if child.tag.startswith(SSD) else ""
        _require(name in allowed and name not in result, "unsupported/duplicate SSD container")
        _shape(child, name)
        result[name] = child
        positions.append(allowed.index(name))
    _require(positions == sorted(positions), "SSD container order")
    return result


def _unique(rows, context):
    _require(len(rows) <= MAX_ITEMS, "SSD " + context + " count")
    indexed = {row["name"]: row for row in rows}
    _require(len(indexed) == len(rows), "duplicate SSD " + context)
    return indexed


def _connectors(container):
    rows = []
    for node in container:
        _shape(node, "Connector", ("name", "kind"))
        _require(node.get("kind") in ("input", "output") and len(node) == 1, "unsupported SSD connector")
        scalar = node[0]
        kind = scalar.tag[len(SSC):] if scalar.tag.startswith(SSC) else ""
        _require(kind in TYPES and not scalar.attrib and not len(scalar) and not (scalar.text or "").strip()
                 and not (scalar.tail or "").strip(), "unsupported SSD scalar type")
        rows.append({"name": _label(node.get("name")), "kind": node.get("kind"), "type": kind})
    _unique(rows, "connector")
    return rows


def _connections(container, own, elements):
    own_index = _unique(own, "connector")
    element_index = {name: _unique(row["connectors"], "connector") for name, row in elements.items()}
    seen, destinations, rows = set(), set(), []
    for node in container:
        _shape(node, "Connection", ("startConnector", "endConnector"), ("startElement", "endElement"))
        _require(not len(node) and len(rows) < MAX_ITEMS, "unsupported SSD connection")
        row = {key: node.get(key) for key in ("startElement", "startConnector", "endElement", "endConnector")}
        endpoints, descriptors, roles = [], [], []
        for side in ("start", "end"):
            owner, port = row[side+"Element"], _label(row[side+"Connector"])
            if owner is not None:
                _label(owner)
                _require(owner in element_index, "unknown SSD element")
            index = own_index if owner is None else element_index[owner]
            _require(port in index, "unknown SSD connector")
            definition = index[port]
            endpoints.append((owner, port))
            descriptors.append(definition["type"])
            # A system input represents a source inside that system; a child
            # output is a source at the enclosing level. The XML endpoint order
            # itself does not encode direction.
            roles.append("source" if definition["kind"] == ("input" if owner is None else "output") else "destination")
        _require(descriptors[0] == descriptors[1], "SSD scalar type mismatch")
        _require(set(roles) == {"source", "destination"}, "unsupported SSD connector relationship")
        pair = frozenset(endpoints)
        destination = endpoints[roles.index("destination")]
        _require(pair not in seen and destination not in destinations, "duplicate SSD connection/destination")
        seen.add(pair)
        destinations.add(destination)
        rows.append(row)
    return rows


def _element(node, depth):
    _require(depth <= MAX_DEPTH, "SSD hierarchy depth")
    system = node.tag == SSD + "System"
    _shape(node, "System" if system else "Component", ("name",), () if system else ("source", "type"))
    containers = _containers(node, ("Connectors", "Elements", "Connections") if system else ("Connectors",))
    row = {"kind": "system" if system else "component", "name": _label(node.get("name")),
           "connectors": _connectors(containers.get("Connectors", ()))}
    if system:
        children = containers.get("Elements", ())
        _require(len(children) <= MAX_ITEMS, "SSD element count")
        row["elements"] = [_element(child, depth + 1) for child in children]
        row["connections"] = _connections(containers.get("Connections", ()), row["connectors"],
                                           _unique(row["elements"], "element"))
    else:
        # Source and MIME type are retained as descriptive strings, not resolved.
        row["source"] = None if node.get("source") is None else _label(node.get("source"))
        row["mediaType"] = None if node.get("type") is None else _label(node.get("type"))
    return row


def import_ssd_description(data):
    """Normalize the described hierarchy; refuse unsupported semantic content."""
    _require(type(data) is bytes and 0 < len(data) <= MAX_BYTES, "SSD bytes")
    try:
        text = data.decode("utf-8-sig")
        _require("<!DOCTYPE" not in text and "<!ENTITY" not in text, "unsupported SSD XML declaration")
        root = ET.fromstring(text)
    except (UnicodeError, ValueError, ET.ParseError) as exc:
        raise ProjectError("invalid SSD XML") from exc
    _shape(root, "SystemStructureDescription", ("name", "version"))
    _require(root.get("version") == "2.0" and len(root) == 1 and root[0].tag == SSD+"System", "SSD root/version")
    doc = {"format": FORMAT, "sourceVersion": "2.0", "name": _label(root.get("name")),
           "system": _element(root[0], 1), "execution": "NOT RUN", "peerQualification": "NOT RUN"}
    _size(doc)
    return doc


def _list(value):
    _require(type(value) is list and len(value) <= MAX_ITEMS, "SSD list")
    return value


def _write_element(parent, row, depth):
    _require(depth <= MAX_DEPTH and type(row) is dict and row.get("kind") in ("system", "component"), "SSD element kind/depth")
    system = row["kind"] == "system"
    _fields(row, "kind name connectors " + ("elements connections" if system else "source mediaType"), "SSD element")
    attrs = {"name": _label(row["name"])}
    if not system:
        for key, attr in (("source", "source"), ("mediaType", "type")):
            if row[key] is not None:
                attrs[attr] = _label(row[key])
    node = ET.SubElement(parent, SSD + ("System" if system else "Component"), attrs)
    if _list(row["connectors"]):
        group = ET.SubElement(node, SSD+"Connectors")
        for c in row["connectors"]:
            _fields(c, "name kind type", "SSD connector")
            _require(c["kind"] in ("input", "output") and type(c["type"]) is str and c["type"] in TYPES, "SSD connector type")
            child = ET.SubElement(group, SSD+"Connector", {"name": _label(c["name"]), "kind": c["kind"]})
            ET.SubElement(child, SSC+c["type"])
    if system:
        if _list(row["elements"]):
            group = ET.SubElement(node, SSD+"Elements")
            for child in row["elements"]:
                _write_element(group, child, depth + 1)
        if _list(row["connections"]):
            group = ET.SubElement(node, SSD+"Connections")
            for c in row["connections"]:
                _fields(c, "startElement startConnector endElement endConnector", "SSD connection")
                attrs = {key: _label(value) for key, value in c.items() if value is not None}
                ET.SubElement(group, SSD+"Connection", attrs)


def export_ssd_description(doc):
    """Render normalized XML and check the same admitted semantics on re-import."""
    _fields(doc, "format sourceVersion name system execution peerQualification", "SSD document")
    _require(doc["format"] == FORMAT and doc["sourceVersion"] == "2.0" and
             doc["execution"] == doc["peerQualification"] == "NOT RUN", "SSD format/qualification")
    _size(doc)
    root = ET.Element(SSD+"SystemStructureDescription", {"name": _label(doc["name"]), "version": "2.0"})
    _write_element(root, doc["system"], 1)
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    _require(import_ssd_description(data) == doc, "SSD round-trip mismatch")
    return data
