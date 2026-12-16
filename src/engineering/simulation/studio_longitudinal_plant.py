# SPDX-License-Identifier: Apache-2.0
"""SI-unit longitudinal reference plant; not calibrated or production control."""
from dataclasses import dataclass
from math import cos, sin, isfinite

G = 9.80665


def finite(value):
    if type(value) not in (float,int):
        return False
    try:
        return isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True)
class Parameters:
    mass_kg: float
    rolling_coefficient: float
    drag_area_m2: float
    air_density_kg_m3: float = 1.225

    def __post_init__(self):
        if (not all(finite(v) for v in (self.mass_kg,self.rolling_coefficient,
                                        self.drag_area_m2,self.air_density_kg_m3))
                or not 1 <= self.mass_kg <= 100000
                or not 0 <= self.rolling_coefficient <= 1
                or not 0 <= self.drag_area_m2 <= 100
                or not 0 <= self.air_density_kg_m3 <= 10):
            raise ValueError("Invalid plant parameters")


@dataclass(frozen=True)
class State:
    speed_m_s: float = 0.0
    position_m: float = 0.0


def step(parameters, state, *, drive_n, brake_n, grade_rad, dt_s):
    """Forward-only point mass; exact stop handling within a constant-force step."""
    if (not isinstance(parameters,Parameters) or not isinstance(state,State)
            or not all(finite(v) for v in (state.speed_m_s,state.position_m,
                                           drive_n,brake_n,grade_rad,dt_s))
            or not 0 <= state.speed_m_s <= 150 or not 0 <= state.position_m <= 1e12
            or not 0 <= drive_n <= 1e6 or not 0 <= brake_n <= 1e6
            or not -0.5 <= grade_rad <= 0.5 or not 0 < dt_s <= 0.1):
        raise ValueError("Invalid longitudinal plant input")
    p=parameters
    rolling=p.mass_kg*G*p.rolling_coefficient*cos(grade_rad)
    grade=p.mass_kg*G*sin(grade_rad)
    drag=0.5*p.air_density_kg_m3*p.drag_area_m2*state.speed_m_s**2
    acceleration=(drive_n-brake_n-rolling-grade-drag)/p.mass_kg
    moving_dt=dt_s
    if acceleration < 0 and state.speed_m_s + acceleration*dt_s < 0:
        moving_dt=-state.speed_m_s/acceleration
    speed=max(0.0,state.speed_m_s+acceleration*moving_dt)
    if speed > 150:
        raise ValueError("Plant outside declared speed range")
    distance=(state.speed_m_s+speed)*moving_dt/2
    position=state.position_m+distance
    if position > 1e12:
        raise ValueError("Plant outside declared position range")
    return State(speed,position)
