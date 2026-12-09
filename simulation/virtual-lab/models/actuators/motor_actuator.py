"""Candidate host-side motor model for the virtual laboratory.

Speed and position are numbers on the development host derived from the declared
duty, direction and load terms below. The model executes no target instruction,
drives no motor and admits nothing.
"""
# SPDX-License-Identifier: MIT
from .base_actuator import ActuatorModel


class MotorActuator(ActuatorModel):
    """Candidate DC motor model with position and speed feedback."""

    def __init__(
        self,
        actuator_id: str,
        max_power_watts: float = 100.0,
        max_speed_rpm: float = 100.0,
        max_position: float = 100.0
    ):
        super().__init__(
            actuator_id=actuator_id,
            actuator_type="MOTOR",
            max_power_watts=max_power_watts
        )
        self._max_speed_rpm = max_speed_rpm
        self._max_position = max_position
        self._position: float = 0.0
        self._speed_rpm: float = 0.0
        self._direction: int = 1  # 1 for forward, -1 for reverse
        self._load_torque: float = 0.1  # Normalized load
        self._stall_torque: float = 1.0
        self._no_load_speed: float = max_speed_rpm

    def set_direction(self, direction: int) -> None:
        """Set motor direction (1=forward, -1=reverse)."""
        self._direction = 1 if direction >= 0 else -1

    def _get_feedback(self) -> float:
        """Get position feedback."""
        if self._fault_injected and self._fault_type == "OPEN_CIRCUIT":
            return 0.0
        return self._position

    @property
    def position(self) -> float:
        """Get current position."""
        return self._position

    @property
    def speed_rpm(self) -> float:
        """Get current speed in RPM."""
        return self._speed_rpm

    def set_load(self, load_torque: float) -> None:
        """Set load torque (0.0 to 1.0 normalized)."""
        self._load_torque = max(0.0, min(1.0, load_torque))

    def update(self, dt: float) -> None:
        """Advance the model by ``dt`` seconds."""
        super().update(dt)

        if self._fault_injected:
            if self._fault_type in ("STUCK", "OPEN_CIRCUIT"):
                self._speed_rpm = 0.0
                return

        if not self._enabled:
            # Coast to stop
            self._speed_rpm *= 0.95
            if abs(self._speed_rpm) < 0.1:
                self._speed_rpm = 0.0
        else:
            # Motor speed based on duty cycle and load
            target_speed = self._no_load_speed * self._duty_cycle * self._direction
            speed_drop = self._load_torque * self._stall_torque * self._duty_cycle * 0.3
            self._speed_rpm = target_speed * (1.0 - speed_drop)

        # Signed speed integrated over dt, scaled so ten revolutions move the
        # mechanism across the full declared position range.
        position_delta = (self._speed_rpm / 60.0) * dt * (self._max_position / 10.0)
        self._position += position_delta
        self._position = max(0.0, min(self._max_position, self._position))

    def to_dict(self) -> dict:
        """Export motor state to dictionary."""
        data = super().to_dict()
        data.update({
            "position": self._position,
            "speed_rpm": self._speed_rpm,
            "direction": self._direction,
            "load_torque": self._load_torque
        })
        return data
