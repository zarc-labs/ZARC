# SPDX-License-Identifier: MIT
"""Fail closed unless the native guest independently records every plant grant."""
import importlib.util
import json
import re
import sys
from pathlib import Path

# The grant expectations come from the plant model itself. Repeating them here as
# a table would let the scenario, the model and this oracle drift apart.
_model_path=Path(__file__).resolve().parents[1]/"virtual-lab/models/vehicle-plant/p01_thermal.py"
_spec=importlib.util.spec_from_file_location("p01_thermal",_model_path)
model=importlib.util.module_from_spec(_spec)
sys.modules[_spec.name]=model
_spec.loader.exec_module(model)

def verify(trace, log):
    if len(trace)>65536 or len(log)>16*1024*1024:
        raise ValueError("capture exceeds bounds")
    rows=[json.loads(line) for line in trace.splitlines()]
    grants=model.expected_grants()
    if len(rows)!=len(grants) or "ZARC-P01-HPC FAIL" in log:
        raise ValueError("incomplete or failed plant run")
    if log.count("ZARC-P01-HPC READY runtime=1 zones=2")!=1:
        raise ValueError("invalid native guest readiness")
    matches=re.findall(r"^ZARC-P01-GRANT step=(\d+) logical_ms=(\d+) front=(\d+) rear=(\d+) bits=(\d+)\r?$",log,re.M)
    expected=[]
    prev=[0,0]
    for r,grant in zip(rows,grants):
        if r["step"]!=grant["step"] or r["logical_ms"]!=grant["logical_ms"] or r["hpc_ack"] is not True:
            raise ValueError("invalid plant barrier")
        samples=r["samples"]
        if [s["role"] for s in samples]!=["front","rear"]:
            raise ValueError("missing zone")
        for j,s in enumerate(samples):
            if (s["output"]!=grant["output"] or s["demand"]!=1
                or s["voltage_uv"]!=grant["voltage_uv"]
                or type(s["adc"]) is not int or abs(s["adc"]-grant["adc"])>2
                or type(s["seq"]) is not int or not prev[j]<s["seq"]<=0xffffffff):
                raise ValueError("invalid feedback or stale observation")
            prev[j]=s["seq"]
        if r["next_voltage_uv"]!={"front":grant["next_voltage_uv"],"rear":grant["next_voltage_uv"]}:
            raise ValueError("inconsistent next plant state")
        expected.append((grant["step"],grant["logical_ms"],*prev,grant["bits"]))
    if [tuple(map(int,m)) for m in matches]!=expected:
        raise ValueError("native guest grant evidence mismatch")

if __name__=="__main__":
    verify(Path(sys.argv[1]).read_text(),Path(sys.argv[2]).read_text())
