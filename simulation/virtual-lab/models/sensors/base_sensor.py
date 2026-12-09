"""Base sensor model for virtual hardware lab."""
# SPDX-License-Identifier: MIT
from __future__ import annotations
import json
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class SensorReading:
    """Single sensor reading with timestamp and quality."""
    value: float
    timestamp: float
    quality: str = "GOOD"  # GOOD, DEGRADED, BAD, NO_DATA
    unit: str = ""
    raw_adc: Optional[int] = None


@dataclass
class SensorModel:
    """Base class for all virtual sensors."""
    sensor_id: str
    sensor_type: str
    unit: str
    min_value: float
    max_value: float
    resolution: float
    update_rate_hz: float = 10.0
    
    # Current state
    _current_value: float = 0.0
    _fault_injected: bool = False
    _fault_type: str = ""  # OPEN_CIRCUIT, SHORT_CIRCUIT, OUT_OF_RANGE, NOISE
    _last_update: float = 0.0
    _readings: list[SensorReading] = field(default_factory=list)
    
    def set_stimulus(self, value: float) -> None:
        """Set the physical stimulus value."""
        if not self._fault_injected:
            self._current_value = max(self.min_value, min(self.max_value, value))
    
    def inject_fault(self, fault_type: str) -> None:
        """Inject a sensor fault."""
        self._fault_injected = True
        self._fault_type = fault_type
    
    def clear_fault(self) -> None:
        """Clear injected fault."""
        self._fault_injected = False
        self._fault_type = ""
    
    def read(self, current_time: float) -> SensorReading:
        """Read sensor value with fault simulation."""
        if self._fault_injected:
            return self._faulted_reading(current_time)
        
        # Add small noise for realism
        noise = (hash(str(current_time)) % 100 - 50) / 1000.0 * self.resolution
        value = self._current_value + noise
        
        reading = SensorReading(
            value=value,
            timestamp=current_time,
            quality="GOOD",
            unit=self.unit,
            raw_adc=self._value_to_adc(value)
        )
        
        self._readings.append(reading)
        if len(self._readings) > 1000:
            self._readings = self._readings[-1000:]
        
        return reading
    
    def _faulted_reading(self, current_time: float) -> SensorReading:
        """Generate faulted sensor reading."""
        if self._fault_type == "OPEN_CIRCUIT":
            return SensorReading(
                value=self.max_value * 1.1,
                timestamp=current_time,
                quality="BAD",
                unit=self.unit,
                raw_adc=4095
            )
        elif self._fault_type == "SHORT_CIRCUIT":
            return SensorReading(
                value=0.0,
                timestamp=current_time,
                quality="BAD",
                unit=self.unit,
                raw_adc=0
            )
        elif self._fault_type == "OUT_OF_RANGE":
            return SensorReading(
                value=self.max_value * 1.5,
                timestamp=current_time,
                quality="DEGRADED",
                unit=self.unit,
                raw_adc=4095
            )
        else:
            return SensorReading(
                value=self._current_value,
                timestamp=current_time,
                quality="BAD",
                unit=self.unit
            )
    
    def _value_to_adc(self, value: float) -> int:
        """Convert physical value to ADC counts (12-bit)."""
        normalized = (value - self.min_value) / (self.max_value - self.min_value)
        return int(max(0, min(4095, normalized * 4095)))
    
    def get_statistics(self) -> dict:
        """Get sensor statistics."""
        if not self._readings:
            return {"count": 0}
        
        values = [r.value for r in self._readings]
        return {
            "count": len(self._readings),
            "min": min(values),
            "max": max(values),
            "avg": sum(values) / len(values),
            "fault_injected": self._fault_injected,
            "fault_type": self._fault_type
        }
    
    def to_dict(self) -> dict:
        """Export sensor state to dictionary."""
        return {
            "sensor_id": self.sensor_id,
            "sensor_type": self.sensor_type,
            "unit": self.unit,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "current_value": self._current_value,
            "fault_injected": self._fault_injected,
            "fault_type": self._fault_type,
            "statistics": self.get_statistics()
        }
