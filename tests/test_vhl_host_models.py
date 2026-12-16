"""Unit tests for the candidate host-side VHL sensor and actuator models.

Scope: these tests exercise the arithmetic of the Python models under
``simulation/virtual-lab/models/sensors`` and ``.../actuators`` on the
development host. They pin what the model source declares. They do not execute
target instructions, do not run firmware and are not evidence about target
behaviour; the models are unimported candidate code, not admitted virtual
hardware.
"""
# SPDX-License-Identifier: Apache-2.0
import importlib.util
import math
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "simulation" / "virtual-lab" / "models"


def load_package(name, directory):
    """Import one kebab-path model directory under a unique module name."""
    spec = importlib.util.spec_from_file_location(
        name, directory / "__init__.py", submodule_search_locations=[str(directory)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


sensors = load_package("vhl_host_model_sensors", MODELS / "sensors")
actuators = load_package("vhl_host_model_actuators", MODELS / "actuators")

NOISE_FRACTION = 0.05  # Declared band: plus or minus five percent of resolution.
MODEL_SOURCES = sorted(list((MODELS / "sensors").glob("*.py"))
                       + list((MODELS / "actuators").glob("*.py")))


def make_sensor(sensor_id="SENS-HOST-001", resolution=0.5, noise_seed=7, **overrides):
    params = {"sensor_id": sensor_id, "sensor_type": "TEST", "unit": "V",
              "min_value": 0.0, "max_value": 10.0, "resolution": resolution,
              "noise_seed": noise_seed}
    params.update(overrides)
    return sensors.SensorModel(**params)


def series(sensor, stimulus, count=12):
    sensor.set_stimulus(stimulus)
    return [sensor.read(float(index)).value for index in range(count)]


class ModelSourceHygieneTests(unittest.TestCase):
    def test_models_import_only_their_own_package_and_stdlib(self):
        # A host model that reached for target sources would no longer be a
        # host model; this keeps the dependency direction visible.
        for path in MODEL_SOURCES:
            with self.subTest(path=path.relative_to(MODELS).as_posix()):
                for line in path.read_text(encoding="utf-8").splitlines():
                    stripped = line.strip()
                    if stripped.startswith(("import ", "from ")):
                        target = stripped.split()[1]
                        self.assertNotIn(target.split(".")[0], ("src", "firmware", "zarc"),
                                         f"{path.relative_to(MODELS).as_posix()} imports {stripped}")

    def test_every_model_module_declares_itself_as_host_only(self):
        for path in MODEL_SOURCES:
            with self.subTest(path=path.relative_to(MODELS).as_posix()):
                declared = " ".join(path.read_text(encoding="utf-8").lower().split())
                self.assertIn("host", declared)
                self.assertIn("no target instruction", declared)


class SensorNoiseTests(unittest.TestCase):
    def test_same_seed_gives_the_same_series(self):
        first = series(make_sensor(), 5.0)
        second = series(make_sensor(), 5.0)
        self.assertEqual(first, second)

    def test_different_seed_gives_a_different_series(self):
        self.assertNotEqual(series(make_sensor(noise_seed=7), 5.0),
                            series(make_sensor(noise_seed=11), 5.0))

    def test_noise_stays_inside_the_declared_band(self):
        sensor = make_sensor()
        # The tiny epsilon is binary float representation, not model slack.
        limit = NOISE_FRACTION * sensor.resolution + 1e-9
        for value in series(sensor, 5.0, count=200):
            self.assertLessEqual(abs(value - 5.0), limit)
        self.assertTrue(any(value != 5.0 for value in series(make_sensor(), 5.0)))

    def test_noise_is_a_stream_not_a_function_of_the_timestamp(self):
        sensor = make_sensor()
        sensor.set_stimulus(5.0)
        self.assertNotEqual(sensor.read(1.0).value, sensor.read(1.0).value)

    def test_series_is_reproducible_across_processes(self):
        script = (
            "import sys;"
            "sys.path.insert(0, {models!r});"
            "from sensors.base_sensor import SensorModel;"
            "s = SensorModel(sensor_id='SENS-HOST-001', sensor_type='TEST', unit='V',"
            " min_value=0.0, max_value=10.0, resolution=0.5, noise_seed=7);"
            "s.set_stimulus(5.0);"
            "print(','.join(repr(s.read(float(i)).value) for i in range(12)))"
        ).format(models=str(MODELS))
        runs = []
        for seed in ("0", "1", "12345"):
            env = dict(os.environ, PYTHONHASHSEED=seed)
            result = subprocess.run([sys.executable, "-c", script], cwd=str(ROOT), env=env,
                                    capture_output=True, text=True, check=True)
            runs.append(result.stdout.strip())
        self.assertEqual(runs[0], runs[1])
        self.assertEqual(runs[1], runs[2])
        self.assertEqual(runs[0], ",".join(repr(v) for v in series(make_sensor(), 5.0)))

    def test_noise_seed_is_part_of_the_exported_state(self):
        self.assertEqual(make_sensor(noise_seed=21).to_dict()["noise_seed"], 21)

    def test_zero_resolution_model_is_noise_free(self):
        sensor = make_sensor(resolution=0.0)
        self.assertEqual(series(sensor, 3.0, count=5), [3.0] * 5)


class SensorNominalTests(unittest.TestCase):
    def test_stimulus_is_clamped_to_the_declared_range(self):
        sensor = make_sensor(resolution=0.0)
        sensor.set_stimulus(42.0)
        self.assertEqual(sensor.read(0.0).value, 10.0)
        sensor.set_stimulus(-42.0)
        self.assertEqual(sensor.read(1.0).value, 0.0)

    def test_adc_mapping_endpoints_and_midpoint(self):
        sensor = make_sensor(resolution=0.0)
        sensor.set_stimulus(0.0)
        self.assertEqual(sensor.read(0.0).raw_adc, 0)
        sensor.set_stimulus(5.0)
        self.assertEqual(sensor.read(1.0).raw_adc, 2047)
        sensor.set_stimulus(10.0)
        self.assertEqual(sensor.read(2.0).raw_adc, 4095)

    def test_nominal_reading_carries_declared_unit_and_quality(self):
        reading = make_sensor().read(4.0)
        self.assertEqual((reading.unit, reading.quality), ("V", "GOOD"))
        self.assertEqual(reading.timestamp, 4.0)

    def test_statistics_accumulate_good_readings_only(self):
        sensor = make_sensor()
        for index in range(6):
            sensor.read(float(index))
        stats = sensor.get_statistics()
        self.assertEqual(stats["count"], 6)
        self.assertLessEqual(stats["min"], stats["avg"])
        self.assertLessEqual(stats["avg"], stats["max"])
        sensor.inject_fault("OPEN_CIRCUIT")
        sensor.read(7.0)
        # Declared behaviour: faulted readings are reported but not accumulated.
        self.assertEqual(sensor.get_statistics()["count"], 6)
        self.assertTrue(sensor.get_statistics()["fault_injected"])

    def test_reading_history_is_bounded(self):
        sensor = make_sensor()
        for index in range(1050):
            sensor.read(float(index))
        self.assertEqual(sensor.get_statistics()["count"], 1000)

    def test_declared_sensor_faults_are_observable(self):
        cases = {
            "OPEN_CIRCUIT": (11.0, "BAD", 4095),
            "SHORT_CIRCUIT": (0.0, "BAD", 0),
            "OUT_OF_RANGE": (15.0, "DEGRADED", 4095),
            "NOISE": (5.0, "BAD", None),
        }
        for fault, (value, quality, raw_adc) in cases.items():
            sensor = make_sensor(resolution=0.0)
            sensor.set_stimulus(5.0)
            sensor.inject_fault(fault)
            reading = sensor.read(0.0)
            with self.subTest(fault=fault):
                self.assertEqual((reading.value, reading.quality, reading.raw_adc),
                                 (value, quality, raw_adc))
                # Declared behaviour: set_stimulus is ignored while faulty, so
                # the stimulus stays at the last accepted value.
                sensor.set_stimulus(7.0)
                self.assertEqual(sensor.read(1.0).value, value)
                sensor.clear_fault()
                self.assertEqual(sensor.read(2.0).value, 5.0)
                sensor.set_stimulus(7.0)
                self.assertEqual(sensor.read(3.0).value, 7.0)


class TemperatureSensorTests(unittest.TestCase):
    def test_declared_units_and_defaults(self):
        sensor = sensors.TemperatureSensor("SENS-TMP-001")
        self.assertEqual(sensor.unit, "°C")
        self.assertEqual((sensor.min_value, sensor.max_value), (-40.0, 150.0))

    def test_heating_pulse_is_energy_over_heat_capacity(self):
        sensor = sensors.TemperatureSensor("SENS-TMP-002")
        sensor.set_stimulus(25.0)
        # 100 W for 10 s is 1000 J; at 50 J per °C that is a 20 °C rise.
        sensor.apply_heating(100.0, 10.0)
        self.assertAlmostEqual(sensor._current_value, 45.0, places=9)
        self.assertAlmostEqual(sensor._target_temp, 45.0, places=9)
        self.assertLessEqual(abs(sensor.read(0.0).value - 45.0), NOISE_FRACTION * sensor.resolution)

    def test_heating_scales_linearly_with_seconds_not_milliseconds(self):
        one_second = sensors.TemperatureSensor("SENS-TMP-003")
        one_second.set_stimulus(25.0)
        one_second.apply_heating(100.0, 1.0)
        self.assertAlmostEqual(one_second._target_temp, 27.0, places=6)

    def test_heating_is_clamped_to_the_declared_range(self):
        sensor = sensors.TemperatureSensor("SENS-TMP-004")
        sensor.apply_heating(100000.0, 100.0)
        self.assertLessEqual(sensor._target_temp, 150.0)
        self.assertLessEqual(sensor._current_value, 150.0)
        sensor.update_thermal(5.0)
        self.assertLessEqual(sensor._current_value, 150.0)

    def test_cooling_moves_the_target_toward_ambient(self):
        sensor = sensors.TemperatureSensor("SENS-TMP-005")
        sensor.set_stimulus(45.0)
        sensor.set_ambient_temperature(25.0)
        sensor.apply_cooling(0.1)
        self.assertAlmostEqual(sensor._target_temp, 43.0, places=6)

    def test_thermal_relaxation_uses_a_seconds_based_time_constant(self):
        sensor = sensors.TemperatureSensor("SENS-TMP-006", noise_seed=5)
        sensor.set_stimulus(25.0)
        sensor.apply_heating(100.0, 10.0)  # Target 45 °C.
        self.assertAlmostEqual(sensor._target_temp, 45.0, places=9)
        sensor.set_stimulus(25.0)  # The surroundings pull the sensed value down.
        alpha = 1.0 - math.exp(-10.0 / sensor._thermal_time_constant_s)
        sensor.update_thermal(10.0)
        self.assertAlmostEqual(sensor._current_value, 25.0 + 20.0 * alpha, places=10)
        sensor.update_thermal(10.0)
        self.assertLess(sensor._current_value, 45.0)
        self.assertGreater(sensor._current_value, 25.0 + 20.0 * alpha)
        sensor.update_thermal(1.0e6)  # Seconds, so the target is reached.
        self.assertAlmostEqual(sensor._current_value, 45.0, places=6)


class PositionSensorTests(unittest.TestCase):
    def placed(self, current, target, velocity, sensor_id="SENS-POS-001"):
        """Build a model with a sensed position, a commanded target and velocity."""
        sensor = sensors.PositionSensor(sensor_id, max_position=100.0, noise_seed=3)
        sensor.set_stimulus(current)
        sensor.set_target_position(target)
        sensor.set_velocity(velocity)
        return sensor

    def test_target_is_clamped(self):
        sensor = sensors.PositionSensor("SENS-POS-002", max_position=50.0)
        sensor.set_target_position(120.0)
        self.assertEqual(sensor._target_position, 50.0)

    def test_positive_velocity_opens_and_negative_closes(self):
        opening = self.placed(20.0, 100.0, 10.0, "SENS-POS-003")
        closing = self.placed(80.0, 0.0, -10.0, "SENS-POS-004")
        opening.update_position(1.0)
        closing.update_position(1.0)
        self.assertAlmostEqual(opening._current_value, 30.0, places=9)
        self.assertAlmostEqual(closing._current_value, 70.0, places=9)
        self.assertGreater(opening._current_value, 20.0)
        self.assertLess(closing._current_value, 80.0)

    def test_signed_velocity_is_reported_through_the_reading_trend(self):
        sensor = self.placed(90.0, 0.0, -25.0, "SENS-POS-005")
        traced = []
        for index in range(3):
            sensor.update_position(1.0)
            traced.append(sensor.read(float(index)).value)
        self.assertEqual(traced, sorted(traced, reverse=True))

    def test_motion_never_overshoots_the_target(self):
        sensor = self.placed(50.0, 100.0, 60.0, "SENS-POS-006")
        sensor.update_position(1.0)
        self.assertEqual(sensor._current_value, 100.0)

    def test_velocity_pointing_away_from_the_target_does_not_move_the_model(self):
        sensor = self.placed(50.0, 100.0, -40.0, "SENS-POS-007")
        sensor.update_position(1.0)
        self.assertEqual(sensor._current_value, 50.0)

    def test_zero_velocity_holds_position(self):
        sensor = self.placed(40.0, 100.0, 0.0, "SENS-POS-008")
        sensor.update_position(1.0)
        self.assertEqual(sensor._current_value, 40.0)

    def test_near_target_snaps_and_clears_velocity(self):
        sensor = self.placed(10.0, 10.05, 50.0, "SENS-POS-009")
        sensor.update_position(0.5)
        self.assertAlmostEqual(sensor._current_value, 10.05, places=9)
        self.assertEqual(sensor._velocity, 0.0)


class ElectricalSensorTests(unittest.TestCase):
    def test_bidirectional_current_range(self):
        sensor = sensors.CurrentSensor("SENS-CUR-001")
        self.assertEqual((sensor.min_value, sensor.max_value), (-100.0, 100.0))
        self.assertEqual(sensor.unit, "A")

    def test_unidirectional_current_range(self):
        self.assertEqual(sensors.CurrentSensor("SENS-CUR-002", bidirectional=False).min_value, 0.0)

    def test_voltage_range_and_seed_passthrough(self):
        sensor = sensors.VoltageSensor("SENS-VLT-001", max_voltage=30.0, noise_seed=9)
        self.assertEqual((sensor.unit, sensor.max_value, sensor.noise_seed), ("V", 30.0, 9))


class ActuatorCurrentTests(unittest.TestCase):
    def actuator(self, duty=0.5):
        model = actuators.ActuatorModel(actuator_id="ACT-HOST-001", actuator_type="GENERIC",
                                        max_power_watts=24.0, nominal_voltage=12.0)
        model.set_duty_cycle(duty)
        return model

    def test_nominal_current_follows_duty_cycle(self):
        model = self.actuator()
        model.update(0.0)
        self.assertAlmostEqual(model.get_state().current_draw, 1.0, places=12)

    def test_duty_cycle_is_clamped_and_gates_enable(self):
        model = actuators.ActuatorModel(actuator_id="ACT-HOST-002", actuator_type="GENERIC",
                                        max_power_watts=24.0)
        model.set_duty_cycle(2.0)
        self.assertEqual((model._duty_cycle, model._enabled), (1.0, True))
        model.set_duty_cycle(0.005)
        self.assertFalse(model._enabled)
        model.update(0.0)
        self.assertEqual(model.get_state().current_draw, 0.0)

    def test_short_circuit_fault_changes_the_reported_current(self):
        model = self.actuator()
        model.update(0.0)
        before = model.get_state().current_draw
        model.inject_fault("SHORT_CIRCUIT")
        model.update(0.0)
        state = model.get_state()
        # Declared surge: twice the full-load current, independent of duty.
        self.assertAlmostEqual(state.current_draw, 4.0, places=12)
        self.assertGreater(state.current_draw, before)
        self.assertEqual(model.to_dict()["current_draw"], state.current_draw)

    def test_short_circuit_on_a_de_energised_output_draws_nothing(self):
        model = self.actuator()
        model.inject_fault("SHORT_CIRCUIT")
        model.disable()
        model.update(0.0)
        self.assertEqual(model.get_state().current_draw, 0.0)

    def test_open_circuit_and_overtemp_de_energise_the_output(self):
        for fault in ("OPEN_CIRCUIT", "OVERTEMP"):
            model = self.actuator()
            model.inject_fault(fault)
            model.update(0.0)
            with self.subTest(fault=fault):
                self.assertEqual(model.get_state().current_draw, 0.0)

    def test_stuck_fault_keeps_the_duty_scaled_current(self):
        model = self.actuator()
        model.inject_fault("STUCK")
        model.update(0.0)
        self.assertAlmostEqual(model.get_state().current_draw, 1.0, places=12)

    def test_temperature_rises_with_dissipation_and_latches_overtemp(self):
        model = self.actuator(duty=1.0)
        model.update(10.0)
        # 2 A at 12 V with ten percent dissipated: 2.4 W over 10 s on 100 J/°C,
        # less the passive cooling term.
        self.assertAlmostEqual(model._temperature, 25.0 + 0.24 - (25.24 - 25.0) * 0.01 * 10.0,
                               places=10)
        hot = actuators.ActuatorModel(actuator_id="ACT-HOST-003", actuator_type="GENERIC",
                                      max_power_watts=1200.0)
        hot.set_duty_cycle(1.0)
        for _ in range(400):
            hot.update(1.0)
            if hot.to_dict()["fault_type"] == "OVERTEMP":
                break
        self.assertEqual(hot.to_dict()["fault_type"], "OVERTEMP")
        self.assertGreater(hot.get_state().temperature, 125.0)
        hot.update(1.0)
        self.assertEqual(hot.get_state().current_draw, 0.0)


class LightingActuatorTests(unittest.TestCase):
    def test_brightness_follows_duty(self):
        light = actuators.LightingActuator("ACT-LGT-001", max_power_watts=55.0)
        light.set_duty_cycle(0.4)
        light.update(0.0)
        self.assertAlmostEqual(light.brightness, 0.4, places=12)
        self.assertAlmostEqual(light.get_state().current_draw, 55.0 / 12.0 * 0.4, places=12)

    def test_open_circuit_loses_brightness_feedback(self):
        light = actuators.LightingActuator("ACT-LGT-002")
        light.set_duty_cycle(0.8)
        light.update(0.0)
        light.inject_fault("OPEN_CIRCUIT")
        light.update(0.0)
        self.assertEqual(light.brightness, 0.0)

    def test_short_circuit_is_visible_in_current_only(self):
        light = actuators.LightingActuator("ACT-LGT-003", max_power_watts=55.0)
        light.set_duty_cycle(0.4)
        light.inject_fault("SHORT_CIRCUIT")
        light.update(0.0)
        state = light.get_state()
        self.assertAlmostEqual(state.current_draw, 55.0 / 12.0 * 2.0, places=12)
        self.assertAlmostEqual(state.feedback_value, 0.4, places=12)

    def test_colour_temperature_clamps(self):
        light = actuators.LightingActuator("ACT-LGT-004")
        light.set_color_temperature(1000)
        self.assertEqual(light._color_temp, 2700)
        light.set_color_temperature(9000)
        self.assertEqual(light._color_temp, 6500)


class MotorActuatorTests(unittest.TestCase):
    def motor(self, duty=0.5):
        model = actuators.MotorActuator("ACT-MOT-001", max_power_watts=100.0,
                                        max_speed_rpm=100.0, max_position=100.0)
        model.set_duty_cycle(duty)
        return model

    def test_nominal_speed_and_position_integration(self):
        model = self.motor()
        model.update(1.0)
        self.assertAlmostEqual(model.get_state().current_draw, 100.0 / 12.0 * 0.5, places=12)
        # Load term: 0.1 * 1.0 * 0.5 * 0.3 = 0.015 of the no-load speed.
        self.assertAlmostEqual(model.speed_rpm, 50.0 * 0.985, places=10)
        self.assertAlmostEqual(model.position, model.speed_rpm / 60.0 * 10.0, places=10)

    def test_reverse_direction_reverses_speed_and_position(self):
        model = self.motor()
        for _ in range(2):
            model.update(1.0)
        forward_position = model.position
        model.set_direction(-1)
        model.update(1.0)
        self.assertLess(model.speed_rpm, 0.0)
        self.assertLess(model.position, forward_position)

    def test_position_is_clamped_to_the_declared_range(self):
        model = self.motor(duty=1.0)
        for _ in range(200):
            model.update(1.0)
        self.assertEqual(model.position, 100.0)

    def test_load_reduces_speed(self):
        model = self.motor(duty=0.8)
        model.set_load(1.0)
        model.update(1.0)
        self.assertAlmostEqual(model.speed_rpm, 80.0 * (1.0 - 0.24), places=10)

    def test_stuck_and_open_circuit_halt_the_motor(self):
        for fault in ("STUCK", "OPEN_CIRCUIT"):
            model = self.motor()
            model.update(1.0)
            position = model.position
            model.inject_fault(fault)
            model.update(1.0)
            with self.subTest(fault=fault):
                self.assertEqual(model.speed_rpm, 0.0)
                self.assertEqual(model.position, position)

    def test_disabled_motor_coasts_to_stop(self):
        model = self.motor(duty=1.0)
        for _ in range(5):
            model.update(1.0)
        model.disable()
        speeds = []
        for _ in range(3):
            model.update(1.0)
            speeds.append(model.speed_rpm)
        self.assertEqual(speeds, sorted(speeds, reverse=True))
        self.assertLess(speeds[-1], speeds[0])
        for _ in range(200):
            model.update(1.0)
        self.assertEqual(model.speed_rpm, 0.0)

    def test_short_circuit_surge_is_reported(self):
        model = self.motor()
        model.inject_fault("SHORT_CIRCUIT")
        model.update(0.0)
        self.assertAlmostEqual(model.get_state().current_draw, 100.0 / 12.0 * 2.0, places=12)


class FanActuatorTests(unittest.TestCase):
    def fan(self, duty=1.0, max_power_watts=30.0):
        model = actuators.FanActuator("ACT-FAN-001", max_power_watts=max_power_watts,
                                      max_speed_rpm=3000.0)
        model.set_duty_cycle(duty)
        return model

    def test_nominal_first_order_ramp_and_airflow(self):
        model = self.fan()
        model.update(0.0)
        self.assertAlmostEqual(model.speed_rpm, 300.0, places=10)
        self.assertAlmostEqual(model.airflow_cfm, 5.0, places=10)
        self.assertAlmostEqual(model.get_state().current_draw, 2.5, places=12)
        self.assertAlmostEqual(model.get_state().feedback_value, 300.0, places=10)

    def test_speed_converges_toward_the_commanded_speed(self):
        model = self.fan()
        previous = -1.0
        for _ in range(120):
            model.update(0.0)
            self.assertGreaterEqual(model.speed_rpm, previous)
            previous = model.speed_rpm
        self.assertGreater(model.speed_rpm, 2999.9)

    def test_overtemp_fault_decelerates_the_fan(self):
        model = self.fan()
        for _ in range(120):
            model.update(0.0)
        commanded = model.speed_rpm
        model.inject_fault("OVERTEMP")
        speeds = []
        airflows = []
        for _ in range(20):
            model.update(0.0)
            speeds.append(model.speed_rpm)
            airflows.append(model.airflow_cfm)
        self.assertLess(speeds[0], commanded)
        self.assertEqual(speeds, sorted(speeds, reverse=True))
        self.assertEqual(airflows, sorted(airflows, reverse=True))
        self.assertEqual(model.get_state().current_draw, 0.0)
        self.assertEqual(model.get_state().feedback_value, speeds[-1])

    def test_thermal_latch_protects_the_fan(self):
        model = self.fan(max_power_watts=1200.0)
        latched = False
        for _ in range(400):
            before = model.speed_rpm
            model.update(1.0)
            if model.to_dict()["fault_type"] == "OVERTEMP":
                self.assertLess(model.speed_rpm, before)
                latched = True
                break
        self.assertTrue(latched, "the model never reached its declared 125 °C latch")
        decaying = [model.speed_rpm]
        for _ in range(80):
            model.update(1.0)
            decaying.append(model.speed_rpm)
        self.assertEqual(decaying, sorted(decaying, reverse=True))
        self.assertEqual(decaying[-1], 0.0)
        self.assertEqual(model.airflow_cfm, 0.0)

    def test_open_circuit_and_stuck_stop_the_rotor(self):
        for fault in ("OPEN_CIRCUIT", "STUCK"):
            model = self.fan()
            for _ in range(20):
                model.update(0.0)
            model.inject_fault(fault)
            model.update(0.0)
            with self.subTest(fault=fault):
                self.assertEqual((model.speed_rpm, model.airflow_cfm), (0.0, 0.0))

    def test_disabled_fan_coasts_down_and_stops(self):
        model = self.fan()
        for _ in range(20):
            model.update(0.0)
        model.disable()
        speeds = []
        for _ in range(60):
            model.update(0.0)
            speeds.append(model.speed_rpm)
        self.assertEqual(speeds, sorted(speeds, reverse=True))
        self.assertEqual(model.speed_rpm, 0.0)
        self.assertEqual(model.airflow_cfm, 0.0)

    def test_exported_state_includes_speed_and_airflow(self):
        model = self.fan(duty=0.5)
        model.update(0.0)
        data = model.to_dict()
        self.assertEqual(data["actuator_type"], "FAN")
        self.assertAlmostEqual(data["speed_rpm"], 150.0, places=10)
        self.assertAlmostEqual(data["airflow_cfm"], data["speed_rpm"] / 3000.0 * 50.0, places=10)


if __name__ == "__main__":
    unittest.main()
