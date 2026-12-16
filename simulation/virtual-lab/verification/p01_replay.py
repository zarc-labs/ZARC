# SPDX-License-Identifier: Apache-2.0
"""Compare independently retained selected thermal runs at logical boundaries."""
import json
from pathlib import Path
import sys

ROLES=("front","rear")
def normalize(path):
    if not path.is_file() or not 0<path.stat().st_size<=65536:
        raise ValueError("missing or oversized plant trace")
    rows=[json.loads(line) for line in path.read_text().splitlines()]
    if len(rows)!=7:
        raise ValueError("incomplete replay trace")
    result=[]
    prev=[0,0]
    voltage=0
    for i,(r,output) in enumerate(zip(rows,(1,1,1,0,0,0,1)),1):
        if r["step"]!=i or r["logical_ms"]!=1000*i or r["hpc_ack"] is not False:
            raise ValueError("wrong logical replay boundary")
        samples=r["samples"]
        if [s["role"] for s in samples]!=list(ROLES):
            raise ValueError("missing zone")
        for j,s in enumerate(samples):
            if (s["output"]!=output or s["demand"]!=1 or s["voltage_uv"]!=voltage or
                type(s["seq"]) is not int or not prev[j]<s["seq"]<=0xffffffff or
                type(s["adc"]) is not int or abs(s["adc"]-round(voltage*65535/3300000))>2):
                raise ValueError("incorrect native plant sample")
            prev[j]=s["seq"]
        next_voltage=max(0,min(3300000,voltage+(800000 if output else -600000)))
        if r["next_voltage_uv"]!={role:next_voltage for role in ROLES}:
            raise ValueError("invalid plant transition")
        result.append((i,voltage,output,next_voltage))
        voltage=next_voltage
    return result

def verify(first, second):
    if first.resolve()==second.resolve():
        raise ValueError("separate captures required")
    if normalize(first)!=normalize(second):
        raise ValueError("logical plant replay mismatch")
    return {"logical_steps":7,"result":"MATCHED","physical_timing":"NOT ASSERTED","acceptance":"NOT RUN"}

if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2]))))
