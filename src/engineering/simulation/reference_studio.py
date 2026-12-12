"""Read-only local Studio for the fixed, compiled whole-vehicle fixture."""
# SPDX-License-Identifier: MIT
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Lock, Thread

from .reference_host_campaign import run_host_campaign
from .reference_topology import fingerprint
from .reference_vehicle_demo import build_demo
from .reference_live_scene import project_scene
from .reference_socket_campaign import run_socket_campaign, verify_delivery
from .studio_communication import build_report, PROFILES


class StudioRun:
    def __init__(self, *, socket_transport=False, communication_profile="host-only"):
        if type(socket_transport) is not bool:
            raise ValueError("socket_transport must be boolean")
        if communication_profile not in PROFILES:
            raise ValueError("unsupported communication profile")
        self._communication_profile = communication_profile
        self._communication = None
        self._socket_transport = socket_transport
        self._transport_evidence = None
        self._delivery = None
        topology, _, campaign, _, _ = build_demo()
        self._lock = Lock()
        self._topology = deepcopy(topology)
        self._components = deepcopy(campaign["graph"]["components"])
        self._steps = campaign["graph"]["steps"]
        self._frames = []
        self._state = "READY"
        self._evidence = None

    def snapshot(self):
        with self._lock:
            record = {"schema": "zarc.reference-studio/1", "state": self._state,
                      "topology": self._topology, "components": self._components,
                      "topology_basis": "HOST_RUN_DIGEST_MATCHED" if self._state == "COMPLETED" else "REFERENCE_ALLOCATION",
                      "steps": self._steps, "frames": self._frames,
                      "evidence_sha256": self._evidence,
                      "transport_mode": "AF_UNIX_LOCAL_DATAGRAM_SOCKETPAIR" if self._socket_transport else "IN_MEMORY",
                      "transport_evidence_sha256": self._transport_evidence,
                      "delivery": self._delivery,
                      "communication_profile": self._communication_profile,
                      "communication": self._communication,
                      "quality": "MATCHED_HOST_FIXTURE" if self._state == "COMPLETED" else "PROVISIONAL_HOST_FIXTURE",
                      "target_execution": "NOT RUN", "wire_execution": "NOT RUN",
                      "reverse_authority": False, "acceptance": "NOT RUN", "conformance": "C0"}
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
            transcript = None
            if self._socket_transport:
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
                communication = build_report(host_topology, self._components, self._frames,
                                             transcript, transport_evidence,
                                             self._communication_profile)
                self._communication = communication
                self._topology = host_topology
                self._evidence = result["record_sha256"]
                self._delivery = delivery
                self._transport_evidence = transport_evidence
                self._state = "COMPLETED"
            return result
        except BaseException:
            with self._lock:
                self._state = "FAILED"
                self._communication = None
                self._evidence = None
                self._delivery = None
                self._transport_evidence = None
            raise


def make_server(session, port=0):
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
            if self.path == "/":
                raw, kind = PAGE.encode(), "text/html; charset=utf-8"
            elif self.path == "/state":
                raw = json.dumps(session.snapshot(), sort_keys=True, allow_nan=False).encode()
                kind = "application/json; charset=utf-8"
            elif self.path == "/communication":
                report = session.snapshot()["communication"]
                if report is None:
                    self.send_error(409)
                    return
                raw = json.dumps(report, sort_keys=True, allow_nan=False).encode()
                kind = "application/json; charset=utf-8"
            elif self.path.startswith("/scene/"):
                index = self.path[len("/scene/"):]
                frames = session.snapshot()["frames"]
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
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            self.send_error(405)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


PAGE = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ZARC Reference Studio</title>
<style>body{margin:0;background:#101a28;color:#e5eff9;font:15px system-ui}main{max-width:1100px;margin:auto;padding:24px}h1{font-size:30px}h2{font-size:19px}section{border:1px solid #53677d;border-radius:10px;padding:16px;margin:12px 0;background:#18283b}label{display:block;margin:10px 0}input{width:100%;accent-color:#6edecb}select{font:inherit;padding:5px}pre{white-space:pre-wrap;overflow-wrap:anywhere}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:7px;border-bottom:1px solid #53677d}svg{width:100%;max-height:250px}small{color:#bed0e3}</style>
<main><h1>ZARC Reference Studio</h1><p>Live observation of the isolated host C fixture. Logical quantities only. No target firmware, wire traffic or control authority.</p><section><strong id="status">Connecting</strong><p id="evidence"></p><pre id="delivery">Local transport evidence not yet verified</pre><label><input id="follow" type="checkbox" checked style="width:auto"> Follow newest completed frame</label><label>Frame <span id="index">–</span><input id="slider" type="range" min="0" max="0" value="0"></label></section>
<section><h2>Vehicle observations</h2><svg viewBox="0 0 360 200" aria-label="Illustrative vehicle"><rect x="110" y="8" width="140" height="184" rx="33" fill="#31516b" stroke="#bed0e3"/><rect x="135" y="58" width="90" height="75" rx="12" fill="#101a28"/><rect id="frontL" x="121" y="17" width="32" height="12" rx="3" fill="#53677d"/><rect id="frontR" x="207" y="17" width="32" height="12" rx="3" fill="#53677d"/><rect id="rearL" x="121" y="171" width="32" height="12" rx="3" fill="#53677d"/><rect id="rearR" x="207" y="171" width="32" height="12" rx="3" fill="#53677d"/><text x="180" y="97" text-anchor="middle" fill="#e5eff9">FIXTURE</text></svg><pre id="metrics">No observations yet</pre></section>
<section><h2>Live 3D projection</h2><p>Illustrative geometry from the selected completed frame; provisional until final comparison.</p><img id="scene3d" alt="3D vehicle projection" style="width:100%;height:auto" hidden></section><section><h2>ECU inspector</h2><label>Role <select id="role"></select></label><pre id="signals"></pre></section><section><h2>Declared network domains</h2><table><thead><tr><th>Network</th><th>Protocol label</th><th>Members</th></tr></thead><tbody id="networks"></tbody></table><h2>Declared routes</h2><label>Route <select id="route"></select></label><pre id="routeDetail"></pre><small>These allocations are not observed bus traffic.</small></section><section><h2>Communication monitor</h2><p id="commStatus">Awaiting completed evidence</p><p><a href="/communication" style="color:#bed0e3">Completed JSON evidence</a></p><table><thead><tr><th>Logical ms</th><th>Source</th><th>Destination</th><th>Signal / value</th><th>Declared protocol</th><th>Verification</th></tr></thead><tbody id="commRows"></tbody></table><h3>Provider assessment and separate functional observations</h3><pre id="commProviders"></pre></section></main>
<script>"use strict";const $=id=>document.getElementById(id);let state=null;function options(id,values){const e=$(id);if(e.options.length)return;for(const value of values){const o=document.createElement('option');o.value=value;o.textContent=value;e.append(o)}}function draw(){if(!state)return;const frames=state.frames;const last=frames.length-1;$('slider').max=Math.max(0,last);if($('follow').checked)$('slider').value=Math.max(0,last);const f=frames[Number($('slider').value)];$('index').textContent=f?(f.sequence+1)+'/'+state.steps+' · '+f.end_ms+' logical ms':'–';$('status').textContent=state.state+' · '+state.quality+' · '+frames.length+'/'+state.steps+' frames';$('evidence').textContent=state.evidence_sha256?'Matched evidence SHA-256: '+state.evidence_sha256:'Final comparison not yet verified';$('delivery').textContent=JSON.stringify({transport:state.transport_mode,delivery:state.delivery,evidence:state.transport_evidence_sha256},null,2);if(f){const img=$('scene3d');const url='/scene/'+f.sequence;if(img.getAttribute('src')!==url){img.src=url}img.hidden=false;const o=f.outputs.observer;$('metrics').textContent=JSON.stringify(o,null,2);for(const id of ['frontL','frontR'])$(id).setAttribute('fill',o.lamp?'#f8f2c5':'#53677d');for(const id of ['rearL','rearR'])$(id).setAttribute('fill',o.brake_lamp?'#f07171':'#53677d');const r=$('role').value;$('signals').textContent=JSON.stringify({input:f.inputs[r],output:f.outputs[r],units:state.components[r]},null,2)}const c=state.communication;$('commRows').replaceChildren();$('commStatus').textContent=c?'Completed projection | '+c.report.profile+' | no automotive wire verification':'Awaiting completed evidence';$('commProviders').textContent=c?JSON.stringify({providers:c.report.providers,functional_reference:c.report.functional_reference},null,2):'';if(c&&f)for(const e of c.report.observations.filter(e=>e.sequence===f.sequence)){const tr=document.createElement('tr');for(const v of [e.logical_ms,e.source,e.destination,e.signal+' = '+e.value,e.declared_protocol,e.verification]){const td=document.createElement('td');td.textContent=v;tr.append(td)}$('commRows').append(tr)}const route=state.topology.routes.find(r=>r.id===$('route').value);$('routeDetail').textContent=JSON.stringify(route,null,2)}async function refresh(){try{const response=await fetch('/state',{cache:'no-store'});if(!response.ok)throw Error('state');state=await response.json();options('role',Object.keys(state.components).sort());options('route',state.topology.routes.map(r=>r.id));if(!$('networks').children.length)for(const n of state.topology.networks){const tr=document.createElement('tr');for(const v of [n.id,n.protocol,n.members.join(', ')]){const td=document.createElement('td');td.textContent=v;tr.append(td)}$('networks').append(tr)}draw()}catch(e){$('status').textContent='Observation unavailable'}finally{if(!state||!['COMPLETED','FAILED'].includes(state.state))setTimeout(refresh,100)}}for(const id of ['follow','slider','role','route'])$(id).addEventListener('input',()=>{if(id==='slider')$('follow').checked=false;draw()});refresh();</script></html>'''


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--in-memory", action="store_true", help="Use the functional in-memory transport instead of local datagrams")
    parser.add_argument("--communication-profile", choices=PROFILES, default="host-only",
                        help="Optionally include a separate functional communication scenario")
    args = parser.parse_args()
    session = StudioRun(socket_transport=not args.in_memory,
                        communication_profile=args.communication_profile)
    server = make_server(session, args.port)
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
