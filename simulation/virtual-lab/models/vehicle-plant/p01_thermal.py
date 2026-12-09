# SPDX-License-Identifier: MIT
"""Deterministic bounded motor thermal-load reference model, not vehicle physics.

One logical tick is one second. The selected plant receives independently
observed binary enable and verified 50% PWM duty; a normalized temperature
maps linearly to a 0..3.3 V sensor output.
"""
from dataclasses import dataclass

STEP_MS = 1000
MAX_MV = 3300
ADC_FULL_SCALE = 65535
# Observed enable states of the selected plant campaign, one grant per tick.
GRANT_OUTPUTS = (1, 1, 1, 0, 0, 0, 1)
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

def adc_counts(voltage_uv):
    """Converter counts this model expects for a sensor voltage."""
    return round(voltage_uv * ADC_FULL_SCALE / (MAX_MV * 1000))

def expected_grants(outputs=GRANT_OUTPUTS):
    """Declare what a grant run must record, derived by stepping this model.

    The oracles read their expectations from here so a changed campaign cannot
    leave a separate hard-coded table behind still asserting the old behaviour.
    """
    if not outputs or any(type(v) is not int or v not in (0, 1) for v in outputs):
        raise ValueError("invalid grant campaign")
    load = ThermalLoad()
    grants = []
    for tick, output in enumerate(outputs, 1):
        voltage_uv = load.millivolts * 1000
        grants.append({"step": tick, "logical_ms": tick * STEP_MS, "output": output,
                       "bits": 3 * output, "adc": adc_counts(voltage_uv),
                       "voltage_uv": voltage_uv,
                       "next_voltage_uv": load.step(500 if output else 0)})
    return tuple(grants)
