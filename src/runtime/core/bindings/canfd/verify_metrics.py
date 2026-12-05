"""Check native binding result trace and report measured SIL latency/stack only."""
# SPDX-License-Identifier: MIT
import argparse
import json
import re
from pathlib import Path

EXPECTED=[0,0,5,2,4,3,1,0] # enum zarc_result from core.h
def report(root):
    a=(root/"client.uart").read_text()
    b=(root/"receiver.uart").read_text()
    if "ZARC-BIND FAIL" in a+b or "ZARC-BIND CLIENT PASS" not in a or "ZARC-BIND RECEIVER PASS" not in b:
        raise ValueError("native scenario failed or incomplete")
    rows=[tuple(map(int,m.groups())) for m in re.finditer(r"ZARC-BIND CASE (\d+) RESULT (\d+) REPEAT (\d+) LATENCY_MS (\d+)",a)]
    if [(i,r,t) for i,r,t,_ in rows]!=[(i,r,int(i==1)) for i,r in enumerate(EXPECTED)]:
        raise ValueError("native client result mismatch")
    rr=[tuple(map(int,m.groups())) for m in re.finditer(r"ZARC-BIND RX (\d+) RESULT (\d+) REPEAT (\d+)",b)]
    if rr!=[(i,r,int(i==1)) for i,r in enumerate(EXPECTED)]:
        raise ValueError("native receiver result mismatch")
    if "ZARC-BIND AUDIT COUNT 8 HIGH_WATER 8 DROPPED 0" not in b:
        raise ValueError("diagnostic counter mismatch")
    stacks={}
    for role,raw in (("client",a),("receiver",b)):
        match=re.search(r"ZARC-BIND MAIN STACK UNUSED (\d+)",raw)
        stacks[role]=int(match[1]) if match else None
    return {"schema":"zarc.binding-metrics/1","environment":"SIL","acceptance":"NOT RUN",
            "sample_count":len(rows),"max_roundtrip_virtual_ms":max(r[3] for r in rows),
            "roundtrip_samples_virtual_ms":[r[3] for r in rows],
            "main_stack_unused_bytes":stacks,"audit_high_water":8,"audit_capacity":8,
            "audit_workload":"intentionally filled diagnostic fixture, not nominal occupancy",
            "limitations":["1 ms device-uptime granularity","not physical timing","main-thread stack only","no system-wide RAM headroom"]}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("root",type=Path);a=p.parse_args()
    (a.root/"metrics.json").write_text(json.dumps(report(a.root),indent=2,sort_keys=True)+"\n")
