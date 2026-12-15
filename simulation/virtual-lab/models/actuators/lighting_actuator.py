"""Candidate host-side lighting model for the virtual laboratory.

Brightness and colour temperature are numbers on the development host. The
model executes no target instruction, drives no lamp and admits nothing.
"""
# SPDX-License-Identifier: Apache-2.0
from .base_actuator import ActuatorModel


class LightingActuator(ActuatorModel):
    """Candidate lighting output model (LED or bulb) with brightness control."""

    def __init__(self, actuator_id: str, max_power_watts: float = 55.0):
        super().__init__(
            actuator_id=actuator_id,
            actuator_type="LIGHTING",
            max_power_watts=max_power_watts
        )
        self._brightness: float = 0.0  # 0.0 to 1.0
        self._color_temp: int = 5000  # Correlated colour temperature in kelvin

    def _get_feedback(self) -> float:
        """Get brightness feedback."""
        if self._fault_injected and self._fault_type == "OPEN_CIRCUIT":
            return 0.0
        return self._duty_cycle

    @property
    def brightness(self) -> float:
        """Get current brightness."""
        return self._get_feedback()

    def set_color_temperature(self, kelvin: int) -> None:
        """Set the colour temperature in kelvin, clamped to 2700 to 6500."""
        self._color_temp = max(2700, min(6500, kelvin))
