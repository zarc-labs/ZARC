# SPDX-License-Identifier: MIT
"""Deterministic bounded motor thermal-load reference model, not vehicle physics.

One logical tick is one second. The selected plant receives independently
observed binary enable and verified 50% PWM duty; a normalized temperature
maps linearly to a 0..3.3 V sensor output.
"""
from dataclasses import dataclass

STEP_MS = 1000
MAX_MV = 3300
@dataclass
class ThermalLoad:
    millivolts: int = 0

    def __post_init__(self):
        if type(self.millivolts) is not int or not 0 <= self.millivolts <= MAX_MV:
            raise ValueError("invalid initial thermal state")

    def step(self, duty_permille):
        if type(duty_permille) is not int or duty_permille not in (0, 500):
            raise ValueError("unsupported observed actuator duty")
        delta = 800 if duty_permille == 500 else -600
        self.millivolts = min(MAX_MV, max(0, self.millivolts + delta))
        return self.millivolts * 1000
