# SPDX-License-Identifier: Apache-2.0
"""Deterministic bounded motor thermal-load reference model, not vehicle physics.

One logical tick is one second. The selected plant receives independently
observed binary enable and verified 50% PWM duty; a normalized temperature
maps linearly to a 0..3.3 V sensor output.
"""
from dataclasses import dataclass

STEP_MS = 1000
MAX_MV = 3300
ADC_FULL_SCALE = 65535
SUSTAINED_SCHEMA = "zarc.p01-sustained-demand/1"
MAX_SUSTAINED_GRANTS = 3600
MAX_SUSTAINED_SCENARIO_BYTES = 256 * 1024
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



def validate_scenario(value):
    """Bounded pre-run demand schedule for the selected two-zone plant."""
    if type(value) is not dict or set(value) != {"schema", "demands"} or value["schema"] not in ("zarc.p01-demand/1", SUSTAINED_SCHEMA):
        raise ValueError("invalid P01 demand scenario")
    demands = value["demands"]
    maximum = 32 if value["schema"] == "zarc.p01-demand/1" else MAX_SUSTAINED_GRANTS
    if type(demands) is not list or not 1 <= len(demands) <= maximum:
        raise ValueError(f"scenario requires 1–{maximum} grants")
    for row in demands:
        if (type(row) is not dict or set(row) != {"front", "rear"}
                or any(type(v) is not int or v not in (0, 1) for v in row.values())):
            raise ValueError("each grant requires binary front and rear demand")
    return {"schema": value["schema"], "demands": [dict(row) for row in demands]}


def read_scenario(path):
    import json
    from pathlib import Path
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate scenario key")
            result[key] = value
        return result
    path = Path(path)
    if not path.is_file() or path.is_symlink() or not 0 < path.stat().st_size <= MAX_SUSTAINED_SCENARIO_BYTES:
        raise ValueError("invalid scenario file")
    raw = path.read_bytes()
    if len(raw) > MAX_SUSTAINED_SCENARIO_BYTES:
        raise ValueError("scenario file exceeds bound")
    value = validate_scenario(json.loads(raw, object_pairs_hook=unique))
    if value["schema"] == "zarc.p01-demand/1" and len(raw) > 8192:
        raise ValueError("short scenario file exceeds bound")
    return value


def scenario_grants(value):
    """Expected observations from the configured demand and selected thermal policy."""
    scenario = validate_scenario(value)
    roles = ("front", "rear")
    loads = {role: ThermalLoad() for role in roles}
    inhibited = dict.fromkeys(roles, False)
    grants = []
    for step, demands in enumerate(scenario["demands"], 1):
        samples, next_voltage = {}, {}
        for role in roles:
            voltage = loads[role].millivolts * 1000
            counts = adc_counts(voltage)
            if counts >= 43690:
                inhibited[role] = True
            elif counts <= 21845:
                inhibited[role] = False
            output = int(bool(demands[role]) and not inhibited[role])
            samples[role] = {"voltage_uv": voltage, "adc": counts,
                             "demand": demands[role], "output": output}
            next_voltage[role] = loads[role].step(500 if output else 0)
        grants.append({"step": step, "logical_ms": step * STEP_MS,
                       "samples": samples, "next_voltage_uv": next_voltage,
                       "bits": samples["front"]["output"] | (samples["rear"]["output"] << 1)})
    return tuple(grants)
