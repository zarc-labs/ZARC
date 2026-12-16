# SPDX-License-Identifier: Apache-2.0
"""Deterministic, simulation-only P01 electrical and longitudinal plant.

Fixed 100 ms logical step; integer units throughout. Parameters are bench
assumptions, not measured vehicle data or production control limits.
No native ECU, battery protection, physical timing or acceptance is implied.
"""
from dataclasses import dataclass

STEP_MS = 100
UC_PER_MAH = 3_600_000


def bounded(name, value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in [{low}, {high}]")
    return value


@dataclass(frozen=True)
class Parameters:
    capacity_mah: int = 50_000
    empty_mv: int = 11_000
    full_mv: int = 13_000
    resistance_mohm: int = 30
    minimum_mv: int = 10_000
    idle_ma: int = 1_000
    traction_ma: int = 100_000
    mass_kg: int = 1_500
    drive_force_mn: int = 3_000_000
    brake_force_mn: int = 6_000_000
    rolling_force_mn: int = 150_000

    def __post_init__(self):
        for name in self.__dataclass_fields__:
            bounded(name, getattr(self, name), 1, 100_000_000)
        if not self.minimum_mv < self.empty_mv < self.full_mv:
            raise ValueError("invalid voltage limits")


@dataclass(frozen=True)
class Command:
    drive_permille: int = 0
    brake_permille: int = 0
    auxiliary_ma: int = 0

    def __post_init__(self):
        bounded("drive_permille", self.drive_permille, 0, 1000)
        bounded("brake_permille", self.brake_permille, 0, 1000)
        bounded("auxiliary_ma", self.auxiliary_ma, 0, 100_000)


@dataclass(frozen=True)
class Observation:
    step: int
    logical_ms: int
    charge_uc: int
    soc_permille: int
    terminal_mv: int
    current_ma: int
    speed_mm_s: int
    distance_mm: int
    traction_admitted: bool
    auxiliary_powered: bool
    requested_load_undervoltage: bool


class VehiclePlant:
    def __init__(self, parameters=None, initial_soc_permille=1000):
        self.p = parameters if parameters is not None else Parameters()
        if not isinstance(self.p, Parameters):
            raise TypeError("expected Parameters")
        bounded("initial_soc_permille", initial_soc_permille, 0, 1000)
        self.capacity_uc = self.p.capacity_mah * UC_PER_MAH
        self.charge_uc = self.capacity_uc * initial_soc_permille // 1000
        self.speed_mm_s = 0
        self.distance_um = 0
        self.step_count = 0

    def _loaded_voltage(self, current_ma):
        p = self.p
        ocv = p.empty_mv + (p.full_mv - p.empty_mv) * self.charge_uc // self.capacity_uc
        return max(0, ocv - current_ma * p.resistance_mohm // 1000)

    def _can_supply(self, current_ma):
        return (self.charge_uc > 0
                and self.charge_uc >= current_ma * STEP_MS
                and self._loaded_voltage(current_ma) >= self.p.minimum_mv)

    def step(self, command):
        if not isinstance(command, Command):
            raise TypeError("expected Command")
        p = self.p
        # Brake takes precedence; no regenerative charging in this model.
        drive = command.drive_permille if not command.brake_permille else 0
        base_current = p.idle_ma + command.auxiliary_ma
        requested_current = base_current + p.traction_ma * drive // 1000
        requested_ok = self._can_supply(requested_current)
        base_ok = self._can_supply(base_current)
        traction = bool(drive and requested_ok)
        powered = requested_ok or base_ok
        current = requested_current if requested_ok else base_current if base_ok else 0
        voltage = self._loaded_voltage(current) if powered else 0
        self.charge_uc = max(0, self.charge_uc - current * STEP_MS)

        force = (p.drive_force_mn * drive // 1000 if traction else 0)
        force -= p.brake_force_mn * command.brake_permille // 1000
        if self.speed_mm_s > 0 or force > 0:
            force -= p.rolling_force_mn
        # Trapezoidal distance; forward-only model, no reverse/grade/aerodynamics.
        old_speed = self.speed_mm_s
        self.speed_mm_s = max(0, old_speed + force * STEP_MS // (1000 * p.mass_kg))
        self.distance_um += (old_speed + self.speed_mm_s) * STEP_MS // 2
        self.step_count += 1
        return Observation(
            self.step_count, self.step_count * STEP_MS, self.charge_uc,
            self.charge_uc * 1000 // self.capacity_uc, voltage, current,
            self.speed_mm_s, self.distance_um // 1000, traction, powered,
            not requested_ok,
        )
