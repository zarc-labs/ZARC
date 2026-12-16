"""Candidate host-side base actuator model for the virtual laboratory.

The class carries duty cycle, current and temperature as numbers on the
development host. It is candidate modelling code: it executes no target
instruction, replaces no driver output and admits nothing.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional


@dataclass
class ActuatorState:
    """Current actuator model state.

    ``duty_cycle`` is normalized 0.0 to 1.0 and ``temperature`` is degrees
    Celsius, the same scale the sensor models declare.
    """
    duty_cycle: float  # 0.0 to 1.0
    enabled: bool
    feedback_value: Optional[float] = None
    current_draw: float = 0.0  # Amperes
    temperature: float = 25.0  # Degrees Celsius


@dataclass
class ActuatorModel:
    """Candidate base model for one virtual actuator."""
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
        """Declare an actuator fault for subsequent model updates."""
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
        """Calculate current draw for the duty cycle and declared fault.

        The declared fault types change the electrical output:

        * ``OPEN_CIRCUIT`` breaks the supply path, so no current flows.
        * ``SHORT_CIRCUIT`` bypasses the load, so an energised output draws the
          declared surge (twice the full-load current) whatever the duty cycle;
          a de-energised output still draws nothing.
        * ``OVERTEMP`` de-energises the output, matching the thermal latch in
          ``_calculate_temperature``.
        * ``STUCK`` leaves the electrical path intact, so the duty-scaled
          current continues; locked-rotor inrush is not modelled.

        Any other fault type keeps the duty-scaled current.
        """
        if self._fault_injected:
            if self._fault_type == "OPEN_CIRCUIT":
                return 0.0
            if self._fault_type == "SHORT_CIRCUIT":
                if not self._enabled:
                    return 0.0
                return self.max_power_watts / self.nominal_voltage * 2.0
            if self._fault_type == "OVERTEMP":
                return 0.0

        if not self._enabled:
            return 0.0

        # Normal operation
        return (self.max_power_watts / self.nominal_voltage) * self._duty_cycle

    def _calculate_temperature(self, dt: float) -> None:
        """Move the model temperature for the current dissipation over ``dt``."""
        power_dissipated = self._current_draw * self.nominal_voltage * 0.1  # 10% loss as heat
        temp_rise = power_dissipated * dt / 100.0  # J/°C model heat capacity
        self._temperature += temp_rise

        # Passive cooling toward the 25 °C ambient assumed by the model
        cooling = (self._temperature - 25.0) * 0.01 * dt
        self._temperature -= cooling

        # Thermal latch: above 125 °C the model declares an OVERTEMP fault
        if self._temperature > 125.0:
            self._fault_injected = True
            self._fault_type = "OVERTEMP"

    def update(self, dt: float) -> None:
        """Advance the model by ``dt`` seconds."""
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
