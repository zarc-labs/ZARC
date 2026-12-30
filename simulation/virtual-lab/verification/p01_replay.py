# SPDX-License-Identifier: Apache-2.0
"""Compare independently retained selected thermal runs at logical boundaries."""
import importlib.util
import json
from pathlib import Path
import sys

# The replay expectations come from the plant model itself, the same source
# simulation/renode/verify_p01_plant.py reads them from. Repeating the campaign
# here as a literal table would let the scenario, the model and this comparator
# drift apart while all three still reported a match.
_model_path=(Path(__file__).resolve().parents[1]
             /"models"/"vehicle-plant"/"p01_thermal.py")
_spec=importlib.util.spec_from_file_location("p01_thermal_replay",_model_path)
model=importlib.util.module_from_spec(_spec)
sys.modules[_spec.name]=model
_spec.loader.exec_module(model)

ROLES=("front","rear")
def normalize(path):
    if not path.is_file() or not 0<path.stat().st_size<=65536:
        raise ValueError("missing or oversized plant trace")
    rows=[json.loads(line) for line in path.read_text().splitlines()]
    grants=model.expected_grants()
    if len(rows)!=len(grants):
        raise ValueError("incomplete replay trace")
    result=[]
    prev=[0,0]
    for grant,row in zip(grants,rows):
        if (row["step"]!=grant["step"] or row["logical_ms"]!=grant["logical_ms"]
                or row["hpc_ack"] is not False):
            raise ValueError("wrong logical replay boundary")
        samples=row["samples"]
        if [s["role"] for s in samples]!=list(ROLES):
            raise ValueError("missing zone")
        # Converter counts are retained per capture rather than discarded, so a
        # second run that lands inside the acceptance band but reports a different
        # trajectory is a disagreement instead of an automatic match. The per-run
        # sequence counter is deliberately excluded: it restarts with the runtime
        # and only its ordering within a capture carries meaning here.
        observed=[]
        for j,s in enumerate(samples):
            if (s["output"]!=grant["output"] or s["demand"]!=1
                or s["voltage_uv"]!=grant["voltage_uv"]
                or type(s["seq"]) is not int or not prev[j]<s["seq"]<=0xffffffff
                or type(s["adc"]) is not int or abs(s["adc"]-grant["adc"])>2):
                raise ValueError("incorrect native plant sample")
            prev[j]=s["seq"]
            observed.append((s["role"],s["adc"]))
        if row["next_voltage_uv"]!={role:grant["next_voltage_uv"] for role in ROLES}:
            raise ValueError("invalid plant transition")
        result.append((grant["step"],grant["voltage_uv"],grant["output"],
                       tuple(observed),grant["next_voltage_uv"]))
    return result

def verify(first, second):
    if first.resolve()==second.resolve():
        raise ValueError("separate captures required")
    a,b=normalize(first),normalize(second)
    if a!=b:
        raise ValueError("logical plant replay mismatch")
    return {"logical_steps":len(a),"result":"MATCHED","physical_timing":"NOT ASSERTED",
            "acceptance":"NOT RUN"}

if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2]))))
