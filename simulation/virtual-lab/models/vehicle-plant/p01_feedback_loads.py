# SPDX-License-Identifier: Apache-2.0
"""Deterministic selected supply and spring-return bench plants.

Inputs are independently observed PWM duty. This is not a calibrated vehicle
battery, window mechanism or safety model. One logical tick is one second.
"""
from dataclasses import dataclass

def check_duty(duty):
    if type(duty) is not int or duty not in (0,500):
        raise ValueError("unadmitted actuator duty")

@dataclass
class SupplyLoad:
    # Selected 10 Ah normalized supply, deliberately weak series resistance.
    charge_mams: int = 36_000_000_000
    current_ma: int = 200

    def __post_init__(self):
        if type(self.charge_mams) is not int or not 0<=self.charge_mams<=36_000_000_000:
            raise ValueError("invalid charge")
        if type(self.current_ma) is not int or self.current_ma not in (200,4200):
            raise ValueError("invalid load")

    @property
    def sensor_uv(self):
        ocv_mv=10800+1800*self.charge_mams//36_000_000_000
        # 1000 milliohm series resistance, 5:1 analog divider.
        return max(0,ocv_mv-self.current_ma)*200

    def step(self,duty):
        check_duty(duty)
        self.current_ma=200+8*duty
        self.charge_mams=max(0,self.charge_mams-1000*self.current_ma)
        return self.sensor_uv

@dataclass
class PositionLoad:
    position_permille: int = 0

    def __post_init__(self):
        if type(self.position_permille) is not int or not 0<=self.position_permille<=1000:
            raise ValueError("invalid position")

    @property
    def sensor_uv(self):
        return 3300*self.position_permille

    def step(self,duty):
        check_duty(duty)
        # Motor drives one direction; spring returns with zero drive.
        self.position_permille=max(0,min(1000,self.position_permille+(250 if duty else -250)))
        return self.sensor_uv

SEQUENCES={"supply":(1,0,1,0,1,0),"position":(1,1,1,1,0,0,0,0,1)}
def create(profile):
    if profile=="supply": return SupplyLoad()
    if profile=="position": return PositionLoad()
    raise ValueError("unknown feedback profile")
