"""Bounded self-contained glTF 2.0 / GLB static component geometry interchange.

Only the mapped ZARC profile is admitted; no external resources, animation,
skin, arbitrary scene hierarchy, or executable content. Imported meshes do
not establish physical fidelity and cannot change observation bindings.
"""
# SPDX-License-Identifier: Apache-2.0
import base64
import binascii
import json
import math
import struct
from pathlib import Path

from .reference_twin import VERTICES, INDICES
from .reference_vehicle_view import geometry_profiles, validate_geometry

SCHEMA = "zarc.vehicle-gltf-geometry/1"
PREFIX = "data:application/octet-stream;base64,"
LIMIT = 2 * 1024 * 1024
BOX_POINTS = [VERTICES[i:i+3] for i in range(0, len(VERTICES), 3)]


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def export_geometry(profile, format_="gltf"):
    """Export the actual selected component meshes and stable mapping."""
    if format_ not in ("gltf", "glb"):
        raise ValueError("unsupported geometry format")
    payload, views, accessors, meshes, materials, nodes = bytearray(), [], [], [], [], []

    def accessor(values, code, count, shape, component_type, target, minimum, maximum):
        while len(payload) % 4:
            payload.append(0)
        data = struct.pack("<" + code * len(values), *values)
        views.append({"buffer": 0, "byteOffset": len(payload), "byteLength": len(data), "target": target})
        payload.extend(data)
        accessors.append({"bufferView": len(views)-1, "componentType": component_type,
                          "count": count, "type": shape, "min": minimum, "max": maximum})
        return len(accessors)-1

    for p in profile["components"]:
        geometry = p.get("mesh", {"positions": BOX_POINTS, "indices": INDICES})
        points, indices = geometry["positions"], geometry["indices"]
        pos = accessor([v for point in points for v in point], "f", len(points), "VEC3", 5126, 34962,
                       [min(point[i] for point in points) for i in range(3)],
                       [max(point[i] for point in points) for i in range(3)])
        idx = accessor(indices, "H", len(indices), "SCALAR", 5123, 34963, [min(indices)], [max(indices)])
        color = [int(p["color"][i:i+2], 16)/255 for i in (1, 3, 5)] + [1]
        materials.append({"pbrMetallicRoughness": {"baseColorFactor": color, "metallicFactor": 0,
                                                   "roughnessFactor": 1}, "doubleSided": True})
        meshes.append({"primitives": [{"attributes": {"POSITION": pos}, "indices": idx,
                                        "material": len(materials)-1, "mode": 4}]})
        nodes.append({"name": p["label"], "mesh": len(meshes)-1, "translation": p["center"],
                      "scale": p["size"], "extras": {"component_id": p["id"]}})
    asset = {"asset": {"version": "2.0", "generator": "ZARC mapped geometry"},
             "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}],
             "nodes": nodes, "meshes": meshes, "materials": materials,
             "bufferViews": views, "accessors": accessors, "buffers": [{"byteLength": len(payload)}],
             "extras": {"schema": SCHEMA, "profile_id": profile["id"], "profile_label": profile["label"],
                        "fidelity": "ILLUSTRATIVE_NOT_CAD"}}
    if format_ == "gltf":
        asset["buffers"][0]["uri"] = PREFIX + base64.b64encode(payload).decode("ascii")
        raw = _json(asset)
    else:
        metadata = _json(asset)
        metadata += b" " * (-len(metadata) % 4)
        binary = bytes(payload) + b"\0" * (-len(payload) % 4)
        raw = (struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(metadata) + 8 + len(binary))
               + struct.pack("<I4s", len(metadata), b"JSON") + metadata
               + struct.pack("<I4s", len(binary), b"BIN\0") + binary)
    if len(raw) > LIMIT:
        raise ValueError("geometry exceeds interchange limit")
    return raw


def _unpack(raw, format_):
    if not 0 < len(raw) <= LIMIT:
        raise ValueError("geometry outside size limit")
    if format_ == "gltf":
        return json.loads(raw.decode("utf-8")), None
    if format_ != "glb" or len(raw) < 28:
        raise ValueError("unsupported geometry container")
    magic, version, length = struct.unpack_from("<4sII", raw)
    if magic != b"glTF" or version != 2 or length != len(raw):
        raise ValueError("invalid GLB header")
    size, kind = struct.unpack_from("<I4s", raw, 12)
    end = 20 + size
    if kind != b"JSON" or size % 4 or end + 8 > len(raw):
        raise ValueError("invalid GLB JSON chunk")
    bin_size, bin_kind = struct.unpack_from("<I4s", raw, end)
    if bin_kind != b"BIN\0" or bin_size % 4 or end + 8 + bin_size != len(raw):
        raise ValueError("invalid GLB binary chunk")
    return json.loads(raw[20:end].decode("utf-8")), raw[end+8:]


def import_geometry(raw, format_, baseline):
    """Read static indexed triangle primitives, map IDs, validate finite bounds."""
    def indexed(items, index):
        if type(items) is not list or type(index) is not int or not 0 <= index < len(items):
            raise ValueError("invalid geometry index")
        return items[index]

    try:
        asset, binary = _unpack(raw, format_)
        allowed = {"asset", "scene", "scenes", "nodes", "meshes", "materials",
                   "bufferViews", "accessors", "buffers", "extras"}
        if (type(asset) is not dict or set(asset) != allowed or asset["asset"]["version"] != "2.0"
                or asset["extras"]["schema"] != SCHEMA or asset["scene"] != 0
                or len(asset["scenes"]) != 1 or len(asset["buffers"]) != 1):
            raise ValueError("unsupported mapped glTF profile")
        buffer = asset["buffers"][0]
        size = buffer["byteLength"]
        if type(size) is not int or not 0 < size <= LIMIT:
            raise ValueError("invalid geometry buffer size")
        if binary is None:
            uri = buffer["uri"]
            if set(buffer) != {"byteLength", "uri"} or type(uri) is not str or not uri.startswith(PREFIX):
                raise ValueError("external geometry resources not admitted")
            binary = base64.b64decode(uri[len(PREFIX):], validate=True)
            if len(binary) != size:
                raise ValueError("geometry buffer size mismatch")
        elif set(buffer) != {"byteLength"} or not size <= len(binary) <= size + 3 or any(binary[size:]):
            raise ValueError("invalid GLB padding or buffer")
        binary = binary[:size]

        def accessor(index, positions):
            a = indexed(asset["accessors"], index)
            if (set(a) - {"bufferView", "componentType", "count", "type", "byteOffset", "min", "max"}
                    or a["type"] != ("VEC3" if positions else "SCALAR")
                    or a["componentType"] not in ((5126,) if positions else (5123, 5125))):
                raise ValueError("unsupported geometry accessor")
            count = a["count"]
            if type(count) is not int or not 1 <= count <= (512 if positions else 3072):
                raise ValueError("geometry accessor count outside bounds")
            view = indexed(asset["bufferViews"], a["bufferView"])
            if set(view) - {"buffer", "byteOffset", "byteLength", "target"} or view["buffer"] != 0:
                raise ValueError("unsupported geometry buffer view")
            start, length, offset = view.get("byteOffset", 0), view["byteLength"], a.get("byteOffset", 0)
            code = "f" if positions else "H" if a["componentType"] == 5123 else "I"
            width = 3 if positions else 1
            byte_count = struct.calcsize("<" + code) * count * width
            if (any(type(n) is not int or n < 0 for n in (start, length, offset))
                    or start + length > len(binary) or offset + byte_count > length
                    or (start + offset) % struct.calcsize("<" + code)):
                raise ValueError("geometry accessor outside buffer")
            values = list(struct.unpack_from("<" + code * count * width, binary, start + offset))
            return [values[i:i+3] for i in range(0, len(values), 3)] if positions else values

        original = {p["id"]: p for p in baseline["components"]}
        nodes = asset["nodes"]
        if (type(nodes) is not list or len(nodes) != len(original)
                or asset["scenes"][0]["nodes"] != list(range(len(nodes)))):
            raise ValueError("mapped node inventory mismatch")
        parts = []
        for node in nodes:
            if set(node) != {"name", "mesh", "translation", "scale", "extras"}:
                raise ValueError("unsupported mapped node transform")
            component_id = node["extras"]["component_id"]
            source = original[component_id]
            mesh = indexed(asset["meshes"], node["mesh"])
            if set(mesh) != {"primitives"} or len(mesh["primitives"]) != 1:
                raise ValueError("unsupported mesh primitive inventory")
            primitive = mesh["primitives"][0]
            if (set(primitive) - {"attributes", "indices", "material", "mode"}
                    or primitive.get("mode", 4) != 4 or set(primitive["attributes"]) != {"POSITION"}):
                raise ValueError("unsupported geometry primitive")
            points = accessor(primitive["attributes"]["POSITION"], True)
            indices = accessor(primitive["indices"], False)
            color = indexed(asset["materials"], primitive["material"])["pbrMetallicRoughness"]["baseColorFactor"]
            if (type(color) is not list or len(color) != 4 or color[3] != 1
                    or any(type(n) not in (int, float) or not math.isfinite(n) or not 0 <= n <= 1 for n in color)):
                raise ValueError("unsupported geometry material")
            part = {"id": component_id, "label": node["name"], "center": node["translation"],
                    "size": node["scale"], "color": "#" + "".join(f"{round(n*255):02x}" for n in color[:3]),
                    "role": source["role"], "output_field": source["output_field"]}
            if points != BOX_POINTS or indices != INDICES:
                part["mesh"] = {"positions": points, "indices": indices}
            parts.append(part)
        document = {"schema": "zarc.vehicle-geometry/2", "model": {
            "id": asset["extras"]["profile_id"], "label": asset["extras"]["profile_label"], "components": parts}}
        return validate_geometry(document, baseline)
    except (KeyError, TypeError, IndexError, AttributeError, UnicodeError, struct.error,
            binascii.Error, OverflowError) as error:
        raise ValueError("invalid mapped geometry") from error


def read_geometry(path, baseline=None):
    path = Path(path)
    baseline = geometry_profiles()[0] if baseline is None else baseline
    if not path.is_file() or path.is_symlink() or path.stat().st_size > LIMIT:
        raise ValueError("geometry unavailable or oversized")
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("geometry oversized")
    if path.suffix.lower() in (".gltf", ".glb"):
        return import_geometry(raw, path.suffix.lower()[1:], baseline)
    if path.suffix.lower() != ".json":
        raise ValueError("unsupported geometry extension")
    return validate_geometry(json.loads(raw.decode("utf-8")), baseline)
