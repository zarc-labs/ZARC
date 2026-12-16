# SPDX-License-Identifier: Apache-2.0
"""Configuration-driven fixed-step simulation of selected longitudinal I/O.

This runner is a model-level integration, not a replacement for target firmware.
The command inputs are explicit synthetic stimuli. No hardware I/O.
"""
from dataclasses import asdict, dataclass
import argparse
import json
from pathlib import Path

from p01_io import Actuator, ActuatorFault, ActuatorSpec, Sensor, SensorFault, SensorSpec
from p01_vehicle import Command, Parameters, VehiclePlant, bounded


@dataclass(frozen=True)
class Profile:
    battery: Parameters
    drive: ActuatorSpec
    brake: ActuatorSpec
    auxiliary: ActuatorSpec
    speed: SensorSpec
    voltage: SensorSpec

    @classmethod
    def from_mapping(cls, config):
        if not isinstance(config, dict) or set(config)!={"battery","drive","brake","auxiliary","speed","voltage"}:
            raise ValueError("incomplete or unknown profile fields")
        constructors = {"battery": Parameters, "drive": ActuatorSpec, "brake": ActuatorSpec,
                        "auxiliary": ActuatorSpec, "speed": SensorSpec, "voltage": SensorSpec}
        try:
            return cls(**{name: factory(**config[name]) for name,factory in constructors.items()})
        except TypeError as exc:
            raise ValueError("invalid profile parameters") from exc


class ClosedLoop:
    def __init__(self, profile, initial_soc=1000):
        self.plant = VehiclePlant(profile.battery, initial_soc)
        self.actuators = {name: Actuator(getattr(profile,name)) for name in ("drive","brake","auxiliary")}
        self.sensors = {name: Sensor(getattr(profile,name)) for name in ("speed","voltage")}
        self.tick = 0

    def advance(self, commands, actuator_faults=None, sensor_faults=None):
        actuator_faults = {} if actuator_faults is None else actuator_faults
        sensor_faults = {} if sensor_faults is None else sensor_faults
        for supplied,known in ((commands,self.actuators),(actuator_faults,self.actuators),(sensor_faults,self.sensors)):
            if not isinstance(supplied,dict) or not set(supplied)<=set(known):
                raise ValueError("unknown I/O channel")
        # Validate all inputs before changing model state.
        for value in commands.values():
            bounded("command",value,0,1000)
        af = {name: ActuatorFault(value) for name,value in actuator_faults.items()}
        sf = {name: SensorFault(value) for name,value in sensor_faults.items()}
        a = {name: obj.advance(self.tick,commands.get(name),af.get(name,ActuatorFault.NONE))
             for name,obj in self.actuators.items()}
        # Drive and brake modeled as effective normalized commands; their
        # electrical draw is allocated by VehiclePlant. Auxiliary is separate.
        p = self.plant.step(Command(a["drive"].position,a["brake"].position,a["auxiliary"].current_ma))
        values = {"speed":p.speed_mm_s,"voltage":p.terminal_mv}
        s = {name: obj.observe(self.tick,values[name],sf.get(name,SensorFault.NONE))
             for name,obj in self.sensors.items()}
        result = {"tick":self.tick,"plant":asdict(p),
                  "actuators":{name:asdict(value) for name,value in a.items()},
                  "sensors":{name:asdict(value) for name,value in s.items()}}
        self.tick+=1
        return result


def run(profile, stimuli):
    if not isinstance(stimuli,list) or not 1<=len(stimuli)<=100000:
        raise ValueError("invalid scenario length")
    model=ClosedLoop(profile)
    result=[]
    for row in stimuli:
        if not isinstance(row,dict) or not set(row)<={"commands","actuator_faults","sensor_faults"}:
            raise ValueError("unknown scenario fields")
        result.append(model.advance(**row) if "commands" in row else model.advance({},**row))
    return result


def read_json(path):
    if not path.is_file() or path.stat().st_size>8*1024*1024:
        raise ValueError("missing or oversized input")
    return json.loads(path.read_text(encoding="utf-8"))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile",type=Path)
    parser.add_argument("scenario",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    rows=run(Profile.from_mapping(read_json(args.profile)),read_json(args.scenario))
    with args.output.open("x",encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row,sort_keys=True,allow_nan=False)+"\n")
