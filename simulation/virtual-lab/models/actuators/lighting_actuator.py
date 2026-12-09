"""Lighting actuator model for virtual hardware lab."""
# SPDX-License-Identifier: MIT
from .base_actuator import ActuatorModel


class LightingActuator(ActuatorModel):
    """Lighting actuator (LED or bulb) with brightness control."""
    
    def __init__(self, actuator_id: str, max_power_watts: float = 55.0):
        super().__init__(
            actuator_id=actuator_id,
            actuator_type="LIGHTING",
            max_power_watts=max_power_watts
        )
        self._brightness: float = 0.0  # 0.0 to 1.0
        self._color_temp: int = 5000  # Kelvin
    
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
        """Set color temperature (for RGB/adjustable lights)."""
        self._color_temp = max(2700, min(6500, kelvin))
