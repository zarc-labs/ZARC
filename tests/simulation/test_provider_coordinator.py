"""WP05 coordinator contract tests (native subprocess execution is not exercised)."""
# SPDX-License-Identifier: MIT
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engineering.simulation.provider_coordinator import (
    SCHEMA, ProviderCoordinator, capabilities, negotiate, verify_logical_replay)


def config(mode="functional", configuration=None, required=None):
    if configuration is None:
        configuration = {"ecus": [{"id": "a", "isa": "arm", "memory_bytes": 1024,
                                   "peripherals": {"pin": "gpio"}}]}
    return {"schema": SCHEMA, "mode": mode, "configuration": configuration,
            "required": [] if required is None else required}


EVENT = {"tick": 2, "ecu": "a", "port": "pin", "value": 1}


class CoordinatorTests(unittest.TestCase):
    def test_negotiation_is_explicit(self):
        for mode in ("functional", "recorded", "renode-native", "qemu-native"):
            for op in ("physical_timing", "cross_provider_sync", "pause", "resume"):
                self.assertFalse(capabilities(mode)["operations"][op])
                with self.assertRaises(ValueError):
                    negotiate(mode, [op])
        self.assertTrue(negotiate("functional", ["step", "schedule"])["operations"]["step"])
        self.assertTrue(negotiate("renode-native", ["native_stimulus"])["operations"]["native_stimulus"])
        with self.assertRaises(ValueError):
            negotiate("qemu-native", ["native_stimulus"])
        with self.assertRaises(ValueError):
            negotiate("recorded", ["schedule"])

    def test_independent_lifecycle_and_identity(self):
        manager = ProviderCoordinator()
        first = manager.configure("one", config())
        manager.configure("two", config())
        manager.operate("one", "schedule", EVENT)
        manager.operate("one", "start")
        result = manager.operate("one", "step")
        self.assertEqual(result["time"]["value"], 2)
        self.assertEqual(result["identity"]["sequence"], 3)
        self.assertEqual(result["identity"]["run_id"], first["identity"]["run_id"])
        self.assertEqual(manager.observe("two")["time"]["value"], 0)
        with self.assertRaises(ValueError):
            manager.operate("one", "pause")
        self.assertEqual(manager.observe("one"), result)
        manager.operate("one", "stop")
        reset = manager.operate("one", "reset")
        self.assertNotEqual(reset["identity"]["run_id"], first["identity"]["run_id"])
        self.assertEqual(reset["time"]["value"], 0)
        manager.remove("one")
        self.assertEqual(list(manager.inventory()), ["two"])

    def test_native_failure_and_fresh_restart(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            cfg = dict(source_root=root, source_commit="a"*40, zephyr_workspace=root,
                       sdk=root, binary=root/"qemu", output=root/"out")
            manager = ProviderCoordinator()
            manager.configure("native", config("qemu-native", cfg))
            with patch("engineering.simulation.qemu_provider.execute", side_effect=ValueError("failed")):
                with self.assertRaises(ValueError):
                    manager.operate("native", "run_batch")
            failed = manager.observe("native")
            self.assertEqual(failed["state"], "FAILED")
            self.assertIsNone(failed["provider"]["batch_report"])
            self.assertEqual(failed["error"]["recovery"], "FRESH_CONFIGURATION")
            with self.assertRaises(ValueError):
                manager.operate("native", "restart", {"configuration": cfg})
            cfg["output"] = root/"new"
            restarted = manager.operate("native", "restart", {"configuration": cfg})
            self.assertEqual(restarted["state"], "CONFIGURED")
            self.assertNotEqual(restarted["identity"]["run_id"], failed["identity"]["run_id"])
            self.assertIsNone(restarted["time"]["value"])

    def test_actual_runner_stage_callback_and_refusal(self):
        from engineering.simulation.native_progress import stage
        with TemporaryDirectory() as temp:
            root = Path(temp)
            cfg = dict(source_root=root, source_commit="a"*40, zephyr_workspace=root,
                       sdk=root, binary=root/"qemu", output=root/"out")
            manager = ProviderCoordinator()
            manager.configure("native", config("qemu-native", cfg))

            def execute(**kwargs):
                stage("BUILD_FIRMWARE")
                current = manager.observe("native")
                self.assertEqual(current["state"], "RUNNING")
                self.assertEqual(current["progress"]["stage"], "BUILD_FIRMWARE")
                with self.assertRaises(ValueError):
                    manager.operate("native", "pause")
                stage("VALIDATE_CAPTURE")
                return {"acceptance": "NOT RUN"}

            with patch("engineering.simulation.qemu_provider.execute", side_effect=execute):
                result = manager.operate("native", "run_batch")
            self.assertEqual(result["progress"]["stage"], "COMPLETED")

    def test_logical_replay(self):
        one = verify_logical_replay(config(), [EVENT])
        two = verify_logical_replay(config(), [EVENT])
        self.assertEqual(one, two)
        self.assertEqual(one["logical_replay"], "MATCH")
        self.assertEqual(one["native_execution"], "NOT RUN")
        with self.assertRaises(ValueError):
            verify_logical_replay(config("qemu-native", {}), [])


if __name__ == "__main__":
    unittest.main()
