# SPDX-License-Identifier: MIT
"""Local read-only live UART observer; does not launch or control emulators."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import time

ROLES=("front","rear","body","power")
SAMPLE=re.compile(r"ZARC-P01-PLANT (front|rear) adc=(\d+) demand=([01]) output=([01]) seq=(\d+)")
LIFE=re.compile(r"ZARC-P01-LIFE (front|rear) (HOLD reason=\d+|REARM seq=\d+)")
METRIC=re.compile(r"ZARC-P01-METRIC (front|rear|body|power) generation=(\d+) elapsed_ms=(\d+) pending=(\d+) peak=(\d+) capacity=(\d+) stack_free=(\d+) refused=(\d+) expired=(\d+) dropped=(\d+)")
READY=re.compile(r"ZARC-P01-NET (front|rear|body|power) READY runtime=1")
def tail(path):
    if not path.is_file(): return ""
    with path.open("rb") as f:
        f.seek(max(0,path.stat().st_size-262144))
        return f.read(262144).decode("utf-8",errors="replace")
def snapshot(directory, guest, verdict=None):
    nodes={}
    for role in ROLES:
        p=directory/(role+".uart")
        raw=tail(p)
        n={"role":role,"capture":"AVAILABLE" if p.is_file() else "MISSING",
           "ready_marker":False,"last_sample":None,"last_metric":None,"last_lifecycle":None,"diagnostics":[],"fail":False}
        for line in raw.splitlines():
            if (m:=READY.fullmatch(line)) and m[1]==role: n["ready_marker"]=True
            if (m:=SAMPLE.fullmatch(line)) and m[1]==role:
                n["last_sample"]={"adc":int(m[2]),"demand":int(m[3]),"output":int(m[4]),"seq":int(m[5])}
            if (m:=METRIC.fullmatch(line)) and m[1]==role:
                n["last_metric"]=dict(zip(("generation","elapsed_ms","pending","peak","capacity","stack_free","refused","expired","dropped"),map(int,m.groups()[1:])))
            if (m:=LIFE.fullmatch(line)) and m[1]==role: n["last_lifecycle"]=m[2]
            if line.startswith("ZARC-P01-DIAG "+role+" "): n["diagnostics"].append(line[:240])
            if line.startswith("ZARC-P01-NET "+role+" FAIL "): n["fail"]=True
        n["diagnostics"]=n["diagnostics"][-10:]
        n["capture_modified"]=p.stat().st_mtime if p.is_file() else None
        nodes[role]=n
    h=tail(guest)
    grants=[s for s in h.splitlines() if s.startswith("ZARC-P01-GRANT ")][-10:]
    return {"scope":"UART observations; not proof of current ECU readiness",
            "observed_at":time.time(),"nodes":nodes,
            "hpc":{"capture":"AVAILABLE" if guest.is_file() else "MISSING",
                   "ready_marker":"ZARC-P01-HPC READY runtime=1 zones=2" in h,
                   "fail":"ZARC-P01-HPC FAIL" in h,"grants":grants},
            "acceptance_report":verdict if isinstance(verdict,dict) else None}
def serve(directory, guest, port):
    page=Path(__file__).with_name("p01-studio.html").read_bytes()
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path=="/": data=page; kind="text/html; charset=utf-8"
            elif self.path=="/api/state":
                data=json.dumps(snapshot(directory,guest)).encode(); kind="application/json"
            else: self.send_error(404); return
            self.send_response(200); self.send_header("Content-Type",kind)
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
    with ThreadingHTTPServer(("127.0.0.1",port),Handler) as server:
        print(f"Read-only P01 Studio: http://127.0.0.1:{port}",flush=True)
        server.serve_forever()
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--captures",type=Path,required=True)
    p.add_argument("--guest",type=Path,required=True)
    p.add_argument("--port",type=int,default=8765)
    p.add_argument("--snapshot",type=Path)
    p.add_argument("--verdict",type=Path)
    a=p.parse_args()
    if a.snapshot:
        report=json.loads(a.verdict.read_text()) if a.verdict else None
        a.snapshot.parent.mkdir(parents=True,exist_ok=True)
        a.snapshot.write_text(json.dumps(snapshot(a.captures,a.guest,report),indent=2)+"\n")
    else: serve(a.captures,a.guest,a.port)
