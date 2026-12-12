"""Integrated P01 virtual vehicle with sensors, actuators, and peripherals."""
# SPDX-License-Identifier: MIT
from __future__ import annotations
import sys
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

# Add paths for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from models.sensors import TemperatureSensor, VoltageSensor, CurrentSensor, PositionSensor
from models.actuators import LightingActuator, MotorActuator, FanActuator
from models.peripherals.gpio import GPIOPort
from models.peripherals.can import CANController, CANBus, CANMessage


@dataclass
class P01VehicleState:
    """Complete P01 vehicle state."""
    time: float = 0.0
    tick_count: int = 0
    vehicle_speed_kmh: float = 0.0
    ambient_temperature: float = 25.0
    battery_voltage: float = 12.6
    battery_current: float = 0.0
    engine_running: bool = False
    ignition_on: bool = False


class P01VirtualVehicle:
    """Complete P01 virtual vehicle with all sensors, actuators, and peripherals."""
    
    def __init__(self):
        self.state = P01VehicleState()
        
        # Initialize sensors
        self.sensors = {
            "coolant_temp": TemperatureSensor("coolant_temp", min_temp=-40, max_temp=150),
            "ambient_temp": TemperatureSensor("ambient_temp", min_temp=-40, max_temp=60),
            "battery_voltage": VoltageSensor("battery_voltage", max_voltage=20),
            "battery_current": CurrentSensor("battery_current", max_current=200, bidirectional=True),
            "window_position": PositionSensor("window_position", max_position=100),
        }
        
        # Initialize actuators
        self.actuators = {
            "headlight_left": LightingActuator("headlight_left", max_power_watts=55),
            "headlight_right": LightingActuator("headlight_right", max_power_watts=55),
            "window_motor": MotorActuator("window_motor", max_power_watts=100, max_speed_rpm=50),
            "cooling_fan": FanActuator("cooling_fan", max_power_watts=30, max_speed_rpm=3000),
        }
        
        # Initialize peripherals
        self.gpio_ports = {
            "body_gpio": GPIOPort("body_gpio", pin_count=16),
            "zonal_gpio": GPIOPort("zonal_gpio", pin_count=32),
        }
        
        self.can_controllers = {
            "body_can": CANController("body_can", bitrate=500000),
            "zonal_can": CANController("zonal_can", bitrate=500000),
        }
        
        self.can_buses = {
            "canfd_1": CANBus("canfd_1"),
        }
        
        # Connect controllers to buses
        self.can_buses["canfd_1"].connect_controller(self.can_controllers["body_can"])
        self.can_buses["canfd_1"].connect_controller(self.can_controllers["zonal_can"])
        
        # Configure GPIO pins
        self._configure_gpio()
        
        # Set initial sensor values
        self.sensors["ambient_temp"].set_stimulus(self.state.ambient_temperature)
        self.sensors["battery_voltage"].set_stimulus(self.state.battery_voltage)
    
    def _configure_gpio(self):
        """Configure GPIO pins for P01 topology."""
        # Body controller GPIO
        body_gpio = self.gpio_ports["body_gpio"]
        body_gpio.configure_pin("body_gpio_PIN0", "INPUT")  # Headlight switch
        body_gpio.configure_pin("body_gpio_PIN1", "INPUT")  # Window switch UP
        body_gpio.configure_pin("body_gpio_PIN2", "INPUT")  # Window switch DOWN
        body_gpio.configure_pin("body_gpio_PIN3", "OUTPUT")  # Headlight relay
        
        # Zonal controller GPIO
        zonal_gpio = self.gpio_ports["zonal_gpio"]
        zonal_gpio.configure_pin("zonal_gpio_PIN0", "OUTPUT")  # Left headlight PWM
        zonal_gpio.configure_pin("zonal_gpio_PIN1", "OUTPUT")  # Right headlight PWM
        zonal_gpio.configure_pin("zonal_gpio_PIN2", "OUTPUT")  # Window motor PWM
        zonal_gpio.configure_pin("zonal_gpio_PIN3", "OUTPUT")  # Cooling fan PWM
    
    def update(self, dt: float) -> None:
        """Update vehicle state by time delta."""
        self.state.time += dt
        self.state.tick_count += 1
        
        # Update sensors
        for sensor in self.sensors.values():
            sensor.read(self.state.time)
        
        # Update actuators
        for actuator in self.actuators.values():
            actuator.update(dt)
        
        # Process CAN transmissions
        for bus in self.can_buses.values():
            bus.process_transmissions(self.state.time)
        
        # Simulate vehicle dynamics
        self._update_vehicle_dynamics(dt)
    
    def _update_vehicle_dynamics(self, dt: float) -> None:
        """Simulate vehicle physical dynamics."""
        # Update battery based on load
        total_current = sum(act.get_state().current_draw for act in self.actuators.values())
        self.state.battery_current = total_current
        self.sensors["battery_current"].set_stimulus(total_current)
        
        # Battery voltage drops with load
        voltage_drop = total_current * 0.01  # Simple model
        self.state.battery_voltage = max(0.0, 12.6 - voltage_drop)
        self.sensors["battery_voltage"].set_stimulus(self.state.battery_voltage)
        
        # Update cooling fan based on temperature
        coolant_temp = self.sensors["coolant_temp"].read(self.state.time).value
        if coolant_temp > 90:
            fan_duty = min(1.0, (coolant_temp - 90) / 20)
            self.actuators["cooling_fan"].set_duty_cycle(fan_duty)
        
        # Update window position based on motor
        window_pos = self.actuators["window_motor"].position
        self.sensors["window_position"].set_stimulus(window_pos)
    
    def inject_switch_input(self, switch_name: str, value: bool) -> None:
        """Inject switch input stimulus."""
        gpio = self.gpio_ports["body_gpio"]
        if switch_name == "headlight":
            gpio.pins["body_gpio_PIN0"].set_input(value)
        elif switch_name == "window_up":
            gpio.pins["body_gpio_PIN1"].set_input(value)
        elif switch_name == "window_down":
            gpio.pins["body_gpio_PIN2"].set_input(value)
    
    def inject_sensor_fault(self, sensor_name: str, fault_type: str) -> None:
        """Inject sensor fault."""
        if sensor_name in self.sensors:
            self.sensors[sensor_name].inject_fault(fault_type)
    
    def inject_actuator_fault(self, actuator_name: str, fault_type: str) -> None:
        """Inject actuator fault."""
        if actuator_name in self.actuators:
            self.actuators[actuator_name].inject_fault(fault_type)
    
    def inject_can_error(self) -> None:
        """Inject CAN bus error."""
        for controller in self.can_controllers.values():
            controller.inject_error()
    
    def get_state_snapshot(self) -> dict:
        """Get complete vehicle state snapshot."""
        return {
            "time": self.state.time,
            "tick_count": self.state.tick_count,
            "sensors": {name: sensor.to_dict() for name, sensor in self.sensors.items()},
            "actuators": {name: actuator.to_dict() for name, actuator in self.actuators.items()},
            "vehicle": {
                "speed_kmh": self.state.vehicle_speed_kmh,
                "ambient_temperature": self.state.ambient_temperature,
                "battery_voltage": self.state.battery_voltage,
                "battery_current": self.state.battery_current,
                "engine_running": self.state.engine_running,
                "ignition_on": self.state.ignition_on,
            }
        }
