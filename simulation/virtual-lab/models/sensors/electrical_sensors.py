"""Candidate host-side voltage and current models for the virtual laboratory.

Both classes report numbers in volts or amperes on the development host. They
execute no target instruction, replace no sensing hardware and admit nothing.
"""
# SPDX-License-Identifier: Apache-2.0
from .base_sensor import SensorModel


class VoltageSensor(SensorModel):
    """Candidate model of a battery or power rail voltage input."""

    def __init__(self, sensor_id: str, max_voltage: float = 60.0, noise_seed: int = 0):
        super().__init__(
            sensor_id=sensor_id,
            sensor_type="VOLTAGE",
            unit="V",
            min_value=0.0,
            max_value=max_voltage,
            resolution=0.01,
            update_rate_hz=10.0,
            noise_seed=noise_seed
        )


class CurrentSensor(SensorModel):
    """Candidate model of a load or battery current input."""

    def __init__(self, sensor_id: str, max_current: float = 100.0, bidirectional: bool = True,
                 noise_seed: int = 0):
        min_value = -max_current if bidirectional else 0.0
        super().__init__(
            sensor_id=sensor_id,
            sensor_type="CURRENT",
            unit="A",
            min_value=min_value,
            max_value=max_current,
            resolution=0.01,
            update_rate_hz=10.0,
            noise_seed=noise_seed
        )
