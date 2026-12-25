"""Read-only bounded interchange inspection; never loads executable model code."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
import io
import json
import math
import re
import struct
import zipfile
import xml.etree.ElementTree as ET

from engineering.output_policy import Refusal, require

MAX_BYTES = 16 * 1024 * 1024
MAX_XML = 1024 * 1024
MAX_ENTRIES = 256
SSP = "{http://ssp-standard.org/SSP1/SystemStructureDescription}"


def _bytes(data, limit=MAX_BYTES):
    require(type(data) is bytes and 0 < len(data) <= limit, "input",
            "not a bounded byte string",
            expected="bytes between 1 and " + str(limit) + " bytes, got "
                     + (str(len(data)) + " bytes" if type(data) is bytes
                        else type(data).__name__))
    return data


def _xml(data):
    text = _bytes(data, MAX_XML).decode("utf-8-sig")
    require("<!DOCTYPE" not in text.upper() and "<!ENTITY" not in text.upper()
            and "\x00" not in text, "XML document",
            "DTD, general entity or NUL byte present",
            expected="a document with no DOCTYPE or ENTITY declaration, no NUL byte and a UTF-8 "
                     "encoding; the reader never resolves external declarations")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise Refusal("XML document", "not well-formed",
                      expected="one parseable root element; the parser reported "
                               + str(exc)) from exc
    require(sum(1 for _ in root.iter()) <= 10000, "XML document",
            "element count above the admitted bound",
            expected="at most 10000 elements, because the tree is held whole in memory")
    return root


def _name(value, where="identifier"):
    require(isinstance(value, str) and 0 < len(value) <= 256, where,
            "identifier missing or oversized",
            expected="a non-empty string of at most 256 characters, got "
                     + type(value).__name__)
    return value


def _path(value, where="archive member name"):
    value = _name(value, where)
    require("\\" not in value and ":" not in value and "%" not in value
            and all(part not in ("", ".", "..") for part in value.split("/")),
            where, "path is not archive-local",
            expected="a relative POSIX path with no drive letter, backslash, percent sign, empty "
                     "segment or '.'/'..' segment, got " + repr(value))
    return value


def _archive(data):
    """Inspect in memory; no extraction, symlinks, or executable loading."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(_bytes(data)))
        with archive:
            items = archive.infolist()
            require(items and len(items) <= MAX_ENTRIES, "archive member list",
                    "container empty or above the admitted entry count",
                    expected="between 1 and " + str(MAX_ENTRIES) + " members, got "
                             + str(len(items)))
            require(sum(item.file_size for item in items) <= MAX_BYTES, "archive contents",
                    "expanded size above the admitted bound",
                    expected="at most " + str(MAX_BYTES) + " bytes once expanded")
            result = {}
            seen = set()
            for item in items:
                path = _path(item.filename.rstrip("/") if item.is_dir() else item.filename)
                require(path.casefold() not in seen and not item.flag_bits & 1
                        and (item.external_attr >> 16) & 0o170000 != 0o120000,
                        "archive member " + path,
                        "case-duplicate, encrypted or symlinked entry",
                        expected="names distinct when case-folded, the encryption flag clear and "
                                 "the file mode not a symlink")
                seen.add(path.casefold())
                if not item.is_dir():
                    require(item.file_size <= MAX_BYTES, "archive member " + path,
                            "member larger than the admitted bound",
                            expected="at most " + str(MAX_BYTES) + " bytes per member")
                    result[path] = archive.read(item)
            return result
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise Refusal("archive", "not an inspectable ZIP container",
                      expected="a readable ZIP archive whose members can be inspected in memory; "
                               + type(exc).__name__ + ": " + str(exc)) from exc


def _report(kind, version, data, **fields):
    return {"schema": "zarc.interchange-inspection/1", "format": kind,
            "version": version, "source_sha256": hashlib.sha256(data).hexdigest(),
            "scope": "READ_ONLY_SUBSET", "execution": "NOT RUN",
            "independent_validation": "NOT RUN", "acceptance": "NOT RUN", **fields}


def inspect_fmu(data):
    members = _archive(data)
    require("modelDescription.xml" in members, "archive root", "model description absent",
            expected="a member named 'modelDescription.xml', which every FMI 2.0 and 3.0 package "
                     "carries")
    root = _xml(members["modelDescription.xml"])
    version = root.get("fmiVersion")
    require(root.tag == "fmiModelDescription" and version in ("2.0", "3.0"),
            "modelDescription.xml: /fmiModelDescription@fmiVersion",
            "unsupported FMI version",
            expected="a fmiModelDescription root with fmiVersion '2.0' or '3.0', got "
                     + repr(root.tag) + " fmiVersion=" + repr(version))
    modes = {}
    for mode in ("CoSimulation", "ModelExchange", "ScheduledExecution"):
        node = root.find(mode)
        if node is not None:
            require(not (mode == "ScheduledExecution" and version != "3.0"),
                    "modelDescription.xml: /" + mode,
                    "scheduled execution requires FMI 3",
                    expected="a ScheduledExecution element only when fmiVersion is '3.0', not "
                             + repr(version))
            identifier = _name(node.get("modelIdentifier"), mode + "@modelIdentifier")
            require(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", identifier),
                    mode + "@modelIdentifier", "invalid model identifier",
                    expected="an XML name starting with a letter or underscore, got "
                             + repr(identifier))
            modes[mode] = identifier
    variables = root.find("ModelVariables")
    require(modes and variables is not None, "modelDescription.xml",
            "no interface type or no variable declarations",
            expected="at least one of CoSimulation/ModelExchange/ScheduledExecution plus a "
                     "ModelVariables element")
    ports = {}
    for variable in variables:
        name = _name(variable.get("name"), "ModelVariables/ScalarVariable@name")
        require(name not in ports, "ModelVariables variable '" + name + "'",
                "duplicate variable name",
                expected="one declaration per variable name, because the port map is keyed by it")
        ref = variable.get("valueReference", "")
        require(re.fullmatch(r"[0-9]{1,10}", ref) and int(ref) <= 0xffffffff,
                "ModelVariables/'" + name + "'@valueReference", "invalid value reference",
                expected="an unsigned 32-bit integer written in decimal, got " + repr(ref))
        if version == "2.0":
            require(variable.tag == "ScalarVariable" and len(variable) == 1,
                    "ModelVariables/" + variable.tag, "unsupported FMI 2 variable declaration",
                    expected="a ScalarVariable with exactly one typed child, got "
                             + str(len(variable)))
            scalar = variable[0]
        else:
            scalar = variable
        ports[name] = {"type": scalar.tag, "value_reference": int(ref),
                       "causality": variable.get("causality", "local"),
                       "unit": scalar.get("unit")}
    return _report("FMU", version, data, model=_name(root.get("modelName"), "modelName"),
                   interfaces=modes, variables=ports,
                   members=sorted(members), binaries_loaded=False)


def inspect_ssp(data):
    members = _archive(data)
    require("SystemStructure.ssd" in members, "archive root", "SSP root description absent",
            expected="a member named 'SystemStructure.ssd'")
    root = _xml(members["SystemStructure.ssd"])
    require(root.tag == SSP+"SystemStructureDescription" and root.get("version") == "1.0",
            "SystemStructure.ssd: root@version", "only SSP 1.0 flat system subset supported",
            expected="a SystemStructureDescription element with version='1.0', got "
                     + repr(root.get("version")))
    system = root.find(SSP+"System")
    require(system is not None, "SystemStructure.ssd", "no System element",
            expected="exactly one /System element describing the flat subsystem")
    elements = system.find(SSP+"Elements")
    require(elements is not None, "SystemStructure.ssd: /System", "no Elements element",
            expected="a /System/Elements container, even if it holds no component")
    components = {}
    for element in elements:
        require(element.tag == SSP+"Component", "SystemStructure.ssd: /System/Elements/"
                + element.tag, "nested or non-FMU element",
                expected="only Component children in the flat system subset")
        name = _name(element.get("name"), "Component@name")
        source = _path(element.get("source"), "Component@source")
        require(name not in components and source in members and source.endswith(".fmu"),
                "Component '" + name + "'", "duplicate or unavailable component",
                expected="a unique name whose 'source' member " + repr(source)
                         + " is present in the archive and ends with '.fmu'")
        model = inspect_fmu(members[source])
        connectors = {}
        for connector in element.findall(SSP+"Connectors/"+SSP+"Connector"):
            cname = _name(connector.get("name"), "Connector@name")
            kind = connector.get("kind")
            require(cname not in connectors and kind in ("input", "output"),
                    "Component '" + name + "'/Connector '" + cname + "'",
                    "duplicate or unsupported connector",
                    expected="a unique connector name with kind 'input' or 'output', got "
                             + repr(kind))
            require(model["variables"].get(cname, {}).get("causality") == kind,
                    "Component '" + name + "'/Connector '" + cname + "'@kind",
                    "connector and FMU causality mismatch",
                    expected="kind equal to the referenced FMU variable's causality '"
                             + str(model["variables"].get(cname, {}).get("causality")) + "'")
            connectors[cname] = kind
        components[name] = {"source": source, "model": model, "connectors": connectors}
    connections = []
    destinations = set()
    for connection in system.findall(SSP+"Connections/"+SSP+"Connection"):
        start, end = connection.get("startElement"), connection.get("endElement")
        output, inp = connection.get("startConnector"), connection.get("endConnector")
        require(not (components.get(start, {}).get("connectors", {}).get(output) != "output"
                     or components.get(end, {}).get("connectors", {}).get(inp) != "input"
                     or (end, inp) in destinations),
                "Connection " + str(start) + "." + str(output) + " -> " + str(end) + "." + str(inp),
                "unsupported or conflicting connection",
                expected="an existing output connector at the start and an input at the end, with "
                         "no earlier connection already driving that input")
        destinations.add((end, inp))
        connections.append([start, output, end, inp])
    return _report("SSP", "1.0", data, system=_name(system.get("name"), "System@name"),
                   components=components, connections=connections,
                   parameterization="NOT ASSESSED")


def _number(value, nonnegative=False, where="numeric field"):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise Refusal(where, "not a number",
                      expected="a decimal or integer value, got " + repr(value)) from exc
    require(math.isfinite(number) and not (nonnegative and number < 0), where,
            "non-finite or negative numeric field",
            expected=("a finite number" if not nonnegative else "a finite number greater than or "
                      "equal to zero") + ", got " + repr(value))
    return number


def inspect_openscenario(data):
    root = _xml(data)
    header = root.find("FileHeader")
    rev_major = header.get("revMajor") if header is not None else None
    rev_minor = header.get("revMinor") if header is not None else None
    require(root.tag == "OpenSCENARIO" and (rev_major, rev_minor) == ("1", "2"),
            "OpenSCENARIO/FileHeader@revMajor.revMinor",
            "only OpenSCENARIO XML 1.2 inventory supported",
            expected="an OpenSCENARIO root whose FileHeader reads revMajor='1' revMinor='2', got "
                     + repr(root.tag) + " " + repr(rev_major) + "/" + repr(rev_minor))
    entities = [_name(node.get("name"), "Entities/ScenarioObject@name")
                for node in root.findall("./Entities/ScenarioObject")]
    require(len(entities) == len(set(entities)), "Entities/ScenarioObject",
            "duplicate scenario entity",
            expected="one ScenarioObject per name, because later entries would shadow earlier ones")
    speeds = []
    for action in root.iter("SpeedAction"):
        target = action.find("./SpeedActionTarget/AbsoluteTargetSpeed")
        dynamics = action.find("SpeedActionDynamics")
        require(target is not None and dynamics is not None,
                "Story/Actors/Property/SpeedAction", "only absolute speed actions can be inspected",
                expected="a SpeedActionTarget/AbsoluteTargetSpeed and a SpeedActionDynamics; "
                         "relative or dynamic-target speed actions are out of the admitted subset")
        speeds.append({"target_m_s": _number(target.get("value"), True,
                                            "AbsoluteTargetSpeed@value"),
                       "shape": _name(dynamics.get("dynamicsShape"),
                                      "SpeedActionDynamics@dynamicsShape"),
                       "dimension": _name(dynamics.get("dynamicsDimension"),
                                          "SpeedActionDynamics@dynamicsDimension"),
                       "value": _number(dynamics.get("value"), True,
                                        "SpeedActionDynamics@value")})
    return _report("OpenSCENARIO XML", "1.2", data, entities=entities,
                   speed_actions=speeds, trigger_semantics="NOT ASSESSED")


def inspect_opendrive(data):
    root = _xml(data)
    header = root.find("header")
    require(root.tag == "OpenDRIVE" and header is not None
            and (header.get("revMajor"), header.get("revMinor")) == ("1", "7"),
            "OpenDRIVE/header@revMajor.revMinor", "only OpenDRIVE 1.7 road inventory supported",
            expected="an OpenDRIVE root whose header reads revMajor='1' revMinor='7'")
    roads = {}
    for road in root.findall("road"):
        name = _name(road.get("id"), "road@id")
        require(name not in roads, "road@" + name, "duplicate road identifier",
                expected="one road element per id, because the inventory is keyed by it")
        length = _number(road.get("length"), True, "road '" + name + "'@length")
        require(length != 0, "road '" + name + "'@length", "zero-length road",
                expected="a length greater than zero metres")
        roads[name] = {"length_m": length, "junction": road.get("junction"),
                       "geometry_count": len(road.findall("./planView/geometry"))}
    return _report("OpenDRIVE", "1.7", data, roads=roads,
                   geometry_and_connectivity="NOT ASSESSED")


def _json(data, where="JSON document"):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, where + " member '" + str(key) + "'",
                    "duplicate JSON key",
                    expected="each member name to appear once, because json would otherwise keep "
                             "the last value and shadow the earlier one")
            result[key] = value
        return result

    def reject(value):
        raise Refusal(where, "non-finite JSON constant",
                      expected="a finite number; " + repr(value)
                               + " has no IEEE-754 equivalent here")

    try:
        value = json.loads(_bytes(data).decode("utf-8"), object_pairs_hook=pairs,
                           parse_constant=reject)
    except (UnicodeError, RecursionError, json.JSONDecodeError) as exc:
        raise Refusal(where, "not a decodable JSON document",
                      expected="UTF-8 JSON within the decoder's recursion depth; "
                               + type(exc).__name__ + ": " + str(exc)) from exc
    require(type(value) is dict, where, "root is not an object",
            expected="an object at the document root, got " + type(value).__name__)
    return value


def inspect_gltf(data):
    _bytes(data)
    binary = data.startswith(b"glTF")
    bin_size = None
    if binary:
        require(len(data) >= 20, "GLB header", "truncated GLB header",
                expected="at least 20 bytes of header, got " + str(len(data)))
        magic, version, length, size, kind = struct.unpack_from("<4sIII4s", data)
        require(version == 2 and length == len(data) and kind == b"JSON" and size % 4 == 0,
                "GLB header", "invalid GLB 2.0 header",
                expected="version 2, a total length equal to the buffer (" + str(length)
                         + " declared), a 'JSON' first chunk kind and a 4-aligned chunk size")
        end = 20 + size
        require(end <= len(data), "GLB header/chunkLength", "truncated GLB JSON",
                expected="a declared JSON chunk that fits the buffer; " + str(end)
                         + " exceeds " + str(len(data)))
        document = _json(data[20:end], "GLB JSON chunk")
        if end < len(data):
            require(end + 8 <= len(data), "GLB binary chunk", "truncated binary chunk",
                    expected="8 more bytes of chunk header after offset " + str(end))
            bin_size, kind = struct.unpack_from("<I4s", data, end)
            require(kind == b"BIN\x00" and bin_size % 4 == 0
                    and end + 8 + bin_size == len(data),
                    "GLB binary chunk", "unsupported GLB chunk layout",
                    expected="a 'BIN\\0' chunk whose padded length accounts for the whole buffer")
    else:
        document = _json(data, "glTF JSON document")
    require(document.get("asset", {}).get("version") == "2.0", "asset@version",
            "only glTF 2.0 supported",
            expected="'2.0', got " + repr(document.get("asset", {}).get("version")))
    counts = {}
    for name in ("scenes", "nodes", "meshes", "animations", "buffers"):
        items = document.get(name, [])
        require(type(items) is list and all(type(item) is dict for item in items),
                "glTF document /" + name, "invalid glTF inventory",
                expected="an array of objects, got " + type(items).__name__)
        counts[name] = len(items)
    for index, buffer in enumerate(document.get("buffers", [])):
        length = buffer.get("byteLength")
        require(type(length) is int and length >= 1, "buffers[" + str(index) + "].byteLength",
                "invalid buffer length", expected="an integer of at least 1, got " + repr(length))
        if "uri" not in buffer:
            require(index == 0 and bin_size is not None and length <= bin_size <= length + 3,
                    "buffers[" + str(index) + "]@uri", "unavailable embedded buffer",
                    expected="the first buffer only, with a BIN chunk of " + str(length)
                             + " to " + str(length + 3) + " bytes to read it from")
    return _report("GLB" if binary else "glTF", "2.0", data, counts=counts,
                   external_resources="NOT RESOLVED", geometry="NOT VALIDATED")


def inspect_sumo_tripinfo(data):
    root = _xml(data)
    require(root.tag == "tripinfos", "SUMO output root", "unsupported SUMO output",
            expected="a tripinfos root element, got " + repr(root.tag))
    trips = {}
    for trip in root.findall("tripinfo"):
        name = _name(trip.get("id"), "tripinfo@id")
        require(name not in trips, "tripinfo '" + name + "'@id", "duplicate trip identifier",
                expected="one tripinfo element per id")
        depart = _number(trip.get("depart"), True, "tripinfo '" + name + "'@depart")
        arrival = _number(trip.get("arrival"), True, "tripinfo '" + name + "'@arrival")
        duration = _number(trip.get("duration"), True, "tripinfo '" + name + "'@duration")
        require(arrival >= depart and math.isclose(arrival-depart, duration, abs_tol=0.02),
                "tripinfo '" + name + "'@arrival", "inconsistent completed trip time",
                expected="arrival at or after depart with arrival-depart within 0.02 s of "
                         "duration=" + str(duration))
        trips[name] = {"depart_s": depart, "arrival_s": arrival,
                       "duration_s": duration, "route_length_m":
                       _number(trip.get("routeLength"), True, "tripinfo '" + name + "'@routeLength")}
    return _report("SUMO tripinfo", "UNDECLARED", data, trips=trips,
                   producer_authentication="NOT ASSESSED")
