"""WP05 coordinator contract tests (native subprocess execution is not exercised)."""
# SPDX-License-Identifier: Apache-2.0
import os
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
            for op in ("physical_timing", "cross_provider_sync"):
                self.assertFalse(capabilities(mode)["operations"][op])
                with self.assertRaises(ValueError):
                    negotiate(mode, [op])
        for mode in ("functional", "recorded", "renode-native"):
            for op in ("pause", "resume"):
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

    def test_qmp_control_requires_real_confirmation(self):
        from engineering.simulation.native_progress import control_observer
        with TemporaryDirectory() as temp:
            root = Path(temp)
            cfg = dict(source_root=root, source_commit="a"*40, zephyr_workspace=root,
                       sdk=root, binary=root/"qemu", output=root/"out")
            manager = ProviderCoordinator()
            with patch("engineering.simulation.qemu_control.available", return_value=True):
                manager.configure("native", config("qemu-native", cfg, ["pause", "resume"]))

            def execute(**kwargs):
                endpoint = control_observer()
                endpoint(root/"monitor.sock")
                try:
                    with patch("engineering.simulation.qemu_control.change", return_value="PAUSED") as qmp:
                        self.assertEqual(manager.operate("native", "pause")["state"], "PAUSED")
                        qmp.assert_called_once_with(root/"monitor.sock", "pause")
                    with patch("engineering.simulation.qemu_control.change", side_effect=ValueError("not confirmed")):
                        with self.assertRaises(ValueError):
                            manager.operate("native", "resume")
                    self.assertEqual(manager.observe("native")["progress"]["native_vm_state"], "UNKNOWN")
                    with patch("engineering.simulation.qemu_control.change", return_value="RUNNING"):
                        self.assertEqual(manager.operate("native", "resume")["state"], "RUNNING")
                finally:
                    endpoint(None)
                return {"acceptance": "NOT RUN"}

            with patch("engineering.simulation.qemu_provider.execute", side_effect=execute):
                self.assertEqual(manager.operate("native", "run_batch")["state"], "COMPLETED")
            with self.assertRaises(ValueError):
                manager.operate("native", "resume")

    def test_renode_pre_run_stimulus(self):
        manager = ProviderCoordinator()
        cfg = dict(topology={}, coverage={}, variant="baseline", source_root="source",
                   zephyr_workspace="workspace", output_dir="out")
        with patch("engineering.simulation.topology.validate_topology",
                   return_value={"scenario": "DEMO-LIGHT-001"}):
            manager.configure("native", config("renode-native", cfg))
            with self.assertRaises(ValueError):
                manager.operate("native", "native_stimulus", {"variant": "invalid"})
            manager.operate("native", "native_stimulus", {"variant": "revised"})
        with patch("engineering.simulation.renode_provider.execute_native",
                   return_value={"acceptance": "NOT RUN"}) as execute:
            manager.operate("native", "run_batch")
            self.assertEqual(execute.call_args.kwargs["variant"], "revised")
        with self.assertRaises(ValueError):
            manager.operate("native", "native_stimulus", {"variant": "baseline"})

    def test_native_replay_identity_and_fresh_outputs(self):
        from engineering.simulation.provider_coordinator import verify_native_replay
        with TemporaryDirectory() as temp:
            root = Path(temp)
            cfg = dict(source_root=root, source_commit="a"*40, zephyr_workspace=root,
                       sdk=root, binary=root/"qemu", output=root/"out")
            a = config("qemu-native", cfg)
            b = config("qemu-native", dict(cfg, output=root/"other"))
            report = dict(acceptance="NOT RUN", native_result="PASS", provider="qemu-arm-native",
                          source_commit="a"*40, zephyr_commit="b"*40, sdk_version="0.17.2",
                          qemu_sha256="c"*64, board="qemu_cortex_m3", elf_sha256="d"*64,
                          observations={"baseline": [{"sequence": 0, "button": False, "duty": 0}]})
            with patch("engineering.simulation.qemu_provider.execute", return_value=report) as execute:
                self.assertEqual(verify_native_replay(a, b)["logical_replay"], "MATCH")
                self.assertEqual(execute.call_count, 2)
                with self.assertRaises(ValueError):
                    verify_native_replay(a, a)
            with patch("engineering.simulation.qemu_provider.execute",
                       side_effect=[report, dict(report, elf_sha256="e"*64)]):
                with self.assertRaises(ValueError):
                    verify_native_replay(a, b)

    def test_combined_configuration_refuses_unbounded_or_unknown_fields(self):
        from engineering.simulation.combined_native_campaign import SCHEMA as combined_schema, configuration
        value = dict(schema=combined_schema, source_root="source", source_commit="a"*40,
                     renode="renode", registry="registry", qemu_binary="qemu",
                     output="out", repeats=2, timeout=180)
        self.assertEqual(configuration(value)["source_commit"], "a"*40)
        for changes in ({"repeats": 1}, {"timeout": 601}, {"command": "custom"},
                        {"source_commit": "main"}):
            with self.assertRaises(ValueError):
                configuration(dict(value, **changes))

    def test_combined_session_admits_only_selected_sync_and_reset(self):
        from engineering.simulation.combined_native_campaign import SCHEMA as combined_schema
        with TemporaryDirectory() as temp:
            root = Path(temp)
            value = dict(schema=combined_schema, source_root=root/"source", source_commit="a"*40,
                         renode=root/"renode", registry=root/"registry", qemu_binary=root/"qemu",
                         output=root/"out", repeats=2, timeout=180)
            manager = ProviderCoordinator()
            initial = manager.configure("combined", config("combined-native", value, ["cross_provider_sync"]))
            self.assertEqual(initial["time"]["cross_provider_sync"], "NOT ASSERTED")
            with self.assertRaises(ValueError):
                manager.operate("combined", "schedule", EVENT)
            report = {"logical_replay": "MATCH", "acceptance": "NOT RUN"}
            with patch("engineering.simulation.combined_native_campaign.run", return_value=report) as execute:
                result = manager.operate("combined", "cross_provider_sync")
                execute.assert_called_once()
            self.assertEqual(result["state"], "COMPLETED")
            self.assertEqual(result["time"]["cross_provider_sync"], "SELECTED_NATIVE_SCALAR_EXCHANGE")
            with self.assertRaises(ValueError):
                manager.operate("combined", "reset", {"output": str(root/"out")})
            reset = manager.operate("combined", "reset", {"output": str(root/"fresh")})
            self.assertEqual(reset["state"], "CONFIGURED")
            self.assertNotEqual(reset["identity"]["run_id"], initial["identity"]["run_id"])

    def test_live_ecu_control_reset_and_expiry(self):
        from unittest.mock import Mock
        with TemporaryDirectory() as temp:
            root = Path(temp)
            value = dict(ecu={}, image=root/"image", binary=root/"binary", metadata={},
                         output=root/"out", lifetime_seconds=60)
            def raw(state, generation=0):
                return {"state": state, "generation": generation,
                        "provider_status": {"running": state == "RUNNING"} if state in ("PAUSED", "RUNNING") else None}
            ecu = Mock()
            ecu.assign.return_value = raw("LOADED")
            ecu.open.return_value = raw("PAUSED")
            ecu.resume.return_value = raw("RUNNING")
            ecu.pause.return_value = raw("PAUSED")
            ecu.reset.return_value = raw("PAUSED", 1)
            ecu.close.return_value = raw("FAILED", 1)
            manager = ProviderCoordinator()
            with patch("engineering.simulation.qemu_control.available", return_value=True), patch(
                    "engineering.simulation.native_ecu_live.LiveECU", return_value=ecu):
                initial = manager.configure("live", config("qemu-live", value, ["pause", "reset"]))
            self.assertEqual(manager.operate("live", "start")["state"], "PAUSED")
            self.assertEqual(manager.operate("live", "resume")["state"], "RUNNING")
            with self.assertRaises(ValueError):
                manager.remove("live")
            manager.operate("live", "pause")
            reset = manager.operate("live", "reset")
            self.assertNotEqual(reset["identity"]["run_id"], initial["identity"]["run_id"])
            ecu.observe.side_effect = ValueError("expired")
            failed = manager.operate("live", "progress")
            self.assertEqual(failed["state"], "FAILED")
            self.assertEqual(failed["error"]["operation"], "progress")
            ecu.close.assert_called_once()
            manager.remove("live")

    def test_pinned_renode_stimulus_dispatch(self):
        from unittest.mock import Mock
        with TemporaryDirectory() as temp:
            root = Path(temp)
            value = dict(ecu={"case": "gpio"}, image=root/"image", source_root=root/"source",
                         runner=root/"runner", metadata={}, output=root/"out")
            ecu = Mock()
            ecu.assign.return_value = {"state": "LOADED"}
            ecu.run.return_value = {"state": "COMPLETED", "report": {
                "native_result": "PASS", "acceptance": "NOT RUN",
                "mapped_ports": {"button": {"samples": [0, 1, 0]}}}}
            manager = ProviderCoordinator()
            with patch("engineering.simulation.native_ecu_renode.RenodeECU", return_value=ecu):
                manager.configure("case", config("renode-case-native", value, ["native_stimulus"]))
            with self.assertRaises(ValueError):
                manager.operate("case", "native_stimulus", {"value": 1})
            observed = manager.operate("case", "native_stimulus")
            self.assertEqual(observed["state"], "COMPLETED")
            self.assertEqual(observed["provider"]["batch_report"]["mapped_ports"]["button"]["samples"], [0, 1, 0])
            ecu.run.assert_called_once_with(root/"out")

    def test_logical_replay(self):
        one = verify_logical_replay(config(), [EVENT])
        two = verify_logical_replay(config(), [EVENT])
        self.assertEqual(one, two)
        self.assertEqual(one["logical_replay"], "MATCH")
        self.assertEqual(one["native_execution"], "NOT RUN")
        with self.assertRaises(ValueError):
            verify_logical_replay(config("qemu-native", {}), [])



@unittest.skipUnless(os.name == "posix", "native Genesis uses POSIX paths")
class GenesisNetworkLiveTests(unittest.TestCase):
    def test_explicit_capabilities_and_typed_gpio_admission(self):
        from engineering.simulation.genesis_live_provider import MODE, command
        info = negotiate(MODE, ["start", "stop", "pause", "resume", "native_stimulus"])
        self.assertEqual(info["pause_resume_scope"], "RENODE_ONLY_DISPATCH")
        for denied in ("step", "cross_provider_sync", "physical_timing", "inject_fault", "run_batch"):
            with self.assertRaises(ValueError):
                negotiate(MODE, [denied])
        self.assertEqual(command("native_stimulus", {
            "node_id": "front-left", "port": "button", "value": True}),
            {"action": "set-button", "zone": "front-left", "pressed": True})
        for arguments in (
            {"node_id": "hpc", "port": "button", "value": True},
            {"node_id": "front-left", "port": "button", "value": 1},
            {"node_id": "front-left", "port": "led", "value": True},
            {"node_id": "front-left", "port": "button", "value": True, "extra": 0},
        ):
            with self.assertRaises(ValueError):
                command("native_stimulus", arguments)

    def test_configuration_and_fresh_reset_without_native_execution(self):
        from engineering.simulation.genesis_live_provider import MODE
        with TemporaryDirectory() as temp:
            root = Path(temp)
            value = dict(source_root=str(root/"source"), source_commit="a"*40,
                         artifacts=str(root/"artifacts"), manifest_sha256="b"*64,
                         output=str(root/"first"), renode=str(root/"renode"),
                         renode_sha256="c"*64, qemu=str(root/"qemu"),
                         qemu_sha256="d"*64, bridge="br0", renode_tap="tap0",
                         qemu_tap="tap1", lifetime_seconds=60)
            manager = ProviderCoordinator()
            first = manager.configure("genesis", config(MODE, value, ["start"]))
            self.assertEqual(first["state"], "CONFIGURED")
            self.assertEqual(first["time"]["domain"], "INDEPENDENT_PROVIDER_CLOCKS")
            self.assertIsNone(first["time"]["value"])
            self.assertEqual(first["provider"]["provider_observation"]["node_ids"],
                             ["hpc", "front-left", "front-right", "rear-left", "rear-right", "cabin"])
            self.assertEqual(first["acceptance"], "NOT RUN")
            with self.assertRaises(ValueError):
                manager.operate("genesis", "reset", {"output": str(root/"first")})
            second = manager.operate("genesis", "reset", {"output": str(root/"second")})
            self.assertNotEqual(first["identity"]["run_id"], second["identity"]["run_id"])
            self.assertEqual(second["provider"]["provider_observation"]["output"], str(root/"second"))
            manager.close()
            manager.remove("genesis")

    def test_dispatch_does_not_invent_pause_or_observation(self):
        from engineering.simulation.genesis_live_provider import GenesisLiveSession
        with TemporaryDirectory() as temp:
            root = Path(temp)
            value = dict(source_root=str(root/"source"), source_commit="a"*40,
                         artifacts=str(root/"artifacts"), manifest_sha256="b"*64,
                         output=str(root/"out"), renode=str(root/"renode"),
                         renode_sha256="c"*64, qemu=str(root/"qemu"),
                         qemu_sha256="d"*64, bridge="br0", renode_tap="tap0",
                         qemu_tap="tap1", lifetime_seconds=60)
            session = GenesisLiveSession(value)
            session.state = "RUNNING"
            with patch.object(session, "_send", return_value={
                    "state": "DISPATCHED_NOT_OBSERVED", "action": "pause-renode"}) as send:
                result = session.operate("pause", {})
            send.assert_called_once_with({"action": "pause-renode"})
            self.assertEqual(result["state"], "RUNNING")
            self.assertEqual(result["provider_observation"]["observation_quality"],
                             "DISPATCH_OR_LIVENESS_ONLY")
            self.assertEqual(result["provider_observation"]["oaif_wire_interoperability"],
                             "NOT ESTABLISHED")
            self.assertIsNone(result["provider_observation"]["capture"])


if __name__ == "__main__":
    unittest.main()
