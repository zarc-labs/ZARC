"""Bounded scene annotations, road metadata and optional OSI protobuf inspection."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
import json
import math
import re

LIMIT = 1024 * 1024


def _data(data):
    if type(data) is not bytes or not 1 <= len(data) <= LIMIT:
        raise ValueError("unsupported input size")
    return data


def _result(data, name, version, **fields):
    return {"schema": "zarc.scenario-interchange/1", "format": name, "version": version,
            "source_sha256": hashlib.sha256(data).hexdigest(), "scope": "READ_ONLY_SUBSET",
            "independent_validation": "NOT RUN", "acceptance": "NOT RUN", **fields}


def _object(value):
    if type(value) is not dict:
        raise ValueError("expected object")
    return value


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(
                f"duplicate key {key!r} in the scenario object being read; each member name must "
                f"appear once, so remove the repeated entry before re-importing the scenario")
        result[key] = value
    return result


def _reject(value):
    raise ValueError("non-finite JSON constant")


def _identifier(value):
    if type(value) is not str or not re.fullmatch(r"(?:0|[1-9][0-9]{0,15}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})", value):
        raise ValueError("unsupported object identifier")
    return value


def _name(value):
    if type(value) is not str or not 1 <= len(value) <= 256:
        raise ValueError("missing or oversized name")
    return value


def inspect_openlabel(data):
    root = _object(json.loads(_data(data).decode("utf-8"), object_pairs_hook=_pairs,
                              parse_constant=_reject))
    document = _object(root.get("openlabel"))
    if _object(document.get("metadata")).get("schema_version") != "1.0.0":
        raise ValueError("unsupported OpenLABEL version")
    objects = {}
    for uid, value in _object(document.get("objects", {})).items():
        value = _object(value)
        objects[_identifier(uid)] = {"name": _name(value.get("name")), "type": _name(value.get("type"))}
    frames = {}
    for frame, value in _object(document.get("frames", {})).items():
        if not re.fullmatch(r"(?:0|[1-9][0-9]{0,9})", frame):
            raise ValueError("unsupported frame identifier")
        refs = sorted(_object(_object(value).get("objects", {})))
        if any(ref not in objects for ref in refs):
            raise ValueError("unresolved frame object")
        frames[frame] = refs
    return _result(data, "OpenLABEL", "1.0.0", objects=objects, frames=frames,
                   geometry_and_annotation_semantics="NOT ASSESSED")


def inspect_opencrg_header(data):
    """Only a header-only ISO-8859-1 OpenCRG 1.2 profile; no grid interpolation."""
    sections, active = {}, None
    for raw in _data(data).decode("latin-1").splitlines():
        if len(raw) > 72 or any(ord(char) < 32 and char != "\t" for char in raw):
            raise ValueError("unsupported header record")
        line = raw.split("!", 1)[0].strip()
        if not line or line.startswith("*"):
            continue
        if line == "$":
            if active is None:
                raise ValueError("unexpected section close")
            active = None
        elif line.startswith("$"):
            key = line[1:].upper()
            if active is not None or key in sections or key not in ("CT", "ROAD_CRG", "KD_DEFINITION"):
                raise ValueError("unsupported or duplicate section")
            if not sections and key != "CT":
                raise ValueError("header information must come first")
            sections[key] = []
            active = key
        elif active is None:
            raise ValueError("road data payload not supported by header reader")
        else:
            sections[active].append(line)
    if active is not None or set(sections) != {"CT", "ROAD_CRG", "KD_DEFINITION"}:
        raise ValueError("incomplete header inventory")
    parameters = {}
    for line in sections["ROAD_CRG"]:
        key, sep, value = line.partition("=")
        key = key.strip().upper()
        if not sep or not re.fullmatch(r"[A-Z_]+", key) or key in parameters:
            raise ValueError("invalid parameter")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("non-finite parameter")
        parameters[key] = number
    if parameters.get("REFERENCE_LINE_INCREMENT", 0) <= 0:
        raise ValueError("positive reference line increment required")
    formats = [line[2:].strip().upper() for line in sections["KD_DEFINITION"] if line.startswith("#:")]
    channels = [line[2:].strip() for line in sections["KD_DEFINITION"] if line.startswith("D:")]
    if len(formats) != 1 or formats[0] not in ("LRFI", "LDFI", "KRBI", "KDBI") or not channels:
        raise ValueError("unsupported data definition")
    if any(not line.startswith(("#:", "D:", "U:")) for line in sections["KD_DEFINITION"]):
        raise ValueError("unsupported channel declaration")
    return _result(data, "OpenCRG header", "1.2 profile", parameters=parameters,
                   data_format=formats[0], channels=channels, grid="NOT PRESENT")


def inspect_osi_sensor_data(data, expected_version=(3, 7, 0)):
    """Decode one raw SensorData message using separately provisioned upstream bindings."""
    _data(data)
    if expected_version != (3, 7, 0):
        raise ValueError("unsupported OSI profile")
    try:
        from osi3.osi_sensordata_pb2 import SensorData
        from google.protobuf.message import DecodeError
    except ImportError as exc:
        raise RuntimeError("provision trusted OSI 3.7 generated Python bindings") from exc
    message = SensorData()
    try:
        message.ParseFromString(data)
    except DecodeError as exc:
        raise ValueError("invalid OSI protobuf") from exc
    if not message.HasField("version") or not message.HasField("timestamp"):
        raise ValueError("missing OSI version or timestamp")
    version = tuple(getattr(message.version, "version_" + field) for field in ("major", "minor", "patch"))
    stamp = message.timestamp
    if version != expected_version or not 0 <= stamp.nanos < 1000000000 or stamp.seconds < 0:
        raise ValueError("unsupported OSI version or timestamp")
    return _result(data, "OSI SensorData", ".".join(map(str, version)),
                   timestamp_ns=stamp.seconds * 1000000000 + stamp.nanos,
                   moving_objects=len(message.moving_object), stationary_objects=len(message.stationary_object),
                   object_semantics="NOT ASSESSED")
