"""Exercise the real functional facade and native admission/error boundaries."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.simulation.provider_session import ProviderSession
from engineering.simulation import qemu_provider
from engineering.simulation.virtual_lab import LIMITS


class ProviderSessionContractTests(unittest.TestCase):
    def test_capability_scope_and_isolated_snapshots(self):
        session = ProviderSession()
        caps = session.capabilities()
        expected = {"functional": "FUNCTIONAL_MODEL", "recorded": "RECORDED_REPLAY",
                    "renode-native": "NATIVE_BATCH", "qemu-native": "NATIVE_BATCH"}
        self.assertEqual(set(caps), set(expected))
        for mode, origin in expected.items():
            with self.subTest(mode=mode):
                self.assertEqual(caps[mode]["observation_origin"], origin)
                self.assertTrue(caps[mode]["fidelity"])
                self.assertTrue(caps[mode]["device_coverage"])
                self.assertTrue(caps[mode]["limitations"])
        self.assertEqual(set(caps["functional"]["device_coverage"]), set(LIMITS))
        caps["functional"]["device_coverage"].clear()
        self.assertEqual(set(session.capabilities()["functional"]["device_coverage"]), set(LIMITS))

    def test_real_functional_order_boundaries_and_reset(self):
        session = ProviderSession()
        configured = session.configure("functional", {"ecus": [
            {"id": "a", "isa": "arm", "memory_bytes": 1024,
             "peripherals": {"pin": "gpio", "pwm": "pwm"}}]})
        self.assertEqual(configured["capabilities"]["observation_origin"], "FUNCTIONAL_MODEL")
        session.schedule(2, "a", "pin", 1)
        session.schedule(2, "a", "pin", 0)
        session.schedule(2**63 - 1, "a", "pwm", 10000)
        before = session.observe()
        for args in ((0, "a", "pin", 1), (2, "a", "pin", 2),
                     (2**63, "a", "pwm", 10000), (1, "a", "pwm", 10001)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                session.schedule(*args)
            self.assertEqual(session.observe(), before)
        session.start()
        first = session.step()
        self.assertEqual([x["value"] for x in first["step_result"]["applied"]], [1, 0])
        self.assertEqual(first["observation"]["provider_observation"]["tick"], 2)
        last = session.step()["observation"]["provider_observation"]
        self.assertEqual(last["tick"], 2**63 - 1)
        self.assertEqual(last["values"]["a"]["pwm"], 10000)
        self.assertEqual(last["native_execution"], "NOT RUN")
        with self.assertRaises(ValueError):
            session.step()
        session.stop()
        self.assertEqual(session.reset()["provider_observation"]["tick"], 0)
        self.assertEqual(session.observe()["provider_observation"]["values"]["a"], {"pin": 0, "pwm": 0})

    def native_config(self, root):
        source, workspace, sdk = (root / name for name in ("src", "ws", "sdk"))
        source.mkdir(); (workspace / ".west").mkdir(parents=True); sdk.mkdir()
        return dict(source_root=source, source_commit="a" * 40, zephyr_workspace=workspace,
                    sdk=sdk, binary=root / "missing-qemu", output=root / "out")

    def test_real_native_preflight_failure_and_reconfigure(self):
        with TemporaryDirectory() as temp:
            session = ProviderSession()
            config = self.native_config(Path(temp))
            session.configure("qemu-native", config)
            with self.assertRaisesRegex(ValueError, "QEMU executable unavailable"):
                session.run_batch()
            self.assertEqual(session.observe()["state"], "FAILED")
            self.assertIsNone(session.observe()["batch_report"])
            self.assertFalse(config["output"].exists())
            self.assertEqual(session.configure("qemu-native", config)["state"], "CONFIGURED")

    def test_native_malformed_report_refusal_and_recovery(self):
        class Uncopyable:
            def __deepcopy__(self, memo):
                raise RuntimeError("report retention failed")
        with TemporaryDirectory() as temp:
            config = self.native_config(Path(temp))
            session = ProviderSession()
            for report, error in ((None, ValueError), ({"acceptance": "PASS"}, ValueError),
                                  ({"acceptance": "NOT RUN", "value": Uncopyable()}, RuntimeError)):
                session.configure("qemu-native", config)
                with patch.object(qemu_provider, "execute", return_value=report):
                    with self.assertRaises(error):
                        session.run_batch()
                self.assertEqual(session.observe()["state"], "FAILED")
                self.assertIsNone(session.observe()["batch_report"])
            session.configure("qemu-native", config)
            with patch.object(qemu_provider, "execute", return_value={"acceptance": "NOT RUN"}):
                self.assertEqual(session.run_batch()["state"], "COMPLETED")

    def test_interrupt_is_propagated_without_stuck_running_state(self):
        with TemporaryDirectory() as temp:
            config = self.native_config(Path(temp))
            session = ProviderSession()
            session.configure("qemu-native", config)
            with patch.object(qemu_provider, "execute", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    session.run_batch()
            self.assertEqual(session.observe()["state"], "FAILED")
            self.assertIsNone(session.observe()["batch_report"])
            self.assertEqual(session.configure("qemu-native", config)["state"], "CONFIGURED")

if __name__ == "__main__":
    unittest.main()
