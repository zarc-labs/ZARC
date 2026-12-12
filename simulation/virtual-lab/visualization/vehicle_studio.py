# SPDX-License-Identifier: MIT
"""Read-only loopback observer for native-role and model-level vehicle traces."""
import argparse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path

from vehicle_live_view import LiveView, signals, LINKS, WINDOWS, LIGHTS

ROLES=("body","power","safety")
MAX_TRACE=32*1024*1024
ROOT=Path(__file__).resolve().parents[3]
# Served from the single vendored copy; the viewer never fetches from a network.
VENDOR={"three.min.js":"text/javascript; charset=utf-8",
        "three-license.txt":"text/plain; charset=utf-8"}
POLICY="default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


def snapshot(trace):
    empty={"scope":"NATIVE_ROLE_AND_REFERENCE_MODEL_OBSERVATIONS",
           "capture":"MISSING","last_grant":None,"native_roles":{},
           "model":None,"full_virtual_acceptance":"BLOCKED"}
    try:
        if not trace.is_file():
            return empty
        if not 0<trace.stat().st_size<=MAX_TRACE:
            return dict(empty,capture="INVALID_SIZE")
        with trace.open("rb") as stream:
            raw=stream.read(MAX_TRACE+1)
        if len(raw)>MAX_TRACE:
            return dict(empty,capture="INVALID_SIZE")
        complete=raw.split(b"\n")[:-1]
        if not complete:
            return dict(empty,capture="WAITING")
        row=json.loads(complete[-1])
        return snapshot_row(row)
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):
        return dict(empty,capture="INVALID_RECORD")


def snapshot_row(row):
    """Use the same validated observation boundary for live and replay."""
    empty={"scope":"NATIVE_ROLE_AND_REFERENCE_MODEL_OBSERVATIONS"}
    grant=row["grant"]
    if type(grant) is not int or grant<1:
        raise ValueError("invalid grant")
    native,metrics=row["native_status"],row["native_metrics"]
    if set(native)!=set(ROLES) or set(metrics)!=set(ROLES):
        raise ValueError("incomplete native role inventory")
    roles={}
    for role in ROLES:
        status,resource=native[role],metrics[role]
        if (type(status) is not list or len(status)!=6 or status[0]!=role
                or status[1]!=grant or status[2] not in (0,1,2)
                or resource["role"]!=role or resource["sequence"]!=grant
                or any(type(status[i]) is not int or status[i] not in (0,1) for i in (3,4,5))):
            raise ValueError("inconsistent native observation")
        for key in ("uptime_ms","elapsed_cycles","stack_free_bytes"):
            if type(resource[key]) is not int or resource[key]<0:
                raise ValueError("invalid resource observation")
        roles[role]={"mode":("HOLD","READY","DEGRADED")[status[2]],
                     "request":bool(status[3]),"eligible":bool(status[4]),
                     "accepted":bool(status[5]),"metrics":resource,
                     "scope":"RETAINED_NATIVE_UART_RECORD"}
    model=row["model"]
    if model.get("scope")!="MODEL_ONLY" or model["logical_ms"]!=grant*100:
        raise ValueError("wrong model observation scope or logical grant")
    return {"scope":empty["scope"],"capture":"AVAILABLE","last_grant":grant,
            "native_roles":roles,"model":model,
            "full_virtual_acceptance":"BLOCKED"}


def trace_inventory(trace):
    """Complete, strictly ordered retained grants; never synthesize gaps."""
    trace=Path(trace)
    if not trace.is_file() or trace.is_symlink() or not 0<trace.stat().st_size<=MAX_TRACE:
        raise ValueError("trace unavailable or oversized")
    with trace.open("rb") as stream:
        raw=stream.read(MAX_TRACE+1)
    if len(raw)>MAX_TRACE:
        raise ValueError("trace oversized")
    complete=raw.split(b"\n")[:-1]
    if len(complete)>4096:
        raise ValueError("retained frame inventory exceeds 4096")
    frames=[]
    for line in complete:
        state=signals(snapshot_row(json.loads(line)))
        if not state["available"] or (frames and state["grant"]<=frames[-1]["grant"]):
            raise ValueError("invalid or non-increasing retained grants")
        frames.append(state)
    return frames


class TraceProvider:
    """Shared reference Studio adapter; observation only, never advances a model."""

    def __init__(self, trace, *, geometry=None):
        self.trace=Path(trace)
        self.geometry=geometry

    def snapshot(self):
        from engineering.simulation.reference_vehicle_view import trace_view_payload
        try:
            records=trace_inventory(self.trace)
            capture="AVAILABLE" if records else "WAITING"
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
            records=[]
            capture="INVALID_OR_UNAVAILABLE"
        return trace_view_payload(records, capture, self.geometry)


def make_server(trace,port=0):
    page=Path(__file__).with_name("vehicle-studio.html").read_bytes()
    live=Path(__file__).with_name("vehicle-live-3d.html").read_bytes()
    view=LiveView()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def do_GET(self):
            try:
                if self.headers.get("Host")!="127.0.0.1:"+str(self.server.server_port):
                    self.send_error(403)
                    return
                if self.path=="/":
                    content,kind=page,"text/html; charset=utf-8"
                elif self.path=="/live":
                    content,kind=live,"text/html; charset=utf-8"
                elif self.path=="/api/state":
                    content,kind=json.dumps(snapshot(trace)).encode(),"application/json"
                elif self.path=="/api/live":
                    content,kind=json.dumps(view.observe(snapshot(trace))).encode(),"application/json"
                elif self.path.startswith("/vendor/"):
                    name=self.path[len("/vendor/"):]
                    if name not in VENDOR:
                        self.send_error(404)
                        return
                    content,kind=(ROOT/"website/vendor"/name).read_bytes(),VENDOR[name]
                else:
                    self.send_error(404)
                    return
            except OSError:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(content)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy",POLICY)
            self.end_headers()
            self.wfile.write(content)
    return ThreadingHTTPServer(("127.0.0.1",port),Handler)


def serve(trace,port):
    with make_server(trace,port) as server:
        print(f"Read-only virtual vehicle: http://127.0.0.1:{server.server_port}/live",flush=True)
        server.serve_forever()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace",type=Path,required=True)
    parser.add_argument("--snapshot",type=Path)
    parser.add_argument("--port",type=int,default=8767)
    args=parser.parse_args()
    if args.snapshot:
        args.snapshot.parent.mkdir(parents=True,exist_ok=True)
        args.snapshot.write_text(json.dumps(snapshot(args.trace),indent=2)+"\n",encoding="utf-8")
    else:
        serve(args.trace,args.port)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
