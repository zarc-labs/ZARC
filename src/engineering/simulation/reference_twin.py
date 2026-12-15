"""Observation-only glTF replay of the completed compiled reference vehicle."""
# SPDX-License-Identifier: Apache-2.0
from base64 import b64encode
from copy import deepcopy
from pathlib import Path
import json
import struct

from .reference_topology import fingerprint, digest, validate_reference_topology
from .reference_vehicle_demo import build_demo, run_demo

# Illustrative positions, not CAD, packaging or actual hardware allocations.
POSITIONS = {
    "sensor": (1.8, .8, 0), "brake": (1.3, .5, -.8), "steering": (1.3, .5, .8),
    "adas": (1.0, 1.1, 0), "vcu": (.6, .7, 0), "motor": (-1.6, .5, 0),
    "bms": (-.8, .4, 0), "charger": (-1.6, .7, .6), "thermal": (-1.6, .7, -.6),
    "zone_fl": (1.5, .8, -.75), "zone_fr": (1.5, .8, .75),
    "zone_rl": (-1.4, .8, -.75), "zone_rr": (-1.4, .8, .75),
    "body": (0, .8, -.6), "gateway": (0, .9, 0), "diagnostic": (0, .8, .6),
    "central": (.5, 1.1, 0), "infotainment": (.5, 1.1, .6),
    "cluster": (.5, 1.1, -.6), "telematics": (-.5, 1.1, .6), "observer": (-.5, 1.1, -.6),
}
VERTICES = [-.5,-.5,-.5, .5,-.5,-.5, .5,.5,-.5, -.5,.5,-.5,
            -.5,-.5,.5, .5,-.5,.5, .5,.5,.5, -.5,.5,.5]
INDICES = [0,2,1,0,3,2,4,5,6,4,6,7,0,1,5,0,5,4,
           3,7,6,3,6,2,0,4,7,0,7,3,1,2,6,1,6,5]


def checked_frames(envelope, expected_sha256):
    """Verify caller-pinned records and independently regenerate logical frames.

    This cannot authenticate the host producer or prove the compiler was used.
    """
    def unpack(value):
        if (type(value) is not dict or set(value) != {"record", "record_sha256"}
                or type(value["record"]) is not dict
                or value["record_sha256"] != fingerprint(value["record"])):
            raise ValueError("evidence envelope mismatch")
        return value["record"]
    try:
        r = unpack(envelope)
        if not digest(expected_sha256) or envelope["record_sha256"] != expected_sha256:
            raise ValueError("external evidence pin mismatch")
        host = unpack(r["host_graph"])
        graph = unpack(host["graph_run"])
        reference = run_demo()
        original = reference["record"]
        expected = original["graph_run"]["record"]
        topology, catalog, campaign, _, _ = build_demo()
        if (r["schema"] != "zarc.reference-host-campaign/1"
                or r["host_execution"] != "COMPLETED" or r["comparison"] != "MATCH"
                or r["reference_sha256"] != reference["record_sha256"]
                or r["compared_frames"] != len(expected["frames"])
                or r["executed_role_steps"] != len(expected["frames"]) * len(POSITIONS)
                or graph != expected or host["route_bindings"] != original["route_bindings"]
                or host["reverse_authority"] is not False
                or r["conformance"] != "C0" or host["conformance"] != "C0"
                or any(r[k] != "NOT RUN" for k in ("target_emulator_execution", "wire_execution", "physical_correlation", "acceptance"))
                or any(host[k] != "NOT RUN" for k in ("native_execution", "wire_execution", "physical_correlation", "acceptance"))):
            raise ValueError("host/reference scope or frame mismatch")
        config = host["configuration"]
        topology["id"] = "whole-vehicle-host-c-fixture"
        for profile in catalog["profiles"]:
            profile.update(provider="host-c-fixture", processor=r["host_machine"] or "unknown",
                           os="host", firmware_sha256=r["binary_sha256"])
        topology["catalog_sha256"] = fingerprint(catalog)
        campaign["topology_sha256"] = fingerprint(topology)
        expected_config = validate_reference_topology(topology, catalog,
            expected_topology_sha256=fingerprint(topology), expected_catalog_sha256=fingerprint(catalog))
        if (config != expected_config
                or host["campaign_sha256"] != fingerprint(campaign)
                or set(POSITIONS) != {e["id"] for e in topology["ecus"]}
                or host["firmware_sha256_by_profile"] != dict.fromkeys(POSITIONS, r["binary_sha256"])
                or not digest(r["binary_sha256"])):
            raise ValueError("host topology or artifact allocation mismatch")
        return deepcopy(graph["frames"]), topology
    except (KeyError, TypeError, IndexError) as error:
        raise ValueError("invalid host evidence structure") from error


def make_scene(envelope, expected_sha256):
    frames, topology = checked_frames(envelope, expected_sha256)
    payload, views, accessors = bytearray(), [], []
    def add(values, code, component, count, shape, minimum=None, maximum=None, target=None):
        while len(payload) % 4:
            payload.append(0)
        raw = struct.pack("<" + code * len(values), *values)
        view = {"buffer": 0, "byteOffset": len(payload), "byteLength": len(raw)}
        if target is not None:
            view["target"] = target
        payload.extend(raw)
        views.append(view)
        accessor = {"bufferView": len(views)-1, "componentType": component, "count": count, "type": shape}
        if minimum is not None:
            accessor["min"] = minimum
        if maximum is not None:
            accessor["max"] = maximum
        accessors.append(accessor)
        return len(accessors)-1
    vertices = add(VERTICES, "f", 5126, 8, "VEC3", [-.5]*3, [.5]*3, 34962)
    indices = add(INDICES, "H", 5123, len(INDICES), "SCALAR", [0], [7], 34963)
    colors = [[.2,.4,.65,.3], [.15,.2,.3,1], [.2,.8,.7,1], [1,.9,.4,1], [1,.1,.1,1]]
    materials = [{"pbrMetallicRoughness": {"baseColorFactor": c, "metallicFactor": 0, "roughnessFactor": .8},
                  **({"alphaMode": "BLEND"} if c[3] < 1 else {})} for c in colors]
    meshes = [{"primitives": [{"attributes": {"POSITION": vertices}, "indices": indices, "material": i}]} for i in range(len(colors))]
    nodes = [{"name": "Illustrative vehicle", "children": []}]
    def node(name, mesh, location, scale, **extra):
        i = len(nodes)
        nodes.append({"name": name, "mesh": mesh, "translation": list(location), "scale": list(scale), **extra})
        nodes[0]["children"].append(i)
        return i
    node("Chassis", 0, (0,.25,0), (4,.45,1.8))
    for x in (-1.3, 1.3):
        for z in (-.95, .95):
            node("Wheel", 1, (x,.25,z), (.65,.65,.3))
    for role, position in POSITIONS.items():
        node(role, 2, position, (.18,.18,.18), extras={"ecu_role": role})
    lamps = [(node("Headlamp " + str(z), 3, (2,.5,z), (.1,.15,.3)), "lamp") for z in (-.65,.65)]
    lamps += [(node("Brake lamp " + str(z), 4, (-2,.5,z), (.1,.15,.3)), "brake_lamp") for z in (-.65,.65)]
    # The source speed is a fixture quantity; displacement is illustrative only.
    times = [f["end_ms"]/1000 for f in frames]
    times = [t-times[0] for t in times]
    timeline = add(times, "f", 5126, len(times), "SCALAR", [0], [times[-1]])
    translation, distance = [], 0.0
    for i, f in enumerate(frames):
        if i:
            distance += f["outputs"]["observer"]["speed"] / 4000 * (times[i]-times[i-1])
        translation.extend([distance,0,0])
    tracks = [(0, "translation", translation)]
    for n, field in lamps:
        scale = []
        for f in frames:
            scale.extend([.1,.15,.3] if f["outputs"]["observer"][field] else [.001]*3)
        nodes[n]["scale"] = scale[:3]
        tracks.append((n,"scale",scale))
    samplers, channels = [], []
    for n, path, values in tracks:
        samplers.append({"input": timeline, "output": add(values,"f",5126,len(times),"VEC3"), "interpolation": "STEP"})
        channels.append({"sampler":len(samplers)-1,"target":{"node":n,"path":path}})
    return {"asset":{"version":"2.0","generator":"ZARC reference host twin"}, "scene":0,
            "scenes":[{"nodes":[0]}], "nodes":nodes, "meshes":meshes, "materials":materials,
            "accessors":accessors, "bufferViews":views,
            "buffers":[{"byteLength":len(payload),"uri":"data:application/octet-stream;base64,"+b64encode(payload).decode("ascii")}],
            "animations":[{"name":"Completed host fixture observations","samplers":samplers,"channels":channels}],
            "extras":{"schema":"zarc.reference-host-twin/1","mode":"RECORDED_REPLAY","freshness":"HISTORICAL",
                      "reverse_authority":False,"evidence_sha256":expected_sha256,"topology":topology,
                      "frames":frames,"acceptance":"NOT RUN","conformance":"C0",
                      "limitations":["illustrative geometry and normalized motion, no CAD or physical units",
                                     "host record digest and logical replay checked, producer not authenticated",
                                     "no live target execution, wire traffic or physical correlation"]}}


def export(evidence_path, expected_sha256, output):
    evidence_path, output = Path(evidence_path), Path(output)
    if not evidence_path.is_file() or evidence_path.is_symlink() or evidence_path.stat().st_size > 2*1024*1024:
        raise ValueError("evidence unavailable or oversized")
    scene = make_scene(json.loads(evidence_path.read_text(encoding="utf-8")), expected_sha256)
    with output.open("x", encoding="utf-8") as handle:
        json.dump(scene, handle, sort_keys=True, separators=(",", ":"), allow_nan=False)
        handle.write("\n")
    return scene


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("expected_sha256")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.evidence, args.expected_sha256, args.output)
