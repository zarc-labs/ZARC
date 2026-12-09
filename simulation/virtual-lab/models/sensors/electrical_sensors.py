"""Voltage and current sensor models for virtual hardware lab."""
# SPDX-License-Identifier: MIT
from .base_sensor import SensorModel


class VoltageSensor(SensorModel):
    """Voltage sensor for battery and power rail monitoring."""
    
    def __init__(self, sensor_id: str, max_voltage: float = 60.0):
        super().__init__(
            sensor_id=sensor_id,
            sensor_type="VOLTAGE",
            unit="V",
            min_value=0.0,
            max_value=max_voltage,
            resolution=0.01,
            update_rate_hz=10.0
        )


class CurrentSensor(SensorModel):
    """Current sensor for load and battery current monitoring."""
    
    def __init__(self, sensor_id: str, max_current: float = 100.0, bidirectional: bool = True):
        min_value = -max_current if bidirectional else 0.0
        super().__init__(
            sensor_id=sensor_id,
            sensor_type="CURRENT",
            unit="A",
            min_value=min_value,
            max_value=max_current,
            resolution=0.01,
            update_rate_hz=10.0
        )
