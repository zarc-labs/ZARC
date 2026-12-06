"""Functional virtual lab tests, not native execution evidence."""
# SPDX-License-Identifier: MIT
import unittest
from engineering.simulation.virtual_lab import FunctionalVehicleLab


def fixture():
    return [{"id": "a", "isa": "arm", "memory_bytes": 1024,
             "peripherals": {"pin": "gpio", "sample": "adc", "output": "dac"}},
            {"id": "b", "isa": "riscv", "memory_bytes": 2048,
             "peripherals": {"duty": "pwm", "counter": "timer"}}]


class VirtualLabTests(unittest.TestCase):
    def setUp(self):
        self.lab = FunctionalVehicleLab()
        self.lab.configure(fixture())

    def test_inventory_and_observation_are_copied(self):
        cfg = fixture()
        result = self.lab.configure(cfg)
        cfg[0]["memory_bytes"] = 0
        result["configuration"]["a"]["memory_bytes"] = 0
        self.assertEqual(self.lab.observe()["configuration"]["a"]["memory_bytes"], 1024)

    def test_invalid_configuration_atomic(self):
        before = self.lab.observe()
        for change in ({"id": "b"}, {"isa": "x86"}, {"memory_bytes": True}, {"peripherals": {"x": "spi"}}):
            cfg = fixture()
            cfg[0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.lab.configure(cfg)
            self.assertEqual(self.lab.observe(), before)

    def test_order_and_same_tick(self):
        self.lab.schedule(5, "a", "pin", 1)
        self.lab.schedule(2, "b", "duty", 5000)
        self.lab.schedule(2, "a", "sample", 65535)
        self.lab.schedule(2, "a", "sample", 7)
        self.lab.start()
        frame = self.lab.step()
        self.assertEqual([x["sequence"] for x in frame["applied"]], [1, 2, 3])
        self.assertEqual(frame["observation"]["values"]["a"]["sample"], 7)
        self.assertEqual(self.lab.step()["observation"]["tick"], 5)

    def test_peripheral_limits_and_rejection_atomic(self):
        for tick, ecu, port, value in [(0, "a", "pin", 1), (1, "a", "pin", 2),
                                      (1, "a", "sample", 65536), (1, "a", "output", -1),
                                      (1, "b", "duty", 10001), (1, "b", "counter", 2**31),
                                      (1, "a", "pin", True), (1, "c", "pin", 1), (1, "a", "missing", 0)]:
            with self.assertRaises(ValueError):
                self.lab.schedule(tick, ecu, port, value)
        self.assertEqual(self.lab.observe()["pending"], 0)

    def test_lifecycle_and_reset(self):
        with self.assertRaises(ValueError):
            self.lab.step()
        self.lab.schedule(1, "a", "output", 65535)
        self.lab.schedule(1, "b", "counter", 2147483647)
        self.lab.start()
        with self.assertRaises(ValueError):
            self.lab.reset()
        frame = self.lab.step()
        self.assertEqual(frame["observation"]["values"]["b"]["counter"], 2147483647)
        with self.assertRaises(ValueError):
            self.lab.step()
        self.lab.stop()
        self.lab.reset()
        self.assertEqual(self.lab.observe()["values"]["a"]["output"], 0)
        self.assertEqual(self.lab.observe()["tick"], 0)
        self.assertEqual(self.lab.observe()["native_execution"], "NOT RUN")
