"""Export a portable, evidence-bound glTF scene of the isolated vehicle fixture."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import base64
import json
import struct
from pathlib import Path

from .provider import ROLES, VARIANTS
from .vehicle_presentation import presentation
from .vss import VSS_5_MAPPING, project_signal

RUNS = ("first", "second")


def observation_records(data: dict, variant: str, run: str) -> list:
    if variant not in VARIANTS or run not in RUNS:
        raise ValueError("unknown variant or run")
    nodes = data["variants"][variant]["runs"][run]
    if set(nodes) != set(ROLES):
        raise ValueError("invalid ECU inventory")
    records = []
    for role in ROLES:
        node = nodes[role]
        for event in node["events"]:
            common = {
                "role": role, "sequence": event["sequence"],
                "device_uptime_ms": event["device_uptime_ms"],
                "clock_domain": role + ".device-uptime",
                "capture_sha256": node["sha256"],
                "epoch_kind": "CAPTURE_SCOPED_NOT_DEVICE_EPOCH",
                "source_commit": data["source_commit"],
                "manifest_sha256": data["manifest_sha256"],
                "variant": variant, "run": run,
                "environment": "SIL", "mode": "RECORDED_REPLAY",
                "freshness": "HISTORICAL", "reverse_authority": False,
                "acceptance": "NOT RUN"
            }
            records.append(dict(common, identifier="Zarc.Bench.Button",
                                datatype="boolean", unit=None, value=event["button"],
                                quality="RECORDED_FIXTURE_OBSERVATION"))
            if role == "body":
                records.append(dict(common, identifier="Zarc.Bench.PwmDutyCommand",
                                    datatype="uint8", unit="percent", value=event["duty"],
                                    quality="RECORDED_COMMAND"))
                signal = project_signal(event, (VSS_5_MAPPING,), VSS_5_MAPPING.stable_id,
                                        catalog_version=VSS_5_MAPPING.catalog_version,
                                        mapping_version=VSS_5_MAPPING.mapping_version)
                records.append(dict(common, identifier=signal["identifier"],
                                    catalog=signal["catalog"],
                                    catalog_version=signal["catalog_version"],
                                    mapping_version=signal["mapping_version"],
                                    stable_id=signal["stable_id"], authority=signal["authority"],
                                    datatype=signal["datatype"], unit=signal["unit"],
                                    value=signal["value"], quality=signal["quality"]))
    return records


class Geometry:
    def __init__(self):
        self.payload = bytearray()
        self.views = []
        self.accessors = []

    def add(self, values, component, shape, count, minimum=None, maximum=None, target=None):
        code = {5123: "H", 5126: "f"}[component]
        while len(self.payload) % 4:
            self.payload.append(0)
        raw = struct.pack("<" + code * len(values), *values)
        view = {"buffer": 0, "byteOffset": len(self.payload), "byteLength": len(raw)}
        if target is not None:
            view["target"] = target
        self.payload.extend(raw)
        index = len(self.views)
        self.views.append(view)
        accessor = {"bufferView": index, "componentType": component, "count": count, "type": shape}
        if minimum is not None:
            accessor["min"] = minimum
        if maximum is not None:
            accessor["max"] = maximum
        self.accessors.append(accessor)
        return len(self.accessors) - 1


def make_scene(data: dict, variant: str, run: str) -> dict:
    records = observation_records(data, variant, run)
    if data["environment"] != "SIL" or data["acceptance"] != "NOT RUN":
        raise ValueError("unexpected evidence context")
    body = data["variants"][variant]["runs"][run]["body"]["events"]
    if [(e["sequence"], e["button"], e["duty"]) for e in body] != [
            (i, bool(b), VARIANTS[variant] if b else 0)
            for i, b in enumerate((0, 1, 0))]:
        raise ValueError("invalid body command sequence")
    geometry = Geometry()
    # Six separate faces with outward normals; one unit cube reused by all nodes.
    faces = [
        ((0, 0, 1), [(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]),
        ((0, 0,-1), [(1,-1,-1),(-1,-1,-1),(-1,1,-1),(1,1,-1)]),
        ((1, 0, 0), [(1,-1,1),(1,-1,-1),(1,1,-1),(1,1,1)]),
        ((-1,0, 0), [(-1,-1,-1),(-1,-1,1),(-1,1,1),(-1,1,-1)]),
        ((0, 1, 0), [(-1,1,1),(1,1,1),(1,1,-1),(-1,1,-1)]),
        ((0,-1, 0), [(-1,-1,-1),(1,-1,-1),(1,-1,1),(-1,-1,1)])
    ]
    positions, normals, indices = [], [], []
    for normal, vertices in faces:
        start = len(positions) // 3
        for vertex in vertices:
            positions.extend(v * 0.5 for v in vertex)
            normals.extend(normal)
        indices.extend(start + n for n in (0, 1, 2, 0, 2, 3))
    position = geometry.add(positions, 5126, "VEC3", 24, [-.5]*3, [.5]*3, 34962)
    normal = geometry.add(normals, 5126, "VEC3", 24, target=34962)
    index = geometry.add(indices, 5123, "SCALAR", 36, [0], [23], 34963)
    materials = []
    for name, color in (("body", [.12,.26,.42,1]), ("glass", [.06,.12,.19,1]),
                        ("wheel", [.035,.045,.06,1]), ("lamp command", [.55,1,.85,1]),
                        ("sensor ECU", [.14,.55,.88,1]), ("gateway ECU", [.88,.55,.14,1]),
                        ("body ECU", [.18,.75,.49,1]), ("observer ECU", [.64,.42,.9,1])):
        material = {"name": name, "pbrMetallicRoughness": {
            "baseColorFactor": color, "metallicFactor": .1, "roughnessFactor": .65}}
        if name == "lamp command":
            material["emissiveFactor"] = [.15,.8,.55]
        materials.append(material)
    meshes = [{"primitives": [{"attributes": {"POSITION": position, "NORMAL": normal},
                                "indices": index, "material": i}]}
              for i in range(len(materials))]
    nodes = []
    def add_node(name, mesh, location, scale, extras=None):
        node = {"name": name, "mesh": mesh, "translation": location, "scale": scale}
        if extras is not None:
            node["extras"] = extras
        nodes.append(node)
        return len(nodes)-1

    add_node("Illustrative chassis", 0, [0,.5,0], [1.8,.5,4.2])
    add_node("Illustrative cabin", 1, [0,.98,.15], [1.45,.65,2.1])
    for side in (-1,1):
        for end in (-1,1):
            add_node("Illustrative wheel", 2, [side*.98,.35,end*1.35], [.32,.7,.7])
    lamps = [add_node("Lamp command indicator", 3, [side*.6,.6,2.13],
                      [.03,.03,.03], {"signal": "Zarc.Bench.PwmDutyCommand",
                                        "meaning": "command indicator size, not optical intensity"})
             for side in (-1,1)]
    for i, role in enumerate(ROLES):
        add_node(role + " ECU marker", 4+i,
                 [(-1 if i%2==0 else 1)*.52,1.42,(-1 if i<2 else 1)*.65],
                 [.28,.22,.28], {"role":role, "placement":"illustrative"})
    times = geometry.add([0.,1.,2.], 5126, "SCALAR", 3, [0.], [2.])
    scales = []
    for event in body:
        scales.extend([.46,.17,.1] if event["button"] else [.03,.03,.03])
    output = geometry.add(scales, 5126, "VEC3", 3)
    animations = [{
        "name": "Recorded logical command sequence (display seconds)",
        "samplers": [{"input": times, "output": output, "interpolation": "STEP"}],
        "channels": [{"sampler": 0, "target": {"node": lamp, "path": "scale"}} for lamp in lamps]
    }]
    while len(geometry.payload)%4:
        geometry.payload.append(0)
    return {
        "asset": {"version":"2.0", "generator":"ZARC vehicle evidence scene"},
        "scene":0, "scenes":[{"nodes":list(range(len(nodes)))}],
        "nodes":nodes, "meshes":meshes, "materials":materials,
        "animations":animations, "accessors":geometry.accessors, "bufferViews":geometry.views,
        "buffers":[{"byteLength":len(geometry.payload),
                    "uri":"data:application/octet-stream;base64,"+
                          base64.b64encode(geometry.payload).decode("ascii")}],
        "extras": {
            "schema":"zarc.vehicle-scene/1", "scenario":data["scenario"],
            "source_commit":data["source_commit"], "manifest_sha256":data["manifest_sha256"],
            "variant":variant, "run":run, "environment":"SIL",
            "mode":"RECORDED_REPLAY", "conformance":"C0", "acceptance":"NOT RUN",
            "reverse_authority":False, "time_model":"illustrative display seconds indexed by logical sequence",
            "observations":records,
            "limitations":data["limitations"]+[
                "illustrative geometry, dimensions and ECU placement; not a vehicle CAD or dynamics model",
                "animation duration is illustrative; no synchronized device time",
                "lamp indicator shows logical command only, not brightness or energy"
            ]
        }
    }


def export(bundle: Path, expected_digest: str, variant: str, run: str, output: Path) -> None:
    data = presentation(bundle, expected_digest)
    scene = make_scene(data, variant, run)
    with output.open("x", encoding="utf-8", newline="\n") as target:
        json.dump(scene, target, sort_keys=True, separators=(",", ":"), allow_nan=False)
        target.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--expected-digest", required=True)
    parser.add_argument("--variant", choices=VARIANTS, required=True)
    parser.add_argument("--run", choices=RUNS, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    export(args.bundle, args.expected_digest, args.variant, args.run, args.output)


if __name__ == "__main__":
    main()
