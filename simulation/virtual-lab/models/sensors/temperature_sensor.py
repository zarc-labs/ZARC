"""Temperature sensor model for virtual hardware lab."""
# SPDX-License-Identifier: MIT
from .base_sensor import SensorModel


class TemperatureSensor(SensorModel):
    """Temperature sensor with thermal characteristics."""
    
    def __init__(self, sensor_id: str, min_temp: float = -40.0, max_temp: float = 150.0):
        super().__init__(
            sensor_id=sensor_id,
            sensor_type="TEMPERATURE",
            unit="°C",
            min_value=min_temp,
            max_value=max_temp,
            resolution=0.5,
            update_rate_hz=1.0
        )
        self._thermal_mass: float = 10.0  # Time constant in seconds
        self._ambient_temp: float = 25.0
        self._target_temp: float = 25.0
    
    def set_ambient_temperature(self, temp: float) -> None:
        """Set ambient temperature for thermal simulation."""
        self._ambient_temp = temp
    
    def apply_heating(self, power_watts: float, duration_seconds: float) -> None:
        """Apply heating power with thermal mass simulation."""
        # Simple first-order thermal model
        temp_rise = power_watts * duration_seconds / self._thermal_mass
        self._target_temp = self._current_value + temp_rise
        self.set_stimulus(self._target_temp)
    
    def apply_cooling(self, factor: float = 0.1) -> None:
        """Apply passive cooling toward ambient."""
        temp_diff = self._current_value - self._ambient_temp
        self._target_temp = self._current_value - (temp_diff * factor)
        self.set_stimulus(self._target_temp)
    
    def update_thermal(self, dt: float) -> None:
        """Update thermal state based on time delta."""
        # Exponential approach to target
        alpha = 1.0 - (2.718 ** (-dt / self._thermal_mass))
        self._current_value += (self._target_temp - self._current_value) * alpha
