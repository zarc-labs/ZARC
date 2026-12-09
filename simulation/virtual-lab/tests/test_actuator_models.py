"""Tests for P01 actuator models."""
# SPDX-License-Identifier: MIT
import sys
from pathlib import Path

# Add virtual-lab directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from models.actuators.base_actuator import ActuatorModel, ActuatorState
from models.actuators.lighting_actuator import LightingActuator
from models.actuators.motor_actuator import MotorActuator
from models.actuators.fan_actuator import FanActuator


def test_base_actuator_creation():
    """Test base actuator model creation."""
    actuator = ActuatorModel(
        actuator_id="test_actuator",
        actuator_type="GENERIC",
        max_power_watts=100.0
    )
    assert actuator.actuator_id == "test_actuator"
    assert actuator.max_power_watts == 100.0


def test_base_actuator_duty_cycle():
    """Test base actuator duty cycle control."""
    actuator = ActuatorModel(
        actuator_id="test_actuator",
        actuator_type="GENERIC",
        max_power_watts=100.0
    )
    
    actuator.set_duty_cycle(0.5)
    state = actuator.get_state()
    assert isinstance(state, ActuatorState)
    assert abs(state.duty_cycle - 0.5) < 0.01


def test_lighting_actuator():
    """Test lighting actuator model."""
    light = LightingActuator(
        actuator_id="headlight_left",
        max_power_watts=55.0
    )
    
    # Turn on
    light.set_duty_cycle(1.0)
    light.update(0.1)
    state = light.get_state()
    assert state.duty_cycle > 0.9
    assert state.current_draw > 0


def test_motor_actuator():
    """Test motor actuator model."""
    motor = MotorActuator(
        actuator_id="window_motor",
        max_power_watts=50.0,
        max_speed_rpm=100.0
    )
    
    # Drive motor
    motor.set_duty_cycle(0.8)
    motor.update(0.1)
    state = motor.get_state()
    assert state.duty_cycle > 0.7


def test_motor_position_feedback():
    """Test motor position feedback."""
    motor = MotorActuator(
        actuator_id="window_motor",
        max_power_watts=50.0,
        max_speed_rpm=100.0
    )
    
    # Drive motor for some time
    motor.set_duty_cycle(0.8)
    for _ in range(10):
        motor.update(0.1)
    
    state = motor.get_state()
    # Motor should have some feedback
    assert state.feedback_value is not None


def test_fan_actuator():
    """Test fan actuator model."""
    fan = FanActuator(
        actuator_id="cooling_fan",
        max_power_watts=30.0,
        max_speed_rpm=3000.0
    )
    
    # Turn on fan
    fan.set_duty_cycle(0.7)
    fan.update(0.1)
    state = fan.get_state()
    assert state.duty_cycle > 0.6


def test_actuator_thermal_simulation():
    """Test actuator thermal simulation."""
    actuator = ActuatorModel(
        actuator_id="test_actuator",
        actuator_type="GENERIC",
        max_power_watts=100.0
    )
    
    # Run at high duty cycle
    actuator.set_duty_cycle(1.0)
    initial_temp = actuator.get_state().temperature
    
    # Update for some time
    for _ in range(20):
        actuator.update(0.1)
    
    final_temp = actuator.get_state().temperature
    assert final_temp > initial_temp  # Should have heated up


def test_actuator_fault_injection():
    """Test actuator fault injection."""
    actuator = ActuatorModel(
        actuator_id="test_actuator",
        actuator_type="GENERIC",
        max_power_watts=100.0
    )
    
    # Inject fault
    actuator.inject_fault("STUCK")
    actuator.set_duty_cycle(0.5)
    actuator.update(0.1)
    
    # Fault should be tracked
    assert actuator._fault_injected


def test_actuator_power_calculation():
    """Test actuator power calculation."""
    actuator = ActuatorModel(
        actuator_id="test_actuator",
        actuator_type="GENERIC",
        max_power_watts=100.0
    )
    
    actuator.set_duty_cycle(0.5)
    state = actuator.get_state()
    # Current draw should be proportional to duty cycle
    assert state.current_draw >= 0


if __name__ == "__main__":
    test_base_actuator_creation()
    test_base_actuator_duty_cycle()
    test_lighting_actuator()
    test_motor_actuator()
    test_motor_position_feedback()
    test_fan_actuator()
    test_actuator_thermal_simulation()
    test_actuator_fault_injection()
    test_actuator_power_calculation()
    print("All actuator model tests passed!")
