"""Observation-only interactive reference vehicle data and browser view."""
# SPDX-License-Identifier: MIT
from copy import deepcopy
import json
import math
import re
from pathlib import Path

from .reference_twin import POSITIONS


def geometry_profiles():
    """Two illustrative layouts; stable component IDs, no CAD or physical units."""
    parts = []

    def box(id_, label, center, size, color, role=None, field=None):
        parts.append({"id": id_, "label": label, "center": list(center),
                      "size": list(size), "color": color, "role": role,
                      "output_field": field})

    box("chassis", "Chassis", (0, .25, 0), (4, .45, 1.8), "#426582")
    for x, end in ((1.3, "front"), (-1.3, "rear")):
        for z, side in ((-.95, "left"), (.95, "right")):
            box("wheel:" + end + ":" + side, end + " " + side + " wheel",
                (x, .25, z), (.65, .65, .3), "#263445")
    bindings = {"sensor": "valid", "brake": "active", "steering": "angle",
                "motor": "load", "vcu": "ready", "bms": "permit"}
    for role, position in POSITIONS.items():
        box("ecu:" + role, role, position, (.18, .18, .18),
            "#42b9a2", role, bindings.get(role))
    for z, side in ((-.65, "left"), (.65, "right")):
        box("headlamp:" + side, "Headlamp " + side, (2, .5, z),
            (.1, .15, .3), "#526273", "observer", "lamp")
        box("brakelamp:" + side, "Brake lamp " + side, (-2, .5, z),
            (.1, .15, .3), "#526273", "observer", "brake_lamp")
    extended = deepcopy(parts)
    for part in extended:
        for key in ("center", "size"):
            part[key][0] *= 1.25
            part[key][2] *= 1.1
    return [
        {"id": "reference", "label": "Reference illustrative vehicle", "components": parts},
        {"id": "extended", "label": "Extended illustrative vehicle", "components": extended},
    ]


def frame_comparisons(frames, expected):
    """Compare only captured frames with the independent functional reference.

    A per-frame match is provisional until the existing host campaign and
    digest checks finish. Missing reference frames cannot be reported as matches.
    """
    result = []
    for frame in frames:
        sequence = frame["sequence"]
        reference = expected[sequence] if 0 <= sequence < len(expected) else None
        result.append({
            "sequence": sequence,
            "result": ("UNAVAILABLE" if reference is None else
                       "MATCH" if frame == reference else "MISMATCH"),
            "expected_inputs": reference["inputs"] if reference is not None else {},
            "expected_outputs": reference["outputs"] if reference is not None else {},
            "basis": "Independent functional fixture reference, same frame",
            "role_results": {role: ("MATCH" if reference["inputs"].get(role) == frame["inputs"].get(role)
                                     and reference["outputs"].get(role) == frame["outputs"].get(role) else "MISMATCH")
                             for role in reference["outputs"]} if reference is not None else {},
        })
    return result


def geometry_document(profile):
    return {"schema": "zarc.vehicle-geometry/2" if any("mesh" in p for p in profile["components"]) else "zarc.vehicle-box-geometry/1",
            "model": deepcopy(profile)}


def validate_geometry(document, baseline=None):
    """Bounded editable box geometry, with immutable observation bindings."""
    baseline = geometry_profiles()[0] if baseline is None else baseline
    if (type(document) is not dict or set(document) != {"schema", "model"}
            or document["schema"] not in ("zarc.vehicle-box-geometry/1", "zarc.vehicle-geometry/2")):
        raise ValueError("unsupported geometry document")
    profile = document["model"]
    if (type(profile) is not dict or set(profile) != {"id", "label", "components"}
            or type(profile["id"]) is not str
            or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", profile["id"])
            or type(profile["label"]) is not str or not 1 <= len(profile["label"]) <= 100
            or type(profile["components"]) is not list):
        raise ValueError("invalid geometry profile")
    original = {part["id"]: part for part in baseline["components"]}
    if len(profile["components"]) != len(original):
        raise ValueError("geometry component inventory mismatch")
    seen = set()
    for part in profile["components"]:
        required = {"id", "label", "center", "size", "color", "role", "output_field"}
        if (type(part) is not dict or set(part) not in (required, required | {"mesh"})
                or type(part["id"]) is not str or part["id"] not in original
                or part["id"] in seen):
            raise ValueError("invalid geometry component")
        seen.add(part["id"])
        for key in ("role", "output_field"):
            if part[key] != original[part["id"]][key]:
                raise ValueError("geometry cannot change observation bindings")
        if (type(part["label"]) is not str or not 1 <= len(part["label"]) <= 100
                or type(part["color"]) is not str
                or not re.fullmatch(r"#[0-9a-fA-F]{6}", part["color"])):
            raise ValueError("invalid component appearance")
        for key in ("center", "size"):
            vector = part[key]
            if (type(vector) is not list or len(vector) != 3 or
                    any(type(v) not in (int, float) or not -10 <= v <= 10
                        or not math.isfinite(v) or (key == "size" and v < .001)
                        for v in vector)):
                raise ValueError("invalid geometry vector")
        if "mesh" in part:
            if document["schema"] != "zarc.vehicle-geometry/2":
                raise ValueError("mesh requires geometry schema 2")
            mesh = part["mesh"]
            if type(mesh) is not dict or set(mesh) != {"positions", "indices"}:
                raise ValueError("invalid triangle geometry")
            points, indices = mesh["positions"], mesh["indices"]
            if (type(points) is not list or not 3 <= len(points) <= 512
                    or any(type(p) is not list or len(p) != 3 or any(type(x) not in (int, float)
                           or not -1 <= x <= 1 or not math.isfinite(x) for x in p) for p in points)
                    or type(indices) is not list or not 3 <= len(indices) <= 3072 or len(indices) % 3
                    or any(type(i) is not int or not 0 <= i < len(points) for i in indices)):
                raise ValueError("triangle mesh outside bounds")
    return deepcopy(profile)


def read_geometry(path, baseline=None):
    from .reference_vehicle_geometry import import_geometry, LIMIT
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


def configured_profiles(profiles, custom):
    if custom is None:
        return profiles
    if any(p["id"] == custom["id"] for p in profiles):
        return [custom if p["id"] == custom["id"] else p for p in profiles]
    return profiles + [custom]


def fixture_motion(frames):
    """Normalized displacement only, not a physical position or spatial sensor."""
    distance, previous = 0.0, None
    result = []
    for frame in frames:
        end = frame["end_ms"]
        if previous is not None:
            distance += frame["outputs"]["observer"]["speed"] / 4000 * (end - previous) / 1000
        result.append({"sequence": frame["sequence"], "displacement": distance,
                       "unit": "normalized fixture distance",
                       "steering_display_deg": frame["outputs"]["observer"]["angle"],
                       "steering_basis": "fixture angle illustrated as display degrees, not physical measurement",
                       "obstacle_input": frame["inputs"]["adas"].get("obstacle")})
        previous = end
    return result


def view_payload(frames, expected, custom=None):
    return {"schema": "zarc.reference-interactive-vehicle/1",
            "source": "HOST_FIXTURE_OBSERVATIONS",
            "reverse_authority": False,
            "fidelity": {"geometry": "ILLUSTRATIVE_NOT_CAD",
                         "signals": "LOGICAL_FIXTURE_UNITS",
                         "physics": "NOT VALIDATED",
                         "environment": "NO SPATIAL ENVIRONMENT MODEL",
                         "acceptance": "NOT RUN"},
            "models": configured_profiles(geometry_profiles(), custom),
            "motion": fixture_motion(frames),
            "comparisons": frame_comparisons(frames, expected)}


def trace_geometry_profiles(roles):
    """Illustrative allocations of observed logical components, not ECU packaging."""
    base = geometry_profiles()[0]
    parts = [p for p in base["components"] if p["id"] == "chassis" or p["id"].startswith("wheel:")]

    def part(id_, label, role, field, center, size=(.18, .18, .18), color="#42b9a2"):
        parts.append({"id": id_, "label": label, "role": role, "output_field": field,
                      "center": list(center), "size": list(size), "color": color})

    part("ecu:plant", "Model plant", "plant", "traction_admitted", (0, .6, 0))
    part("ecu:auxiliary", "Model auxiliary plant", "auxiliary", "supply_available", (0, .7, .5))
    part("ecu:networks", "Model network observations", "networks", None, (0, .8, -.5))
    for i, role in enumerate(roles):
        part("ecu:" + role, "Retained UART: " + role, role, "accepted", (-.8 + i * .8, 1, 0))
    for i, name in enumerate(("window_fl", "window_fr", "window_rl", "window_rr")):
        part("window:" + name, "Model " + name, "auxiliary", name,
             (1 if i < 2 else -1, 1, -.85 if i % 2 == 0 else .85),
             (.7, .35, .05), "#7ebcdd")
    for i in range(8):
        name = "light_" + str(i + 1)
        part("light:" + name, "Model " + name, "auxiliary", name,
             (2 if i < 4 else -2, .5, -.6 + (i % 4) * .4), (.1, .12, .15), "#526273")
    part("actuator:brake", "Model brake position", "plant", "brake_permille", (1.3, .5, -.65))
    part("actuator:drive", "Model drive position", "plant", "drive_permille", (-1.3, .5, .65))
    for i, name in enumerate(("ambient", "front", "rear", "battery")):
        part("sensor:temperature:" + name, "Model temperature " + name, "auxiliary", "temperature_" + name,
             (-1.5 + i, .9, .3))
    for i, name in enumerate(("fan_front", "fan_rear")):
        part("actuator:" + name, "Model " + name, "auxiliary", name, (1.4 - i * 2.8, .7, .3))
    for i, name in enumerate(("NET-CANFD-001", "NET-CANFD-002", "NET-ETH-001", "NET-FR-001", "NET-LIN-001")):
        part("link:" + name, "Model " + name, "networks", name, (-1.6 + i * .8, .2, 1.15))
    extended = deepcopy(parts)
    for p in extended:
        for key in ("center", "size"):
            p[key][0] *= 1.25
            p[key][2] *= 1.1
    return [{"id": "trace-reference", "label": "Trace model illustrative layout", "components": parts},
            {"id": "trace-extended", "label": "Trace model extended layout", "components": extended}]


def trace_view_payload(records, capture, custom=None):
    """Translate validated virtual-lab records without pretending they are host frames."""
    roles = sorted({role for record in records for role in record["roles"]} or {"body", "power", "safety"})
    components = {
        "plant": {"source": "MODEL_ONLY", "outputs": {
            "speed_mm_s": "mm/s", "distance_mm": "mm", "soc_permille": "permille",
            "terminal_mv": "mV", "current_ma": "mA", "drive_permille": "permille",
            "brake_permille": "permille", "traction_admitted": "boolean",
            "auxiliary_powered": "boolean", "ready": "boolean", "mode": "model domain state"}},
        "auxiliary": {"source": "MODEL_ONLY", "outputs": {
            **dict.fromkeys(("window_fl", "window_fr", "window_rl", "window_rr"), "permille"),
            **dict.fromkeys(("light_" + str(i) for i in range(1, 9)), "permille"),
            **dict.fromkeys(("temperature_" + n for n in ("ambient", "front", "rear", "battery")), "deci-degrees C"),
            "fan_front": "rpm", "fan_rear": "rpm", "supply_available": "boolean"}},
        "networks": {"source": "MODEL_ONLY", "outputs": {
            **dict.fromkeys(("NET-CANFD-001", "NET-CANFD-002", "NET-ETH-001", "NET-FR-001", "NET-LIN-001"), "boolean"),
            "time_quality": "model label", "lin_status": "model label"}},
    }
    for role in roles:
        components[role] = {"source": "RETAINED_NATIVE_UART_RECORD", "outputs": {
            "mode": "recorded role mode", "request": "boolean", "eligible": "boolean",
            "accepted": "boolean", "uptime_ms": "ms", "elapsed_cycles": "cycles",
            "stack_free_bytes": "bytes"}}
    frames, motion = [], []
    for record in records:
        sequence = record["grant"]
        outputs = {
            "plant": record["vehicle"],
            "auxiliary": {**record["windows"], **record["lights"], **record["fans"],
                          **{"temperature_" + k: v for k, v in record["temperature_dc"].items()},
                          "supply_available": record["supply_available"]},
            "networks": {**record["links"], "time_quality": record["time_quality"],
                         "lin_status": record["lin_status"]},
            **record["roles"],
        }
        frames.append({"sequence": sequence, "end_ms": record["logical_ms"],
                       "inputs": {}, "outputs": outputs})
        motion.append({"sequence": sequence, "displacement": record["vehicle"]["distance_mm"] / 1000,
                       "unit": "modeled distance (m); display grid is illustrative",
                       "obstacle_input": None})
    return {"schema": "zarc.reference-studio/1", "state": "FOLLOWING_TRACE", "quality": capture,
            "topology": {"networks": [], "routes": []}, "components": components,
            "topology_basis": "MODEL_AND_RETAINED_UART_NOT_PHYSICAL_TOPOLOGY",
            "steps": len(frames), "frames": frames, "evidence_sha256": None,
            "transport_mode": "RETAINED_VIRTUAL_LAB_TRACE", "transport_evidence_sha256": None,
            "delivery": None, "target_execution": "NOT CLAIMED", "wire_execution": "NOT RUN",
            "reverse_authority": False, "acceptance": "NOT RUN", "conformance": "NOT CLAIMED",
            "vehicle_view": {"schema": "zarc.reference-interactive-vehicle/1",
                             "source": "VIRTUAL_LAB_TRACE_OBSERVATIONS", "reverse_authority": False,
                             "fidelity": {"geometry": "ILLUSTRATIVE_NOT_CAD", "signals": "MODEL_AND_RETAINED_UART",
                                          "physics": "MODEL_ONLY_NOT_PHYSICALLY_VALIDATED",
                                          "environment": "NO SPATIAL ENVIRONMENT MODEL", "acceptance": "NOT RUN"},
                             "models": configured_profiles(trace_geometry_profiles(roles), custom), "motion": motion,
                             "comparisons": []}}


VIEW_HTML = '''<section><h2>Interactive reference vehicle</h2>
<p id="vehicleMode" aria-live="polite">No captured frame</p>
<p>Illustrative geometry. Units and fidelity are source-specific; no physical validation or control authority.</p>
<label>Vehicle model <select id="vehicleModel"></select></label>
<p>Export selected geometry: <a id="vehicleGeometry" href="/geometry/reference" download="vehicle-geometry.json">JSON</a> · <a id="vehicleGltf" href="/geometry/reference.gltf" download="vehicle-geometry.gltf">glTF</a> · <a id="vehicleGlb" href="/geometry/reference.glb" download="vehicle-geometry.glb">GLB</a></p>
<pre id="vehicleMotion">No motion observation</pre>
<pre id="vehicleEnvironment">No spatial observation supplied</pre>
<label>Rotation <input id="vehicleYaw" type="range" min="-180" max="180" value="35"></label>
<label>Elevation <input id="vehiclePitch" type="range" min="10" max="80" value="35"></label>
<label>Zoom <input id="vehicleZoom" type="range" min="0.7" max="2" step="0.1" value="1"></label>
<label>Component <select id="vehicleComponent"></select></label>
<canvas id="vehicleCanvas" aria-label="Interactive illustrative vehicle" style="width:100%;height:auto" hidden></canvas>
<p id="vehicleRenderStatus" aria-live="polite">Waiting for observation</p>
<img id="scene3d" alt="Legacy reference vehicle projection" style="width:100%;height:auto" hidden>
<svg id="vehiclePlan" viewBox="0 0 640 360" role="img" aria-label="Interactive component plan fallback" hidden style="width:100%;max-height:none;display:none"></svg>
<pre id="vehicleComponentDetail">No component selected</pre>
<h3>Expected and observed (same selected frame and ECU)</h3><pre id="vehicleComparison">No captured frame</pre>
<h3>Supplied expected fields (when available)</h3><pre id="vehicleExternalComparison">No supplied reference</pre>
<pre id="vehicleFidelity"></pre></section>'''


VIEW_SCRIPT = r"""
(function () {
    "use strict";
    const $ = id => document.getElementById(id);
    const canvas = $("vehicleCanvas"), model = $("vehicleModel"), component = $("vehicleComponent");
    let renderer, scene, camera, selectedOutline, grid, loadedModel, lastRole, current, frame, follow;
    let meshes = [], environmentMeshes = [], contextLost = false;

    function options(select, values) {
        const previous = select.value;
        select.replaceChildren();
        for (const [value, label] of values) {
            const option = document.createElement("option");
            option.value = value;
            option.textContent = label;
            select.append(option);
        }
        if ([...select.options].some(o => o.value === previous)) select.value = previous;
    }

    function showPlan(show) {
        $("vehiclePlan").hidden = !show;
        $("vehiclePlan").style.display = show ? "block" : "none";
    }

    function hide3d(message) {
        canvas.hidden = true;
        $("scene3d").hidden = true;
        showPlan(!!frame);
        $("vehicleRenderStatus").textContent = message;
        canvas.removeAttribute("data-rendered-sequence");
    }

    function clear() {
        current = frame = null;
        hide3d("No current observation; 3D view unavailable.");
        $("vehicleMode").textContent = "NO_CAPTURE";
        $("vehicleComponentDetail").textContent = "No current observation";
        $("vehicleComparison").textContent = "No current observation";
        $("vehicleFidelity").textContent = "";
        $("vehicleMotion").textContent = "No motion observation";
        $("vehicleEnvironment").textContent = "No spatial observation supplied";
        $("vehicleExternalComparison").textContent = "No supplied reference";
        $("vehiclePlan").replaceChildren();
        model.replaceChildren(); component.replaceChildren();
        delete model.dataset.inventory; delete component.dataset.model;
        for (const id of ["vehicleGeometry", "vehicleGltf", "vehicleGlb"]) $(id).removeAttribute("href");
        lastRole = null;
    }

    function dispose(object) {
        if (!object) return;
        scene.remove(object);
        object.geometry.dispose();
        object.material.dispose();
    }

    function createScene(profile) {
        const T = window.THREE;
        if (!renderer) {
            renderer = new T.WebGLRenderer({canvas, antialias: true});
            scene = new T.Scene();
            scene.background = new T.Color(0x142436);
            camera = new T.PerspectiveCamera(42, 1, .1, 300);
            grid = new T.GridHelper(40, 40, 0x426582, 0x263445);
            grid.position.y = -.1;
            scene.add(grid);
        }
        const geometryKey = JSON.stringify(profile);
        if (loadedModel === geometryKey) return;
        dispose(selectedOutline);
        selectedOutline = null;
        for (const mesh of meshes) dispose(mesh);
        meshes = [];
        for (const part of profile.components) {
            const material = new T.MeshBasicMaterial({color: part.color,
                transparent: part.id === "chassis", opacity: part.id === "chassis" ? .35 : 1});
            let geometry;
            if (part.mesh) {
                geometry = new T.BufferGeometry();
                geometry.setAttribute("position", new T.Float32BufferAttribute(part.mesh.positions.flat(), 3));
                geometry.setIndex(part.mesh.indices);
                material.side = T.DoubleSide;
            } else {
                geometry = new T.BoxGeometry(...part.size);
            }
            const mesh = new T.Mesh(geometry, material);
            if (part.mesh) mesh.scale.set(...part.size);
            mesh.position.set(...part.center);
            mesh.userData.part = part;
            scene.add(mesh);
            meshes.push(mesh);
        }
        loadedModel = geometryKey;
    }

    function value(part) {
        return part.role && part.output_field ?
            frame.outputs[part.role]?.[part.output_field] : undefined;
    }

    function color(part) {
        const observed = value(part);
        if (current.vehicle_view.source === "P01_NATIVE_CAPTURE_OBSERVATIONS" && part.id.startsWith("actuator:"))
            return observed === 1 ? "#42b9a2" : observed === 0 ? "#526273" : part.color;
        if (part.id.startsWith("headlamp:")) return observed > 0 ? "#fff4b0" : part.color;
        if (part.id.startsWith("brakelamp:") || part.id === "actuator:brake") return observed > 0 ? "#fb5757" : part.color;
        if (part.id.startsWith("light:")) return observed > 0 ? "#fff4b0" : part.color;
        if (part.role === "sensor") return observed === 1 || observed === true ? "#42b9a2" : observed === 0 || observed === false ? "#fb5757" : "#526273";
        if (part.role === "brake") return observed === 1 ? "#fb5757" : observed === 0 ? part.color : "#526273";
        if (part.output_field && !Number.isFinite(observed) && typeof observed !== "boolean") return "#526273";
        if (part.output_field && typeof observed === "boolean") return observed ? "#42b9a2" : "#526273";
        if (["steering", "motor", "vcu", "bms"].includes(part.role))
            return observed !== 0 ? "#f0b95d" : part.color;
        if (part.output_field && Number.isFinite(observed)) return observed !== 0 ? "#f0b95d" : part.color;
        return part.color;
    }

    function spatialFrame() {
        return current.vehicle_view.spatial_context?.find(row => row.sequence === frame.sequence);
    }

    function updateEnvironment() {
        for (const mesh of environmentMeshes) dispose(mesh);
        environmentMeshes = [];
        const spatial = spatialFrame();
        if (!spatial) {grid.rotation.y=0; grid.position.z=0; return;}
        const T=window.THREE;
        grid.rotation.y=spatial.heading_deg*Math.PI/180;
        grid.position.x=0; grid.position.z=0;
        for (const object of spatial.objects) {
            if (!object.visible) continue;
            const material=new T.MeshBasicMaterial({color:object.kind==="obstacle"?"#f07171":"#f0b95d",transparent:true,opacity:.65});
            const mesh=new T.Mesh(new T.BoxGeometry(...object.size),material);
            mesh.position.set(...object.center);
            mesh.rotation.y=spatial.heading_deg*Math.PI/180;
            scene.add(mesh); environmentMeshes.push(mesh);
        }
    }

    function drawPlan(profile, selected) {
        const plan = $("vehiclePlan");
        plan.replaceChildren();
        const ns = "http://www.w3.org/2000/svg";
        const add = (name, attrs, parent=plan) => {
            const node = document.createElementNS(ns, name);
            for (const [k,v] of Object.entries(attrs)) node.setAttribute(k, String(v));
            parent.append(node);
            return node;
        };
        const objects = (spatialFrame()?.objects || []).filter(o=>o.visible);
        const extent = Math.max(4, ...profile.components.flatMap(p => [Math.abs(p.center[0])+p.size[0],Math.abs(p.center[2])+p.size[2]]), ...objects.flatMap(p=>[Math.abs(p.center[0])+p.size[0],Math.abs(p.center[2])+p.size[2]]));
        const scale = 150 / extent;
        const project = p => [320 + p[0]*scale, 180 + p[2]*scale];
        add("rect", {width:640,height:360,fill:"#142436"});
        for (const o of objects) {
            const [x,y]=project(o.center);
            const g=add("g", {"data-environment-object":o.id,transform:"translate("+x+" "+y+") rotate("+(-spatialFrame().heading_deg)+")"});
            add("rect",{x:-o.size[0]*scale/2,y:-o.size[2]*scale/2,width:o.size[0]*scale,height:o.size[2]*scale,fill:"#f0b95d",opacity:.45,stroke:"#f0b95d"},g);
            const label=add("title",{},g); label.textContent=o.id+" · "+o.kind;
        }
        for (const p of [...profile.components].sort((a,b) => a.center[1]-b.center[1])) {
            const [x,y] = project(p.center);
            const g = add("g", {"data-component":p.id,role:"button",tabindex:0,"aria-label":p.label});
            const title = add("title", {}, g); title.textContent = p.label;
            add("rect", {x:x-p.size[0]*scale/2,y:y-p.size[2]*scale/2,width:p.size[0]*scale,height:p.size[2]*scale,
                fill:color(p),opacity:p.id==="chassis"?.4:1,stroke:p.id===selected.id?"#ffffff":"#263445","stroke-width":p.id===selected.id?3:1},g);
            const choose = () => {component.value=p.id; selectPart();};
            g.addEventListener("click", choose);
            g.addEventListener("keydown", event => {if(event.key==="Enter"||event.key===" "){event.preventDefault();choose();}});
        }
        const label = add("text",{x:10,y:22,fill:"#e5eff9","font-size":13});
        label.textContent = "Top view · illustrative component bounds · frame " + frame.sequence;
    }

    function draw(profile, selected) {
        drawPlan(profile, selected);
        if (!window.THREE || contextLost) {
            hide3d("Interactive WebGL unavailable; component plan and ECU details remain available.");
            return;
        }
        try {
            createScene(profile);
            const motion = current.vehicle_view.motion?.find(item => item.sequence === frame.sequence);
            grid.position.x = Number.isFinite(motion?.displacement) ? -(motion.displacement % 1) : 0;
            updateEnvironment();
            for (const mesh of meshes) {
                const part = mesh.userData.part;
                mesh.material.color.set(color(part));
                if (part.id.startsWith("window:")) {
                    const position = value(part);
                    mesh.position.y = part.center[1] - (Number.isFinite(position) ? (1 - position / 1000) * .26 : 0);
                }
                if (part.id.startsWith("wheel:")) {
                    mesh.rotation.z = Number.isFinite(motion?.displacement) ? (motion.displacement / .325) % (2 * Math.PI) : 0;
                    mesh.rotation.y = part.id.startsWith("wheel:front:") && Number.isFinite(motion?.steering_display_deg) ? -motion.steering_display_deg * Math.PI / 180 : 0;
                }
            }
            dispose(selectedOutline);
            selectedOutline = null;
            const target = meshes.find(mesh => mesh.userData.part.id === selected.id);
            if (target) {
                selectedOutline = new window.THREE.BoxHelper(target, 0xf0b95d);
                scene.add(selectedOutline);
            }
            const width = Math.max(280, Math.min(1100, canvas.parentElement.clientWidth - 32));
            const height = Math.round(width * .53);
            renderer.setSize(width, height, false);
            camera.aspect = width / height;
            camera.updateProjectionMatrix();
            const yaw = Number($("vehicleYaw").value) * Math.PI / 180;
            const pitch = Number($("vehiclePitch").value) * Math.PI / 180;
            const extent = Math.max(4, ...profile.components.flatMap(p => p.center.map((v, i) => Math.abs(v) + p.size[i] * (p.mesh ? 1 : .5))),
                ...(spatialFrame()?.objects || []).filter(o=>o.visible).flatMap(o=>o.center.map((v,i)=>Math.abs(v)+Math.max(...o.size)/2)));
            const radius = extent * 2 / Number($("vehicleZoom").value);
            camera.position.set(radius * Math.cos(pitch) * Math.sin(yaw),
                .5 + radius * Math.sin(pitch), radius * Math.cos(pitch) * Math.cos(yaw));
            camera.lookAt(0, .5, 0);
            renderer.render(scene, camera);
            canvas.hidden = false;
            showPlan(false);
            canvas.setAttribute("data-rendered-sequence", String(frame.sequence));
            $("scene3d").hidden = true;
            $("vehicleRenderStatus").textContent = "Interactive geometry · selected frame " + frame.sequence;
        } catch (error) {
            hide3d("Interactive rendering unavailable; component plan and ECU details remain available.");
        }
    }

    function render(state, observedFrame, role, following) {
        current = state;
        frame = observedFrame;
        follow = following;
        if (!frame || !state.vehicle_view) { clear(); return; }
        const data = state.vehicle_view;
        const modelKey = JSON.stringify(data.models.map(p => [p.id, p.label]));
        if (model.dataset.inventory !== modelKey) {
            options(model, data.models.map(p => [p.id, p.label]));
            model.dataset.inventory = modelKey;
        }
        const profile = data.models.find(p => p.id === model.value) || data.models[0];
        const partKey = JSON.stringify(profile.components.map(p => [p.id, p.label]));
        if (!component.options.length || component.dataset.model !== partKey) {
            options(component, profile.components.map(p => [p.id, p.label]));
            component.dataset.model = partKey;
        }
        if (lastRole !== role || !profile.components.some(p => p.id === component.value)) {
            const selectedPart = profile.components.find(p => p.id === component.value);
            if (!selectedPart || selectedPart.role !== role) component.value = "ecu:" + role;
            lastRole = role;
        }
        const selected = profile.components.find(p => p.id === component.value) || profile.components[0];
        const matched = state.state === "COMPLETED" && state.quality === "MATCHED_HOST_FIXTURE" &&
            typeof state.evidence_sha256 === "string" && /^[0-9a-f]{64}$/.test(state.evidence_sha256);
        const nativeMatched = data.source === "VERIFIED_NATIVE_RECORDING" && state.quality === "VERIFIED_RECORDED_ENVELOPE";
        $("vehicleMode").textContent = nativeMatched ? "RECORDED_NATIVE_VERIFIED — integrity only, not live" : data.source === "P01_NATIVE_CAPTURE_OBSERVATIONS" ?
            "P01 NATIVE UART / APPLICATION GRANT — producer liveness unverified" : matched ? "RECORDED_HOST_MATCHED — not live" :
            ["RUNNING", "FOLLOWING_TRACE"].includes(state.state) && following ? (data.source === "HOST_FIXTURE_OBSERVATIONS" ?
                "LIVE_HOST_PROVISIONAL" : "FOLLOW_TRACE_MODEL_ONLY — producer liveness unverified") : "CAPTURED_UNVERIFIED — not live";
        const geometryRoute = (state.route_prefix || "") + "/geometry/" + encodeURIComponent(profile.id);
        $("vehicleGeometry").href = geometryRoute;
        $("vehicleGltf").href = geometryRoute + ".gltf";
        $("vehicleGlb").href = geometryRoute + ".glb";
        $("vehicleMotion").textContent = JSON.stringify(data.motion?.find(m => m.sequence === frame.sequence) || {status: "UNAVAILABLE"}, null, 2);
        $("vehicleEnvironment").textContent = JSON.stringify({context:data.context || null, spatial:spatialFrame() || {status:"UNAVAILABLE"}},null,2);
        const external = data.external_comparisons?.find(m=>m.sequence===frame.sequence);
        $("vehicleExternalComparison").textContent = JSON.stringify({context:data.context || null,result:external?.result || "UNAVAILABLE",role,comparison:external?.roles?.[role] || null,basis:external?.basis || null},null,2);
        $("vehicleComponentDetail").textContent = JSON.stringify({
            component: selected.id, role: selected.role, output_field: selected.output_field,
            observed_value: value(selected) ?? null, sequence: frame.sequence,
            time_value: frame.end_ms, time_basis: state.time_basis || "logical ms", provider: data.source,
            units: selected.role ? state.components[selected.role] : null
        }, null, 2);
        const comparison = data.comparisons.find(item => item.sequence === frame.sequence);
        $("vehicleComparison").textContent = JSON.stringify({
            frame: frame.sequence, role, quality: nativeMatched ? "VERIFIED_RECORDED_ENVELOPE" : data.source === "P01_NATIVE_CAPTURE_OBSERVATIONS" ? state.quality : matched ? "MATCHED_HOST_FIXTURE" : data.source === "VIRTUAL_LAB_TRACE_OBSERVATIONS" ? "MODEL_AND_RETAINED_UART" : "PROVISIONAL",
            whole_frame: comparison?.result || "UNAVAILABLE",
            comparison_basis: comparison?.basis || "No independent expected observation supplied",
            selected_role_result: comparison?.role_results?.[role] || "UNAVAILABLE",
            expected_input: comparison?.expected_inputs[role] ?? null,
            observed_input: frame.inputs[role] ?? null,
            expected_output: comparison?.expected_outputs[role] ?? null,
            observed_output: frame.outputs[role] ?? null
        }, null, 2);
        $("vehicleFidelity").textContent = JSON.stringify(data.fidelity, null, 2);
        draw(profile, selected);
    }

    function redraw() {
        if (current && frame) render(current, frame, $("role").value, follow);
    }

    function selectPart() {
        if (!current || !frame) return;
        const profile = current.vehicle_view.models.find(p => p.id === model.value);
        const part = profile?.components.find(p => p.id === component.value);
        if (part?.role) {
            $("role").value = part.role;
            $("role").dispatchEvent(new Event("input"));
        } else {
            redraw();
        }
    }

    for (const id of ["vehicleModel", "vehicleYaw", "vehiclePitch", "vehicleZoom"])
        $(id).addEventListener("input", redraw);
    component.addEventListener("input", selectPart);
    canvas.addEventListener("click", event => {
        if (canvas.hidden || !renderer || !frame) return;
        const rect = canvas.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        const ray = new window.THREE.Raycaster();
        ray.setFromCamera({x: (event.clientX - rect.left) / rect.width * 2 - 1,
            y: -(event.clientY - rect.top) / rect.height * 2 + 1}, camera);
        const hits = ray.intersectObjects(meshes);
        const hit = hits.find(item => item.object.userData.part.id !== "chassis") || hits[0];
        if (hit) {
            component.value = hit.object.userData.part.id;
            selectPart();
        }
    });
    canvas.addEventListener("webglcontextlost", event => {
        event.preventDefault();
        contextLost = true;
        hide3d("WebGL context lost; reload or use the component plan and ECU details.");
    });
    window.addEventListener("resize", redraw);
    window.referenceVehicle = {render, clear};
}());
"""
