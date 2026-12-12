"""Observation-only interactive reference vehicle data and browser view."""
# SPDX-License-Identifier: MIT
from copy import deepcopy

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
        })
    return result


def view_payload(frames, expected):
    return {"schema": "zarc.reference-interactive-vehicle/1",
            "source": "HOST_FIXTURE_OBSERVATIONS",
            "reverse_authority": False,
            "fidelity": {"geometry": "ILLUSTRATIVE_NOT_CAD",
                         "signals": "LOGICAL_FIXTURE_UNITS",
                         "physics": "NOT VALIDATED",
                         "environment": "NO SPATIAL ENVIRONMENT MODEL",
                         "acceptance": "NOT RUN"},
            "models": geometry_profiles(),
            "comparisons": frame_comparisons(frames, expected)}


VIEW_HTML = '''<section><h2>Interactive reference vehicle</h2>
<p id="vehicleMode" aria-live="polite">No captured frame</p>
<p>Illustrative geometry; logical fixture units only. No physical correlation, spatial environment model, or control authority.</p>
<label>Vehicle model <select id="vehicleModel"></select></label>
<label>Rotation <input id="vehicleYaw" type="range" min="-180" max="180" value="35"></label>
<label>Elevation <input id="vehiclePitch" type="range" min="10" max="80" value="35"></label>
<label>Zoom <input id="vehicleZoom" type="range" min="0.7" max="2" step="0.1" value="1"></label>
<label>Component <select id="vehicleComponent"></select></label>
<canvas id="vehicleCanvas" aria-label="Interactive illustrative vehicle" style="width:100%;height:auto" hidden></canvas>
<p id="vehicleRenderStatus" aria-live="polite">Waiting for observation</p>
<img id="scene3d" alt="Fallback 3D vehicle projection" style="width:100%;height:auto" hidden>
<pre id="vehicleComponentDetail">No component selected</pre>
<h3>Expected and observed (same selected frame and ECU)</h3><pre id="vehicleComparison">No captured frame</pre>
<pre id="vehicleFidelity"></pre></section>'''


VIEW_SCRIPT = r"""
(function () {
    "use strict";
    const $ = id => document.getElementById(id);
    const canvas = $("vehicleCanvas"), model = $("vehicleModel"), component = $("vehicleComponent");
    let renderer, scene, camera, selectedOutline, loadedModel, lastRole, current, frame, follow;
    let meshes = [], contextLost = false;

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

    function hide3d(message) {
        canvas.hidden = true;
        $("scene3d").hidden = !frame;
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
            camera = new T.PerspectiveCamera(42, 1, .1, 100);
        }
        if (loadedModel === profile.id) return;
        dispose(selectedOutline);
        selectedOutline = null;
        for (const mesh of meshes) dispose(mesh);
        meshes = [];
        for (const part of profile.components) {
            const material = new T.MeshBasicMaterial({color: part.color,
                transparent: part.id === "chassis", opacity: part.id === "chassis" ? .35 : 1});
            const mesh = new T.Mesh(new T.BoxGeometry(...part.size), material);
            mesh.position.set(...part.center);
            mesh.userData.part = part;
            scene.add(mesh);
            meshes.push(mesh);
        }
        loadedModel = profile.id;
    }

    function value(part) {
        return part.role && part.output_field ?
            frame.outputs[part.role]?.[part.output_field] : undefined;
    }

    function color(part) {
        const observed = value(part);
        if (part.id.startsWith("headlamp:")) return observed === 1 ? "#fff4b0" : part.color;
        if (part.id.startsWith("brakelamp:")) return observed === 1 ? "#fb5757" : part.color;
        if (part.role === "sensor") return observed === 1 ? "#42b9a2" : observed === 0 ? "#fb5757" : "#526273";
        if (part.role === "brake") return observed === 1 ? "#fb5757" : observed === 0 ? part.color : "#526273";
        if (part.output_field && !Number.isFinite(observed)) return "#526273";
        if (["steering", "motor", "vcu", "bms"].includes(part.role))
            return observed !== 0 ? "#f0b95d" : part.color;
        return part.color;
    }

    function draw(profile, selected) {
        if (!window.THREE || contextLost) {
            hide3d("Interactive WebGL unavailable; SVG and ECU details remain available.");
            return;
        }
        try {
            createScene(profile);
            for (const mesh of meshes) mesh.material.color.set(color(mesh.userData.part));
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
            const radius = (profile.id === "extended" ? 9 : 8) / Number($("vehicleZoom").value);
            camera.position.set(radius * Math.cos(pitch) * Math.sin(yaw),
                .5 + radius * Math.sin(pitch), radius * Math.cos(pitch) * Math.cos(yaw));
            camera.lookAt(0, .5, 0);
            renderer.render(scene, camera);
            canvas.hidden = false;
            canvas.setAttribute("data-rendered-sequence", String(frame.sequence));
            $("scene3d").hidden = true;
            $("vehicleRenderStatus").textContent = "Interactive geometry · selected frame " + frame.sequence;
        } catch (error) {
            hide3d("Interactive rendering unavailable; SVG and ECU details remain available.");
        }
    }

    function render(state, observedFrame, role, following) {
        current = state;
        frame = observedFrame;
        follow = following;
        if (!frame || !state.vehicle_view) { clear(); return; }
        const data = state.vehicle_view;
        if (!model.options.length) options(model, data.models.map(p => [p.id, p.label]));
        const profile = data.models.find(p => p.id === model.value) || data.models[0];
        if (!component.options.length || component.dataset.model !== profile.id) {
            options(component, profile.components.map(p => [p.id, p.label]));
            component.dataset.model = profile.id;
        }
        if (lastRole !== role) {
            const selectedPart = profile.components.find(p => p.id === component.value);
            if (!selectedPart || selectedPart.role !== role) component.value = "ecu:" + role;
            lastRole = role;
        }
        const selected = profile.components.find(p => p.id === component.value) || profile.components[0];
        const matched = state.state === "COMPLETED" && state.quality === "MATCHED_HOST_FIXTURE" &&
            typeof state.evidence_sha256 === "string" && /^[0-9a-f]{64}$/.test(state.evidence_sha256);
        $("vehicleMode").textContent = matched ? "RECORDED_HOST_MATCHED — not live" :
            state.state === "RUNNING" && following ? "LIVE_HOST_PROVISIONAL" : "CAPTURED_UNVERIFIED — not live";
        $("vehicleComponentDetail").textContent = JSON.stringify({
            component: selected.id, role: selected.role, output_field: selected.output_field,
            observed_value: value(selected) ?? null, sequence: frame.sequence,
            logical_ms: frame.end_ms, provider: data.source,
            units: selected.role ? state.components[selected.role] : null
        }, null, 2);
        const comparison = data.comparisons.find(item => item.sequence === frame.sequence);
        $("vehicleComparison").textContent = JSON.stringify({
            frame: frame.sequence, role, quality: matched ? "MATCHED_HOST_FIXTURE" : "PROVISIONAL",
            whole_frame: comparison?.result || "UNAVAILABLE",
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
        hide3d("WebGL context lost; reload or use SVG and ECU details.");
    });
    window.addEventListener("resize", redraw);
    window.referenceVehicle = {render, clear};
}());
"""
