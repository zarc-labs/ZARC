# SPDX-License-Identifier: Apache-2.0
"""Local, read-only VDC communication console for a bounded synthetic scenario."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.metadata import version

from .communication_session import CommunicationSession, Link, LIMITS

SCHEMA = "zarc.communication-observation/1"
WS_VERSION = "16.0"


def observations():
    """Fresh independent fixture per subscriber; no native or external target."""
    session = CommunicationSession(tuple(Link(p, p, ("sensor", "body"), 2, 2)
                                         for p in LIMITS))
    session.start()
    def record(label, delivered=()):
        return {"schema": SCHEMA, "source": "SYNTHETIC_FIXTURE", "phase": label,
                "delivered": list(delivered), "snapshot": session.observe()}
    yield record("configured")
    for p in LIMITS:
        session.send(p, "sensor", "body", b"\x01")
    yield record("normal", session.step())
    session.send("canfd", "sensor", "body", b"\x02")
    session.set_link("canfd", False)
    session.send("lin", "sensor", "body", b"\x03")
    yield record("link-loss", session.step())
    session.set_link("canfd", True)
    session.send("canfd", "sensor", "body", b"\x04")
    yield record("recovery", session.step())
    session.send("ethernet", "sensor", "body", b"\x05")
    yield record("expiry", session.step(3))
    session.stop()
    yield record("stopped")


def encoded(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


HTML = '''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ZARC VDC Communication</title><style>
body{font:16px system-ui;margin:2rem auto;max-width:70rem;padding:0 1rem;color:#17233b}
button,select{font:inherit;padding:.45rem;margin:.2rem}table{border-collapse:collapse;width:100%}
th,td{border-bottom:1px solid #ccd3de;text-align:left;padding:.6rem}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef2f6;padding:1rem}
</style><h1>VDC Communication</h1><p>Synthetic logical-time fixture. Native execution, independent automotive peers and acceptance: NOT RUN.</p>
<button id="run">Run virtual fixture</button> <label>Protocol <select id="filter"><option value="">All</option><option>can</option><option>canfd</option><option>lin</option><option>ethernet</option></select></label>
<label>Recorded phase <select id="phase" disabled></select></label><p id="status" role="status">Ready</p>
<table><thead><tr><th>Protocol</th><th>Link</th><th>Epoch</th><th>Pending</th><th>Delivered</th><th>Expired</th><th>Invalidated</th></tr></thead><tbody id="rows"></tbody></table><h2>Delivered observations</h2><pre id="events">[]</pre>
<script>
const by=id=>document.getElementById(id);let stream,records=[];
function render(){const r=records[Number(by('phase').value)];if(!r)return;
 const filter=by('filter').value;by('rows').replaceChildren();
 for(const [key,v] of Object.entries(r.snapshot.links)){if(filter&&filter!==key)continue;
 const tr=document.createElement('tr');for(const x of [key,v.up?'UP':'DOWN',v.epoch,v.pending,v.delivered,v.expired,v.invalidated]){const td=document.createElement('td');td.textContent=x;tr.append(td)}by('rows').append(tr)}
 by('events').textContent=JSON.stringify(r.delivered.filter(e=>!filter||e.link===filter),null,2);
}
by('filter').onchange=render;by('phase').onchange=render;
by('run').onclick=()=>{if(stream)stream.close();records=[];by('phase').replaceChildren();by('phase').disabled=true;by('rows').replaceChildren();by('events').textContent='[]';by('status').textContent='Running';by('run').disabled=true;
 stream=new EventSource('/events');stream.onmessage=e=>{const r=JSON.parse(e.data);records.push(r);const o=document.createElement('option');o.value=records.length-1;o.textContent=r.phase+' / tick '+r.snapshot.tick;by('phase').append(o);by('phase').value=o.value;by('phase').disabled=false;render()};
 stream.addEventListener('done',()=>{stream.close();by('status').textContent='Fixture complete — logical model only';by('run').disabled=false});
 stream.onerror=()=>{stream.close();by('status').textContent='Stream interrupted';by('run').disabled=false};};
</script></html>'''


class ConsoleHandler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(3)

    def do_GET(self):
        if self.headers.get_all("Host") != [f"127.0.0.1:{self.server.server_port}"]:
            self.send_error(400)
            return
        if self.path == "/":
            body = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                for index, record in enumerate(observations()):
                    self.wfile.write(f"id: {index}\ndata: {encoded(record)}\n\n".encode("utf-8"))
                    self.wfile.flush()
                self.wfile.write(b"event: done\ndata: {}\n\n")
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                return
        else:
            self.send_error(404)

    def log_message(self, *args):
        pass


def http_server(port=0):
    return HTTPServer(("127.0.0.1", port), ConsoleHandler)


def websocket_server(port=0):
    """Optional exact-version upstream WebSocket server; finite observation stream."""
    if version("websockets") != WS_VERSION:
        raise RuntimeError(f"requires websockets=={WS_VERSION}")
    from websockets.sync.server import serve

    def handler(connection):
        if connection.request.path != "/events":
            connection.close(1008, "unsupported path")
            return
        for record in observations():
            connection.send(encoded(record))
        connection.close(1000, "fixture complete")

    # No browser origin is accepted: the optional peer is a local non-browser client.
    return serve(handler, "127.0.0.1", port, origins=[None], open_timeout=3,
                 close_timeout=2, max_size=1024, max_queue=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--websocket", action="store_true")
    args = parser.parse_args()
    server = websocket_server(args.port) if args.websocket else http_server(args.port)
    with server:
        port = server.socket.getsockname()[1]
        print(f"{'ws' if args.websocket else 'http'}://127.0.0.1:{port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
