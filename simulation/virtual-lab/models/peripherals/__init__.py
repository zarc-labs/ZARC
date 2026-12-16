"""Behavioural peripheral stand-ins for the P01 virtual hardware lab.

MODEL_SCOPE: behavioural-approximation, not protocol-conformant.
These classes model register-shaped state and queue behaviour for host-side
scenarios. They are not register-accurate device models and they are not protocol
providers. See ``simulation/virtual-lab/models/model-scope.json`` for the integration
status of this directory.
"""
# SPDX-License-Identifier: Apache-2.0
from .gpio import GPIOPin, GPIOPort
from .can import CANMessage, CANController, CANBus

MODEL_SCOPE = "behavioural-approximation, not protocol-conformant"

__all__ = [
    'GPIOPin',
    'GPIOPort',
    'CANMessage',
    'CANController',
    'CANBus',
]
