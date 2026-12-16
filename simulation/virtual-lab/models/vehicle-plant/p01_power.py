# SPDX-License-Identifier: Apache-2.0
"""Selected low-voltage power-domain model, fixed 100 ms logical boundaries.

The load responds to the previous electrical plant observation, not an
assumed hardware-ready signal. This is simulation-only. Current, timing
and thresholds are uncalibrated bench assumptions, not physical allocations.
"""
from dataclasses import asdict, dataclass
from enum import Enum
from p01_vehicle import Parameters, VehiclePlant, Command, STEP_MS, bounded


class Mode(str, Enum):
    OFF = "OFF"
    STARTING = "STARTING"
    ACTIVE = "ACTIVE"
    SLEEP = "SLEEP"
    BROWNOUT = "BROWNOUT"


class Request(str, Enum):
    OFF = "OFF"
    SLEEP = "SLEEP"
    WAKE = "WAKE"


@dataclass(frozen=True)
class PowerSpec:
    minimum_mv: int = 10500
    recovery_mv: int = 11500
    startup_ticks: int = 3
    sleep_ma: int = 20
    startup_ma: int = 2000
    active_ma: int = 1000

    def __post_init__(self):
        bounded("minimum_mv", self.minimum_mv, 1, 1000000)
        bounded("recovery_mv", self.recovery_mv, 1, 1000000)
        bounded("startup_ticks", self.startup_ticks, 1, 10000)
        for name in ("sleep_ma", "startup_ma", "active_ma"):
            bounded(name, getattr(self, name), 0, 100000)
        if self.minimum_mv >= self.recovery_mv or not self.sleep_ma <= self.active_ma <= self.startup_ma:
            raise ValueError("invalid power thresholds or load allocation")


@dataclass(frozen=True)
class DomainObservation:
    tick: int
    mode: Mode
    requested_load_ma: int
    ready: bool
    supply_mv: int | None
    startup_elapsed: int


class PowerDomain:
    def __init__(self, spec):
        if not isinstance(spec, PowerSpec):
            raise TypeError("expected PowerSpec")
        self.spec = spec
        self.mode = Mode.OFF
        self.elapsed = 0
        self.tick = -1

    def step(self, tick, request, supply_mv):
        bounded("tick", tick, 0, 2**63-1)
        if tick != self.tick+1 or not isinstance(request, Request):
            raise ValueError("invalid domain boundary or request")
        if supply_mv is not None:
            bounded("supply_mv", supply_mv, 0, 10**9)
        p = self.spec
        self.tick = tick
        # Explicit OFF clears the latched refusal, but a subsequent WAKE
        # still needs a known recovered supply.
        if request is Request.OFF:
            self.mode, self.elapsed = Mode.OFF, 0
        elif self.mode is Mode.BROWNOUT:
            pass
        elif supply_mv is None or supply_mv < p.minimum_mv:
            self.mode, self.elapsed = Mode.BROWNOUT, 0
        elif request is Request.SLEEP:
            if self.mode is not Mode.OFF:
                self.mode, self.elapsed = Mode.SLEEP, 0
        elif self.mode in (Mode.OFF, Mode.SLEEP):
            if supply_mv >= p.recovery_mv:
                self.mode, self.elapsed = Mode.STARTING, 1
        elif self.mode is Mode.STARTING:
            self.elapsed += 1
            if self.elapsed > p.startup_ticks:
                self.mode = Mode.ACTIVE
        loads = {Mode.OFF:0, Mode.BROWNOUT:0, Mode.SLEEP:p.sleep_ma,
                 Mode.STARTING:p.startup_ma, Mode.ACTIVE:p.active_ma}
        return DomainObservation(tick,self.mode,loads[self.mode],self.mode is Mode.ACTIVE,
                                 supply_mv,self.elapsed)


class PowerPlant:
    """Couple a domain and the existing electrical plant via one-step feedback.

    This model has no authority over a real ECU or actuator. The plant's
    baseline current remains allocated even when the modeled domain is OFF.
    """
    def __init__(self, power=None, battery=None, initial_soc=1000):
        self.domain = PowerDomain(PowerSpec() if power is None else power)
        self.plant = VehiclePlant(Parameters() if battery is None else battery, initial_soc)
        self.supply = None
        self.tick = 0

    def advance(self, request, external_load_ma=0):
        if not isinstance(request, Request):
            raise ValueError("explicit power request required")
        bounded("external_load_ma", external_load_ma, 0, 100000)
        if external_load_ma+max(self.domain.spec.startup_ma,self.domain.spec.active_ma,
                                self.domain.spec.sleep_ma)>100000:
            raise ValueError("combined load exceeds plant allocation")
        domain = self.domain.step(self.tick,request,self.supply)
        power = self.plant.step(Command(auxiliary_ma=external_load_ma+domain.requested_load_ma))
        self.supply = power.terminal_mv if power.auxiliary_powered else 0
        result={"logical_ms":(self.tick+1)*STEP_MS,"domain":asdict(domain),"plant":asdict(power),
                "scope":"SIMULATION_ONLY","acceptance":"NOT RUN"}
        self.tick += 1
        return result
