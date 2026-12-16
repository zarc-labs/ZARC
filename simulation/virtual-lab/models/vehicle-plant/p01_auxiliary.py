# SPDX-License-Identifier: Apache-2.0
"""Bounded deterministic P01 electrical and mechanical reference plant.

This module models hardware response, not ECU control decisions. Inputs are
measured actuator values; output signals are candidate sensor stimuli.
No calibration, safety qualification or native wiring is inferred.
"""
from dataclasses import dataclass, field

STEP_MS=100
WINDOWS=("window_fl","window_fr","window_rl","window_rr")
FANS=("fan_front","fan_rear")
LIGHTS=tuple(f"light_{i}" for i in range(1,9))
SWITCHES=tuple(f"switch_{i}" for i in range(1,9))
MOTORS=WINDOWS+FANS
OUTPUTS=MOTORS+LIGHTS

def integer(value,lo,hi,label):
    if type(value) is not int or not lo<=value<=hi:
        raise ValueError(f"{label} outside model range")
    return value

def approach(value,target,rate):
    return min(target,value+rate) if value<target else max(target,value-rate)

@dataclass
class Window:
    position:int=0 # permille, 0=open and 1000=closed
    current_ma:int=0
    stalled:bool=False
    def advance(self,command,obstruction):
        integer(command,-1000,1000,"signed window duty")
        if type(obstruction) is not bool: raise ValueError("invalid obstruction")
        # Selected low-voltage bench, normalized load. Actual obstruction
        # response/reversal is the responsibility of the native controller.
        limit=600 if obstruction else 1000
        movement=abs(command)*80//1000
        if command>0:
            self.position=max(self.position,min(limit,self.position+movement))
        elif command<0:
            self.position=max(0,self.position-movement)
        self.stalled=bool(command>0 and self.position>=limit or command<0 and self.position==0)
        self.current_ma=(abs(command)*(10000 if self.stalled else 2400)//1000)
        return self.current_ma

@dataclass
class Fan:
    rpm:int=0
    temperature_dc:int=250
    current_ma:int=0
    def advance(self,duty,ambient_dc):
        integer(duty,0,1000,"fan duty")
        self.rpm=approach(self.rpm,duty*4,400)
        self.current_ma=duty*1800//1000
        target=ambient_dc+250*(1000-duty)//1000
        self.temperature_dc=approach(self.temperature_dc,target,2)
        return self.current_ma

@dataclass
class Battery:
    capacity_mas:int=40*3600*1000
    remaining_mas:int=40*3600*1000
    voltage_mv:int=12600
    current_ma:int=0
    def advance(self,current_ma):
        integer(current_ma,0,100000,"battery current")
        self.current_ma=current_ma
        self.remaining_mas=max(0,self.remaining_mas-current_ma*STEP_MS//1000)
        open_mv=11000+1600*self.remaining_mas//self.capacity_mas
        self.voltage_mv=max(0,open_mv-current_ma*25//1000)
    @property
    def soc_permille(self):
        return self.remaining_mas*1000//self.capacity_mas

@dataclass
class AuxiliaryPlant:
    windows:dict=field(default_factory=lambda:{k:Window() for k in WINDOWS})
    fans:dict=field(default_factory=lambda:{k:Fan() for k in FANS})
    battery:Battery=field(default_factory=Battery)
    step_count:int=0
    def advance_loads(self,actuators,switches,obstructions,ambient_dc=250,*,powered=True):
        if type(powered) is not bool: raise ValueError("explicit power availability required")
        if set(actuators)!=set(OUTPUTS) or set(switches)!=set(SWITCHES) or set(obstructions)!=set(WINDOWS):
            raise ValueError("complete distinct signal set required")
        integer(ambient_dc,-400,850,"ambient temperature")
        # Validate all inputs before changing plant state.
        for key in OUTPUTS: integer(actuators[key],-1000 if key in WINDOWS else 0,1000,key)
        if any(type(x) is not bool for x in switches.values()) or any(type(x) is not bool for x in obstructions.values()):
            raise ValueError("digital signals must be boolean")
        # Unpowered electrical outputs cannot produce movement or current.
        if not powered: actuators={key:0 for key in OUTPUTS}
        currents={}
        for key in WINDOWS: currents[key]=self.windows[key].advance(actuators[key],obstructions[key])
        for key in FANS: currents[key]=self.fans[key].advance(actuators[key],ambient_dc)
        for key in LIGHTS: currents[key]=actuators[key]*600//1000
        front=sum(currents[k] for k in ("window_fl","window_fr","fan_front",*LIGHTS[:4]))+(50 if powered else 0)
        rear=sum(currents[k] for k in ("window_rl","window_rr","fan_rear",*LIGHTS[4:]))+(50 if powered else 0)
        self.step_count+=1
        return {"logical_ms":self.step_count*STEP_MS,
                "switches":dict(switches),
                "position_permille":{k:self.windows[k].position for k in WINDOWS},
                "stalled":{k:self.windows[k].stalled for k in WINDOWS},
                "motor_current_ma":{k:currents[k] for k in MOTORS},
                "fan_rpm":{k:self.fans[k].rpm for k in FANS},
                "temperature_dc":{"ambient":ambient_dc,
                    "front":self.fans["fan_front"].temperature_dc,
                    "rear":self.fans["fan_rear"].temperature_dc,"battery":ambient_dc},
                "current_ma":{"front":front,"rear":rear},
                "light_duty":{k:actuators[k] for k in LIGHTS}}

    def advance(self,actuators,switches,obstructions,ambient_dc=250):
        """Standalone reference battery; shared-vehicle callers use advance_loads."""
        result=self.advance_loads(actuators,switches,obstructions,ambient_dc)
        front,rear=(result["current_ma"][key] for key in ("front","rear"))
        self.battery.advance(front+rear)
        result["voltage_mv"]={"front":max(0,self.battery.voltage_mv-front*10//1000),
                              "rear":max(0,self.battery.voltage_mv-rear*10//1000)}
        result["battery_soc_permille"]=self.battery.soc_permille
        return result
