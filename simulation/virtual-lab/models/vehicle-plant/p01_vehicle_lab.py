# SPDX-License-Identifier: Apache-2.0
"""Candidate vehicle-level reference integration with one logical time owner.

Uses the existing vehicle/auxiliary/power and communication models. All inputs
are explicit synthetic observations; no physical interface or native firmware
substitution is authorized. A failed grant does not commit partial model state.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from p01_closed_loop import Profile, read_json
from p01_power import PowerSpec, Request
from p01_shared_auxiliary import SharedAuxiliaryVehicle
from p01_vehicle_networks import VehicleNetworks


class VehicleLab:
    def __init__(self, profile, power=None, initial_soc=1000):
        self.plant = SharedAuxiliaryVehicle(profile,power,initial_soc)
        self.networks = VehicleNetworks()

    def advance(self, request, commands, auxiliary_commands, switches, obstructions,
                *, ambient_dc=250, actuator_faults=None, sensor_faults=None,
                availability=None, synchronized=False):
        plant,networks = deepcopy(self.plant),deepcopy(self.networks)
        observation = plant.advance(request,commands,auxiliary_commands,switches,obstructions,
                                    ambient_dc=ambient_dc,actuator_faults=actuator_faults,
                                    sensor_faults=sensor_faults)
        network = networks.advance(observation,availability=availability,synchronized=synchronized)
        if observation["logical_ms"] != network["logical_ms"]:
            raise ValueError("model logical boundary mismatch")
        self.plant,self.networks = plant,networks
        return {"schema":"zarc.p01-vehicle-lab-observation/1",
                "logical_ms":observation["logical_ms"],"vehicle":observation,
                "networks":network,"scope":"MODEL_ONLY","acceptance":"NOT RUN"}


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")


def execute(profile,power,stimuli,output):
    if type(stimuli) is not list or not 1<=len(stimuli)<=10000:
        raise ValueError("invalid bounded scenario")
    required={"request","commands","auxiliary_commands","switches","obstructions"}
    optional={"ambient_dc","actuator_faults","sensor_faults","availability","synchronized"}
    model=VehicleLab(profile,power)
    digest=hashlib.sha256()
    previous_charge=model.plant.vehicle.plant.charge_uc
    for index,row in enumerate(stimuli,1):
        if type(row) is not dict or not required<=set(row) or not set(row)<=required|optional:
            raise ValueError("invalid stimulus fields")
        args=dict(row)
        args["request"]=Request(args["request"])
        result=model.advance(**args)
        if result["logical_ms"] != index*100:
            raise ValueError("unexpected grant progression")
        charge=result["vehicle"]["plant"]["charge_uc"]
        if not 0<=charge<=previous_charge:
            raise ValueError("battery accounting invariant")
        previous_charge=charge
        record=canonical(result)+b"\n"
        output.write(record)
        digest.update(record)
    return {"schema":"zarc.p01-vehicle-lab-summary/1","scope":"MODEL_ONLY",
            "steps":len(stimuli),"trace_sha256":digest.hexdigest(),
            "last_logical_ms":len(stimuli)*100,"acceptance":"NOT RUN",
            "native_execution":"NOT RUN"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile",type=Path,required=True)
    parser.add_argument("--scenario",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(parents=True)
    profile=Profile.from_mapping(read_json(args.profile))
    scenario=read_json(args.scenario)
    with (args.out/"vehicle.jsonl").open("xb") as stream:
        result=execute(profile,PowerSpec(),scenario,stream)
    with (args.out/"summary.json").open("xb") as stream:
        stream.write(canonical(result)+b"\n")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
