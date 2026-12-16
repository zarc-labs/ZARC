"""Host-only checks of bounded native IO plans and capture admission."""
# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.simulation.native_ecu_scenario import default_scenario, observations, plan_tsv, validate_scenario


RAW = (b"ZARC-IO READY\n"
       b"ZARC-IO RESULT 0 0 0 0 0 20 UNUSED 500\n"
       b"ZARC-IO RESULT 1 1 32768 2048 5000 31 UNUSED 480\n"
       b"ZARC-IO RESULT 2 0 65535 4095 2500 41 UNAVAILABLE -22\n")


class ScenarioTests(unittest.TestCase):
    def test_canonical_plan(self):
        plan = default_scenario()
        self.assertEqual(plan_tsv(plan), b"0\t0\t0\t0\t0\t20\n1\t1\t1650000\t2048\t5000\t30\n2\t0\t3300000\t4095\t2500\t40\n")
        validated = validate_scenario(plan)
        validated[0]["button"] = 1
        self.assertEqual(plan[0]["button"], 0)

    def test_bounds_and_types(self):
        for field, invalid in (("button", True), ("adc_uv", 100), ("dac_code", 4096),
                               ("pwm_bp", 1111), ("timer_ms", 0), ("timer_ms", 501)):
            plan = default_scenario()
            plan[0][field] = invalid
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_scenario(plan)
        for plan in ([], default_scenario() * 6, [{"button": 0}]):
            with self.assertRaises(ValueError):
                plan_tsv(plan)

    def test_observed_ports_and_memory(self):
        report = observations(default_scenario(), RAW)
        self.assertEqual(report["ports"]["adc15"]["samples"], [0, 32768, 65535])
        self.assertEqual(report["ports"]["dac1"]["samples"], [0, 32776, 65535])
        self.assertEqual(report["ports"]["wake"]["samples"], [20, 31, 41])
        self.assertEqual(report["ports"]["pwm-led"]["measured_duty"], "NOT MEASURED")
        self.assertEqual(report["runtime_memory"]["samples"][2]["error_code"], -22)
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_capture_rejections(self):
        for raw in (RAW.replace(b" 32768 ", b" 32767 "), RAW.replace(b" 31 UNUSED", b" 29 UNUSED"),
                    RAW.replace(b"RESULT 1", b"RESULT 0"), RAW.replace(b"READY\n", b"READY\nZARC-IO READY\n"),
                    RAW.rsplit(b"\n", 2)[0], RAW + b"ZARC-IO FAIL\n"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                observations(default_scenario(), raw)

    def test_configuration_not_fixed(self):
        plan = copy.deepcopy(default_scenario()[1:2])
        plan[0].update(button=0, dac_code=1234, pwm_bp=7500, timer_ms=50)
        raw = b"ZARC-IO READY\nZARC-IO RESULT 0 0 32768 1234 7500 51 UNUSED 450\n"
        self.assertEqual(observations(plan, raw)["ports"]["wake"]["samples"], [51])


if __name__ == "__main__":
    unittest.main()
