# SPDX-License-Identifier: Apache-2.0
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

def verify(trace, log, scenario=None):
    limit = 4*1024*1024 if scenario is not None and scenario.get('schema') == model.SUSTAINED_SCHEMA else 65536
    if len(trace.encode('utf-8'))>limit or len(log.encode('utf-8'))>16*1024*1024:
        raise ValueError("capture exceeds bounds")
    rows=[json.loads(line) for line in trace.splitlines()]
    grants=model.expected_grants() if scenario is None else model.scenario_grants(scenario)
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
            target = (dict(grant, demand=1) if scenario is None
                      else grant["samples"][s["role"]])
            if (s["output"]!=target["output"] or s["demand"]!=target["demand"]
                or s["voltage_uv"]!=target["voltage_uv"]
                or type(s["adc"]) is not int or abs(s["adc"]-target["adc"])>2
                or type(s["seq"]) is not int or not prev[j]<s["seq"]<=0xffffffff):
                raise ValueError("invalid feedback or stale observation")
            prev[j]=s["seq"]
        next_voltage = ({"front":grant["next_voltage_uv"],"rear":grant["next_voltage_uv"]}
                        if scenario is None else grant["next_voltage_uv"])
        if r["next_voltage_uv"]!=next_voltage:
            raise ValueError("inconsistent next plant state")
        expected.append((grant["step"],grant["logical_ms"],*prev,grant["bits"]))
    if [tuple(map(int,m)) for m in matches]!=expected:
        raise ValueError("native guest grant evidence mismatch")

if __name__=="__main__":
    if len(sys.argv) not in (3, 4):
        raise SystemExit("usage: verify_p01_plant.py TRACE UART [SCENARIO]")
    scenario = model.read_scenario(sys.argv[3]) if len(sys.argv) == 4 else None
    verify(Path(sys.argv[1]).read_text(),Path(sys.argv[2]).read_text(),scenario)
