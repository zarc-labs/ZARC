"""Candidate host-side virtual sensor models for ZARC VHL.

The classes run on the development host only. They execute no target
instruction, are not admitted virtual sensors and qualify nothing.
"""
# SPDX-License-Identifier: Apache-2.0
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
