"""Candidate host-side cooling fan model for the virtual laboratory.

Speed and airflow are numbers on the development host derived from the declared
first-order response below. The model executes no target instruction, spins no
blades and admits nothing.
"""
# SPDX-License-Identifier: MIT
from .base_actuator import ActuatorModel


class FanActuator(ActuatorModel):
    """Candidate cooling fan model with speed feedback."""

    def __init__(
        self,
        actuator_id: str,
        max_power_watts: float = 30.0,
        max_speed_rpm: float = 3000.0
    ):
        super().__init__(
            actuator_id=actuator_id,
            actuator_type="FAN",
            max_power_watts=max_power_watts
        )
        self._max_speed_rpm = max_speed_rpm
        self._speed_rpm: float = 0.0
        self._airflow_cfm: float = 0.0  # Cubic feet per minute

    def _get_feedback(self) -> float:
        """Get speed feedback in RPM."""
        if self._fault_injected and self._fault_type == "OPEN_CIRCUIT":
            return 0.0
        return self._speed_rpm

    @property
    def speed_rpm(self) -> float:
        """Get current speed in RPM."""
        return self._speed_rpm

    @property
    def airflow_cfm(self) -> float:
        """Get current airflow in CFM."""
        return self._airflow_cfm

    def _coast_down(self) -> None:
        """Reduce speed ten percent per update and stop below ten RPM."""
        self._speed_rpm *= 0.90
        if self._speed_rpm < 10.0:
            self._speed_rpm = 0.0

    def update(self, dt: float) -> None:
        """Advance the model by ``dt`` seconds.

        A declared OPEN_CIRCUIT or STUCK fault stops the rotor immediately. An
        OVERTEMP fault is protection: the drive is de-energised (the base model
        returns zero current) and the fan coasts down instead of accelerating
        toward the commanded speed.
        """
        super().update(dt)

        if self._fault_injected and self._fault_type in ("OPEN_CIRCUIT", "STUCK"):
            self._speed_rpm = 0.0
            self._airflow_cfm = 0.0
            return

        protected = self._fault_injected and self._fault_type == "OVERTEMP"
        if not self._enabled or protected:
            # Coast to stop
            self._coast_down()
        else:
            # Fan speed based on duty cycle
            target_speed = self._max_speed_rpm * self._duty_cycle
            # Simple first-order response
            self._speed_rpm += (target_speed - self._speed_rpm) * 0.1

        # Airflow proportional to speed
        self._airflow_cfm = (self._speed_rpm / self._max_speed_rpm) * 50.0

    def to_dict(self) -> dict:
        """Export fan state to dictionary."""
        data = super().to_dict()
        data.update({
            "speed_rpm": self._speed_rpm,
            "airflow_cfm": self._airflow_cfm
        })
        return data
