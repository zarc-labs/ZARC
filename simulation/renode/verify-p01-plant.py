# SPDX-License-Identifier: MIT
"""Fail closed unless the native guest independently records every plant grant."""
import json
import re
import sys
from pathlib import Path

def verify(trace, log):
    if len(trace)>65536 or len(log)>16*1024*1024:
        raise ValueError("capture exceeds bounds")
    rows=[json.loads(line) for line in trace.splitlines()]
    if len(rows)!=7 or "ZARC-P01-HPC FAIL" in log:
        raise ValueError("incomplete or failed plant run")
    if log.count("ZARC-P01-HPC READY runtime=1 zones=2")!=1:
        raise ValueError("invalid native guest readiness")
    matches=re.findall(r"^ZARC-P01-GRANT step=(\d+) logical_ms=(\d+) front=(\d+) rear=(\d+) bits=(\d+)\r?$",log,re.M)
    expected=[]
    prev=[0,0]
    for i,(r,output,voltage) in enumerate(zip(rows,[1,1,1,0,0,0,1],
        [0,800000,1600000,2400000,1800000,1200000,600000]),1):
        if r["step"]!=i or r["logical_ms"]!=1000*i or r["hpc_ack"] is not True:
            raise ValueError("invalid plant barrier")
        samples=r["samples"]
        if [s["role"] for s in samples]!=["front","rear"]:
            raise ValueError("missing zone")
        for j,s in enumerate(samples):
            counts=round(voltage*65535/3300000)
            if (s["output"]!=output or s["demand"]!=1 or s["voltage_uv"]!=voltage
                or type(s["adc"]) is not int or abs(s["adc"]-counts)>2
                or type(s["seq"]) is not int or not prev[j]<s["seq"]<=0xffffffff):
                raise ValueError("invalid feedback or stale observation")
            prev[j]=s["seq"]
        next_voltage=min(3300000,max(0,voltage+(800000 if output else -600000)))
        if r["next_voltage_uv"]!={"front":next_voltage,"rear":next_voltage}:
            raise ValueError("inconsistent next plant state")
        expected.append((i,i*1000,*prev,3*output))
    if [tuple(map(int,m)) for m in matches]!=expected:
        raise ValueError("native guest grant evidence mismatch")

if __name__=="__main__":
    verify(Path(sys.argv[1]).read_text(),Path(sys.argv[2]).read_text())
