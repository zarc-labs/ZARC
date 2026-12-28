"""Bounded AUTOSAR XML package inventory; no schema or runtime claim."""
import hashlib
import re
import xml.etree.ElementTree as ET

NS = "{http://autosar.org/schema/r4.0}"
MAX_XML = 1024 * 1024
SELECTED = {"APPLICATION-SW-COMPONENT-TYPE", "COMPOSITION-SW-COMPONENT-TYPE",
            "SENDER-RECEIVER-INTERFACE", "CLIENT-SERVER-INTERFACE", "SERVICE-INTERFACE"}


def inspect_arxml(raw):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_XML:
        raise ValueError("invalid XML size")
    try:
        text = raw.decode("utf-8-sig")
        if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.IGNORECASE):
            raise ValueError("XML declarations outside selected subset")
        root = ET.fromstring(text)
    except (UnicodeError, ET.ParseError) as error:
        raise ValueError("invalid XML") from error
    if root.tag != NS + "AUTOSAR":
        raise ValueError("unsupported AUTOSAR namespace")
    if sum(1 for _ in root.iter()) > 8192:
        raise ValueError("XML element budget exceeded")
    identities = set()
    records, unsupported = [], []

    def name(node):
        names = node.findall(NS + "SHORT-NAME")
        if len(names) != 1 or len(names[0]) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,127}", names[0].text or ""):
            raise ValueError("unsupported short name")
        return names[0].text

    def add(path):
        if path in identities:
            raise ValueError("duplicate package or element path")
        identities.add(path)

    def selected_children(element, kind, path):
        containers = {
            "APPLICATION-SW-COMPONENT-TYPE": ("PORTS", {"P-PORT-PROTOTYPE", "R-PORT-PROTOTYPE", "PR-PORT-PROTOTYPE"}),
            "COMPOSITION-SW-COMPONENT-TYPE": ("PORTS", {"P-PORT-PROTOTYPE", "R-PORT-PROTOTYPE", "PR-PORT-PROTOTYPE"}),
            "SENDER-RECEIVER-INTERFACE": ("DATA-ELEMENTS", {"VARIABLE-DATA-PROTOTYPE"}),
            "CLIENT-SERVER-INTERFACE": ("OPERATIONS", {"CLIENT-SERVER-OPERATION"}),
        }
        if kind not in containers:
            return
        container_name, kinds = containers[kind]
        found = element.findall(NS + container_name)
        if len(found) > 1:
            raise ValueError("duplicate selected element container")
        for container in found:
            for child in container:
                if not child.tag.startswith(NS):
                    raise ValueError("unsupported nested element namespace")
                child_kind = child.tag[len(NS):]
                child_path = path + "/" + name(child)
                add(child_path)
                selected = records if child_kind in kinds else unsupported
                selected.append({"path": child_path, "kind": child_kind})

    def packages(container, prefix, depth):
        if depth > 16:
            raise ValueError("package nesting limit exceeded")
        for package in container:
            if package.tag != NS + "AR-PACKAGE":
                raise ValueError("unsupported package structure")
            path = prefix + "/" + name(package)
            add(path)
            records.append({"path": path, "kind": "AR-PACKAGE"})
            for elements in package.findall(NS + "ELEMENTS"):
                for element in elements:
                    if not element.tag.startswith(NS):
                        raise ValueError("unsupported element namespace")
                    kind = element.tag[len(NS):]
                    element_path = path + "/" + name(element)
                    add(element_path)
                    if kind in SELECTED:
                        records.append({"path": element_path, "kind": kind})
                        selected_children(element, kind, element_path)
                    else:
                        unsupported.append({"path": element_path, "kind": kind})
            for nested in package.findall(NS + "AR-PACKAGES"):
                packages(nested, path, depth + 1)

    top = root.findall(NS + "AR-PACKAGES")
    if len(top) != 1:
        raise ValueError("expected one top-level package container")
    packages(top[0], "", 1)
    return {"format": "AUTOSAR r4.0 XML namespace subset", "source_sha256": hashlib.sha256(raw).hexdigest(),
            "records": sorted(records, key=lambda x: x["path"]), "unsupported_elements": sorted(unsupported, key=lambda x: x["path"]),
            "scope": "package and selected nested element names only; properties and references not assessed",
            "schema_conformance": "NOT RUN", "native_interoperability": "NOT RUN", "acceptance": "NOT RUN"}
