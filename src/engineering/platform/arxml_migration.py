"""Strict selected ARXML interface migration; unsupported semantics block output."""
# SPDX-License-Identifier: Apache-2.0
from fractions import Fraction
import hashlib
import re
import xml.etree.ElementTree as ET
from engineering.local_exchange.serialization import sha256_object
from engineering.services.composition import validate_exact_fields, is_valid_identifier
from engineering.services.deployment import valid_digest
from .arxml_inventory import NS, MAX_XML
from .arxml_schema import validate_arxml

NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,127}")
INTEGER = re.compile(r"-?(?:0|[1-9][0-9]{0,11})")
NUMBER = re.compile(r"-?(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,12})?")


def _children(node, tags):
    if node.attrib or (node.text or "").strip() or any((c.tail or "").strip() for c in node):
        raise ValueError("unsupported container content")
    expected = [NS + t for t in tags]
    if [c.tag for c in node] != expected:
        raise ValueError("unsupported or ambiguous element structure")
    return list(node)


def _leaf(node, pattern=None):
    if node.attrib or len(node) or not isinstance(node.text, str):
        raise ValueError("unsupported leaf content")
    value = node.text.strip()
    if not value or len(value) > 128 or (pattern and not pattern.fullmatch(value)):
        raise ValueError("invalid leaf value")
    return value


def _reference(node, dest):
    if node.attrib != {"DEST": dest} or len(node) or not isinstance(node.text, str):
        raise ValueError("invalid typed reference")
    path = node.text.strip()
    if not path.startswith("/") or not all(NAME.fullmatch(p) for p in path[1:].split("/")):
        raise ValueError("invalid reference path")
    return path


def _many(node, tag):
    if node.attrib or (node.text or "").strip() or not 1 <= len(node) <= 128:
        raise ValueError("unsupported inventory container")
    if any(c.tag != NS + tag or (c.tail or "").strip() for c in node):
        raise ValueError("unsupported inventory element")
    return list(node)


def _descriptor(row):
    validate_exact_fields(row, ("source_id", "native_id", "type", "unit", "direction",
                                "scale_numerator", "scale_denominator", "offset_numerator",
                                "offset_denominator", "initial_raw", "invalid_raw"))
    if (row["type"] not in ("uint8", "uint16", "uint32", "int8", "int16", "int32")
            or not is_valid_identifier(row["native_id"]) or row["direction"] not in ("receive", "send")
            or not isinstance(row["unit"], str) or not row["unit"].strip()):
        raise ValueError("invalid native descriptor")
    bits = int(row["type"].lstrip("uint"))
    signed = row["type"].startswith("int")
    lo, hi = (-(1 << (bits-1)), (1 << (bits-1))-1) if signed else (0, (1 << bits)-1)
    if (any(type(row[k]) is not int or not lo <= row[k] <= hi for k in ("initial_raw", "invalid_raw"))
            or row["initial_raw"] == row["invalid_raw"]):
        raise ValueError("invalid native raw semantics")
    for numerator, denominator in (("scale_numerator", "scale_denominator"),
                                   ("offset_numerator", "offset_denominator")):
        if (type(row[numerator]) is not int or type(row[denominator]) is not int
                or not -2**63 < row[numerator] < 2**63 or not 0 < row[denominator] < 2**63):
            raise ValueError("invalid native rational representation")
    if row["scale_numerator"] == 0:
        raise ValueError("zero scale")


def migrate_arxml(raw, xsd, allocation, *, expected_source_sha256, expected_xsd_sha256,
                  expected_allocation_sha256):
    if (not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_XML
            or not valid_digest(expected_source_sha256)
            or hashlib.sha256(raw).hexdigest() != expected_source_sha256
            or not valid_digest(expected_allocation_sha256)
            or sha256_object(allocation) != expected_allocation_sha256):
        raise ValueError("source or allocation fingerprint mismatch")
    validate_exact_fields(allocation, ("schema", "edition", "rights", "component", "signals"))
    rights = allocation["rights"]
    validate_exact_fields(rights, ("basis", "review_sha256"))
    if (allocation["schema"] != "zarc.arxml-interface-allocation/1"
            or not is_valid_identifier(allocation["edition"])
            or rights["basis"] not in ("SYNTHETIC", "LICENSED_DECLARATION")
            or not valid_digest(rights["review_sha256"])
            or not isinstance(allocation["signals"], dict) or not 1 <= len(allocation["signals"]) <= 128):
        raise ValueError("unsupported or unauthorized migration allocation")
    validated = validate_arxml(raw, xsd, expected_schema_sha256=expected_xsd_sha256)
    losses = []
    config = None
    if validated["xsd_check"] != "PASS":
        losses.append("pinned local schema validation failed")
    else:
        try:
            root = ET.fromstring(raw)
            top, = _children(root, ["AR-PACKAGES"])
            objects = {}

            def packages(container, prefix="", depth=0):
                if depth >= 16:
                    raise ValueError("package nesting limit")
                for package in _many(container, "AR-PACKAGE"):
                    tags = [c.tag for c in package]
                    names = ["SHORT-NAME", "ELEMENTS"]
                    if tags == [NS + "SHORT-NAME", NS + "ELEMENTS", NS + "AR-PACKAGES"]:
                        names.append("AR-PACKAGES")
                    parts = _children(package, names)
                    path = prefix + "/" + _leaf(parts[0], NAME)
                    for element in parts[1]:
                        if not element.tag.startswith(NS) or not len(element) or element[0].tag != NS+"SHORT-NAME":
                            raise ValueError("unsupported package member")
                        identity = path + "/" + _leaf(element[0], NAME)
                        if identity in objects or len(objects) >= 512:
                            raise ValueError("duplicate or oversized source inventory")
                        objects[identity] = element
                    if parts[1].attrib or (parts[1].text or "").strip() or any(
                            (e.tail or "").strip() for e in parts[1]):
                        raise ValueError("unsupported element container")
                    if len(parts) == 3:
                        packages(parts[2], path, depth+1)
            packages(top)
            used = set()

            def get(path, kind):
                if path not in objects or objects[path].tag != NS+kind:
                    raise ValueError("unresolved or incompatible typed reference")
                used.add(path)
                return objects[path]

            component = get(allocation["component"], "APPLICATION-SW-COMPONENT-TYPE")
            _, ports = _children(component, ["SHORT-NAME", "PORTS"])
            result = []
            for port in ports:
                if port.tag == NS+"R-PORT-PROTOTYPE":
                    direction, ref = "receive", "REQUIRED-INTERFACE-TREF"
                elif port.tag == NS+"P-PORT-PROTOTYPE":
                    direction, ref = "send", "PROVIDED-INTERFACE-TREF"
                else:
                    raise ValueError("unsupported component port")
                pname, pref = _children(port, ["SHORT-NAME", ref])
                port_name = _leaf(pname, NAME)
                interface_path = _reference(pref, "SENDER-RECEIVER-INTERFACE")
                interface = get(interface_path, "SENDER-RECEIVER-INTERFACE")
                _, elements = _children(interface, ["SHORT-NAME", "DATA-ELEMENTS"])
                for variable in _many(elements, "VARIABLE-DATA-PROTOTYPE"):
                    name, tref, initial = _children(variable, ["SHORT-NAME", "TYPE-TREF", "INIT-VALUE"])
                    source_id = allocation["component"] + "/" + port_name + "/" + _leaf(name, NAME)
                    typ = get(_reference(tref, "IMPLEMENTATION-DATA-TYPE"), "IMPLEMENTATION-DATA-TYPE")
                    _, category, props = _children(typ, ["SHORT-NAME", "CATEGORY", "SW-DATA-DEF-PROPS"])
                    if _leaf(category) != "VALUE":
                        raise ValueError("unsupported implementation category")
                    variants, = _children(props, ["SW-DATA-DEF-PROPS-VARIANTS"])
                    conditional, = _children(variants, ["SW-DATA-DEF-PROPS-CONDITIONAL"])
                    base_ref, compu_ref, unit_ref = _children(conditional,
                        ["BASE-TYPE-REF", "COMPU-METHOD-REF", "UNIT-REF"])
                    base = get(_reference(base_ref, "SW-BASE-TYPE"), "SW-BASE-TYPE")
                    _, size, encoding = _children(base, ["SHORT-NAME", "BASE-TYPE-SIZE", "BASE-TYPE-ENCODING"])
                    width, enc = int(_leaf(size, INTEGER)), _leaf(encoding)
                    if width not in (8,16,32) or enc not in ("NONE", "2C"):
                        raise ValueError("unsupported integer type")
                    dtype = ("int" if enc == "2C" else "uint") + str(width)
                    unit = get(_reference(unit_ref, "UNIT"), "UNIT")
                    _, display = _children(unit, ["SHORT-NAME", "DISPLAY-NAME"])
                    compu = get(_reference(compu_ref, "COMPU-METHOD"), "COMPU-METHOD")
                    # IDENTICAL is representable without a native schema change.
                    # Reject any extra transform on this selected identity form.
                    if [c.tag for c in compu] == [NS+"SHORT-NAME", NS+"CATEGORY"]:
                        _, category = _children(compu, ["SHORT-NAME", "CATEGORY"])
                        if _leaf(category) != "IDENTICAL":
                            raise ValueError("unsupported computation method without transform")
                        offset, factor = Fraction(0), Fraction(1)
                    else:
                        _, category, transform = _children(compu, ["SHORT-NAME", "CATEGORY", "COMPU-INTERNAL-TO-PHYS"])
                        if _leaf(category) != "LINEAR":
                            raise ValueError("unsupported computation method")
                        scales, = _children(transform, ["COMPU-SCALES"])
                        scale, = _many(scales, "COMPU-SCALE")
                        coeffs, = _children(scale, ["COMPU-RATIONAL-COEFFS"])
                        numerator, denominator = _children(coeffs, ["COMPU-NUMERATOR", "COMPU-DENOMINATOR"])
                        n0,n1 = _children(numerator, ["V","V"])
                        d0, = _children(denominator, ["V"])
                        d = Fraction(_leaf(d0, NUMBER))
                        if d == 0:
                            raise ValueError("zero scale denominator")
                        offset, factor = Fraction(_leaf(n0, NUMBER))/d, Fraction(_leaf(n1, NUMBER))/d
                    value_spec, = _children(initial, ["NUMERICAL-VALUE-SPECIFICATION"])
                    value, = _children(value_spec, ["VALUE"])
                    policy = allocation["signals"].get(source_id)
                    validate_exact_fields(policy, ("native_id", "invalid_raw"))
                    row = {"source_id": source_id, "native_id": policy["native_id"],
                           "type": dtype, "unit": _leaf(display), "direction": direction,
                           "scale_numerator": factor.numerator, "scale_denominator": factor.denominator,
                           "offset_numerator": offset.numerator, "offset_denominator": offset.denominator,
                           "initial_raw": int(_leaf(value, INTEGER)), "invalid_raw": policy["invalid_raw"]}
                    _descriptor(row)
                    result.append(row)
            if ports.attrib or (ports.text or "").strip() or any((p.tail or "").strip() for p in ports):
                raise ValueError("unsupported port container")
            if (used != set(objects) or not result or len(result) > 128
                    or {r["source_id"] for r in result} != set(allocation["signals"])
                    or len({r["native_id"] for r in result}) != len(result)
                    or len({r["source_id"] for r in result}) != len(result)):
                raise ValueError("untranslated, ambiguous or unallocated source objects")
            config = {"schema": "zarc.native-interface-configuration/1",
                      "source_edition": allocation["edition"], "signals": sorted(result, key=lambda x:x["native_id"])}
        except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
            losses.append(str(exc))
    report = {"source_sha256": expected_source_sha256, "xsd_sha256": expected_xsd_sha256,
              "allocation_sha256": expected_allocation_sha256, "rights": dict(rights),
              "losses": losses, "candidate_configuration": config,
              "candidate_configuration_sha256": sha256_object(config) if config else None,
              "translation_result": "HOLD" if losses else "CANDIDATE",
              "control_authority": False, "native_build": "NOT RUN", "acceptance": "NOT RUN"}
    return {**report, "report_sha256": sha256_object(report)}
