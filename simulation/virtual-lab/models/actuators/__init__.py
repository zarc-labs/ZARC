"""Candidate host-side virtual actuator models for ZARC VHL.

The classes run on the development host only. They execute no target
instruction, are not admitted virtual actuators and qualify nothing.
"""
# SPDX-License-Identifier: Apache-2.0
from .base_actuator import ActuatorModel, ActuatorState
from .lighting_actuator import LightingActuator
from .motor_actuator import MotorActuator
from .fan_actuator import FanActuator

__all__ = [
    'ActuatorModel',
    'ActuatorState',
    'LightingActuator',
    'MotorActuator',
    'FanActuator'
]
