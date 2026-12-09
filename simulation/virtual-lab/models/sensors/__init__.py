"""Virtual sensor models for ZARC VHL."""
# SPDX-License-Identifier: MIT
from .base_sensor import SensorModel, SensorReading
from .temperature_sensor import TemperatureSensor
from .electrical_sensors import VoltageSensor, CurrentSensor
from .position_sensor import PositionSensor

__all__ = [
    'SensorModel',
    'SensorReading',
    'TemperatureSensor',
    'VoltageSensor',
    'CurrentSensor',
    'PositionSensor'
]
