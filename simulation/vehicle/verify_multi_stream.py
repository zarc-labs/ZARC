"""Compare delivered four-ECU SSE rows with exact raw native per-device captures."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path
from engineering.simulation.provider import ROLES,VARIANTS,parse_capture,read_capture

def verify(folder,variant):
    raw=read_capture(folder/"multi-live.sse").decode("utf-8").replace("\r\n","\n")
    if not raw.endswith("\n\n"):raise ValueError("incomplete SSE record")
    grouped={r:[] for r in ROLES};markers={r:[] for r in ROLES};done=0
    for block in raw.split("\n\n"):
        if not block:continue
        if block=="event: done\ndata: {}":done+=1;continue
        if block.startswith("event: invalid\ndata: "):
            try:
                reason = json.loads(block.split("\ndata: ",1)[1]).get("reason","unspecified producer failure")
            except (ValueError, AttributeError):
                reason = "malformed producer error"
            raise ValueError(f"capture producer failed: {reason}")
        if done or not block.startswith("data: "):raise ValueError("invalid SSE sequence")
        row=json.loads(block[6:])
        if type(row) is not dict:raise ValueError("SSE payload must be an object")
        r=row.get("role")
        if (r not in ROLES or row.get("variant")!=variant or row.get("environment")!="SIL" or
            row.get("mode")!="LIVE_CAPTURE" or row.get("clock_domain")!=r+".device-uptime" or
            row.get("quality")!="UNVERIFIED_OBSERVATION" or row.get("acceptance")!="NOT RUN" or row.get("reverse_authority") is not False):
            raise ValueError("invalid stream semantics")
        if row["observation"] is not None:grouped[r].append(row["observation"])
        else:markers[r].append(row["lifecycle"])
    if done!=1:raise ValueError("missing completion")
    for r in ROLES:
        expected=parse_capture(read_capture(folder/"a"/f"{r}.uart"),r,variant)
        if grouped[r]!=expected["events"]:raise ValueError("delivered observation mismatch")
        if markers[r]!=(["READY","REJECTED_MALFORMED_FIXTURE","DONE"] if r=="gateway" else ["READY","DONE"]):
            raise ValueError("delivered lifecycle mismatch")
    return {"verdict":"PASS","roles":list(ROLES),"environment":"SIL","acceptance":"NOT RUN"}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("variant",choices=VARIANTS);p.add_argument("folder",type=Path);a=p.parse_args()
    (a.folder/"multi-stream-verification.json").write_text(json.dumps(verify(a.folder,a.variant),sort_keys=True)+"\n")
