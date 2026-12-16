"""Read-only pinned simulation spatial context and supplied expected fields."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import re

LIMIT = 2 * 1024 * 1024
SOURCES = {"host": "HOST_FIXTURE_OBSERVATIONS",
           "recorded": "HOST_FIXTURE_OBSERVATIONS",
           "trace": "VIRTUAL_LAB_TRACE_OBSERVATIONS",
           "p01": "P01_NATIVE_CAPTURE_OBSERVATIONS",
           "native": "VERIFIED_NATIVE_RECORDING"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(value, lower, upper):
    return type(value) in (int, float) and lower <= value <= upper and math.isfinite(value)


def integer(value, lower, upper):
    return type(value) is int and lower <= value <= upper


def vector(value, lower, upper):
    return type(value) is list and len(value) == 3 and all(number(x, lower, upper) for x in value)


def token(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", value) is not None


def scalar(value):
    return (value is None or type(value) is bool or number(value, -1e15, 1e15)
            or (type(value) is str and len(value) <= 256))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate context key")
        result[key] = value
    return result


def validate_context(document):
    require(type(document) is dict and set(document) == {"schema", "sources"}
            and document["schema"] == "zarc.vehicle-view-context/1", "invalid context schema")
    sources = document["sources"]
    require(type(sources) is dict and 0 < len(sources) <= len(SOURCES)
            and set(sources) <= set(SOURCES), "unknown context source")
    for name, source in sources.items():
        require(type(source) is dict and set(source) == {"provider", "time_basis", "frames"}
                and source["provider"] == SOURCES[name]
                and type(source["time_basis"]) is str and 0 < len(source["time_basis"]) <= 150
                and type(source["frames"]) is list and 0 < len(source["frames"]) <= 4096,
                "invalid context source")
        previous = -1
        for frame in source["frames"]:
            require(type(frame) is dict and {"sequence", "end_ms"} <= set(frame)
                    and set(frame) <= {"sequence", "end_ms", "environment", "expected_inputs", "expected_outputs"}
                    and len(frame) > 2 and integer(frame["sequence"], previous + 1, 2**31 - 1)
                    and integer(frame["end_ms"], 0, 2**53 - 1), "invalid context frame")
            previous = frame["sequence"]
            for key in ("expected_inputs", "expected_outputs"):
                if key not in frame:
                    continue
                roles = frame[key]
                require(type(roles) is dict and len(roles) <= 128, "invalid oracle roles")
                for role, fields in roles.items():
                    require(token(role) and type(fields) is dict and 0 < len(fields) <= 128
                            and all(token(k) and scalar(v) for k, v in fields.items()), "invalid oracle fields")
            if "environment" not in frame:
                continue
            env = frame["environment"]
            require(type(env) is dict and set(env) == {"position_m", "heading_deg",
                    "metres_per_scene_unit", "objects"}
                    and vector(env["position_m"], -1e6, 1e6)
                    and number(env["heading_deg"], -360, 360)
                    and number(env["metres_per_scene_unit"], .01, 100)
                    and type(env["objects"]) is list and len(env["objects"]) <= 64,
                    "invalid spatial context")
            ids = set()
            for obj in env["objects"]:
                require(type(obj) is dict and set(obj) == {"id", "kind", "position_m", "size_m"}
                        and token(obj["id"]) and obj["id"] not in ids
                        and obj["kind"] in ("obstacle", "road_marker", "landmark")
                        and vector(obj["position_m"], -1e6, 1e6)
                        and vector(obj["size_m"], .01, 100), "invalid spatial object")
                ids.add(obj["id"])
    return deepcopy(document)


def load_context(path, expected_sha256):
    path = Path(path)
    require(type(expected_sha256) is str and re.fullmatch(r"[0-9a-f]{64}", expected_sha256)
            and path.is_file() and not path.is_symlink(), "invalid context path or pin")
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    require(0 < len(raw) <= LIMIT and sha256(raw).hexdigest() == expected_sha256,
            "context digest or size mismatch")
    document = validate_context(json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object))
    return {"document": document, "sha256": expected_sha256}


def local_environment(env):
    """Heading increases from +X toward +Z; +Y is up. Vehicle-local display."""
    pose = env["position_m"]
    heading = math.radians(env["heading_deg"])
    c, s = math.cos(heading), math.sin(heading)
    scale = env["metres_per_scene_unit"]
    objects = []
    for obj in env["objects"]:
        x, y, z = (obj["position_m"][i] - pose[i] for i in range(3))
        center = [(c*x + s*z)/scale, y/scale, (-s*x + c*z)/scale]
        size = [n/scale for n in obj["size_m"]]
        visible = max(abs(n) for n in center) <= 20 and max(size) <= 40
        objects.append(dict(obj, center=center, size=size, visible=visible))
    return {"position_m": pose, "heading_deg": env["heading_deg"],
            "metres_per_scene_unit": scale, "objects": objects,
            "basis": "CALLER_PINNED_SIMULATION_CONTEXT_NOT_PHYSICAL_SENSOR"}


def compare_fields(frame, expected):
    by_role = {}
    for name in ("inputs", "outputs"):
        for role, fields in expected.get("expected_" + name, {}).items():
            for field, value in fields.items():
                observed = frame[name].get(role, {})
                present = field in observed
                actual = observed.get(field)
                same = present and (type(actual) is type(value)
                    or (type(actual) in (int, float) and type(value) in (int, float))) and actual == value
                by_role.setdefault(role, []).append({
                    "direction": name, "field": field, "expected": value, "observed": actual,
                    "result": "UNAVAILABLE" if not present else "MATCH" if same else "MISMATCH"})
    def status(rows):
        results = {r["result"] for r in rows}
        return ("MISMATCH" if "MISMATCH" in results else
                "UNAVAILABLE" if not results or "UNAVAILABLE" in results else "MATCH")
    return {"result": status([r for rows in by_role.values() for r in rows]),
            "roles": {role: {"result": status(rows), "fields": rows} for role, rows in by_role.items()},
            "basis": "CALLER_PINNED_EXPECTED_FIELDS_ONLY_NOT_ACCEPTANCE"}


def attach_context(state, source_name, context):
    """Join only exact source, sequence and time basis; preserve native oracle."""
    if context is None:
        return state
    supplied = context["document"]["sources"].get(source_name)
    if supplied is None:
        return state
    state = deepcopy(state)
    view = state["vehicle_view"]
    aligned = (view["source"] == supplied["provider"]
               and state.get("time_basis", "logical ms") == supplied["time_basis"])
    view["context"] = {"sha256": context["sha256"],
                       "status": "SOURCE_AND_TIME_BASIS_MATCH" if aligned else "BASIS_MISMATCH",
                       "producer_authentication": "NOT VERIFIED", "reverse_authority": False}
    view["spatial_context"] = []
    view["external_comparisons"] = []
    if not aligned:
        return state
    index = {row["sequence"]: row for row in supplied["frames"]}
    for frame in state["frames"]:
        expected = index.get(frame["sequence"])
        if expected is None:
            continue
        if expected["end_ms"] != frame["end_ms"]:
            view["external_comparisons"].append({"sequence": frame["sequence"],
                "result": "TIME_MISMATCH", "roles": {}, "basis": "EXACT_FRAME_TIME_REQUIRED"})
            continue
        if "environment" in expected:
            view["spatial_context"].append(dict(local_environment(expected["environment"]),
                                                 sequence=frame["sequence"], end_ms=frame["end_ms"]))
        if any(key in expected for key in ("expected_inputs", "expected_outputs")):
            view["external_comparisons"].append(dict(compare_fields(frame, expected),
                                                      sequence=frame["sequence"]))
    if view["spatial_context"]:
        view["fidelity"]["environment"] = "CALLER_PINNED_SIMULATION_SPATIAL_CONTEXT"
    return state
