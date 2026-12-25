"""Read-only local Studio for the fixed, compiled whole-vehicle fixture."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
from threading import Lock, Thread

from .reference_host_campaign import run_host_campaign
from .reference_topology import fingerprint
from .reference_vehicle_demo import build_demo, run_demo
from .reference_live_scene import project_scene
from .reference_vehicle_view import (VIEW_HTML, VIEW_SCRIPT, view_payload,
                                     geometry_document, validate_geometry, trace_geometry_profiles)
from .reference_vehicle_geometry import export_geometry, read_geometry
from .reference_view_context import attach_context, load_context
from .studio_transport_recording import read_recording
from engineering.output_policy import require_checkout
from .reference_socket_campaign import run_socket_campaign, verify_delivery
from .studio_communication import build_report, PROFILES, GRAPH_PROFILES, load_database, database_mapping
from .studio_virtual_graph import run_virtual_graph, verify_virtual_graph


class StudioRun:
    def __init__(self, *, socket_transport=False, geometry=None, communication_profile="host-only", signal_database=None, supplemental=None):
        if type(socket_transport) is not bool:
            raise ValueError("socket_transport must be boolean")
        if type(communication_profile) is not str or communication_profile not in PROFILES:
            raise ValueError("unsupported communication profile")
        self._communication_profile = communication_profile
        self._signal_database = deepcopy(signal_database)
        self._supplemental = deepcopy(supplemental)
        if communication_profile in GRAPH_PROFILES and not socket_transport:
            raise ValueError("virtual graph requires selected socket transport")
        self._communication = None
        self._socket_transport = socket_transport
        self._geometry = validate_geometry(geometry_document(geometry)) if geometry is not None else None
        self._recorded = False
        self._transport_record = None
        self._transport_evidence = None
        self._delivery = None
        topology, _, campaign, _, _ = build_demo()
        self._lock = Lock()
        self._topology = deepcopy(topology)
        self._components = deepcopy(campaign["graph"]["components"])
        database_mapping(self._signal_database, self._components)
        self._steps = campaign["graph"]["steps"]
        self._frames = []
        self._expected = run_demo()["record"]["graph_run"]["record"]["frames"]
        self._state = "READY"
        self._evidence = None

    @classmethod
    def from_recording(cls, path, expected_sha256, *, geometry=None, signal_database=None):
        frames, topology, host_sha, transport, delivery, virtual = read_recording(path, expected_sha256)
        session = cls(geometry=geometry, signal_database=signal_database)
        session._frames, session._topology = frames, topology
        session._evidence = host_sha
        session._state = "COMPLETED"
        session._recorded = True
        session._transport_record = transport
        session._delivery = delivery
        session._transport_evidence = transport["record_sha256"] if transport else None
        transcript = transport["record"]["delivery"] if transport else None
        session._communication = build_report(topology, session._components, frames,
                                              transcript, session._transport_evidence,
                                              "host-only", recorded=True, virtual_graph=virtual,
                                              host_digest=host_sha, database=session._signal_database)
        return session

    def transport_recording(self):
        """Return the retained evidence only after completed admission."""
        with self._lock:
            return deepcopy(self._transport_record) if self._state == "COMPLETED" else None

    def snapshot(self):
        with self._lock:
            record = {"schema": "zarc.reference-studio/1", "state": self._state,
                      "topology": self._topology, "components": self._components,
                      "topology_basis": "HOST_RUN_DIGEST_MATCHED" if self._state == "COMPLETED" else "REFERENCE_ALLOCATION",
                      "steps": self._steps, "frames": self._frames,
                      "evidence_sha256": self._evidence,
                      "transport_mode": (("RECORDED_" + self._transport_record["record"]["transport"]) if self._transport_record else "RECORDED_HOST_EVIDENCE") if self._recorded else ("DEDICATED_VCAN_FD_AND_LOOPBACK_IP" if self._communication_profile in GRAPH_PROFILES else ("AF_UNIX_LOCAL_DATAGRAM_SOCKETPAIR" if self._socket_transport else "IN_MEMORY")),
                      "transport_evidence_sha256": self._transport_evidence,
                      "transport_recording_available": self._transport_record is not None,
                      "delivery": self._delivery,
                      "communication_profile": self._communication_profile,
                      "communication": self._communication,
                      "quality": "MATCHED_HOST_FIXTURE" if self._state == "COMPLETED" else "PROVISIONAL_HOST_FIXTURE",
                      "target_execution": "NOT RUN", "wire_execution": "NOT RUN",
                      "reverse_authority": False, "acceptance": "NOT RUN", "conformance": "C0"}
            record["vehicle_view"] = view_payload(self._frames, self._expected, self._geometry)
            return deepcopy(record)

    def _observe(self, frame):
        with self._lock:
            if (self._state != "RUNNING" or frame["sequence"] != len(self._frames)
                    or len(self._frames) >= self._steps or set(frame["outputs"]) != set(self._components)):
                raise ValueError("unexpected frame inventory")
            self._frames.append(deepcopy(frame))

    def run(self):
        with self._lock:
            if self._state != "READY":
                raise ValueError("studio run is single-use")
            self._state = "RUNNING"
        try:
            delivery = None
            transport_evidence = None
            transport_record = None
            transcript = None
            virtual_graph = self._communication_profile in GRAPH_PROFILES
            if virtual_graph:
                graph_run = run_virtual_graph(observer=self._observe)
                graph_record = graph_run["record"]
                if (fingerprint(graph_record) != graph_run["record_sha256"]
                        or graph_record["schema"] != "zarc.virtual-graph/1"
                        or graph_record["transport"] != "DEDICATED_VCAN_FD_AND_LOOPBACK_IP"
                        or any(graph_record[k] != "NOT RUN" for k in ("target_execution", "wire_execution", "acceptance"))
                        or graph_record["conformance"] != "C0"):
                    raise ValueError("virtual graph evidence mismatch")
                result = graph_record["host_run"]
                transcript = graph_record["delivery"]
                delivery = verify_virtual_graph(transcript, self._frames)
                transport_evidence = graph_run["record_sha256"]
                transport_record = graph_run
            elif self._socket_transport:
                socket_run = run_socket_campaign(observer=self._observe)
                socket_record = socket_run["record"]
                if (fingerprint(socket_record) != socket_run["record_sha256"]
                        or socket_record["schema"] != "zarc.reference-socket-campaign/1"
                        or socket_record["transport"] != "AF_UNIX_LOCAL_DATAGRAM_SOCKETPAIR"
                        or any(socket_record[k] != "NOT RUN" for k in ("target_execution", "wire_execution", "acceptance"))
                        or socket_record["conformance"] != "C0"):
                    raise ValueError("socket evidence scope or digest mismatch")
                result = socket_record["host_run"]
                transcript = socket_record["delivery"]
                delivery = verify_delivery(transcript, self._frames)
                transport_evidence = socket_run["record_sha256"]
                transport_record = socket_run
            else:
                result = run_host_campaign(observer=self._observe)
            record = result["record"]
            with self._lock:
                if (fingerprint(record) != result["record_sha256"] or record["comparison"] != "MATCH"
                        or record["host_graph"]["record"]["graph_run"]["record"]["frames"] != self._frames
                        or len(self._frames) != self._steps):
                    raise ValueError("final evidence does not match observed frames")
                configuration = record["host_graph"]["record"]["configuration"]
                host_topology = deepcopy(self._topology)
                host_topology["id"] = configuration["topology"]
                host_topology["catalog_sha256"] = configuration["catalog_sha256"]
                if fingerprint(host_topology) != configuration["topology_sha256"]:
                    raise ValueError("host topology does not match reference allocation")
                frames = deepcopy(self._frames)
                components = deepcopy(self._components)
            # Independent fixture execution must not block read-only Studio snapshots.
            communication = build_report(host_topology, components, frames,
                                         transcript, transport_evidence, self._communication_profile,
                                         database=self._signal_database, virtual_graph=virtual_graph,
                                         supplemental=self._supplemental,
                                         host_digest=result["record_sha256"])
            with self._lock:
                self._communication = communication
                self._topology = host_topology
                self._evidence = result["record_sha256"]
                self._delivery = delivery
                self._transport_evidence = transport_evidence
                self._transport_record = deepcopy(transport_record)
                self._state = "COMPLETED"
            return result
        except BaseException:
            with self._lock:
                self._state = "FAILED"
                self._communication = None
                self._evidence = None
                self._delivery = None
                self._transport_evidence = None
                self._transport_record = None
            raise


def make_server(session, port=0, *, recording=None, trace_provider=None, p01_provider=None, native_provider=None,
                view_context=None):
    """Loopback only; fixed read routes, no execution/control request."""
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)

        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get("Host") != "127.0.0.1:" + str(self.server.server_port):
                self.send_error(403)
                return
            path = self.path
            selected = session
            prefix = ""
            if path.startswith("/p01/"):
                if p01_provider is None:
                    self.send_error(404)
                    return
                selected, prefix = p01_provider, "/p01"
                path = path[len(prefix):]
            elif path.startswith("/recorded/"):
                if recording is None:
                    self.send_error(404)
                    return
                selected, prefix = recording, "/recorded"
                path = path[len(prefix):]
            elif path.startswith("/trace/"):
                if trace_provider is None:
                    self.send_error(404)
                    return
                selected, prefix = trace_provider, "/trace"
                path = path[len(prefix):]
            elif path.startswith("/native/"):
                if native_provider is None:
                    self.send_error(404)
                    return
                selected, prefix = native_provider, "/native"
                path = path[len(prefix):]
            if path == "/":
                raw, kind = PAGE.encode(), "text/html; charset=utf-8"
            elif path == "/state":
                state = attach_context(selected.snapshot(), prefix.lstrip("/") or "host", view_context)
                if recording is not None or trace_provider is not None or p01_provider is not None or native_provider is not None:
                    state.update(recording_available=recording is not None,
                                 trace_available=trace_provider is not None,
                                 p01_available=p01_provider is not None, native_available=native_provider is not None, route_prefix=prefix)
                raw = json.dumps(state, sort_keys=True, allow_nan=False).encode()
                kind = "application/json; charset=utf-8"
            elif path in ("/vendor/three.min.js", "/vendor/three-license.txt"):
                name = path.rsplit("/", 1)[-1]
                try:
                    raw = (require_checkout(__file__) / "website/vendor" / name).read_bytes()
                except OSError:
                    self.send_error(404)
                    return
                kind = "application/javascript; charset=utf-8" if name.endswith(".js") else "text/plain; charset=utf-8"
            elif path.startswith("/geometry/"):
                name = path[len("/geometry/"):]
                format_ = "json"
                if name.endswith((".gltf", ".glb")):
                    name, format_ = name.rsplit(".", 1)
                profile = next((p for p in selected.snapshot()["vehicle_view"]["models"] if p["id"] == name), None)
                if profile is None:
                    self.send_error(404)
                    return
                if format_ == "json":
                    raw = json.dumps(geometry_document(profile), allow_nan=False).encode()
                    kind = "application/json; charset=utf-8"
                else:
                    try:
                        raw = export_geometry(profile, format_)
                    except ValueError:
                        self.send_error(422)
                        return
                    kind = "model/gltf+json" if format_ == "gltf" else "model/gltf-binary"
            elif path == "/transport-record":
                getter = getattr(selected, "transport_recording", None)
                record = getter() if callable(getter) else None
                if record is None:
                    self.send_error(409)
                    return
                raw = json.dumps(record, sort_keys=True, allow_nan=False).encode()
                kind = "application/json; charset=utf-8"
            elif path == "/diagnostics":
                report = selected.snapshot().get("diagnostics")
                if report is None:
                    self.send_error(409)
                    return
                raw = json.dumps(report, sort_keys=True, allow_nan=False).encode()
                kind = "application/json; charset=utf-8"
            elif path == "/communication":
                report = selected.snapshot().get("communication")
                if report is None:
                    self.send_error(409)
                    return
                raw = json.dumps(report, sort_keys=True, allow_nan=False).encode()
                kind = "application/json; charset=utf-8"
            elif path.startswith("/scene/"):
                if prefix in ("/trace", "/p01", "/native"):
                    self.send_error(404)
                    return
                index = path[len("/scene/"):]
                frames = selected.snapshot()["frames"]
                if not index.isascii() or not index.isdecimal() or len(index) > 4 or int(index) >= len(frames):
                    self.send_error(404)
                    return
                raw, kind = project_scene(frames[int(index)]).encode(), "image/svg+xml"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            self.send_error(405)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


PAGE = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ZARC Reference Studio</title>
<style>body{margin:0;background:#101a28;color:#e5eff9;font:15px system-ui}main{max-width:1100px;margin:auto;padding:24px}h1{font-size:30px}h2{font-size:19px}section{border:1px solid #53677d;border-radius:10px;padding:16px;margin:12px 0;background:#18283b}label{display:block;margin:10px 0}input{width:100%;accent-color:#6edecb}select{font:inherit;padding:5px}pre{white-space:pre-wrap;overflow-wrap:anywhere}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:7px;border-bottom:1px solid #53677d}svg{width:100%;max-height:250px}small{color:#bed0e3}</style>
<main><h1>ZARC Reference Studio</h1><p>Read-only host fixture and optional retained virtual-lab observations. Each provider declares its units and fidelity. No wire or vehicle control authority.</p><section><strong id="status">Connecting</strong><p id="evidence"></p><label>Observation source <select id="observationSource"><option value="">Current session</option><option value="/recorded" disabled>Verified recorded host evidence</option><option value="/trace" disabled>Virtual-lab retained observations</option><option value="/p01" disabled>P01 native ECU/HPC grant observations</option><option value="/native" disabled>Verified native ECU recording</option></select></label><button id="replay" type="button">Play captured frames</button><pre id="delivery">Local transport evidence not yet verified</pre><label><input id="follow" type="checkbox" checked style="width:auto"> Follow newest completed frame</label><label>Frame <span id="index">–</span><input id="slider" type="range" min="0" max="0" value="0"></label></section>
<section><h2>Vehicle observations</h2><svg id="hostTopView" viewBox="0 0 360 200" aria-label="Illustrative host vehicle"><rect x="110" y="8" width="140" height="184" rx="33" fill="#31516b" stroke="#bed0e3"/><rect x="135" y="58" width="90" height="75" rx="12" fill="#101a28"/><rect id="frontL" x="121" y="17" width="32" height="12" rx="3" fill="#53677d"/><rect id="frontR" x="207" y="17" width="32" height="12" rx="3" fill="#53677d"/><rect id="rearL" x="121" y="171" width="32" height="12" rx="3" fill="#53677d"/><rect id="rearR" x="207" y="171" width="32" height="12" rx="3" fill="#53677d"/><text x="180" y="97" text-anchor="middle" fill="#e5eff9">FIXTURE</text></svg><pre id="metrics">No observations yet</pre></section>
@@INTERACTIVE_VEHICLE@@<section><h2>ECU inspector</h2><label>Role <select id="role"></select></label><pre id="signals"></pre></section><section><h2>Declared network domains</h2><table><thead><tr><th>Network</th><th>Protocol label</th><th>Members</th></tr></thead><tbody id="networks"></tbody></table><h2>Declared routes</h2><label>Route <select id="route"></select></label><pre id="routeDetail"></pre><small>These allocations are not observed bus traffic.</small></section><section><h2>Communication monitor</h2><p id="commStatus">Awaiting completed evidence</p><p><a id="commExport" hidden style="color:#bed0e3">Completed JSON evidence</a> <a id="commTransportRecord" hidden style="color:#bed0e3">Retained transport record</a></p><label>Protocol <select id="commFilter"><option value="">All</option></select></label><table><thead><tr><th>Logical ms</th><th>Source</th><th>Destination</th><th>Signal / value</th><th>Declared protocol</th><th>Network / hop</th><th>Actual transport</th><th>Verification</th></tr></thead><tbody id="commRows"></tbody></table><h3>Selected route observations</h3><pre id="commGateway"></pre><h3>Provider, timing, error and loss observations</h3><pre id="commProviders"></pre></section><section id="nativeDiagnosticSection" hidden><h2>Native diagnostic and lifecycle observations</h2><p>Role-local retained records; not a current health assessment.</p><a id="nativeDiagnosticExport" style="color:#bed0e3">Diagnostic JSON</a><pre id="nativeDiagnostics"></pre></section></main>
@@INTERACTIVE_SCRIPT@@<script>"use strict";const $=id=>document.getElementById(id);let state=null,source=location.pathname==='/p01/'?'/p01':'',generation=0,playTimer=null,pollTimer=null;function options(id,values){const e=$(id);const previous=e.value;if(JSON.stringify([...e.options].map(o=>o.value))===JSON.stringify(values))return;e.replaceChildren();for(const value of values){const o=document.createElement('option');o.value=value;o.textContent=value;e.append(o)}if(values.includes(previous))e.value=previous}function clearCommunication(message){$('commRows').replaceChildren();$('commProviders').textContent='';$('commGateway').textContent='';$('commStatus').textContent=message;$('commExport').hidden=true;$('commExport').removeAttribute('href');$('commTransportRecord').hidden=true;$('commTransportRecord').removeAttribute('href');$('commFilter').value=''}function draw(){if(!state)return;$('nativeDiagnosticSection').hidden=!state.diagnostics;$('nativeDiagnostics').textContent=state.diagnostics?JSON.stringify(state.diagnostics,null,2):'';if(state.diagnostics)$('nativeDiagnosticExport').href=source+'/diagnostics';else $('nativeDiagnosticExport').removeAttribute('href');const frames=state.frames;const last=frames.length-1;$('slider').max=Math.max(0,last);if($('follow').checked)$('slider').value=Math.max(0,last);else $('slider').value=Math.min(Number($('slider').value)||0,Math.max(0,last));$('replay').disabled=!frames.length;if(!frames.length)stopPlay();const f=frames[Number($('slider').value)];$('index').textContent=f?(Number($('slider').value)+1)+'/'+frames.length+' captured · '+f.end_ms+' '+(state.time_basis||'logical ms'):'–';$('status').textContent=state.state+' · '+state.quality+' · '+frames.length+'/'+state.steps+' frames';$('evidence').textContent=state.evidence_sha256?(state.vehicle_view.source==='VERIFIED_NATIVE_RECORDING'?'Verified manifest SHA-256: ':'Matched evidence SHA-256: ')+state.evidence_sha256:'Final comparison not yet verified';$('delivery').textContent=JSON.stringify({transport:state.transport_mode,delivery:state.delivery,evidence:state.transport_evidence_sha256},null,2);const host=state.vehicle_view.source==='HOST_FIXTURE_OBSERVATIONS';$('hostTopView').style.display=host?'':'none';if(f){const img=$('scene3d');if(host){const url=source+'/scene/'+f.sequence;if(img.getAttribute('src')!==url){img.src=url}img.hidden=false}else{img.hidden=true;img.removeAttribute('src')}const o=host?(f.outputs.observer||{}):(f.outputs.plant||(state.vehicle_view.source==='P01_NATIVE_CAPTURE_OBSERVATIONS'?{front:f.outputs.front,rear:f.outputs.rear,hpc:f.outputs.hpc}:f.outputs.body||f.outputs.hpc||{}));$('metrics').textContent=JSON.stringify(o,null,2);for(const id of ['frontL','frontR'])$(id).setAttribute('fill',o.lamp?'#f8f2c5':'#53677d');for(const id of ['rearL','rearR'])$(id).setAttribute('fill',o.brake_lamp?'#f07171':'#53677d');const r=$('role').value;$('signals').textContent=JSON.stringify({input:f.inputs[r],output:f.outputs[r],units:state.components[r]},null,2);window.referenceVehicle.render(state,f,r,$('follow').checked)}else{window.referenceVehicle.clear();$('metrics').textContent='No observations yet';$('signals').textContent='No observations yet';for(const id of ['frontL','frontR','rearL','rearR'])$(id).setAttribute('fill','#53677d')}const c=state.communication;$('commTransportRecord').hidden=!state.transport_recording_available;if(state.transport_recording_available)$('commTransportRecord').href=source+'/transport-record';else $('commTransportRecord').removeAttribute('href');$('commExport').hidden=!c;if(c)$('commExport').href=source+'/communication';else $('commExport').removeAttribute('href');$('commRows').replaceChildren();$('commStatus').textContent=c?'Completed projection | '+c.report.profile+' | '+c.report.source+' | Campaign: '+(c.report.integrated_campaign?.status||c.report.provider_campaign):'Awaiting completed evidence';$('commProviders').textContent=c?JSON.stringify({providers:c.report.providers,provider_results:c.report.provider_results,integrated_campaign:c.report.integrated_campaign,supplemental:c.report.supplemental_provider_evidence,decoded_graph_database:c.report.graph_database,route_timing:c.report.route_timing,functional_reference:c.report.functional_reference,synchronization:c.report.cross_clock_synchronization},null,2):'';if(c){const filter=$('commFilter');if(filter.options.length===1)for(const p of c.report.providers){const opt=document.createElement('option');opt.value=p.protocol;opt.textContent=p.protocol;filter.append(opt)}if(f)for(const e of c.report.observations.filter(e=>e.sequence===f.sequence&&(!filter.value||e.declared_protocol===filter.value))){const tr=document.createElement('tr');for(const v of [e.logical_ms,e.source,e.destination,(e.label||e.signal)+' = '+e.value,e.declared_protocol,e.network+' / '+(e.hop+1),e.actual_transport,e.verification]){const td=document.createElement('td');td.textContent=v;tr.append(td)}$('commRows').append(tr)}}const route=state.topology.routes.find(r=>r.id===$('route').value);$('routeDetail').textContent=JSON.stringify(route,null,2);$('commGateway').textContent=c&&f?JSON.stringify((c.report.gateway_paths||[]).filter(p=>p.sequence===f.sequence&&p.route===$('route').value),null,2):''}async function refresh(){const requested=generation;try{const response=await fetch(source+'/state',{cache:'no-store'});if(!response.ok)throw Error('state');const next=await response.json();if(requested!==generation)return;state=next;$('observationSource').options[1].disabled=!state.recording_available;$('observationSource').options[2].disabled=!state.trace_available;$('observationSource').options[3].disabled=!state.p01_available;$('observationSource').options[4].disabled=!state.native_available;$('observationSource').value=source;options('role',Object.keys(state.components).sort());options('route',state.topology.routes.map(r=>r.id));if(!$('networks').children.length)for(const n of state.topology.networks){const tr=document.createElement('tr');for(const v of [n.id,n.protocol,n.members.join(', ')]){const td=document.createElement('td');td.textContent=v;tr.append(td)}$('networks').append(tr)}draw()}catch(e){if(requested!==generation)return;$('status').textContent='Observation unavailable';state=null;$('nativeDiagnosticSection').hidden=true;$('nativeDiagnostics').textContent='';stopPlay();$('replay').disabled=true;clearCommunication('Observation unavailable');window.referenceVehicle.clear();$('metrics').textContent='Observation unavailable';$('signals').textContent='Observation unavailable';$('slider').max=0;$('index').textContent='–';$('evidence').textContent='Observation unavailable';for(const id of ['frontL','frontR','rearL','rearR'])$(id).setAttribute('fill','#53677d')}finally{if(requested===generation&&(!state||!['COMPLETED','FAILED','CANCELLED'].includes(state.state)))pollTimer=setTimeout(refresh,['/trace','/p01'].includes(source)?500:100)}}function stopPlay(){clearTimeout(playTimer);playTimer=null;$('replay').textContent='Play captured frames'}function advance(){if(!state||Number($('slider').value)>=state.frames.length-1){stopPlay();return}const i=Number($('slider').value);const snapshot=state,sequence=snapshot.frames[i].sequence,next=snapshot.frames[i+1].sequence;playTimer=setTimeout(()=>{if(!state||state.frames[i]?.sequence!==sequence||state.frames[i+1]?.sequence!==next){stopPlay();return}$('slider').value=i+1;draw();advance()},Math.max(1,Math.min(2147483647,snapshot.frames[i+1].end_ms-snapshot.frames[i].end_ms)))}$('replay').addEventListener('click',()=>{if(playTimer!==null){stopPlay();return}if(!state||!state.frames.length)return;$('follow').checked=false;if(Number($('slider').value)>=state.frames.length-1)$('slider').value=0;$('replay').textContent='Pause';draw();advance()});$('observationSource').addEventListener('change',()=>{generation++;clearTimeout(pollTimer);stopPlay();source=$('observationSource').value;state=null;$('nativeDiagnosticSection').hidden=true;$('nativeDiagnostics').textContent='';window.referenceVehicle.clear();$('status').textContent='Loading selected provider';$('metrics').textContent='No current observation';$('signals').textContent='No current observation';$('evidence').textContent='';$('delivery').textContent='';$('hostTopView').style.display='none';$('role').replaceChildren();$('route').replaceChildren();$('networks').replaceChildren();clearCommunication('Loading selected source');$('slider').value=0;$('follow').checked=true;refresh()});for(const id of ['follow','slider','role','route','commFilter'])$(id).addEventListener('input',()=>{if(id==='slider'){$('follow').checked=false;stopPlay()}if(id==='follow')stopPlay();draw()});refresh();</script></html>'''
PAGE = PAGE.replace("@@INTERACTIVE_VEHICLE@@", VIEW_HTML).replace(
    "@@INTERACTIVE_SCRIPT@@", '<script src="/vendor/three.min.js"></script><script>' + VIEW_SCRIPT + '</script>')


def write_communication_report(path, report):
    """Publish a complete digest-matched report without replacing any existing file."""
    import os
    from tempfile import NamedTemporaryFile

    path = Path(path)
    if (type(report) is not dict or set(report) != {"report", "sha256"}
            or type(report["report"]) is not dict
            or report["report"].get("schema") != "zarc.studio-communication/1"
            or fingerprint(report["report"]) != report["sha256"]):
        raise ValueError("invalid completed communication report")
    # Serialize before publication, and use an exclusive same-directory link
    # rather than replacing an existing destination (including a dangling link).
    payload = json.dumps(report, sort_keys=True, allow_nan=False, indent=2) + "\n"
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                dir=path.parent, prefix=".zarc-report-", suffix=".tmp",
                                delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def validate_studio_arguments(parser, args):
    """Reject inconsistent or ignored source options before executing fixtures."""
    for name, path, pin in (
            ("recording", args.recording, args.recording_sha256),
            ("native-bundle", args.native_bundle, args.native_sha256),
            ("p01-captures", args.p01_captures, args.p01_guest),
            ("lin-ldf", args.lin_ldf, args.lin_ldf_sha256),
            ("can-dbc", args.can_dbc, args.can_dbc_sha256),
            ("can-capture", args.can_capture, args.can_capture_sha256),
            ("flexray-probe", args.flexray_probe, args.flexray_probe_sha256)):
        if bool(path) != bool(pin):
            parser.error(name + " and its companion input must be supplied together")
    if args.can_capture and not args.can_dbc:
        parser.error("CAN capture requires a selected pinned DBC")
    sync = (args.synchronized_capture, args.synchronized_capture_commit,
            args.synchronized_capture_sha256)
    if any(sync) and not all(sync):
        parser.error("synchronized capture requires directory, commit and manifest SHA-256")
    if bool(getattr(args, "view_context", None)) != bool(getattr(args, "view_context_sha256", None)):
        parser.error("--view-context and --view-context-sha256 must be supplied together")
    if getattr(args, "p01_geometry", None) and not args.p01_captures:
        parser.error("--p01-geometry requires --p01-captures")
    if args.trace_geometry and not args.virtual_trace:
        parser.error("--trace-geometry requires --virtual-trace")
    if args.native_geometry and not args.native_bundle:
        parser.error("--native-geometry requires --native-bundle")
    if not args.native_bundle and (args.native_variant != "baseline" or args.native_run != "first"):
        parser.error("native replay selection requires --native-bundle")
    if args.communication_profile in GRAPH_PROFILES and args.in_memory:
        parser.error("virtual graph profile requires selected socket transport")
    if args.communication_report:
        if any((args.recording, args.virtual_trace, args.native_bundle, args.p01_captures, getattr(args, "view_context", None))):
            parser.error("--communication-report runs a new campaign; replay sources require the interactive Studio")
        if args.communication_report.exists() or args.communication_report.is_symlink():
            parser.error("communication report must be a new file")
        if not args.communication_report.parent.is_dir():
            parser.error("communication report parent directory must exist")


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--in-memory", action="store_true", help="Use the functional in-memory transport instead of local datagrams")
    parser.add_argument("--geometry", type=Path, help="Mapped JSON, self-contained glTF or GLB geometry")
    parser.add_argument("--trace-geometry", type=Path, help="Mapped virtual-lab JSON, glTF or GLB geometry")
    parser.add_argument("--recording", type=Path, help="Verified host or retained transport recording to compare/replay")
    parser.add_argument("--recording-sha256", help="Externally supplied host record digest")
    parser.add_argument("--virtual-trace", type=Path, help="Optional retained virtual-lab JSONL trace")
    parser.add_argument("--native-bundle", type=Path, help="Verified native evidence package")
    parser.add_argument("--native-sha256", help="Externally supplied native manifest SHA-256")
    parser.add_argument("--native-variant", choices=("baseline", "revised"), default="baseline")
    parser.add_argument("--native-run", choices=("first", "second"), default="first")
    parser.add_argument("--native-geometry", type=Path, help="Mapped native fixture geometry")
    parser.add_argument("--p01-captures", type=Path, help="P01 five-node plant directory containing grants.jsonl and role UART files")
    parser.add_argument("--p01-guest", type=Path, help="Matching P01 native HPC plant UART log")
    parser.add_argument("--p01-geometry", type=Path, help="Mapped P01 fixture geometry")
    parser.add_argument("--view-context", type=Path, help="Pinned spatial context and supplied expected fields")
    parser.add_argument("--view-context-sha256", help="SHA-256 of exact context file bytes")
    parser.add_argument("--communication-profile", choices=PROFILES, default="host-only")
    parser.add_argument("--signal-database", type=Path, help="Bounded fixture signal display mapping JSON")
    parser.add_argument("--lin-ldf", type=Path)
    parser.add_argument("--lin-ldf-sha256")
    parser.add_argument("--can-dbc", type=Path)
    parser.add_argument("--can-dbc-sha256")
    parser.add_argument("--can-capture", type=Path, help="Pinned recorded CAN JSON to decode with selected DBC")
    parser.add_argument("--can-capture-sha256")
    parser.add_argument("--synchronized-capture", type=Path, help="Existing pinned synchronized replay campaign directory")
    parser.add_argument("--synchronized-capture-commit")
    parser.add_argument("--synchronized-capture-sha256")
    parser.add_argument("--communication-report", type=Path, help="Run once, write new completed communication report, and exit")
    parser.add_argument("--flexray-probe", type=Path)
    parser.add_argument("--flexray-probe-sha256")
    args = parser.parse_args()
    validate_studio_arguments(parser, args)
    from .studio_provider_inputs import ldf_observations, dbc_database, native_flexray, recorded_can_observations
    supplemental = {}
    for key, path, pin in (("ldf", args.lin_ldf, args.lin_ldf_sha256),
                           ("dbc", args.can_dbc, args.can_dbc_sha256),
                           ("flexray", args.flexray_probe, args.flexray_probe_sha256)):
        if path:
            if key == "ldf":
                result = ldf_observations(path, pin)
            elif key == "dbc":
                messages = dbc_database(path, pin)
                result = {"database_sha256": pin, "scope": "SELECTED_DBC_DATABASE",
                          "messages": {str(k): v for k, v in messages.items()}}
            else:
                result = native_flexray(path, pin)
            supplemental[key] = {"record": result, "sha256": fingerprint(result)}
    if args.can_capture:
        dbc = supplemental["dbc"]["record"]
        result = recorded_can_observations(args.can_capture, args.can_capture_sha256,
                                           {int(k): v for k, v in dbc["messages"].items()}, dbc["database_sha256"])
        supplemental["can_capture"] = {"record": result, "sha256": fingerprint(result)}
    sync = (args.synchronized_capture, args.synchronized_capture_commit, args.synchronized_capture_sha256)
    if all(sync):
        from .synchronized_campaign import verify
        result = verify(*sync)
        supplemental["synchronized_capture"] = {"record": result, "sha256": fingerprint(result)}
    view_context = load_context(args.view_context, args.view_context_sha256) if args.view_context else None
    if view_context:
        enabled = {"host"} | ({"recorded"} if args.recording else set()) | ({"trace"} if args.virtual_trace else set()) | ({"p01"} if args.p01_captures else set()) | ({"native"} if args.native_bundle else set())
        if set(view_context["document"]["sources"]) - enabled:
            parser.error("context names a source that is not configured")
    geometry = read_geometry(args.geometry) if args.geometry else None
    signal_database = load_database(args.signal_database) if args.signal_database else None
    recording = StudioRun.from_recording(args.recording, args.recording_sha256, geometry=geometry,
                                         signal_database=signal_database) if args.recording else None
    session = StudioRun(socket_transport=not args.in_memory, geometry=geometry,
                        communication_profile=args.communication_profile,
                        signal_database=signal_database, supplemental=supplemental)
    if args.communication_report:
        session.run()
        report = session.snapshot()["communication"]
        write_communication_report(args.communication_report, report)
        if (report["report"]["provider_campaign"] == "INCOMPLETE"
                or report["report"]["integrated_campaign"]["status"] == "INCOMPLETE"):
            raise SystemExit(1)
        return
    trace_provider = None
    if args.virtual_trace:
        import sys
        lab = require_checkout(__file__) / "simulation/virtual-lab/visualization"
        sys.path.insert(0, str(lab))
        try:
            from vehicle_observations import TraceProvider
        finally:
            sys.path.pop(0)
        trace_geometry = read_geometry(args.trace_geometry, trace_geometry_profiles(("body", "power", "safety"))[0]) if args.trace_geometry else None
        trace_provider = TraceProvider(args.virtual_trace, geometry=trace_geometry)
    p01_provider = None
    if args.p01_captures is not None:
        from .p01_vehicle_view import P01NativeView, p01_geometry
        p01_model = read_geometry(args.p01_geometry, p01_geometry()[0]) if args.p01_geometry else None
        p01_provider = P01NativeView(args.p01_captures, args.p01_guest, geometry=p01_model)
    native_provider = None
    if args.native_bundle:
        from .reference_native_view import NativeRecordingProvider, native_geometry_profiles
        native_geometry = read_geometry(args.native_geometry, native_geometry_profiles()[0]) if args.native_geometry else None
        native_provider = NativeRecordingProvider(args.native_bundle, args.native_sha256, args.native_variant,
                                                   args.native_run, geometry=native_geometry)
    server = make_server(session, args.port, recording=recording,
                         trace_provider=trace_provider, p01_provider=p01_provider, native_provider=native_provider,
                         view_context=view_context)
    def execute():
        try:
            session.run()
        except Exception as error:
            print("Host fixture failed:", type(error).__name__, flush=True)
    worker = Thread(target=execute)
    worker.start()
    print(f"Read-only Studio: http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        worker.join()


if __name__ == "__main__":
    main()
