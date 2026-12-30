"""Tests for P01 sensor models - simplified."""
# SPDX-License-Identifier: Apache-2.0
import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

# Add virtual-lab directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from models.sensors import base_sensor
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


# --- guards for the reproducibility claim in models/sensors/base_sensor.py -----
# That module states "A declared noise seed makes the output series reproducible
# across processes" and repeats it in the SensorModel docstring. None of the
# assertions above read a value, so the series could be drawn from an
# entropy-seeded stream and every test would still pass. These guards bind it.

CHILD = (
    "import json,sys;"
    "sys.path.insert(0, sys.argv[1]);"
    "from models.sensors.base_sensor import SensorModel;"
    "s = SensorModel('test_sensor', 'GENERIC', 'V', 0.0, 100.0, 0.1, noise_seed=7);"
    "print(json.dumps([s.read(i * 0.1).value for i in range(12)]))"
)


def _series_from_new_process(hash_seed):
    env = dict(os.environ, PYTHONHASHSEED=str(hash_seed))
    result = subprocess.run(
        [sys.executable, "-c", CHILD, str(Path(__file__).resolve().parent.parent)],
        capture_output=True, text=True, env=env,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_noise_seed_is_reproducible_across_processes():
    """The documented guarantee, measured in separate interpreters."""
    first = _series_from_new_process(1)
    second = _series_from_new_process(999)
    assert first == second, (
        "sensor noise series depends on the process, not on noise_seed"
    )
    local = SensorModel("test_sensor", "GENERIC", "V", 0.0, 100.0, 0.1, noise_seed=7)
    assert [local.read(i * 0.1).value for i in range(12)] == first


def test_declared_seed_changes_the_series():
    """Otherwise an implementation that never perturbs would also be 'reproducible'."""
    def series(seed):
        s = SensorModel("test_sensor", "GENERIC", "V", 0.0, 100.0, 0.1, noise_seed=seed)
        return [s.read(0.0).value for _ in range(12)]

    assert series(7) != series(8)
    # and a distinct sensor_id is a distinct stream, per the same docstring
    a = SensorModel("other_sensor", "GENERIC", "V", 0.0, 100.0, 0.1, noise_seed=7)
    b = SensorModel("test_sensor", "GENERIC", "V", 0.0, 100.0, 0.1, noise_seed=7)
    assert [a.read(0.0).value for _ in range(12)] != [b.read(0.0).value for _ in range(12)]


def test_noise_stays_inside_the_declared_band():
    """Plus or minus five percent of resolution around the applied stimulus."""
    sensor = SensorModel("test_sensor", "GENERIC", "V", 0.0, 100.0, 0.1, noise_seed=7)
    sensor.set_stimulus(40.0)
    values = [sensor.read(0.0).value for _ in range(400)]
    assert max(values) <= 40.0 + 0.05 * 0.1
    assert min(values) >= 40.0 - 0.05 * 0.1
    assert len(set(values)) > 1, "read() returns a constant series"


def test_read_takes_no_clock():
    """The reading timestamp must be the caller's argument, never a live clock.

    A clock call anywhere in the read path would make the series unreproducible
    while the value-only assertions above kept passing.
    """
    source = inspect.getsource(SensorModel.read) + inspect.getsource(SensorModel.__post_init__)
    for banned in ("time.", "datetime", "monotonic", "perf_counter", "counter()",
                   "os.times", "clock("):
        assert banned not in source, f"read path calls a clock: {banned}"
    clock_names = {"time", "datetime", "monotonic", "perf_counter"} & set(vars(base_sensor))
    assert not clock_names, f"sensor model module binds a clock: {clock_names}"

    sensor = SensorModel("test_sensor", "GENERIC", "V", 0.0, 100.0, 0.1)
    assert sensor.read(12.5).timestamp == 12.5
    assert sensor.read(99.25).timestamp == 99.25


def test_unseeded_stream_is_not_confused_with_reproducibility():
    """noise_seed=0 is the default; two untouched models must still agree."""
    def series():
        s = SensorModel("test_sensor", "GENERIC", "V", 0.0, 100.0, 0.1)
        return [s.read(0.0).value for _ in range(8)]

    assert series() == series()


if __name__ == "__main__":
    test_base_sensor_creation()
    test_base_sensor_read()
    test_temperature_sensor()
    test_voltage_sensor()
    test_current_sensor()
    test_position_sensor()
    test_sensor_fault_injection()
    test_sensor_statistics()
    test_noise_seed_is_reproducible_across_processes()
    test_declared_seed_changes_the_series()
    test_noise_stays_inside_the_declared_band()
    test_read_takes_no_clock()
    test_unseeded_stream_is_not_confused_with_reproducibility()
    print("All sensor model tests passed!")
