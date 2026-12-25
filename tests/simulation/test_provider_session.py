"""Host tests of facade dispatch; native provider invocation is mocked."""
# SPDX-License-Identifier: Apache-2.0
import unittest
from unittest.mock import patch
from engineering.simulation.provider_session import ProviderSession


ECUS = [{"id": "a", "isa": "arm", "memory_bytes": 1024, "peripherals": {"pin": "gpio"}}]


class ProviderSessionTests(unittest.TestCase):
    def setUp(self):
        self.session = ProviderSession()

    def test_functional_lifecycle_and_stimulus(self):
        self.session.configure("functional", {"ecus": ECUS})
        self.session.schedule(1, "a", "pin", 1)
        self.session.start()
        out = self.session.step()
        self.assertEqual(out["observation"]["provider_observation"]["values"]["a"]["pin"], 1)
        self.assertEqual(out["observation"]["acceptance"], "NOT RUN")
        self.session.stop()
        self.session.reset()
        self.assertEqual(self.session.observe()["provider_observation"]["values"]["a"]["pin"], 0)

    def test_configuration_atomic_and_running_refusal(self):
        self.session.configure("functional", {"ecus": ECUS})
        before = self.session.observe()
        for mode, cfg in [("qemu", {}), ("functional", {"ecus": []}), ("recorded", {})]:
            with self.assertRaises(ValueError):
                self.session.configure(mode, cfg)
            self.assertEqual(self.session.observe(), before)
        self.session.start()
        with self.assertRaises(ValueError):
            self.session.configure("functional", {"ecus": ECUS})

    def test_capability_snapshots_and_refusals(self):
        capabilities = self.session.capabilities()
        capabilities["functional"]["step"] = False
        self.assertTrue(self.session.capabilities()["functional"]["step"])
        for operation in (self.session.start, self.session.step, self.session.stop,
                          self.session.reset, self.session.run_batch):
            with self.assertRaises(ValueError):
                operation()
        self.session.configure("functional", {"ecus": ECUS})
        with self.assertRaises(ValueError):
            self.session.run_batch()

    def test_recorded_dispatch(self):
        with patch("engineering.simulation.replay_session.RecordedVehicleSession") as factory:
            instance = factory.return_value
            instance.observe.return_value = {"state": "CONFIGURED", "mode": "RECORDED_REPLAY"}
            cfg = dict(topology={}, coverage={}, capture="capture", variant="baseline", expected_digests={})
            self.session.configure("recorded", cfg)
            instance.configure.assert_called_once_with(**cfg)
            with self.assertRaises(ValueError):
                self.session.schedule(1, "a", "pin", 1)
            instance.observe.return_value = {"state": "RUNNING"}
            self.session.start()
            instance.start.assert_called_once()
            self.session.step()
            instance.step.assert_called_once()

    def configure_native(self):
        cfg = dict(topology={}, coverage={}, variant="baseline", source_root="source",
                   zephyr_workspace="workspace", output_dir="output")
        with patch("engineering.simulation.topology.validate_topology", return_value={"scenario": "DEMO-LIGHT-001"}):
            self.session.configure("renode-native", cfg)

    def test_native_batch_dispatch_and_no_step_claim(self):
        self.configure_native()
        for operation in (self.session.start, self.session.step, self.session.reset, self.session.stop):
            with self.assertRaises(ValueError):
                operation()
        with patch("engineering.simulation.renode_provider.execute_native", return_value={"acceptance": "NOT RUN"}) as execute:
            result = self.session.run_batch()
            self.assertEqual(result["state"], "COMPLETED")
            self.assertEqual(execute.call_args.kwargs["scenario"], "DEMO-LIGHT-001")
            result["batch_report"]["acceptance"] = "PASS"
            self.assertEqual(self.session.observe()["batch_report"]["acceptance"], "NOT RUN")
            with self.assertRaises(ValueError):
                self.session.run_batch()

    def test_native_failure_is_not_completion(self):
        self.configure_native()
        with patch("engineering.simulation.renode_provider.execute_native", side_effect=ValueError("native failed")):
            with self.assertRaisesRegex(ValueError, "native failed"):
                self.session.run_batch()
        self.assertEqual(self.session.observe()["state"], "FAILED")
        self.assertIsNone(self.session.observe()["batch_report"])

if __name__ == "__main__":
    unittest.main()
