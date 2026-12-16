"""Candidate host-side temperature model for the virtual laboratory.

All temperatures in this module are degrees Celsius, matching the declared
``unit``. The model runs on the development host only: it executes no target
instruction, stands in for no driver and admits nothing.

Two independent constants are declared because the arithmetic needs two:
``_thermal_time_constant_s`` sets how fast the model approaches its target and
``_heat_capacity_j_per_c`` converts heating energy in joules into a temperature
rise in degrees Celsius.
"""
# SPDX-License-Identifier: Apache-2.0
import math
from .base_sensor import SensorModel


class TemperatureSensor(SensorModel):
    """Candidate temperature sensor model with first-order thermal behaviour."""

    def __init__(self, sensor_id: str, min_temp: float = -40.0, max_temp: float = 150.0,
                 noise_seed: int = 0):
        super().__init__(
            sensor_id=sensor_id,
            sensor_type="TEMPERATURE",
            unit="°C",
            min_value=min_temp,
            max_value=max_temp,
            resolution=0.5,
            update_rate_hz=1.0,
            noise_seed=noise_seed
        )
        self._thermal_time_constant_s: float = 10.0  # Seconds
        self._heat_capacity_j_per_c: float = 50.0  # Joules per degree Celsius
        self._ambient_temp: float = 25.0  # Degrees Celsius
        self._target_temp: float = 25.0  # Degrees Celsius

    def set_ambient_temperature(self, temp: float) -> None:
        """Set the ambient temperature in degrees Celsius."""
        self._ambient_temp = temp

    def _set_target(self, temp: float) -> None:
        """Store the target inside the declared range and apply it."""
        self._target_temp = max(self.min_value, min(self.max_value, temp))
        self.set_stimulus(self._target_temp)

    def apply_heating(self, power_watts: float, duration_seconds: float) -> None:
        """Accumulate a heating pulse into the target temperature.

        ``power_watts * duration_seconds`` is energy in joules; dividing by the
        declared heat capacity in joules per degree Celsius leaves a rise in
        degrees Celsius, which is the unit the model works in.
        """
        energy_joules = power_watts * duration_seconds
        temp_rise = energy_joules / self._heat_capacity_j_per_c
        self._set_target(self._current_value + temp_rise)

    def apply_cooling(self, factor: float = 0.1) -> None:
        """Move the target a fraction of the way back to ambient."""
        temp_diff = self._current_value - self._ambient_temp
        self._set_target(self._current_value - (temp_diff * factor))

    def update_thermal(self, dt: float) -> None:
        """Advance the model toward the target over ``dt`` seconds."""
        # Exponential approach to target
        alpha = 1.0 - (math.exp(-dt / self._thermal_time_constant_s))
        self._current_value += (self._target_temp - self._current_value) * alpha
