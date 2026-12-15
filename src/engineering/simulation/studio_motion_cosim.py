# SPDX-License-Identifier: Apache-2.0
"""Bounded host-only vehicle/controller feedback through the existing graph master.

A proportional speed controller drives the SI reference plant via one-grant
delayed signals. This is a functional controller, not executed ECU firmware.
The low-speed/low-lateral-acceleration limits are admission limits, not
calibration or a demonstrated tire-force envelope.
"""
from copy import deepcopy
from dataclasses import asdict
from math import tan

from .cosim_master import GraphMaster, SCHEMA
from .studio_longitudinal_plant import Parameters, finite
from .studio_planar_plant import PlanarState, advance
from engineering.local_exchange.serialization import sha256_object

STEP_MS = 50
WHEELBASE_M = 2.7
PARAMETERS = Parameters(1500, .012, .65)
GAIN = 1000.0
DRIVE_LIMIT_N = 4000.0
BRAKE_LIMIT_N = 6000.0
MAX_SPEED_M_S = 15.0
MAX_LATERAL_M_S2 = 3.0
PLAN_SCHEMA = "zarc.studio-motion-plan/1"


def validate_plan(plan):
    if (type(plan) is not dict or set(plan) != {"schema", "commands"}
            or plan["schema"] != PLAN_SCHEMA or type(plan["commands"]) is not list
            or not 1 <= len(plan["commands"]) <= 1000):
        raise ValueError("Expected 1–1000 motion commands")
    for command in plan["commands"]:
        if (type(command) is not dict or set(command) != {"target_m_s", "steering_rad", "grade_rad"}
                or not all(finite(v) for v in command.values())
                or not 0 <= command["target_m_s"] <= MAX_SPEED_M_S
                or not -.6 <= command["steering_rad"] <= .6
                or not -.5 <= command["grade_rad"] <= .5):
            raise ValueError("Motion command outside admitted bounds")
    return deepcopy(plan)


def graph(steps):
    return {"schema": SCHEMA, "step_ms": STEP_MS, "steps": steps,
            "components": {
                "controller": {"model": "proportional-speed/1",
                    "inputs": {"target_m_s": "m/s", "speed_m_s": "m/s"},
                    "outputs": {"drive_n": "N", "brake_n": "N"}},
                "plant": {"model": "low-slip-planar/1",
                    "inputs": {"drive_n": "N", "brake_n": "N",
                               "steering_rad": "rad", "grade_rad": "rad"},
                    "outputs": {"speed_m_s": "m/s", "distance_m": "m", "x_m": "m",
                                "y_m": "m", "heading_rad": "rad"}}},
            "connections": [["controller", "drive_n", "plant", "drive_n"],
                            ["controller", "brake_n", "plant", "brake_n"],
                            ["plant", "speed_m_s", "controller", "speed_m_s"]]}


class SpeedController:
    def reset(self):
        return {"drive_n": 0.0, "brake_n": 0.0}

    def step(self, time_ms, step_ms, inputs):
        effort = GAIN * (inputs["target_m_s"] - inputs["speed_m_s"])
        return {"drive_n": min(DRIVE_LIMIT_N, max(0.0, effort)),
                "brake_n": min(BRAKE_LIMIT_N, max(0.0, -effort))}


class MotionPlant:
    def reset(self):
        self.state = PlanarState()
        return asdict(self.state)

    def step(self, time_ms, step_ms, inputs):
        candidate = advance(PARAMETERS, self.state, wheelbase_m=WHEELBASE_M,
                            dt_s=step_ms / 1000, **inputs)
        peak_speed = max(self.state.speed_m_s, candidate.speed_m_s)
        lateral = peak_speed ** 2 * abs(tan(inputs["steering_rad"])) / WHEELBASE_M
        if peak_speed > MAX_SPEED_M_S or lateral > MAX_LATERAL_M_S2:
            raise ValueError("Motion outside low-speed reference model envelope")
        self.state = candidate
        return asdict(candidate)


def run_motion(plan):
    """Run a fresh deterministic host graph; return no result on partial failure."""
    admitted = validate_plan(plan)
    definition = graph(len(admitted["commands"]))
    master = GraphMaster(definition, {"controller": SpeedController(), "plant": MotionPlant()})
    master.start()
    for command in admitted["commands"]:
        master.step({"controller": {"target_m_s": command["target_m_s"]},
                     "plant": {"steering_rad": command["steering_rad"],
                               "grade_rad": command["grade_rad"]}})
    record = {"schema": "zarc.studio-motion-run/1", "plan": admitted,
              "graph": definition, "graph_run": master.report(),
              "parameters": asdict(PARAMETERS), "wheelbase_m": WHEELBASE_M,
              "controller": {"gain_n_per_m_s": GAIN, "max_drive_n": DRIVE_LIMIT_N,
                             "max_brake_n": BRAKE_LIMIT_N},
              "limits": {"max_speed_m_s": MAX_SPEED_M_S,
                         "max_lateral_acceleration_m_s2": MAX_LATERAL_M_S2},
              "scope": "HOST_FUNCTIONAL_CONTROL_AND_LOW_SLIP_PLANT",
              "native_execution": "NOT RUN", "wire_execution": "NOT RUN",
              "physical_correlation": "NOT RUN", "acceptance": "NOT RUN",
              "conformance": "C0"}
    return {"record": record, "record_sha256": sha256_object(record)}
