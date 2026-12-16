"""Candidate host-side base sensor model for the virtual laboratory.

The class models a sensor input as numbers on the development host. It is
candidate modelling code: it executes no target instruction, replaces no
physical sensor driver and admits nothing. A declared noise seed makes the
output series reproducible across processes.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations
import random
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SensorReading:
    """Single model reading with timestamp and declared quality."""
    value: float
    timestamp: float
    quality: str = "GOOD"  # GOOD, DEGRADED, BAD, NO_DATA
    unit: str = ""
    raw_adc: Optional[int] = None


@dataclass
class SensorModel:
    """Candidate host model of one sensor input.

    ``noise_seed`` selects the deterministic noise stream: two models built with
    the same ``sensor_id`` and ``noise_seed`` and read in the same order produce
    the same value series in any process.
    """
    sensor_id: str
    sensor_type: str
    unit: str
    min_value: float
    max_value: float
    resolution: float
    update_rate_hz: float = 10.0
    noise_seed: int = 0

    # Current state
    _current_value: float = 0.0
    _fault_injected: bool = False
    _fault_type: str = ""  # OPEN_CIRCUIT, SHORT_CIRCUIT, OUT_OF_RANGE, NOISE
    _last_update: float = 0.0
    _readings: list[SensorReading] = field(default_factory=list)
    _noise: Optional[random.Random] = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        """Bind the seeded noise source declared by the model."""
        self._noise = random.Random(f"{self.sensor_id}:{self.noise_seed}")

    def set_stimulus(self, value: float) -> None:
        """Set the modelled stimulus value, clamped to the declared range."""
        if not self._fault_injected:
            self._current_value = max(self.min_value, min(self.max_value, value))

    def inject_fault(self, fault_type: str) -> None:
        """Declare a sensor fault for subsequent readings."""
        self._fault_injected = True
        self._fault_type = fault_type

    def clear_fault(self) -> None:
        """Clear the declared fault."""
        self._fault_injected = False
        self._fault_type = ""

    def read(self, current_time: float) -> SensorReading:
        """Read the model value with the declared noise source applied."""
        if self._fault_injected:
            return self._faulted_reading(current_time)

        # Band-limited deterministic noise within plus or minus five percent of
        # the declared resolution. random.Random is seeded, so the series does
        # not depend on the interpreter's per-process string hash.
        noise = (self._noise.randrange(100) - 50) / 1000.0 * self.resolution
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
        """Generate the reading declared for the injected fault."""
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
        """Convert a modelled value to 12-bit ADC counts."""
        span = self.max_value - self.min_value
        if span <= 0:
            return 0
        normalized = (value - self.min_value) / span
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
        """Export the model state to a dictionary, including the noise seed."""
        return {
            "sensor_id": self.sensor_id,
            "sensor_type": self.sensor_type,
            "unit": self.unit,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "noise_seed": self.noise_seed,
            "current_value": self._current_value,
            "fault_injected": self._fault_injected,
            "fault_type": self._fault_type,
            "statistics": self.get_statistics()
        }
