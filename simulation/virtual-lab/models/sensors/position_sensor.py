"""Position sensor model for virtual hardware lab."""
# SPDX-License-Identifier: MIT
from .base_sensor import SensorModel


class PositionSensor(SensorModel):
    """Position sensor for window, door, or valve position feedback."""
    
    def __init__(self, sensor_id: str, max_position: float = 100.0, unit: str = "%"):
        super().__init__(
            sensor_id=sensor_id,
            sensor_type="POSITION",
            unit=unit,
            min_value=0.0,
            max_value=max_position,
            resolution=0.1,
            update_rate_hz=50.0
        )
        self._velocity: float = 0.0  # units/second
        self._target_position: float = 0.0
    
    def set_target_position(self, position: float) -> None:
        """Set target position for motion simulation."""
        self._target_position = max(self.min_value, min(self.max_value, position))
    
    def update_position(self, dt: float) -> None:
        """Update position based on velocity and time delta."""
        # Move toward target at current velocity
        if abs(self._target_position - self._current_value) < 0.1:
            self._current_value = self._target_position
            self._velocity = 0.0
        else:
            direction = 1.0 if self._target_position > self._current_value else -1.0
            self._current_value += direction * abs(self._velocity) * dt
            self._current_value = max(self.min_value, min(self.max_value, self._current_value))
    
    def set_velocity(self, velocity: float) -> None:
        """Set motion velocity."""
        self._velocity = velocity
