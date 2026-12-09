# SPDX-License-Identifier: MIT
"""Read-only loopback observer for native-role and model-level vehicle traces."""
import argparse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path

ROLES=("body","power","safety")
MAX_TRACE=32*1024*1024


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
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):
        return dict(empty,capture="INVALID_RECORD")


def serve(trace,port):
    page=Path(__file__).with_name("vehicle-studio.html").read_bytes()
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path=="/":
                content,kind=page,"text/html; charset=utf-8"
            elif self.path=="/api/state":
                content,kind=json.dumps(snapshot(trace)).encode(),"application/json"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(content)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.end_headers()
            self.wfile.write(content)
    with ThreadingHTTPServer(("127.0.0.1",port),Handler) as server:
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
