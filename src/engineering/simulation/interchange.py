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

MAX_BYTES = 16 * 1024 * 1024
MAX_XML = 1024 * 1024
MAX_ENTRIES = 256
SSP = "{http://ssp-standard.org/SSP1/SystemStructureDescription}"


def _bytes(data, limit=MAX_BYTES):
    if type(data) is not bytes or not 0 < len(data) <= limit:
        raise ValueError("input outside declared byte limit")
    return data


def _xml(data):
    text = _bytes(data, MAX_XML).decode("utf-8-sig")
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper() or "\x00" in text:
        raise ValueError("DTD, entities and non-UTF-8 XML not admitted")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError("malformed XML") from exc
    if sum(1 for _ in root.iter()) > 10000:
        raise ValueError("XML element limit exceeded")
    return root


def _name(value):
    if not isinstance(value, str) or not value or len(value) > 256:
        raise ValueError("missing or oversized identifier")
    return value


def _path(value):
    value = _name(value)
    if ("\\" in value or ":" in value or "%" in value
            or any(part in ("", ".", "..") for part in value.split("/"))):
        raise ValueError("non-local archive path")
    return value


def _archive(data):
    """Inspect in memory; no extraction, symlinks, or executable loading."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(_bytes(data)))
        with archive:
            items = archive.infolist()
            if not items or len(items) > MAX_ENTRIES:
                raise ValueError("archive entry limit")
            if sum(item.file_size for item in items) > MAX_BYTES:
                raise ValueError("expanded archive size limit")
            result = {}
            seen = set()
            for item in items:
                path = _path(item.filename.rstrip("/") if item.is_dir() else item.filename)
                if (path.casefold() in seen or item.flag_bits & 1
                        or (item.external_attr >> 16) & 0o170000 == 0o120000):
                    raise ValueError("duplicate, encrypted or linked archive entry")
                seen.add(path.casefold())
                if not item.is_dir():
                    if item.file_size > MAX_BYTES:
                        raise ValueError("archive member limit")
                    result[path] = archive.read(item)
            return result
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise ValueError("unsupported or malformed archive") from exc


def _report(kind, version, data, **fields):
    return {"schema": "zarc.interchange-inspection/1", "format": kind,
            "version": version, "source_sha256": hashlib.sha256(data).hexdigest(),
            "scope": "READ_ONLY_SUBSET", "execution": "NOT RUN",
            "independent_validation": "NOT RUN", "acceptance": "NOT RUN", **fields}


def inspect_fmu(data):
    members = _archive(data)
    if "modelDescription.xml" not in members:
        raise ValueError("FMU model description missing")
    root = _xml(members["modelDescription.xml"])
    version = root.get("fmiVersion")
    if root.tag != "fmiModelDescription" or version not in ("2.0", "3.0"):
        raise ValueError("unsupported FMI version")
    modes = {}
    for mode in ("CoSimulation", "ModelExchange", "ScheduledExecution"):
        node = root.find(mode)
        if node is not None:
            if mode == "ScheduledExecution" and version != "3.0":
                raise ValueError("scheduled execution requires FMI 3")
            identifier = _name(node.get("modelIdentifier"))
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", identifier):
                raise ValueError("invalid model identifier")
            modes[mode] = identifier
    variables = root.find("ModelVariables")
    if not modes or variables is None:
        raise ValueError("missing interface or variable declarations")
    ports = {}
    for variable in variables:
        name = _name(variable.get("name"))
        if name in ports:
            raise ValueError("duplicate variable name")
        ref = variable.get("valueReference", "")
        if not re.fullmatch(r"[0-9]{1,10}", ref) or int(ref) > 0xffffffff:
            raise ValueError("invalid value reference")
        if version == "2.0":
            if variable.tag != "ScalarVariable" or len(variable) != 1:
                raise ValueError("unsupported FMI 2 variable declaration")
            scalar = variable[0]
        else:
            scalar = variable
        ports[name] = {"type": scalar.tag, "value_reference": int(ref),
                       "causality": variable.get("causality", "local"),
                       "unit": scalar.get("unit")}
    return _report("FMU", version, data, model=_name(root.get("modelName")),
                   interfaces=modes, variables=ports,
                   members=sorted(members), binaries_loaded=False)


def inspect_ssp(data):
    members = _archive(data)
    if "SystemStructure.ssd" not in members:
        raise ValueError("SSP root description missing")
    root = _xml(members["SystemStructure.ssd"])
    if root.tag != SSP+"SystemStructureDescription" or root.get("version") != "1.0":
        raise ValueError("only SSP 1.0 flat system subset supported")
    system = root.find(SSP+"System")
    if system is None:
        raise ValueError("missing system")
    elements = system.find(SSP+"Elements")
    if elements is None:
        raise ValueError("missing components")
    components = {}
    for element in elements:
        if element.tag != SSP+"Component":
            raise ValueError("nested or non-FMU elements unsupported")
        name, source = _name(element.get("name")), _path(element.get("source"))
        if name in components or source not in members or not source.endswith(".fmu"):
            raise ValueError("duplicate or unavailable component")
        model = inspect_fmu(members[source])
        connectors = {}
        for connector in element.findall(SSP+"Connectors/"+SSP+"Connector"):
            cname = _name(connector.get("name"))
            kind = connector.get("kind")
            if cname in connectors or kind not in ("input", "output"):
                raise ValueError("unsupported connector")
            if model["variables"].get(cname, {}).get("causality") != kind:
                raise ValueError("connector and FMU causality mismatch")
            connectors[cname] = kind
        components[name] = {"source": source, "model": model, "connectors": connectors}
    connections = []
    destinations = set()
    for connection in system.findall(SSP+"Connections/"+SSP+"Connection"):
        start, end = connection.get("startElement"), connection.get("endElement")
        output, inp = connection.get("startConnector"), connection.get("endConnector")
        if (components.get(start, {}).get("connectors", {}).get(output) != "output"
                or components.get(end, {}).get("connectors", {}).get(inp) != "input"
                or (end, inp) in destinations):
            raise ValueError("unsupported or conflicting connection")
        destinations.add((end, inp))
        connections.append([start, output, end, inp])
    return _report("SSP", "1.0", data, system=_name(system.get("name")),
                   components=components, connections=connections,
                   parameterization="NOT ASSESSED")


def _number(value, nonnegative=False):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("invalid numeric field") from exc
    if not math.isfinite(number) or (nonnegative and number < 0):
        raise ValueError("non-finite or negative numeric field")
    return number


def inspect_openscenario(data):
    root = _xml(data)
    header = root.find("FileHeader")
    if (root.tag != "OpenSCENARIO" or header is None
            or (header.get("revMajor"), header.get("revMinor")) != ("1", "2")):
        raise ValueError("only OpenSCENARIO XML 1.2 inventory supported")
    entities = [_name(node.get("name")) for node in root.findall("./Entities/ScenarioObject")]
    if len(entities) != len(set(entities)):
        raise ValueError("duplicate scenario entity")
    speeds = []
    for action in root.iter("SpeedAction"):
        target = action.find("./SpeedActionTarget/AbsoluteTargetSpeed")
        dynamics = action.find("SpeedActionDynamics")
        if target is None or dynamics is None:
            raise ValueError("only absolute speed actions can be inspected")
        speeds.append({"target_m_s": _number(target.get("value"), True),
                       "shape": _name(dynamics.get("dynamicsShape")),
                       "dimension": _name(dynamics.get("dynamicsDimension")),
                       "value": _number(dynamics.get("value"), True)})
    return _report("OpenSCENARIO XML", "1.2", data, entities=entities,
                   speed_actions=speeds, trigger_semantics="NOT ASSESSED")


def inspect_opendrive(data):
    root = _xml(data)
    header = root.find("header")
    if (root.tag != "OpenDRIVE" or header is None
            or (header.get("revMajor"), header.get("revMinor")) != ("1", "7")):
        raise ValueError("only OpenDRIVE 1.7 road inventory supported")
    roads = {}
    for road in root.findall("road"):
        name = _name(road.get("id"))
        if name in roads:
            raise ValueError("duplicate road identifier")
        length = _number(road.get("length"), True)
        if length == 0:
            raise ValueError("zero-length road")
        roads[name] = {"length_m": length, "junction": road.get("junction"),
                       "geometry_count": len(road.findall("./planView/geometry"))}
    return _report("OpenDRIVE", "1.7", data, roads=roads,
                   geometry_and_connectivity="NOT ASSESSED")


def _json(data):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def reject(value):
        raise ValueError("non-finite JSON constant")

    try:
        value = json.loads(_bytes(data).decode("utf-8"), object_pairs_hook=pairs,
                           parse_constant=reject)
    except (UnicodeError, RecursionError, json.JSONDecodeError) as exc:
        raise ValueError("invalid JSON document") from exc
    if type(value) is not dict:
        raise ValueError("JSON root must be an object")
    return value


def inspect_gltf(data):
    _bytes(data)
    binary = data.startswith(b"glTF")
    bin_size = None
    if binary:
        if len(data) < 20:
            raise ValueError("truncated GLB header")
        magic, version, length, size, kind = struct.unpack_from("<4sIII4s", data)
        if version != 2 or length != len(data) or kind != b"JSON" or size % 4:
            raise ValueError("invalid GLB 2.0 header")
        end = 20 + size
        if end > len(data):
            raise ValueError("truncated GLB JSON")
        document = _json(data[20:end])
        if end < len(data):
            if end + 8 > len(data):
                raise ValueError("truncated binary chunk")
            bin_size, kind = struct.unpack_from("<I4s", data, end)
            if kind != b"BIN\x00" or bin_size % 4 or end + 8 + bin_size != len(data):
                raise ValueError("unsupported GLB chunk layout")
    else:
        document = _json(data)
    if document.get("asset", {}).get("version") != "2.0":
        raise ValueError("only glTF 2.0 supported")
    counts = {}
    for name in ("scenes", "nodes", "meshes", "animations", "buffers"):
        items = document.get(name, [])
        if type(items) is not list or any(type(item) is not dict for item in items):
            raise ValueError("invalid glTF inventory")
        counts[name] = len(items)
    for index, buffer in enumerate(document.get("buffers", [])):
        length = buffer.get("byteLength")
        if type(length) is not int or length < 1:
            raise ValueError("invalid buffer length")
        if "uri" not in buffer:
            if index != 0 or bin_size is None or not length <= bin_size <= length + 3:
                raise ValueError("unavailable embedded buffer")
    return _report("GLB" if binary else "glTF", "2.0", data, counts=counts,
                   external_resources="NOT RESOLVED", geometry="NOT VALIDATED")


def inspect_sumo_tripinfo(data):
    root = _xml(data)
    if root.tag != "tripinfos":
        raise ValueError("unsupported SUMO output")
    trips = {}
    for trip in root.findall("tripinfo"):
        name = _name(trip.get("id"))
        if name in trips:
            raise ValueError("duplicate trip identifier")
        depart = _number(trip.get("depart"), True)
        arrival = _number(trip.get("arrival"), True)
        duration = _number(trip.get("duration"), True)
        if arrival < depart or not math.isclose(arrival-depart, duration, abs_tol=0.02):
            raise ValueError("inconsistent completed trip time")
        trips[name] = {"depart_s": depart, "arrival_s": arrival,
                       "duration_s": duration, "route_length_m":
                       _number(trip.get("routeLength"), True)}
    return _report("SUMO tripinfo", "UNDECLARED", data, trips=trips,
                   producer_authentication="NOT ASSESSED")
