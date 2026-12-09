"""Tests for P01 sensor models - simplified."""
# SPDX-License-Identifier: MIT
import sys
from pathlib import Path

# Add virtual-lab directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from models.sensors.base_sensor import SensorModel, SensorReading
from models.sensors.temperature_sensor import TemperatureSensor
from models.sensors.electrical_sensors import VoltageSensor, CurrentSensor
from models.sensors.position_sensor import PositionSensor


def test_base_sensor_creation():
    """Test base sensor model creation."""
    sensor = SensorModel(
        sensor_id="test_sensor",
        sensor_type="GENERIC",
        unit="V",
        min_value=0.0,
        max_value=100.0,
        resolution=0.1
    )
    assert sensor.sensor_id == "test_sensor"


def test_base_sensor_read():
    """Test base sensor reading."""
    sensor = SensorModel(
        sensor_id="test_sensor",
        sensor_type="GENERIC",
        unit="V",
        min_value=0.0,
        max_value=100.0,
        resolution=0.1
    )
    reading = sensor.read(0.0)
    assert isinstance(reading, SensorReading)
    assert reading.quality == "GOOD"


def test_temperature_sensor():
    """Test temperature sensor model."""
    sensor = TemperatureSensor(sensor_id="coolant_temp")
    sensor.set_stimulus(25.0)
    reading = sensor.read(0.0)
    assert reading.quality == "GOOD"


def test_voltage_sensor():
    """Test voltage sensor model."""
    sensor = VoltageSensor(sensor_id="battery_voltage")
    reading = sensor.read(0.0)
    assert reading.quality == "GOOD"


def test_current_sensor():
    """Test current sensor model."""
    sensor = CurrentSensor(sensor_id="battery_current")
    reading = sensor.read(0.0)
    assert reading.quality == "GOOD"


def test_position_sensor():
    """Test position sensor model."""
    sensor = PositionSensor(sensor_id="window_position")
    reading = sensor.read(0.0)
    assert reading.quality == "GOOD"


def test_sensor_fault_injection():
    """Test sensor fault injection."""
    sensor = SensorModel(
        sensor_id="test_sensor",
        sensor_type="GENERIC",
        unit="V",
        min_value=0.0,
        max_value=100.0,
        resolution=0.1
    )
    
    # Inject fault
    sensor.inject_fault("OPEN_CIRCUIT")
    reading = sensor.read(0.0)
    assert reading.quality == "BAD"


def test_sensor_statistics():
    """Test sensor statistics tracking."""
    sensor = SensorModel(
        sensor_id="test_sensor",
        sensor_type="GENERIC",
        unit="V",
        min_value=0.0,
        max_value=100.0,
        resolution=0.1
    )
    
    # Take multiple readings
    for _ in range(10):
        sensor.read(0.0)
    
    stats = sensor.get_statistics()
    assert stats['count'] == 10


if __name__ == "__main__":
    test_base_sensor_creation()
    test_base_sensor_read()
    test_temperature_sensor()
    test_voltage_sensor()
    test_current_sensor()
    test_position_sensor()
    test_sensor_fault_injection()
    test_sensor_statistics()
    print("All sensor model tests passed!")
