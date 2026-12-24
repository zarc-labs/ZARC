"""Deterministic, isolated functional co-simulation and read-only observation fixture."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from copy import deepcopy
from engineering.local_exchange.serialization import sha256_object
from ._utilities import require_bounded_integer

SCHEMA = "zarc.closed-loop-scenario/1"
MODEL = "zarc.longitudinal-fixture/1"
STEP_MS = 100
MAX_STEPS = 1000
MAX_SPEED = 40000
MAX_ACCEL = 2000
LIMITS = (
    "integer longitudinal point model; no tire, road geometry or traffic dynamics",
    "logical clock only; no native firmware or independent solver execution",
    "synthetic sensor and controller; no physical or native timing correlation",
    "private fixture signals; no VSS, FMI, SSP, XIL or ASAM conformance",
)


def _integer(value, low, high, field):
    return require_bounded_integer(value, low, high, f'{field} outside declared range')



def validate_scenario(value):
    """Validate the portable logical stimulus before allocating a run."""
    if type(value) is not dict or set(value) != {
        "schema", "seed", "steps", "initial_speed_mm_s",
        "targets_mm_s", "sensor_unavailable_steps"
    } or value["schema"] != SCHEMA:
        raise ValueError("unsupported scenario schema")
    count = _integer(value["steps"], 1, MAX_STEPS, "steps")
    _integer(value["seed"], 0, 0xffffffff, "seed")
    _integer(value["initial_speed_mm_s"], 0, MAX_SPEED, "initial speed")
    targets = value["targets_mm_s"]
    if type(targets) is not list or len(targets) != count:
        raise ValueError("one target per logical step required")
    for item in targets:
        _integer(item, 0, MAX_SPEED, "target speed")
    missing = value["sensor_unavailable_steps"]
    if type(missing) is not list or len(missing) > count:
        raise ValueError("invalid unavailable-step inventory")
    for item in missing:
        _integer(item, 0, count - 1, "unavailable step")
    if missing != sorted(set(missing)):
        raise ValueError("unavailable steps must be unique and ordered")
    return deepcopy(value)


class ClosedLoopScenario:
    """One clock owner; ordered sensor, controller, plant and twin phases.

    This is a functional fixture, not an adapter for external simulators.
    Every observation is a copy and the twin has no command operation.
    """

    def __init__(self, scenario):
        self._scenario = validate_scenario(scenario)
        self._identity = sha256_object(self._scenario)
        self._epoch = -1
        self.reset()

    def reset(self):
        self._epoch += 1
        self._step = 0
        self._speed = self._scenario["initial_speed_mm_s"]
        self._position = 0
        self._noise = self._scenario["seed"]
        self._last = None
        self._state = "CONFIGURED"

    def start(self):
        if self._state != "CONFIGURED":
            raise ValueError("reset before starting")
        self._state = "RUNNING"

    def observe(self):
        return deepcopy({"state": self._state, "epoch": self._epoch,
                         "logical_time_ms": self._step * STEP_MS,
                         "observation": self._last,
                         "reverse_authority": False})

    def step(self):
        if self._state != "RUNNING":
            raise ValueError("step requires a running scenario")
        i = self._step
        # Explicit PRNG algorithm avoids dependence on host random state.
        self._noise = (1664525 * self._noise + 1013904223) & 0xffffffff
        unavailable = i in self._scenario["sensor_unavailable_steps"]
        sensed = None if unavailable else max(
            0, min(MAX_SPEED, self._speed + self._noise % 21 - 10))
        target = self._scenario["targets_mm_s"][i]
        # An unavailable sensor selects a defined zero-acceleration fixture
        # response, NOT an assertion about a real vehicle's safe state.
        command = 0 if sensed is None else max(
            -MAX_ACCEL, min(MAX_ACCEL, (target - sensed) * 2))
        old_speed = self._speed
        self._speed = max(0, min(MAX_SPEED,
                                 old_speed + command * STEP_MS // 1000))
        self._position += (old_speed + self._speed) * STEP_MS // 2000
        self._step += 1
        signals = [
            {"id": "Zarc.Bench.TargetSpeed", "unit": "mm/s",
             "value": target, "quality": "SCENARIO_INPUT", "source": "scenario",
             "logical_time_ms": i * STEP_MS},
            {"id": "Zarc.Bench.SensorSpeed", "unit": "mm/s",
             "value": sensed, "quality": "UNAVAILABLE" if unavailable else "SIMULATED",
             "source": "sensor-model", "logical_time_ms": i * STEP_MS},
            {"id": "Zarc.Bench.AccelerationCommand", "unit": "mm/s2",
             "value": command, "quality": "SIMULATED_COMMAND", "source": "controller-model",
             "logical_time_ms": i * STEP_MS},
            {"id": "Zarc.Bench.PlantSpeed", "unit": "mm/s",
             "value": self._speed, "quality": "SIMULATED", "source": "plant-model",
             "logical_time_ms": self._step * STEP_MS},
            {"id": "Zarc.Bench.PlantPosition", "unit": "mm",
             "value": self._position, "quality": "SIMULATED", "source": "plant-model",
             "logical_time_ms": self._step * STEP_MS},
        ]
        self._last = {"schema": "zarc.closed-loop-observation/1",
                      "sequence": i, "epoch": self._epoch,
                      "logical_time_ms": self._step * STEP_MS,
                      "model": MODEL, "scenario_sha256": self._identity,
                      "clock": "SINGLE_LOGICAL_AUTHORITY",
                      "phase_order": ["sensor", "controller", "plant", "observation"],
                      "mode": "FUNCTIONAL_SIMULATION", "freshness": "LOGICAL_ONLY",
                      "reverse_authority": False, "signals": signals}
        if self._step == self._scenario["steps"]:
            self._state = "COMPLETED"
        return self.observe()


def run_scenario(scenario):
    """Run a bounded scenario with reproducible, digest-bound observations."""
    session = ClosedLoopScenario(scenario)
    session.start()
    frames = []
    while session.observe()["state"] == "RUNNING":
        frames.append(session.step()["observation"])
    record = {"schema": "zarc.closed-loop-run/1", "model": MODEL,
              "scenario": validate_scenario(scenario),
              "step_ms": STEP_MS, "frames": frames, "limitations": list(LIMITS),
              "native_execution": "NOT RUN", "independent_interoperability": "NOT RUN",
              "physical_correlation": "NOT RUN", "acceptance": "NOT RUN",
              "conformance": "C0"}
    return {"record": record, "record_sha256": sha256_object(record)}


def verify_replay(scenario, envelope):
    """Check integrity AND independently regenerate the local functional record."""
    if type(envelope) is not dict or set(envelope) != {"record", "record_sha256"}:
        raise ValueError("invalid run envelope")
    expected = run_scenario(scenario)
    if (envelope["record_sha256"] != sha256_object(envelope["record"])
            or envelope["record_sha256"] != expected["record_sha256"]
            or envelope != expected):
        raise ValueError("run integrity or deterministic replay mismatch")
    return {"functional_replay": "MATCH", "native_execution": "NOT RUN",
            "independent_interoperability": "NOT RUN", "acceptance": "NOT RUN"}
