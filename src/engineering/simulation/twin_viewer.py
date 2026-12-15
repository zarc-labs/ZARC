"""Offline observation-only 3D mesh replay for the internally generated scene profiles."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import base64
import json
import struct
from pathlib import Path

from ._utilities import DATA_URI_PREFIX as PREFIX
from .twin_workbench import functional_scene


def _accessor(scene, payload, index):
    accessor = scene["accessors"][index]
    view = scene["bufferViews"][accessor["bufferView"]]
    if ("sparse" in accessor or "byteStride" in view or view["buffer"] != 0
            or accessor["type"] not in ("SCALAR", "VEC3")
            or accessor["componentType"] not in (5123, 5126)):
        raise ValueError("unsupported generated accessor")
    code = "H" if accessor["componentType"] == 5123 else "f"
    width = 1 if accessor["type"] == "SCALAR" else 3
    count = accessor["count"]
    offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    size = struct.calcsize("<" + code) * count * width
    if not 1 <= count <= 10000 or offset < 0 or offset + size > len(payload):
        raise ValueError("accessor outside generated buffer")
    raw = struct.unpack_from("<" + code * (count * width), payload, offset)
    return list(raw) if width == 1 else [list(raw[i:i+3]) for i in range(0, len(raw), 3)]


def _projection(scene, observations):
    mode = scene["extras"]["mode"]
    if mode not in ("FUNCTIONAL_SIMULATION", "RECORDED_REPLAY") or scene["extras"]["reverse_authority"] is not False:
        raise ValueError("only observation-only generated scenes admitted")
    buffer = scene["buffers"][0]
    if not buffer["uri"].startswith(PREFIX):
        raise ValueError("external geometry not admitted")
    payload = base64.b64decode(buffer["uri"][len(PREFIX):], validate=True)
    if len(payload) != buffer["byteLength"] or len(payload) > 1024*1024:
        raise ValueError("invalid generated geometry")
    meshes = []
    for mesh in scene["meshes"]:
        if len(mesh["primitives"]) != 1:
            raise ValueError("unsupported mesh profile")
        primitive = mesh["primitives"][0]
        if primitive.get("mode", 4) != 4:
            raise ValueError("only triangle geometry admitted")
        points = _accessor(scene, payload, primitive["attributes"]["POSITION"])
        indices = _accessor(scene, payload, primitive["indices"])
        if len(indices) % 3 or any(type(i) is not int or not 0 <= i < len(points) for i in indices):
            raise ValueError("invalid triangle indices")
        material = scene["materials"][primitive["material"]]["pbrMetallicRoughness"]
        meshes.append({"points": points, "indices": indices, "color": material["baseColorFactor"][:3]})
    nodes = scene["nodes"]
    if not 1 <= len(nodes) <= 64 or any("rotation" in n or "matrix" in n for n in nodes):
        raise ValueError("unsupported node profile")
    animation = scene["animations"][0]
    tracks = []
    timeline = None
    for channel in animation["channels"]:
        target = channel["target"]
        sampler = animation["samplers"][channel["sampler"]]
        times = _accessor(scene, payload, sampler["input"])
        values = _accessor(scene, payload, sampler["output"])
        if (target["path"] not in ("translation", "scale") or len(times) != len(values)
                or not times or len(times) > 1001 or any(b <= a for a, b in zip(times, times[1:]))
                or not 0 <= target["node"] < len(nodes)):
            raise ValueError("unsupported animation track")
        if timeline is not None and timeline != times:
            raise ValueError("inconsistent generated animation timelines")
        timeline = times
        tracks.append({"node": target["node"], "path": target["path"], "values": values})
    if timeline is None or len(timeline) != len(observations):
        raise ValueError("observation and animation count mismatch")
    return {"mode": mode, "meshes": meshes, "nodes": nodes,
            "roots": scene["scenes"][scene["scene"]]["nodes"], "tracks": tracks,
            "timeline": timeline, "observations": observations, "metadata": scene["extras"]}


def render_viewer(scene, observations):
    data = json.dumps(_projection(scene, observations), separators=(",", ":"), allow_nan=False)
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return PAGE.replace("@@DATA@@", data)


def functional_viewer(scenario, checks):
    scene, campaign = functional_scene(scenario, checks)
    frames = [{"phase": "INITIAL", "signals": []}] + campaign["logical_run"]["record"]["frames"]
    return render_viewer(scene, frames), campaign


def recorded_frames(scene):
    """Group generated observations by their actual contiguous sequence inventory."""
    records = scene["extras"]["observations"]
    if type(records) is not list or not records:
        raise ValueError("missing recorded observations")
    grouped = {}
    for row in records:
        if (type(row) is not dict or type(row.get("sequence")) is not int
                or not 0 <= row["sequence"] <= 1000):
            raise ValueError("invalid recorded observation sequence")
        grouped.setdefault(row["sequence"], []).append(row)
    if sorted(grouped) != list(range(len(grouped))):
        raise ValueError("incomplete recorded sequence inventory")
    return [{"sequence": i, "signals": grouped[i]} for i in range(len(grouped))]


def recorded_viewer(bundle: Path, expected_digest: str, variant: str, run: str):
    """Reuse the existing full evidence verifier; never claim recorded data are live."""
    from .vehicle_presentation import presentation
    from .vehicle_scene import make_scene
    scene = make_scene(presentation(bundle, expected_digest), variant, run)
    return render_viewer(scene, recorded_frames(scene))


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>ZARC | Offline twin replay</title><style>
:root{color-scheme:dark}body{margin:0;background:#101a28;color:#e5eff9;font:15px system-ui}main{max-width:1000px;margin:auto;padding:20px}canvas{width:100%;height:auto;background:#18283b;border:1px solid #53677d;border-radius:10px}label,button{display:inline-block;margin:8px 12px 8px 0}button{padding:8px 14px}input{accent-color:#6edecb}p{overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#18283b;padding:12px;border-radius:8px}small{color:#bed0e3}
</style></head><body><main><h1>Vehicle digital twin — offline replay</h1>
<p id="mode"></p><small>Illustrative geometry · historical observations · no reverse authority · acceptance NOT RUN</small>
<p id="identity"></p><canvas id="scene" width="900" height="420" aria-label="Projected 3D vehicle mesh"></canvas>
<div><label>Frame <input type="range" id="frame" min="0" step="1" value="0"></label>
<button id="play" type="button">Play</button><label>Rotation <input id="yaw" type="range" min="-180" max="180" value="35"></label></div>
<p id="status" aria-live="polite"></p><h2>Selected observation</h2><pre id="details"></pre>
</main><script id="payload" type="application/json">@@DATA@@</script><script>
"use strict";
const d=JSON.parse(document.getElementById("payload").textContent),canvas=document.getElementById("scene"),ctx=canvas.getContext("2d");
const frame=document.getElementById("frame"),yaw=document.getElementById("yaw"),play=document.getElementById("play");
frame.max=d.timeline.length-1;
document.getElementById("mode").textContent=d.mode==="RECORDED_REPLAY"?"Recorded native ECU replay — not live":"Matched functional simulation — not native ECU telemetry";
document.getElementById("identity").textContent="Source digest: "+(d.metadata.campaign_sha256||d.metadata.manifest_sha256);
let timer=null;
function draw(){
 const i=Number(frame.value),angle=Number(yaw.value)*Math.PI/180,co=Math.cos(angle),si=Math.sin(angle),triangles=[];
 const nodes=d.nodes.map(n=>({translation:(n.translation||[0,0,0]).slice(),scale:(n.scale||[1,1,1]).slice(),children:n.children||[],mesh:n.mesh}));
 for(const track of d.tracks)nodes[track.node][track.path]=track.values[i];
 function visit(index,p,s){
  const n=nodes[index],pos=n.translation.map((v,k)=>p[k]+v*s[k]),scale=n.scale.map((v,k)=>v*s[k]);
  if(n.mesh!==undefined){
   const mesh=d.meshes[n.mesh],points=mesh.points.map(q=>q.map((v,k)=>pos[k]+v*scale[k]));
   for(let j=0;j<mesh.indices.length;j+=3)triangles.push({points:mesh.indices.slice(j,j+3).map(k=>points[k]),color:mesh.color});
  }
  for(const child of n.children)visit(child,pos,scale);
 }
 for(const root of d.roots)visit(root,[0,0,0],[1,1,1]);
 const center=nodes[d.roots[0]].translation;
 function project(p){const x=p[0]-(d.mode==="FUNCTIONAL_SIMULATION"?center[0]:0),y=p[1],z=p[2];const rx=x*co-z*si,rz=x*si+z*co;return [450+rx*76,240-(y*.88-rz*.48)*76,rz*.88+y*.48];}
 const faces=triangles.map(t=>({p:t.points.map(project),c:t.color}));
 faces.sort((a,b)=>a.p.reduce((v,p)=>v+p[2],0)-b.p.reduce((v,p)=>v+p[2],0));
 ctx.clearRect(0,0,canvas.width,canvas.height);ctx.fillStyle="#18283b";ctx.fillRect(0,0,900,420);
 if(d.mode==="FUNCTIONAL_SIMULATION"){
  const lo=Math.floor(center[0])-5,hi=lo+10;
  ctx.strokeStyle="#415c72";ctx.lineWidth=1;
  for(let x=lo;x<=hi;x++){const a=project([x,0,-2]),b=project([x,0,2]);ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.lineTo(b[0],b[1]);ctx.stroke();}
  for(let z=-2;z<=2;z++){const a=project([lo,0,z]),b=project([hi,0,z]);ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.lineTo(b[0],b[1]);ctx.stroke();}
 }
 for(const face of faces){
  ctx.beginPath();face.p.forEach((p,k)=>k?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]));ctx.closePath();
  ctx.fillStyle="rgb("+face.c.map(v=>Math.round(v*255)).join(",")+")";ctx.fill();ctx.strokeStyle="#74899b";ctx.lineWidth=.65;ctx.stroke();
 }
 document.getElementById("status").textContent="Frame "+i+" / "+(d.timeline.length-1)+" · "+(d.mode==="RECORDED_REPLAY"?"illustrative sequence time ":"logical seconds ")+d.timeline[i].toFixed(3);
 document.getElementById("details").textContent=JSON.stringify(d.observations[i],null,2);
 canvas.dataset.triangles=String(faces.length);
}
function stop(){if(timer!==null){clearInterval(timer);timer=null;}play.textContent="Play";}
frame.addEventListener("input",()=>{stop();draw();});yaw.addEventListener("input",draw);
play.addEventListener("click",()=>{if(timer!==null){stop();return;}if(Number(frame.value)===Number(frame.max)){frame.value=0;draw();}play.textContent="Pause";timer=setInterval(()=>{frame.value=Number(frame.value)+1;draw();if(Number(frame.value)===Number(frame.max))stop();},500);});
draw();
</script></body></html>"""
