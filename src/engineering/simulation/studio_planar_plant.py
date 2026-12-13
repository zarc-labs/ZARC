# SPDX-License-Identifier: MIT
"""Planar kinematic bicycle coupled to the scoped SI longitudinal plant.

This low-slip model is not a tire-force, suspension or high-speed dynamics model.
All values are simulated, not calibrated vehicle measurements.
"""
from dataclasses import dataclass
from math import sin, cos, tan, isfinite
from .studio_longitudinal_plant import Parameters, State, step, finite


@dataclass(frozen=True)
class PlanarState:
    speed_m_s: float = 0.0
    distance_m: float = 0.0
    x_m: float = 0.0
    y_m: float = 0.0
    heading_rad: float = 0.0


def advance(parameters, state, *, wheelbase_m, steering_rad, drive_n, brake_n, grade_rad, dt_s):
    if (not isinstance(state, PlanarState)
            or not all(finite(v) for v in (wheelbase_m,steering_rad,state.x_m,state.y_m,state.heading_rad))
            or not .5 <= wheelbase_m <= 20 or not -.6 <= steering_rad <= .6):
        raise ValueError("Invalid planar vehicle state or steering input")
    updated = step(parameters, State(state.speed_m_s,state.distance_m),
                   drive_n=drive_n,brake_n=brake_n,grade_rad=grade_rad,dt_s=dt_s)
    distance = updated.position_m-state.distance_m
    curvature = tan(steering_rad)/wheelbase_m
    delta = distance*curvature
    heading = state.heading_rad+delta
    # The midpoint chord is the same constant-curvature arc without
    # subtracting nearly equal trigonometric values at small steering angles.
    half_delta = delta/2
    chord = distance if half_delta == 0 else distance*sin(half_delta)/half_delta
    midpoint = state.heading_rad+half_delta
    x = state.x_m+chord*cos(midpoint)
    y = state.y_m+chord*sin(midpoint)
    if not all(isfinite(v) for v in (x,y,heading)):
        raise ValueError("Nonfinite planar state")
    return PlanarState(updated.speed_m_s,updated.position_m,x,y,heading)


def run_maneuver(parameters, initial, wheelbase_m, controls):
    if type(controls) is not list or not 1 <= len(controls) <= 10000:
        raise ValueError("Invalid maneuver inventory")
    state = initial
    frames = []
    time_s = 0.0
    for sequence, command in enumerate(controls):
        if type(command) is not dict or set(command)!={"steering_rad","drive_n","brake_n","grade_rad","dt_s"}:
            raise ValueError("Invalid control fields")
        state = advance(parameters,state,wheelbase_m=wheelbase_m,**command)
        time_s += command["dt_s"]
        frames.append({"sequence":sequence,"logical_time_s":time_s,
                       "speed_m_s":state.speed_m_s,"distance_m":state.distance_m,
                       "x_m":state.x_m,"y_m":state.y_m,"heading_rad":state.heading_rad})
    return {"schema":"zarc.studio-planar-maneuver/1","frames":frames,
            "model":"LOW_SLIP_KINEMATIC_BICYCLE","physical_correlation":"NOT RUN",
            "acceptance":"NOT RUN"}
