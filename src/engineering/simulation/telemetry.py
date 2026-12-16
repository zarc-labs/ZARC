"""Local outbound-only live UART tail or replay service for the bench twin."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from .provider import MAX_CAPTURE, VARIANTS, capture_mode, parse_capture, parse_event, read_capture
from .vss import VSS_5_MAPPING, project_signal

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZARC bench twin</title><style>
body{margin:0;background:#111b2c;color:#eaf2ff;font:16px system-ui}
main{max-width:900px;margin:auto;padding:28px}
.scene{height:310px;display:grid;place-items:center;perspective:700px}
.car{width:205px;height:300px;position:relative;transform:rotateX(58deg) rotateZ(-27deg);
transform-style:preserve-3d;background:#394f69;border:5px solid #6b819d;border-radius:52px 52px 36px 36px;box-shadow:0 12px 0 #233247}
.roof{position:absolute;inset:82px 36px;background:#102840;border-radius:22px;transform:translateZ(38px)}
.wheel{position:absolute;width:37px;height:60px;background:#090e18;border-radius:8px}
.w1{left:-20px;top:48px}.w2{right:-20px;top:48px}.w3{left:-20px;bottom:48px}.w4{right:-20px;bottom:48px}
.lamp{position:absolute;top:8px;width:62px;height:22px;border-radius:9px;background:#283c37}
.l1{left:10px}.l2{right:10px}.on{background:#a2ffb5;box-shadow:0 0 25px #55f798}
#bar{height:12px;background:#365069;border-radius:6px;overflow:hidden}#fill{height:100%;width:0;background:#76d6c6}
pre{white-space:pre-wrap;overflow-wrap:anywhere}#status{color:#b4d5ff}
</style><main><h1>ZARC virtual lighting bench</h1>
<p>Illustrative vehicle visualization of native bench telemetry. SIL; acceptance NOT RUN.
Read-only local service. Commanded PWM, not physical measurement.
A followed file does not authenticate its producer.</p>
<p id="status">Connecting to telemetry…</p>
<div class="scene"><div class="car"><div class="roof"></div><div class="wheel w1"></div>
<div class="wheel w2"></div><div class="wheel w3"></div><div class="wheel w4"></div>
<div class="lamp l1"></div><div class="lamp l2"></div></div></div>
<div id="bar"><div id="fill"></div></div><pre id="details"></pre></main>
<script>
const status=document.getElementById('status'),stream=new EventSource('/events');
stream.onmessage=e=>{const d=JSON.parse(e.data);status.textContent=d.mode+' | '+d.quality;
document.querySelectorAll('.lamp').forEach(l=>l.classList.toggle('on',d.button));
document.getElementById('fill').style.width=d.duty+'%';
document.getElementById('details').textContent=JSON.stringify(d,null,2);};
function finish(message){
 stream.close();status.textContent=message;
 document.querySelectorAll('.lamp').forEach(l=>l.classList.remove('on'));
 document.getElementById('fill').style.width='0%';
 document.getElementById('details').textContent='Live state unavailable; no physical state inferred.';
}
stream.addEventListener('done',()=>finish('Capture complete; live state unavailable'));
stream.addEventListener('invalid',()=>finish('Capture invalid or unavailable'));
stream.onerror=()=>finish('Telemetry disconnected; live state unavailable');
</script></html>"""


def events(path: Path, follow: bool, idle_timeout: float = 30, *, variant: str = "baseline"):
    """Snapshot capture provenance when subscribing, before the first byte is read."""
    return _events(path, follow, idle_timeout, variant, capture_mode(path, follow))


def _events(path, follow, idle_timeout, variant, mode):
    """Emit complete lines only, in sequence; no commands or unbounded buffering."""
    if variant not in VARIANTS:
        raise ValueError("unknown scenario variant")
    deadline = time.monotonic() + idle_timeout
    while not path.exists():
        if not follow or time.monotonic() >= deadline:
            raise ValueError("capture unavailable")
        time.sleep(.05)
    if path.is_symlink() or not path.is_file():
        raise ValueError("invalid capture path")
    seq, tick, count = 0, -1, 0
    ready = False
    observed = []
    with path.open("rb") as handle:
        while True:
            pos = handle.tell()
            line = handle.readline(4097)
            if len(line) > 4096:
                raise ValueError("oversized UART line")
            if not line.endswith(b"\n"):
                handle.seek(pos)
                if not follow or time.monotonic() >= deadline:
                    raise ValueError("capture incomplete")
                time.sleep(.05)
                continue
            count += len(line)
            if count > MAX_CAPTURE:
                raise ValueError("capture limit exceeded")
            deadline = time.monotonic() + idle_timeout
            value = line.decode("utf-8").strip()
            if value == "ZARC-VEH READY body" and not ready and seq == 0:
                ready = True
                continue
            if value == "ZARC-VEH DONE body":
                if seq != 3 or not ready:
                    raise ValueError("capture incomplete")
                if parse_capture(read_capture(path), "body", variant)["events"] != observed:
                    raise ValueError("capture changed during streaming")
                return
            if not value.startswith("ZARC-VEH "):
                continue
            e = parse_event(value,"body")
            if not ready or e["sequence"] != seq or e["device_uptime_ms"] <= tick:
                raise ValueError("event order mismatch")
            expected_button = seq == 1
            expected_duty = VARIANTS[variant] if expected_button else 0
            if e["button"] != expected_button or e["duty"] != expected_duty:
                raise ValueError("native observation differs from expected result")
            observed.append(e)
            seq, tick = seq + 1, e["device_uptime_ms"]
            yield {**e, "environment":"SIL", "quality":"UNVERIFIED_OBSERVATION",
                   "mode":mode, "source_authentication":"NOT ASSERTED",
                   "source":"native USART3", "host_observed_utc":datetime.now(timezone.utc).isoformat(),
                   "acceptance":"NOT RUN", "mapping":"zarc.bench/1", "vss_projection":project_signal(
                       e, (VSS_5_MAPPING,), VSS_5_MAPPING.stable_id,
                       catalog_version=VSS_5_MAPPING.catalog_version,
                       mapping_version=VSS_5_MAPPING.mapping_version)}


def handler(path: Path, follow: bool, variant: str = "baseline"):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)

        def do_GET(self):
            if self.headers.get_all('Host') != [f'127.0.0.1:{self.server.server_port}']:
                self.send_error(400)
            elif self.path == "/":
                self.send_response(200)
                self.send_header("Content-Type","text/html; charset=utf-8")
                self.send_header("Cache-Control","no-store")
                self.send_header("X-Content-Type-Options","nosniff")
                self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
                self.end_headers()
                self.wfile.write(PAGE.encode())
            elif self.path == "/events":
                rows = events(path, follow, variant=variant)
                self.send_response(200)
                self.send_header("Content-Type","text/event-stream")
                self.send_header("Cache-Control","no-store")
                self.end_headers()
                try:
                    for e in rows:
                        self.wfile.write(("data: "+json.dumps(e,separators=(",",":"))+"\n\n").encode())
                        self.wfile.flush()
                    self.wfile.write(b"event: done\ndata: {}\n\n")
                except (ValueError,OSError):
                    try: self.wfile.write(b"event: invalid\ndata: {}\n\n")
                    except OSError: pass
            else:
                self.send_error(404)
    return Handler


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture",type=Path)
    parser.add_argument("--live",action="store_true",help="tail an active native UART file")
    parser.add_argument("--variant",choices=VARIANTS,default="baseline")
    parser.add_argument("--port",type=int,default=8766)
    args=parser.parse_args()
    # Deliberately never expose the service on an external interface.
    with HTTPServer(("127.0.0.1",args.port),handler(args.capture,args.live,args.variant)) as server:
        server.serve_forever()

if __name__ == "__main__":
    main()
