# SPDX-License-Identifier: Apache-2.0
"""Descriptive AUTOSAR R23-11 package/element name inventory.

This extracts names only. It explicitly counts omitted element content and
does not export an ARXML document or claim schema conformance.
"""
import re
from xml.etree import ElementTree as ET
from .virtual_engineering_project import MAX_BYTES, ProjectError, _require, _size

NS = "http://autosar.org/schema/r4.0"
PREFIX = "{" + NS + "}"
SCHEMA = "http://autosar.org/schema/r4.0 AUTOSAR_00052.xsd"
LOCATION = "{http://www.w3.org/2001/XMLSchema-instance}schemaLocation"
FORMAT = "zarc.arxml-name-inventory/1"
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,127}")


def inventory_arxml_names(data, edition):
    _require(edition == "R23-11" and type(data) is bytes and 0 < len(data) <= MAX_BYTES, "ARXML edition or bytes")
    try:
        text = data.decode("utf-8-sig")
        _require("<!DOCTYPE" not in text and "<!ENTITY" not in text, "unsupported XML declaration")
        root = ET.fromstring(text)
    except (UnicodeError, ValueError, ET.ParseError) as exc:
        raise ProjectError("invalid ARXML") from exc
    _require(root.tag == PREFIX + "AUTOSAR" and set(root.attrib) <= {LOCATION}, "ARXML root")
    _require(root.get(LOCATION) in (None, SCHEMA), "ARXML schema location outside subset")
    _require([child.tag for child in root] == [PREFIX + "AR-PACKAGES"], "ARXML package envelope")
    packages, elements = [], []
    paths = set()

    def short_name(node):
        names = node.findall(PREFIX + "SHORT-NAME")
        _require(len(names) == 1 and not names[0].attrib and not len(names[0]), "ARXML SHORT-NAME")
        name = names[0].text
        _require(type(name) is str and NAME.fullmatch(name), "ARXML name")
        return name

    def visit(container, parent, depth):
        _require(depth <= 32 and not container.attrib, "ARXML package depth or attributes")
        for pkg in container:
            _require(pkg.tag == PREFIX + "AR-PACKAGE" and len(packages) < 4096, "ARXML package")
            path = parent + "/" + short_name(pkg)
            _require(path not in paths, "duplicate ARXML path")
            paths.add(path)
            groups = list(pkg)
            _require(all(child.tag in {PREFIX + "SHORT-NAME", PREFIX + "ELEMENTS", PREFIX + "AR-PACKAGES"} for child in groups),
                     "unsupported package metadata")
            _require(not pkg.attrib, "unsupported package attributes")
            packages.append(path)
            for tag in ("ELEMENTS", "AR-PACKAGES"):
                _require(len(pkg.findall(PREFIX + tag)) <= 1, "duplicate ARXML group")
            group = pkg.find(PREFIX + "ELEMENTS")
            if group is not None:
                _require(not group.attrib, "ARXML element group")
                for element in group:
                    _require(element.tag.startswith(PREFIX) and len(elements) < 4096, "ARXML element")
                    item = path + "/" + short_name(element)
                    _require(item not in paths, "duplicate ARXML path")
                    paths.add(item)
                    elements.append({"path": item, "kind": element.tag[len(PREFIX):],
                                     "omittedChildElements": sum(1 for child in element if child.tag != PREFIX + "SHORT-NAME"),
                                     "omittedAttributes": len(element.attrib)})
            nested = pkg.find(PREFIX + "AR-PACKAGES")
            if nested is not None:
                visit(nested, path, depth + 1)

    visit(root[0], "", 0)
    doc = {"format": FORMAT, "declaredEdition": edition, "packages": packages, "elements": elements,
           "loss": "Name inventory only; all non-name element content and lexical XML formatting omitted",
           "schemaConformance": "NOT ASSESSED"}
    _size(doc)
    return doc
