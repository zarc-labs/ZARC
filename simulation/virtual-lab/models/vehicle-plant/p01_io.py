# SPDX-License-Identifier: Apache-2.0
"""Fixed-step simulation-only sensor and actuator primitives.
No device access, physical controller or production calibration.
"""
from dataclasses import dataclass
from enum import Enum

from p01_vehicle import bounded


class Quality(str, Enum):
    VALID = "VALID"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    STALE = "STALE"
    UNAVAILABLE = "UNAVAILABLE"


class SensorFault(str, Enum):
    NONE = "NONE"
    DISCONNECTED = "DISCONNECTED"
    FROZEN = "FROZEN"


@dataclass(frozen=True)
class SensorSpec:
    minimum: int
    maximum: int
    bits: int
    period_ticks: int = 1
    freshness_ticks: int = 2
    bias: int = 0

    def __post_init__(self):
        bounded("minimum", self.minimum, -10**9, 10**9)
        bounded("maximum", self.maximum, -10**9, 10**9)
        bounded("bits", self.bits, 1, 24)
        bounded("period_ticks", self.period_ticks, 1, 10000)
        bounded("freshness_ticks", self.freshness_ticks, 1, 10000)
        bounded("bias", self.bias, -10**9, 10**9)
        if self.minimum >= self.maximum:
            raise ValueError("invalid sensor range")


@dataclass(frozen=True)
class Sample:
    tick: int
    sequence: int
    raw: int | None
    quality: Quality


class Sensor:
    def __init__(self, spec):
        if not isinstance(spec, SensorSpec):
            raise TypeError("expected SensorSpec")
        self.spec = spec
        self.last = None
        self.sequence = 0
        self.tick = -1

    def observe(self, tick, physical, fault=SensorFault.NONE):
        bounded("tick", tick, 0, 2**63-1)
        bounded("physical", physical, -10**9, 10**9)
        if not isinstance(fault, SensorFault) or tick <= self.tick:
            raise ValueError("invalid sensor fault or non-increasing tick")
        self.tick = tick
        p = self.spec
        if fault is SensorFault.DISCONNECTED:
            self.last = None
            return Sample(tick, self.sequence, None, Quality.UNAVAILABLE)
        if fault is SensorFault.NONE and tick % p.period_ticks == 0:
            value = physical + p.bias
            clipped = max(p.minimum, min(p.maximum, value))
            raw = ((clipped-p.minimum)*((1<<p.bits)-1)+(p.maximum-p.minimum)//2)//(p.maximum-p.minimum)
            self.sequence += 1
            q = Quality.VALID if clipped == value else Quality.OUT_OF_RANGE
            self.last = Sample(tick, self.sequence, raw, q)
        if self.last is None:
            return Sample(tick, self.sequence, None, Quality.UNAVAILABLE)
        if tick-self.last.tick >= p.freshness_ticks:
            return Sample(self.last.tick, self.last.sequence, self.last.raw, Quality.STALE)
        return self.last


class ActuatorFault(str, Enum):
    NONE = "NONE"
    DISCONNECTED = "DISCONNECTED"
    STUCK = "STUCK"


@dataclass(frozen=True)
class ActuatorSpec:
    rise_per_tick: int
    fall_per_tick: int
    freshness_ticks: int
    nominal_current_ma: int

    def __post_init__(self):
        for name in ("rise_per_tick", "fall_per_tick"):
            bounded(name, getattr(self, name), 1, 1000)
        bounded("freshness_ticks", self.freshness_ticks, 1, 10000)
        bounded("nominal_current_ma", self.nominal_current_ma, 0, 100000)


@dataclass(frozen=True)
class ActuatorState:
    tick: int
    requested: int
    position: int
    current_ma: int
    fresh: bool
    fault: ActuatorFault


class Actuator:
    def __init__(self, spec):
        if not isinstance(spec, ActuatorSpec):
            raise TypeError("expected ActuatorSpec")
        self.spec = spec
        self.tick = -1
        self.command_tick = -1
        self.requested = 0
        self.position = 0

    def advance(self, tick, command=None, fault=ActuatorFault.NONE):
        bounded("tick", tick, 0, 2**63-1)
        if tick != self.tick+1 or not isinstance(fault, ActuatorFault):
            raise ValueError("invalid actuator tick or fault")
        if command is not None:
            bounded("command", command, 0, 1000)
            self.requested, self.command_tick = command, tick
        self.tick = tick
        fresh = self.command_tick >= 0 and tick-self.command_tick < self.spec.freshness_ticks
        target = self.requested if fresh else 0
        if fault is ActuatorFault.DISCONNECTED:
            self.position = 0
        elif fault is ActuatorFault.NONE:
            delta = target-self.position
            self.position += max(-self.spec.fall_per_tick, min(self.spec.rise_per_tick, delta))
        current = self.position*self.spec.nominal_current_ma//1000
        return ActuatorState(tick, self.requested, self.position, current, fresh, fault)
