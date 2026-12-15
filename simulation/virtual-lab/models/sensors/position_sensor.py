"""Candidate host-side position model for the virtual laboratory.

The model reports a position in the declared unit and moves it with a signed
velocity: positive opens (or drives up) and negative closes (or drives down).
It runs on the development host only, executes no target instruction and
admits nothing.
"""
# SPDX-License-Identifier: Apache-2.0
from .base_sensor import SensorModel


class PositionSensor(SensorModel):
    """Candidate position sensor model for window, door or valve feedback."""

    def __init__(self, sensor_id: str, max_position: float = 100.0, unit: str = "%",
                 noise_seed: int = 0):
        super().__init__(
            sensor_id=sensor_id,
            sensor_type="POSITION",
            unit=unit,
            min_value=0.0,
            max_value=max_position,
            resolution=0.1,
            update_rate_hz=50.0,
            noise_seed=noise_seed
        )
        self._velocity: float = 0.0  # Signed units/second
        self._target_position: float = 0.0

    def set_target_position(self, position: float) -> None:
        """Set the position the mechanism is commanded toward."""
        self._target_position = max(self.min_value, min(self.max_value, position))

    def set_velocity(self, velocity: float) -> None:
        """Set signed motion velocity in units per second.

        The sign selects the direction of travel, so an opening and a closing
        movement stay distinguishable in the reported position.
        """
        self._velocity = velocity

    def update_position(self, dt: float) -> None:
        """Advance the position by the signed velocity over ``dt`` seconds."""
        if abs(self._target_position - self._current_value) < 0.1:
            self._current_value = self._target_position
            self._velocity = 0.0
            return

        # The velocity sign carries the direction; it must not be discarded.
        step = self._velocity * dt
        if step == 0.0:
            return

        remaining = self._target_position - self._current_value
        if step * remaining < 0.0:
            # The mechanism does not drive away from its commanded target.
            return
        if abs(step) >= abs(remaining):
            step = remaining

        self._current_value += step
        self._current_value = max(self.min_value, min(self.max_value, self._current_value))
