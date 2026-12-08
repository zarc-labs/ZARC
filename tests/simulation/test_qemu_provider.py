"""Host provider tests; native process calls and strict parser boundary are mocked."""
# SPDX-License-Identifier: MIT
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
import json
import sys
import unittest
from unittest.mock import patch

from engineering.simulation import qemu_provider as q


class QemuProviderTests(unittest.TestCase):
    def test_fixed_plan(self):
        build, launch, elf = q.build_plan(Path("source"), Path("out"), "west", "qemu")
        fixture = str(Path("source") / q.FIXTURE)
        build_dir = str(Path("out") / "build")
        elf_path = str(elf)
        capture_path = str(Path("out") / "uart.txt")
        self.assertEqual(build, ["west", "build", "-p", "always", "-b", "qemu_cortex_m3",
                                 fixture, "-d", build_dir])
        self.assertEqual(launch[1:], [str(Path(fixture) / "run.py"), "qemu",
                                      elf_path, capture_path])

    def test_invalid_revision_and_output(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            with self.assertRaisesRegex(ValueError, "source revision"):
                q.execute(root, "HEAD", root, root, root, root / "out")
            with self.assertRaisesRegex(ValueError, "output must be new"):
                q.execute(root, "a" * 40, root, root, root, root / "out")

    def test_missing_toolchain(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            source, workspace, sdk = (root / n for n in ("src", "ws", "sdk"))
            source.mkdir(); (workspace / ".west").mkdir(parents=True); sdk.mkdir()
            with self.assertRaisesRegex(ValueError, "QEMU executable unavailable"):
                q.execute(source, "a" * 40, workspace, sdk, root / "missing", root / "out")
            self.assertFalse((root / "out").exists())

    def fixture(self, root):
        source, workspace, sdk, output = (root / n for n in ("src", "ws", "sdk", "out"))
        source.mkdir(); (workspace / ".west").mkdir(parents=True)
        (workspace / "zephyr").mkdir(); sdk.mkdir()
        (sdk / "sdk_version").write_text("0.17.2\n")
        binary = root / "qemu"; binary.write_bytes(b"mock executable"); binary.chmod(0o700)
        return source, "a" * 40, workspace, sdk, binary, output

    def test_success_and_failure_dispatch(self):
        for reject in (None, "capture", "version", "build", "launch"):
            with self.subTest(reject=reject), TemporaryDirectory() as d:
                args = self.fixture(Path(d)); output = args[-1]
                commands = []
                def run(argv, cwd, env, log, timeout):
                    commands.append(argv)
                    if argv[0] == "west":
                        elf = output / "build/zephyr/zephyr.elf"
                        elf.parent.mkdir(parents=True); elf.write_bytes(b"firmware")
                        if reject == "build":
                            args[-2].write_bytes(b"replaced executable")
                    if argv[0] == sys.executable:
                        (output / "uart.txt").write_bytes(b"capture")
                        if reject == "launch":
                            args[-2].write_bytes(b"replaced executable")
                def parse(raw):
                    self.assertEqual(raw, b"capture")
                    if reject == "capture":
                        raise ValueError("capture refused")
                    return {"baseline": [], "revised": []}
                lab = ModuleType("simulation.renode.lab"); lab.run_command = run
                parser = ModuleType("engineering.simulation.cross_provider")
                parser.qemu_observations = parse; parser.read_bounded = lambda p: p.read_bytes()
                modules = {"simulation": ModuleType("simulation"),
                           "simulation.renode": ModuleType("simulation.renode"),
                           "simulation.renode.lab": lab, "engineering.simulation.cross_provider": parser}
                responses = iter(["a" * 40, "b" * 40, "b" * 40, "", "QEMU mock"])
                def query(argv, cwd):
                    if reject == "version" and argv[-1] == "--version":
                        args[-2].write_bytes(b"replaced executable")
                    return next(responses)
                with patch.dict(sys.modules, modules), patch.object(q.shutil, "which", return_value="west"), \
                     patch.object(q, "query", side_effect=query):
                    if reject:
                        message = "capture refused" if reject == "capture" else "QEMU executable changed"
                        with self.assertRaisesRegex(ValueError, message):
                            q.execute(*args)
                        self.assertFalse((output / "qemu-provider.json").exists())
                    else:
                        record = q.execute(*args)
                        self.assertEqual(record["native_result"], "PASS")
                        self.assertEqual(record["acceptance"], "NOT RUN")
                        self.assertEqual(json.loads((output / "qemu-provider.json").read_text()), record)
                if reject == "version":
                    self.assertEqual(commands, [])
                else:
                    self.assertEqual(len(commands), 3 if reject == "build" else 4)
                    self.assertEqual(commands[-1][:3], ["git", "worktree", "remove"])

    def test_facade_qemu_mode(self):
        from engineering.simulation.provider_session import ProviderSession
        session = ProviderSession()
        config = dict(source_root="src", source_commit="a" * 40, zephyr_workspace="ws",
                      sdk="sdk", binary="qemu", output="out")
        configured = session.configure("qemu-native", config)
        self.assertTrue(configured["capabilities"]["batch"])
        self.assertFalse(configured["capabilities"]["step"])
        for action in (session.start, session.step, session.stop, session.reset):
            with self.assertRaises(ValueError):
                action()
        with patch.object(q, "execute", return_value={"acceptance": "NOT RUN"}) as execute:
            self.assertEqual(session.run_batch()["state"], "COMPLETED")
            self.assertEqual(execute.call_args.kwargs["source_commit"], "a" * 40)
        with self.assertRaises(ValueError):
            session.run_batch()

    def test_facade_failure_and_invalid_reconfiguration(self):
        from engineering.simulation.provider_session import ProviderSession
        session = ProviderSession()
        config = dict(source_root="src", source_commit="a" * 40, zephyr_workspace="ws",
                      sdk="sdk", binary="qemu", output="out")
        session.configure("qemu-native", config)
        with self.assertRaises(ValueError):
            session.configure("qemu-native", dict(config, source_commit="HEAD"))
        self.assertEqual(session.observe()["state"], "CONFIGURED")
        with patch.object(q, "execute", side_effect=ValueError("native failed")):
            with self.assertRaisesRegex(ValueError, "native failed"):
                session.run_batch()
        self.assertEqual(session.observe()["state"], "FAILED")
        self.assertIsNone(session.observe()["batch_report"])

    def test_riscv_plan_and_refusal(self):
        build, launch, _ = q.build_plan(Path("source"), Path("out"), "west", "qemu", "qemu_riscv32")
        self.assertEqual(build[5], "qemu_riscv32")
        self.assertEqual(launch[-2:], ["--board", "qemu_riscv32"])
        with self.assertRaisesRegex(ValueError, "unsupported QEMU board"):
            q.build_plan(Path("source"), Path("out"), "west", "qemu", "other")

    def test_riscv_facade_dispatch(self):
        from engineering.simulation.provider_session import ProviderSession
        session = ProviderSession()
        config = dict(source_root="src", source_commit="a" * 40, zephyr_workspace="ws",
                      sdk="sdk", binary="qemu", output="out", board="qemu_riscv32")
        session.configure("qemu-native", config)
        with self.assertRaisesRegex(ValueError, "unsupported QEMU board"):
            session.configure("qemu-native", dict(config, board="unknown"))
        self.assertEqual(session.observe()["state"], "CONFIGURED")
        with patch.object(q, "execute", return_value={"acceptance": "NOT RUN"}) as execute:
            self.assertEqual(session.run_batch()["state"], "COMPLETED")
            self.assertEqual(execute.call_args.kwargs["board"], "qemu_riscv32")
