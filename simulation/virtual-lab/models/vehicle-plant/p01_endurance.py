# SPDX-License-Identifier: Apache-2.0
"""Bounded deterministic model endurance campaign with rolling trace digest.

Separate instances execute identical explicit stimuli; this demonstrates
model repeatability only. No native timing, independent execution provenance
or physical acceptance is inferred. Memory is independent of cycle count.
"""
import argparse
import hashlib
import json
from pathlib import Path
from p01_closed_loop import Profile, read_json
from p01_power import Request, PowerSpec
from p01_powered_vehicle import PoweredVehicle
from p01_vehicle import bounded


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")


def execute(profile, power, cycle, repeats):
    bounded("repeats",repeats,1,10000)
    if type(cycle) is not list or not 1<=len(cycle)<=1000 or len(cycle)*repeats>100000:
        raise ValueError("scenario step budget exceeded")
    model=PoweredVehicle(profile,power)
    digest=hashlib.sha256()
    previous_charge=model.plant.charge_uc
    previous_distance=0
    counts={}
    for _ in range(repeats):
        for row in cycle:
            if type(row) is not dict or not {"request","commands"}<=set(row) or not set(row)<={
                    "request","commands","actuator_faults","sensor_faults","external_load_ma"}:
                raise ValueError("unknown endurance input")
            args=dict(row)
            args["request"]=Request(args["request"])
            result=model.advance(**args)
            plant=result["plant"]
            if not 0<=plant["charge_uc"]<=previous_charge or plant["distance_mm"]<previous_distance:
                raise ValueError("plant invariant violated")
            if result["logical_ms"] != model.tick*100 or (not result["domain"]["ready"] and
                    (result["effective_drive_permille"] or result["effective_auxiliary_ma"])):
                raise ValueError("logical time or power invariant violated")
            previous_charge=plant["charge_uc"]
            previous_distance=plant["distance_mm"]
            mode=result["domain"]["mode"].value
            counts[mode]=counts.get(mode,0)+1
            digest.update(canonical(result)+b"\n")
    return {"steps":model.tick,"logical_ms":model.tick*100,"trace_sha256":digest.hexdigest(),
            "mode_counts":counts,"remaining_charge_uc":previous_charge,"distance_mm":previous_distance}


def compare(profile,power,cycle,repeats):
    first=execute(profile,power,cycle,repeats)
    second=execute(profile,power,cycle,repeats)
    if first!=second:
        raise ValueError("model replay mismatch")
    return {"schema":"zarc.p01-model-endurance/1","scope":"MODEL_ONLY",
            "result":"MATCHED","run":first,"native_execution":"NOT RUN","acceptance":"NOT RUN"}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("profile",type=Path)
    p.add_argument("cycle",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--repeats",type=int,default=100)
    args=p.parse_args()
    result=compare(Profile.from_mapping(read_json(args.profile)),PowerSpec(),
                   read_json(args.cycle),args.repeats)
    with args.output.open("x",encoding="utf-8") as stream:
        stream.write(json.dumps(result,sort_keys=True,indent=2)+"\n")
