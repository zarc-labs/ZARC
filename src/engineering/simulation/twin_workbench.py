"""Portable animated twin assets with separate functional and recorded-native paths."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import struct

from .simulation_campaign import run_campaign

VERTICES = [-.5,-.5,-.5, .5,-.5,-.5, .5,.5,-.5, -.5,.5,-.5,
            -.5,-.5,.5, .5,-.5,.5, .5,.5,.5, -.5,.5,.5]
INDICES = [0,2,1,0,3,2,4,5,6,4,6,7,0,1,5,0,5,4,
           3,7,6,3,6,2,0,4,7,0,7,3,1,2,6,1,6,5]


def functional_scene(scenario, checks):
    """Export only a freshly executed and matched two-implementation trajectory."""
    campaign = run_campaign(scenario, checks)
    frames = campaign["logical_run"]["record"]["frames"]
    times = [0.0] + [frame["logical_time_ms"] / 1000 for frame in frames]
    positions = [0.0, 0.0, 0.0]
    for frame in frames:
        value = next(signal["value"] for signal in frame["signals"]
                     if signal["id"] == "Zarc.Bench.PlantPosition")
        positions.extend([value/1000, 0.0, 0.0])
    payload = bytearray()
    views, accessors = [], []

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
    timeline = add(times, "f", 5126, len(times), "SCALAR", [0.0], [times[-1]])
    translation = add(positions, "f", 5126, len(times), "VEC3")
    materials = [{"pbrMetallicRoughness": {"baseColorFactor": color, "metallicFactor": 0,
                   "roughnessFactor": .8}} for color in ([.18,.5,.78,1], [.12,.2,.3,1], [.06,.06,.06,1])]
    meshes = [{"primitives": [{"attributes": {"POSITION": vertices}, "indices": indices,
                               "material": material}]} for material in range(3)]
    nodes = [{"name": "Illustrative vehicle", "children": [1,2,3,4,5,6]},
             {"name": "Chassis", "mesh": 0, "translation": [0,.5,0], "scale": [4,.5,1.8]},
             {"name": "Cabin", "mesh": 1, "translation": [0,1,0], "scale": [2,.6,1.5]}]
    for x in (-1.25, 1.25):
        for z in (-.95, .95):
            nodes.append({"name": "Illustrative wheel", "mesh": 2,
                          "translation": [x,.3,z], "scale": [.65,.65,.3]})
    record = campaign["record"]
    scene = {"asset": {"version": "2.0", "generator": "ZARC functional twin"},
             "scene": 0, "scenes": [{"nodes": [0]}], "nodes": nodes, "meshes": meshes,
             "materials": materials, "accessors": accessors, "bufferViews": views,
             "buffers": [{"byteLength": len(payload), "uri": "data:application/octet-stream;base64,"+
                          base64.b64encode(payload).decode("ascii")}],
             "animations": [{"name": "Functional trajectory", "samplers": [{"input": timeline,
                  "output": translation, "interpolation": "LINEAR"}],
                  "channels": [{"sampler": 0, "target": {"node": 0, "path": "translation"}}]}],
             "extras": {"schema": "zarc.functional-twin-scene/1", "mode": "FUNCTIONAL_SIMULATION",
                        "freshness": "HISTORICAL", "reverse_authority": False,
                        "campaign_sha256": campaign["record_sha256"], "comparison": record["comparison"],
                        "portable_verdict": record["portable_checks"]["record"]["verdict"],
                        "acceptance": "NOT RUN", "source": "matched Python/C++ functional models",
                        "limitations": ["illustrative geometry only; no native ECU or physical correlation",
                                        "translation interpolates logical simulated position"]}}
    return scene, campaign


def _read_json(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 1024*1024:
        raise ValueError("input unavailable or oversized")
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    functional = sub.add_parser("functional")
    functional.add_argument("--scenario", type=Path, required=True)
    functional.add_argument("--checks", type=Path, required=True)
    functional.add_argument("--output", type=Path, required=True)
    functional.add_argument("--report", type=Path, required=True)
    native = sub.add_parser("recorded-native")
    native.add_argument("--bundle", type=Path, required=True)
    native.add_argument("--expected-digest", required=True)
    native.add_argument("--variant", choices=("baseline", "revised"), required=True)
    native.add_argument("--run", choices=("first", "second"), required=True)
    native.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.mode == "recorded-native":
        from .vehicle_scene import export
        export(args.bundle, args.expected_digest, args.variant, args.run, args.output)
    else:
        if args.output.resolve() == args.report.resolve() or args.output.exists() or args.report.exists():
            raise ValueError("distinct new output files required")
        scene, campaign = functional_scene(_read_json(args.scenario), _read_json(args.checks))
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(scene, handle, sort_keys=True, allow_nan=False)
        with args.report.open("x", encoding="utf-8") as handle:
            json.dump(campaign, handle, sort_keys=True, allow_nan=False)


if __name__ == "__main__":
    main()
