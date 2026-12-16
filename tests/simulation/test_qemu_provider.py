"""Host provider tests; only host tool invocations are stubbed, the capture oracle is the shipped one."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
import sys
import unittest
from unittest.mock import patch

from engineering.simulation import qemu_provider as q
from engineering.simulation.cross_provider import qemu_observations, read_bounded


def capture():
    """Marker bytes the pinned fixture writes on one complete logical run."""
    rows = [f"ZARC-QEMU {v} {i} {b} {d if b else 0}"
            for v, d in enumerate((50, 25)) for i, b in enumerate((0, 1, 0))]
    return ("\n".join(rows + ["ZARC-QEMU STACK UNUSED 128", "ZARC-QEMU DONE"]) + "\n").encode()


NATIVE = capture()

# Written out literally: deriving the expectation from qemu_observations would make
# the assertion agree with whatever that oracle happens to decide.
OBSERVATIONS = {
    "baseline": [{"sequence": 0, "button": False, "duty": 0},
                 {"sequence": 1, "button": True, "duty": 50},
                 {"sequence": 2, "button": False, "duty": 0}],
    "revised": [{"sequence": 0, "button": False, "duty": 0},
                {"sequence": 1, "button": True, "duty": 25},
                {"sequence": 2, "button": False, "duty": 0}],
}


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

    def dispatch(self, root, raw, commands, reject=None, zephyr=None):
        """Stand in for the host tools only; the capture oracle stays the shipped one."""
        args = self.fixture(root); output = args[-1]
        zephyr = zephyr or (q.ZEPHYR_COMMIT, q.ZEPHYR_COMMIT)
        responses = iter(["a" * 40, *zephyr, "", "QEMU mock"])
        def run(argv, cwd, env, log, timeout):
            commands.append(argv)
            if argv[0] == "west":
                elf = output / "build/zephyr/zephyr.elf"
                elf.parent.mkdir(parents=True); elf.write_bytes(b"firmware")
                if reject == "build":
                    args[-2].write_bytes(b"replaced executable")
            if argv[0] == sys.executable:
                (output / "uart.txt").write_bytes(raw)
                if reject == "launch":
                    args[-2].write_bytes(b"replaced executable")
        def query(argv, cwd):
            if reject == "version" and argv[-1] == "--version":
                args[-2].write_bytes(b"replaced executable")
            return next(responses)
        lab = ModuleType("simulation.renode.lab"); lab.run_command = run
        parser = ModuleType("engineering.simulation.cross_provider")
        parser.qemu_observations = qemu_observations; parser.read_bounded = read_bounded
        modules = {"simulation": ModuleType("simulation"),
                   "simulation.renode": ModuleType("simulation.renode"),
                   "simulation.renode.lab": lab, "engineering.simulation.cross_provider": parser}
        with patch.dict(sys.modules, modules), patch.object(q.shutil, "which", return_value="west"), \
             patch.object(q, "query", side_effect=query):
            return q.execute(*args)

    def test_dispatch_refuses_changed_and_missing_inputs(self):
        for reject in ("version", "build", "launch"):
            with self.subTest(reject=reject), TemporaryDirectory() as d:
                root = Path(d); commands = []
                with self.assertRaisesRegex(ValueError, "QEMU executable changed"):
                    self.dispatch(root, NATIVE, commands, reject)
                self.assertFalse((root / "out" / "qemu-provider.json").exists())
                if reject == "version":
                    self.assertEqual(commands, [])
                else:
                    self.assertEqual(len(commands), 3 if reject == "build" else 4)
                    self.assertEqual(commands[-1][:3], ["git", "worktree", "remove"])

    def test_pass_verdict_is_derived_from_the_captured_bytes(self):
        with TemporaryDirectory() as d:
            root = Path(d); commands = []
            record = self.dispatch(root, NATIVE, commands)
            self.assertEqual(record["native_result"], "PASS")
            self.assertEqual(record["acceptance"], "NOT RUN")
            self.assertEqual(record["observations"], OBSERVATIONS)
            self.assertEqual(record["uart_sha256"], hashlib.sha256(NATIVE).hexdigest())
            self.assertEqual(json.loads((root / "out" / "qemu-provider.json").read_text()), record)
            self.assertEqual(len(commands), 4)
            self.assertEqual(commands[-1][:3], ["git", "worktree", "remove"])

    def test_contradictory_capture_yields_no_record(self):
        # The shipped oracle has to refuse the run, so a capture that contradicts
        # the logical fixture cannot leave a PASS record behind.
        for raw in (NATIVE.replace(b"ZARC-QEMU DONE\n", b""),
                    NATIVE.replace(b"ZARC-QEMU 1 1 1 25", b"ZARC-QEMU 1 1 1 50"),
                    NATIVE + b"ZARC-QEMU DONE\n",
                    NATIVE.replace(b"ZARC-QEMU STACK UNUSED 128\n", b""),
                    NATIVE.replace(b"ZARC-QEMU 0 0 0 0", b"ZARC-QEMU FAIL")):
            with self.subTest(tail=raw[-26:]), TemporaryDirectory() as d:
                root = Path(d)
                with self.assertRaises(ValueError):
                    self.dispatch(root, raw, [])
                self.assertFalse((root / "out" / "qemu-provider.json").exists())

    def test_zephyr_identity_is_the_pinned_commit_not_a_local_tag(self):
        # A local tag can be moved or re-created, so neither an unrelated HEAD nor
        # a retagged v4.2.0 may stand in for the revision the workflows pin.
        self.assertEqual(q.ZEPHYR_COMMIT, "413b789deb391d3a37d06b463288a5fe765ee57e")
        for zephyr in (("b" * 40, "b" * 40), (q.ZEPHYR_COMMIT, "c" * 40)):
            with self.subTest(zephyr=zephyr), TemporaryDirectory() as d:
                root = Path(d)
                with self.assertRaisesRegex(ValueError, "Zephyr"):
                    self.dispatch(root, NATIVE, [], zephyr=zephyr)
                self.assertFalse((root / "out").exists(), "no run may start on an unpinned Zephyr")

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

if __name__ == "__main__":
    unittest.main()
