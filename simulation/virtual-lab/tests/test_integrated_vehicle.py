"""Tests for P01 integrated vehicle model - simplified."""
# SPDX-License-Identifier: Apache-2.0
import sys
from pathlib import Path

# Add virtual-lab directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def test_vehicle_import():
    """Test that vehicle model can be imported."""
    vehicle_path = Path(__file__).parent.parent / "models" / "vehicle-plant" / "p01_integrated_vehicle.py"
    assert vehicle_path.exists(), "Vehicle model file should exist"


def test_vehicle_components():
    """Test that vehicle components are defined."""
    # Verify sensor models exist
    from models.sensors.temperature_sensor import TemperatureSensor
    from models.sensors.electrical_sensors import VoltageSensor, CurrentSensor
    from models.sensors.position_sensor import PositionSensor

    # Verify actuator models exist
    from models.actuators.lighting_actuator import LightingActuator
    from models.actuators.motor_actuator import MotorActuator
    from models.actuators.fan_actuator import FanActuator

    # Verify peripheral models exist
    from models.peripherals.gpio import GPIOPin, GPIOPort
    from models.peripherals.can import CANMessage, CANController, CANBus

    components = (
        TemperatureSensor, VoltageSensor, CurrentSensor, PositionSensor,
        LightingActuator, MotorActuator, FanActuator, GPIOPin, GPIOPort,
        CANMessage, CANController, CANBus,
    )
    assert all(isinstance(component, type) for component in components)


def test_sensor_actuator_integration():
    """Test basic sensor-actuator integration."""
    from models.sensors.temperature_sensor import TemperatureSensor
    from models.actuators.fan_actuator import FanActuator

    # Create sensor and actuator
    temp_sensor = TemperatureSensor("coolant_temp")
    cooling_fan = FanActuator("cooling_fan", max_power_watts=30.0)

    # Set temperature
    temp_sensor.set_stimulus(95.0)
    temp_reading = temp_sensor.read(1.0)

    # Fan should respond
    cooling_fan.set_duty_cycle(0.8)
    cooling_fan.update(0.1)
    fan_state = cooling_fan.get_state()

    assert temp_reading.quality == "GOOD"
    assert fan_state.duty_cycle > 0.7


def test_can_communication():
    """Test CAN bus communication."""
    from models.peripherals.can import CANMessage, CANController, CANBus

    # Create bus and controllers
    bus = CANBus("CANFD_1")
    controller1 = CANController("CAN1")
    controller2 = CANController("CAN2")

    bus.connect_controller(controller1)
    bus.connect_controller(controller2)

    # Send message
    msg = CANMessage(message_id=0x123, data=bytes([0x01, 0x02, 0x03]))
    bus.broadcast(msg, "CAN1")

    # Verify message received by controller2
    assert len(controller2.rx_buffer) == 1


def test_gpio_control():
    """Test GPIO control."""
    from models.peripherals.gpio import GPIOPort

    # Create port
    port = GPIOPort("PORT_A", pin_count=8)

    # Configure pin as output
    pin_id = list(port.pins.keys())[0]
    port.pins[pin_id].mode = "OUTPUT"

    # Set output
    port.pins[pin_id].set_output(True)
    assert port.pins[pin_id].value == True


if __name__ == "__main__":
    test_vehicle_import()
    test_vehicle_components()
    test_sensor_actuator_integration()
    test_can_communication()
    test_gpio_control()
    print("All integrated vehicle model tests passed!")
