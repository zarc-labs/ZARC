"""Tests for P01 peripheral models - simplified."""
# SPDX-License-Identifier: MIT
import sys
from pathlib import Path

# Add virtual-lab directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from models.peripherals.gpio import GPIOPin, GPIOPort
from models.peripherals.can import CANMessage, CANController, CANBus


def test_gpio_pin_creation():
    """Test GPIO pin creation."""
    pin = GPIOPin(pin_id="PA0", mode="INPUT")
    assert pin.pin_id == "PA0"


def test_gpio_pin_read():
    """Test GPIO pin read."""
    pin = GPIOPin(pin_id="PA0", mode="INPUT")
    value = pin.read_input()
    assert value in [True, False]


def test_gpio_pin_write():
    """Test GPIO pin write."""
    pin = GPIOPin(pin_id="PA0", mode="OUTPUT")
    pin.set_output(True)
    assert pin.value == True


def test_gpio_port_creation():
    """Test GPIO port creation."""
    port = GPIOPort(port_id="PORT_A", pin_count=16)
    assert port.port_id == "PORT_A"
    assert len(port.pins) == 16


def test_can_message_creation():
    """Test CAN message creation."""
    msg = CANMessage(
        message_id=0x123,
        data=bytes([0x01, 0x02, 0x03, 0x04]),
        extended=False
    )
    assert msg.message_id == 0x123
    assert len(msg.data) == 4


def test_can_controller_creation():
    """Test CAN controller creation."""
    controller = CANController(controller_id="CAN1")
    assert controller.controller_id == "CAN1"


def test_can_controller_transmit():
    """Test CAN controller transmit."""
    controller = CANController(controller_id="CAN1")
    msg = CANMessage(message_id=0x123, data=bytes([0x01, 0x02]))
    
    controller.transmit(msg)
    assert len(controller.tx_buffer) == 1


def test_can_controller_receive():
    """Test CAN controller receive."""
    controller = CANController(controller_id="CAN1")
    msg = CANMessage(message_id=0x123, data=bytes([0x01, 0x02]))
    
    controller.inject_message(msg)
    received = controller.receive()
    assert received is not None
    assert received.message_id == 0x123


def test_can_bus_creation():
    """Test CAN bus creation."""
    bus = CANBus(bus_id="CANFD_1")
    assert bus.bus_id == "CANFD_1"


def test_can_bus_connect_controller():
    """Test CAN bus controller connection."""
    bus = CANBus(bus_id="CANFD_1")
    controller = CANController(controller_id="CAN1")
    
    bus.connect_controller(controller)
    assert len(bus.controllers) == 1


if __name__ == "__main__":
    test_gpio_pin_creation()
    test_gpio_pin_read()
    test_gpio_pin_write()
    test_gpio_port_creation()
    test_can_message_creation()
    test_can_controller_creation()
    test_can_controller_transmit()
    test_can_controller_receive()
    test_can_bus_creation()
    test_can_bus_connect_controller()
    print("All peripheral model tests passed!")
