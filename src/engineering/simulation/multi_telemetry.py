"""Read-only, bounded four-ECU capture stream and laboratory visualization."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations
import argparse
import json
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from .provider import ROLES, VARIANTS, capture_mode, parse_capture, read_capture

def stream(capture: Path, variant: str, live: bool, idle_timeout=45):
    modes = {role: capture_mode(capture / f"{role}.uart", live) for role in ROLES}
    return _stream(capture, variant, live, idle_timeout, modes)


def _stream(capture, variant, live, idle_timeout, modes):
    if variant not in VARIANTS: raise ValueError("unknown scenario variant")
    if capture.is_symlink(): raise ValueError("invalid capture directory")
    if idle_timeout <= 0:
        raise ValueError("idle timeout must be positive")
    # FileBackend writes concurrently. Buffer each role until a complete,
    # stable, independently validated capture is available.
    pending = set(ROLES)
    previous = {}
    failures = {}
    complete = {}
    deadline = time.monotonic() + idle_timeout
    while pending:
        for role in ROLES:
            if role not in pending:
                continue
            path = capture / f"{role}.uart"
            if path.is_symlink():
                raise ValueError(f"{role}: invalid UART file")
            try:
                raw = read_capture(path)
                if not raw.endswith(b"\n"):
                    raise ValueError("incomplete UART line")
                if any(len(line) > 4096 for line in raw.splitlines()):
                    raise ValueError("oversized UART line")
                parsed = parse_capture(raw, role, variant)
            except (ValueError, OSError) as exc:
                failures[role] = str(exc)
                previous.pop(role, None)
                if not live:
                    raise ValueError(f"{role}: {exc}") from exc
                continue
            if live and previous.get(role) != raw:
                previous[role] = raw
                failures[role] = "waiting for stable complete capture"
                continue
            complete[role] = raw
            pending.remove(role)
            failures.pop(role, None)
            for lifecycle, observation in (
                [("READY", None)]
                + ([("REJECTED_MALFORMED_FIXTURE", None)] if role == "gateway" else [])
                + [(None, event) for event in parsed["events"]]
                + [("DONE", None)]
            ):
                yield {"schema": "zarc.multi-ecu-observation/1", "role": role,
                       "lifecycle": lifecycle, "observation": observation, "variant": variant,
                       "environment": "SIL", "quality": "UNVERIFIED_OBSERVATION",
                       "mode": modes[role], "source_authentication": "NOT ASSERTED",
                       "clock_domain": f"{role}.device-uptime",
                       "host_observed_utc": datetime.now(timezone.utc).isoformat(),
                       "acceptance": "NOT RUN", "reverse_authority": False}
        if pending:
            if not live or time.monotonic() >= deadline:
                details = "; ".join(f"{role}: {failures.get(role, 'capture unavailable')}" for role in ROLES if role in pending)
                raise ValueError(f"capture incomplete or invalid: {details}")
            time.sleep(.025)
    # Reject trailing or rewritten data rather than accepting a stale snapshot.
    for role, raw in complete.items():
        final = read_capture(capture / f"{role}.uart")
        if final != raw:
            raise ValueError(f"{role}: capture changed after validation")
        parse_capture(final, role, variant)

TOPOLOGY_RECONCILIATION_SCHEMA = "zarc.multi-ecu-topology-reconciliation/1"
MAX_TOPOLOGY_IDENTITIES = 64
MAX_IDENTITY_LENGTH = 128


def reconcile_topology(intended, rows):
    """Reconcile observed node identities against the intended topology.

    ``intended`` is the caller-supplied set of intended node identities (for
    example the reference topology node identities or the provider ROLES) as
    a list or tuple; ``rows`` is a materialized list/tuple of
    zarc.multi-ecu-observation/1 records. The report names missing and
    unexpected identities and classifies every intended identity from the
    rows actually observed. This SIL fixture evidences only SIMULATED
    (software-in-the-loop, unverified) and UNAVAILABLE identities: it
    produces no measured physical observation and rejects stale captures by
    failing the stream rather than yielding them, so those two classes are
    declared and reported as not produced. Producer identity is not
    authenticated and acceptance is not run here.
    """
    if (type(intended) not in (list, tuple)
            or not 1 <= len(intended) <= MAX_TOPOLOGY_IDENTITIES
            or any(type(role) is not str or not 0 < len(role) <= MAX_IDENTITY_LENGTH
                   for role in intended)
            or len(set(intended)) != len(intended)):
        raise ValueError("invalid intended topology")
    if type(rows) not in (list, tuple):
        raise ValueError("invalid observation rows")
    observed, environments = set(), set()
    for row in rows:
        if (type(row) is not dict or type(row.get("role")) is not str
                or not 0 < len(row["role"]) <= MAX_IDENTITY_LENGTH):
            raise ValueError("invalid observation row")
        observed.add(row["role"])
        if type(row.get("environment")) is str and row["environment"]:
            environments.add(row["environment"])
    intended_set = set(intended)
    missing = sorted(intended_set - observed)
    return {
        "schema": TOPOLOGY_RECONCILIATION_SCHEMA,
        "intended_identities": sorted(intended_set),
        "observed_identities": sorted(observed),
        "missing_identities": missing,
        "unexpected_identities": sorted(observed - intended_set),
        "identity_states": {role: ("SIMULATED" if role in observed else "UNAVAILABLE")
                            for role in sorted(intended_set)},
        "simulated_identities": sorted(intended_set & observed),
        "unavailable_identities": missing,
        "measured_observations": "NOT PRODUCED",
        "stale_observations": "NOT PRODUCED",
        "observation_environments": sorted(environments),
        "producer_authentication": "NOT ASSERTED",
        "acceptance": "NOT RUN",
    }

PAGE=r"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZARC multi-ECU laboratory</title><style>
:root{color-scheme:dark}body{margin:0;background:#101926;color:#e3eef8;font:15px system-ui}
main{max-width:1100px;margin:auto;padding:24px}header{border-bottom:1px solid #405065;padding-bottom:15px}
h1{font-size:clamp(23px,3vw,34px);margin:0}p{line-height:1.55}.meta{color:#aac2dd}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}
.node{background:#1b2c40;border:1px solid #405870;padding:14px;border-radius:12px;min-height:130px}
.node strong{display:block;font-size:17px}.node output{display:block;white-space:pre-wrap;overflow-wrap:anywhere;font:13px monospace;margin-top:12px}
.bus{border-top:3px solid #52bdc2;text-align:center;padding:8px;color:#90dee4;margin:16px 0}
.scene{height:310px;display:grid;place-items:center;perspective:700px}
.car{width:205px;height:300px;position:relative;transform:rotateX(58deg) rotateZ(-27deg);transform-style:preserve-3d;background:#394f69;border:5px solid #6b819d;border-radius:52px 52px 36px 36px;box-shadow:0 12px 0 #233247}
.roof{position:absolute;inset:82px 36px;background:#102840;border-radius:22px;transform:translateZ(38px)}
.wheel{position:absolute;width:37px;height:60px;background:#090e18;border-radius:8px}
.w1{left:-20px;top:48px}.w2{right:-20px;top:48px}.w3{left:-20px;bottom:48px}.w4{right:-20px;bottom:48px}
.lamp{position:absolute;top:8px;width:62px;height:22px;border-radius:9px;background:#283c37}
.l1{left:10px}.l2{right:10px}.on{background:#a2ffb5;box-shadow:0 0 25px #55f798}
#bar{height:12px;background:#365069;border-radius:6px;overflow:hidden}#fill{height:100%;width:0;background:#76d6c6}
</style><main><header><h1>ZARC multi-ECU engineering bench</h1>
<p class="meta">Native SIL observations · independent device clock domains · acceptance NOT RUN · no command authority · producer identity not authenticated</p>
<p id="status">Connecting to local capture…</p></header>
<p>Illustrative vehicle visualization of the body's <strong>commanded</strong> lamp and PWM state, not measured physical vehicle state.</p>
<div class="scene"><div class="car"><div class="roof"></div><div class="wheel w1"></div><div class="wheel w2"></div><div class="wheel w3"></div><div class="wheel w4"></div><div class="lamp l1"></div><div class="lamp l2"></div></div></div>
<p id="command">No observed body command</p><div id="bar"><div id="fill"></div></div>
<div class="bus">Isolated native CAN FD fixture · host display order is not synchronized device time</div>
<div class="grid">
<div class="node"><strong>Sensor ECU</strong><output id="sensor">Unavailable</output></div>
<div class="node"><strong>Gateway ECU</strong><output id="gateway">Unavailable</output></div>
<div class="node"><strong>Body ECU</strong><output id="body">Unavailable</output></div>
<div class="node"><strong>Observer ECU</strong><output id="observer">Unavailable</output></div>
</div></main><script>
const nodes=new Map(),roles=['sensor','gateway','body','observer'];
const status=document.getElementById('status'),source=new EventSource('/events');
function render(role,d){
  const n=nodes.get(role)||{lifecycle:'UNAVAILABLE'};
  if(d.lifecycle)n.lifecycle=d.lifecycle;
  if(d.observation)n.observation=d.observation;
  nodes.set(role,n);
  const e=n.observation;
  document.getElementById(role).textContent=n.lifecycle+(e?'\nsequence '+e.sequence+'\nlocal uptime '+e.device_uptime_ms+' ms\nbutton '+e.button+'\nPWM command '+e.duty+'%':'')+'\n'+d.mode+' | '+d.quality;
  if(role==='body'&&e){
    document.querySelectorAll('.lamp').forEach(l=>l.classList.toggle('on',e.button));
    document.getElementById('fill').style.width=e.duty+'%';
    document.getElementById('command').textContent='Body commanded lamp '+(e.button?'on':'off')+' | PWM '+e.duty+'%';
  }
}
function finish(message){
 source.close();status.textContent=message;
 roles.forEach(role=>{if(nodes.has(role))document.getElementById(role).textContent+='\nHistorical; live state unavailable';});
 document.querySelectorAll('.lamp').forEach(l=>l.classList.remove('on'));
 document.getElementById('fill').style.width='0%';
 document.getElementById('command').textContent='Last recorded values are historical; live state unavailable';
}
source.onmessage=event=>{const d=JSON.parse(event.data);if(roles.includes(d.role)){status.textContent='Latest row: '+d.mode+' | '+d.variant+' | '+d.quality;render(d.role,d);}};
source.addEventListener('done',()=>finish('Capture complete; displayed records are historical'));
source.addEventListener('invalid',event=>finish('Invalid capture: '+JSON.parse(event.data).reason));
source.onerror=()=>finish('Disconnected; values are stale');
</script></html>"""

def handler(capture,variant,live):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)

        def do_GET(self):
            if self.headers.get_all('Host') != [f'127.0.0.1:{self.server.server_port}']:
                self.send_error(400)
            elif self.path=="/":
                self.send_response(200);self.send_header("Content-Type","text/html; charset=utf-8")
                self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
                self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
                self.end_headers();self.wfile.write(PAGE.encode())
            elif self.path=="/events":
                rows = stream(capture, variant, live)
                self.send_response(200);self.send_header("Content-Type","text/event-stream")
                self.send_header("Cache-Control","no-store");self.end_headers()
                try:
                    for row in rows:
                        self.wfile.write(("data: "+json.dumps(row,separators=(",",":"))+"\n\n").encode())
                        self.wfile.flush()
                    self.wfile.write(b"event: done\ndata: {}\n\n")
                except (BrokenPipeError, ConnectionResetError) as exc:
                    self.log_error("capture client disconnected: %s", exc)
                except (ValueError, OSError) as exc:
                    self.log_error("capture failed: %s", exc)
                    payload = json.dumps({"reason": str(exc)}, separators=(",", ":"))
                    try:
                        self.wfile.write(("event: invalid\ndata: " + payload + "\n\n").encode())
                        self.wfile.flush()
                    except OSError:
                        self.log_error("could not deliver capture failure")
                    return
            else:self.send_error(404)
    return Handler

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("capture",type=Path)
    p.add_argument("variant",choices=VARIANTS);p.add_argument("--live",action="store_true")
    p.add_argument("--port",type=int,default=8767);a=p.parse_args()
    with HTTPServer(("127.0.0.1",a.port),handler(a.capture,a.variant,a.live)) as server:server.serve_forever()
if __name__=="__main__":main()
