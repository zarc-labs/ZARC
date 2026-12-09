"""Fan actuator model for virtual hardware lab."""
# SPDX-License-Identifier: MIT
from .base_actuator import ActuatorModel


class FanActuator(ActuatorModel):
    """Cooling fan actuator with speed feedback."""
    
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
    
    def update(self, dt: float) -> None:
        """Update fan state with physics simulation."""
        super().update(dt)
        
        if self._fault_injected:
            if self._fault_type in ["OPEN_CIRCUIT", "STUCK"]:
                self._speed_rpm = 0.0
                self._airflow_cfm = 0.0
                return
        
        if not self._enabled:
            # Coast to stop
            self._speed_rpm *= 0.90
            if self._speed_rpm < 10.0:
                self._speed_rpm = 0.0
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
