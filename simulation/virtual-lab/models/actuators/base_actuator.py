"""Base actuator model for virtual hardware lab."""
# SPDX-License-Identifier: MIT
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ActuatorState:
    """Current actuator state."""
    duty_cycle: float  # 0.0 to 1.0
    enabled: bool
    feedback_value: Optional[float] = None
    current_draw: float = 0.0
    temperature: float = 25.0


@dataclass
class ActuatorModel:
    """Base class for all virtual actuators."""
    actuator_id: str
    actuator_type: str
    max_power_watts: float
    nominal_voltage: float = 12.0
    
    # Current state
    _duty_cycle: float = 0.0
    _enabled: bool = False
    _current_draw: float = 0.0
    _temperature: float = 25.0
    _fault_injected: bool = False
    _fault_type: str = ""  # OPEN_CIRCUIT, SHORT_CIRCUIT, STUCK, OVERTEMP
    
    def set_duty_cycle(self, duty: float) -> None:
        """Set PWM duty cycle (0.0 to 1.0)."""
        if not self._fault_injected:
            self._duty_cycle = max(0.0, min(1.0, duty))
            self._enabled = duty > 0.01
    
    def enable(self) -> None:
        """Enable actuator."""
        if not self._fault_injected:
            self._enabled = True
    
    def disable(self) -> None:
        """Disable actuator."""
        self._enabled = False
        self._duty_cycle = 0.0
    
    def inject_fault(self, fault_type: str) -> None:
        """Inject actuator fault."""
        self._fault_injected = True
        self._fault_type = fault_type
    
    def clear_fault(self) -> None:
        """Clear injected fault."""
        self._fault_injected = False
        self._fault_type = ""
    
    def get_state(self) -> ActuatorState:
        """Get current actuator state."""
        return ActuatorState(
            duty_cycle=self._duty_cycle,
            enabled=self._enabled,
            feedback_value=self._get_feedback(),
            current_draw=self._current_draw,
            temperature=self._temperature
        )
    
    def _get_feedback(self) -> Optional[float]:
        """Get feedback value (override in subclasses)."""
        return None
    
    def _calculate_current(self) -> float:
        """Calculate current draw based on duty cycle."""
        if not self._enabled or self._fault_injected:
            return 0.0
        
        if self._fault_type == "OPEN_CIRCUIT":
            return 0.0
        elif self._fault_type == "SHORT_CIRCUIT":
            return self.max_power_watts / self.nominal_voltage * 2.0
        
        # Normal operation
        return (self.max_power_watts / self.nominal_voltage) * self._duty_cycle
    
    def _calculate_temperature(self, dt: float) -> None:
        """Update temperature based on power dissipation."""
        power_dissipated = self._current_draw * self.nominal_voltage * 0.1  # 10% efficiency loss
        temp_rise = power_dissipated * dt / 100.0  # Simple thermal model
        self._temperature += temp_rise
        
        # Passive cooling
        cooling = (self._temperature - 25.0) * 0.01 * dt
        self._temperature -= cooling
        
        # Overtemperature fault
        if self._temperature > 125.0:
            self._fault_injected = True
            self._fault_type = "OVERTEMP"
    
    def update(self, dt: float) -> None:
        """Update actuator state."""
        self._current_draw = self._calculate_current()
        self._calculate_temperature(dt)
    
    def to_dict(self) -> dict:
        """Export actuator state to dictionary."""
        state = self.get_state()
        return {
            "actuator_id": self.actuator_id,
            "actuator_type": self.actuator_type,
            "duty_cycle": state.duty_cycle,
            "enabled": state.enabled,
            "feedback_value": state.feedback_value,
            "current_draw": state.current_draw,
            "temperature": state.temperature,
            "fault_injected": self._fault_injected,
            "fault_type": self._fault_type
        }
