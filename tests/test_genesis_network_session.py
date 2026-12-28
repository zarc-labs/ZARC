"""Unit tests for the Genesis virtual GPIO bench session controller.

Nothing is executed here. ``genesis_network_session`` is loaded with
``importlib`` (``simulation/renode`` is a script tree, not an installed
package) and every host seam -- ``subprocess``, ``os``, ``selectors``,
``sys.stdin``, the executable pins, the network preflight and the launch
generator -- is replaced by an in-process double that records what the module
asked for. A passing test therefore proves the controller *refuses or
dispatches the right monitor text to its own test double*; it says nothing
about Renode, QEMU, firmware, the virtual bench or any real device, and no
such claim is made or implied.
"""
# SPDX-License-Identifier: Apache-2.0
import argparse
from contextlib import contextmanager
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import types
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[1]
RENODE_DIR = ROOT / "simulation" / "renode"
POSIX_HOST = os.name == "posix"


def load_script(name):
    if name in sys.modules and getattr(sys.modules[name], "__file__", "") == str(
            RENODE_DIR / (name + ".py")):
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, RENODE_DIR / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


launch = load_script("genesis_network_launch")
session = load_script("genesis_network_session")
ROLES = launch.ROLES
HEX64 = "a" * 64


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


# --------------------------------------------------------------- small pieces


class NeedAndDigestTests(unittest.TestCase):
    def test_need_is_a_value_error_gate(self):
        self.assertIsNone(launch.need(1, "unused"))
        with self.assertRaises(ValueError):
            launch.need(0, "unused")


class PinnedExecutableTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.tool = self.base / "tool.bin"
        self.tool.write_bytes(b"#!/bin/sh\nexit 0\n")
        self.digest = sha(self.tool.read_bytes())

    def test_refuses_a_relative_path_even_with_a_well_formed_digest(self):
        with self.assertRaises(ValueError) as ctx:
            session.pinned_executable(Path("tool.bin"), self.digest)
        self.assertIn("absolute executable and separate SHA-256 required",
                      str(ctx.exception))

    def test_refuses_a_digest_that_is_not_lowercase_sha256(self):
        for bad in (HEX64.upper(), "a" * 63, "a" * 65, "", "z" * 64, "a" * 63 + "g"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError) as ctx:
                    session.pinned_executable(self.tool, bad)
                self.assertIn("absolute executable and separate SHA-256 required",
                              str(ctx.exception))

    def test_refuses_bytes_that_do_not_match_the_pin(self):
        with self.assertRaises(ValueError) as ctx:
            session.pinned_executable(self.tool, sha(b"another binary"))
        self.assertIn("executable pin mismatch", str(ctx.exception))

    def test_accepts_only_a_path_whose_own_digest_and_bit_both_agree(self):
        if not os.access(self.tool, os.X_OK):
            self.skipTest("host does not report this file as executable")
        self.assertEqual(str(self.tool), session.pinned_executable(self.tool, self.digest))

    def test_a_different_pin_for_the_same_bytes_is_still_refused(self):
        """Pinning is content-addressed: retagging the same file must fail."""
        self.tool.write_bytes(b"#!/bin/sh\nexit 1\n")
        with self.assertRaises(ValueError):
            session.pinned_executable(self.tool, sha(b"#!/bin/sh\nexit 0\n"))


class MonitorPathTests(unittest.TestCase):
    def test_monitor_path_is_reachable_from_the_session_module(self):
        self.assertEqual("@/srv/lab/genesis.resc",
                         session.monitor_path("/srv/lab/genesis.resc"))
        for unsafe in ("srv/resc", "", "/srv/a b", "/srv/`x`", "/srv/;x", "/srv/$x"):
            with self.subTest(unsafe=unsafe):
                self.assertRaises(ValueError, session.monitor_path, unsafe)


# ---------------------------------------------------------------- preflight


class NetDouble:
    """Answers the ``ip -j`` queries network_preflight makes. Runs nothing."""

    def __init__(self, links=None, master=None, default4=None, default6=None,
                 same_namespace=False):
        self.calls = []
        self.master = {"renode": "br0", "qemu": "br0"} if master is None else master
        names = links or ["lo", "br0", "gntap0", "gqtap0"]
        self.links = [{"ifname": n, "master": None if n in ("lo", "br0") else
                       (self.master["renode"] if n == "gntap0" else self.master["qemu"])}
                      for n in names]
        self.default4 = default4 if default4 is not None else []
        self.default6 = default6 if default6 is not None else []
        self.same_namespace = same_namespace

    def stat(self, path):
        return types.SimpleNamespace(st_ino=1 if self.same_namespace and "self" in path
                                     else (2 if "self" in path else 1))

    def check_output(self, argv, timeout=None):
        argv = [str(a) for a in argv]
        self.calls.append(argv)
        if "link" in argv:
            return json.dumps(self.links)
        if "route" in argv:
            return json.dumps(self.default6 if "-6" in argv else self.default4)
        raise AssertionError("preflight asked for an unexpected command: %r" % (argv,))


@contextmanager
def host(namespace, net):
    with unittest.mock.patch.object(session, "sys", namespace), \
            unittest.mock.patch.object(session, "os",
                                       types.SimpleNamespace(stat=net.stat)), \
            unittest.mock.patch.object(session, "subprocess", net):
        yield net


LINUX = types.SimpleNamespace(platform="linux")
WIN = types.SimpleNamespace(platform="win32")


class NetworkPreflightTests(unittest.TestCase):
    def preflight(self, net, platform=LINUX, bridge="br0", renode_tap="gntap0",
                  qemu_tap="gqtap0"):
        with host(platform, net):
            session.network_preflight(bridge, renode_tap, qemu_tap)

    def test_refuses_any_non_linux_host(self):
        with self.assertRaises(ValueError) as ctx:
            self.preflight(NetDouble(), platform=WIN)
        self.assertIn("isolated Linux runner required", str(ctx.exception))

    def test_refuses_names_that_are_not_distinct_and_shell_safe(self):
        for args in (("br0", "gntap0", "gntap0"), ("br0", "br0", "gqtap0"),
                     ("br0", "gn tap", "gqtap0"), ("br0", "gntap0;", "gqtap0"),
                     ("br0", "x" * 16, "gqtap0"), ("br0", "", "gqtap0"),
                     ("br $()", "gntap0", "gqtap0")):
            with self.subTest(args=args):
                with self.assertRaises(ValueError) as ctx:
                    self.preflight(NetDouble(), bridge=args[0], renode_tap=args[1],
                                   qemu_tap=args[2])
                self.assertIn("invalid isolated interface names", str(ctx.exception))

    def test_refuses_the_host_network_namespace(self):
        with self.assertRaises(ValueError) as ctx:
            self.preflight(NetDouble(same_namespace=True))
        self.assertIn("separate network namespace required", str(ctx.exception))

    def test_refuses_any_interface_beyond_the_admitted_four(self):
        for extra in (["lo", "br0", "gntap0", "gqtap0", "eth0"],
                      ["lo", "br0", "gntap0"]):
            with self.subTest(links=extra):
                with self.assertRaises(ValueError) as ctx:
                    self.preflight(NetDouble(links=extra))
                self.assertIn("unexpected interface in virtual namespace",
                              str(ctx.exception))

    def test_refuses_a_tap_that_is_not_on_the_designated_bridge(self):
        for master in ({"renode": "br0", "qemu": "other"},
                       {"renode": None, "qemu": "br0"},
                       {"renode": None, "qemu": None}):
            with self.subTest(master=master):
                with self.assertRaises(ValueError) as ctx:
                    self.preflight(NetDouble(master=master))
                self.assertIn("both TAPs must be attached to the designated bridge",
                              str(ctx.exception))

    def test_refuses_a_default_route_in_either_family(self):
        for defaults in (([{"dst": "default"}], []), ([], [{"dst": "default"}])):
            with self.subTest(defaults=defaults):
                with self.assertRaises(ValueError) as ctx:
                    self.preflight(NetDouble(default4=defaults[0], default6=defaults[1]))
                self.assertIn("default route forbidden in virtual namespace",
                              str(ctx.exception))

    def test_admits_an_isolated_bridged_namespace_and_provisions_nothing(self):
        """Docstring: "Refuse an ordinary host network. This does not provision
        interfaces." So the only external calls allowed are read-only queries."""
        net = NetDouble()
        self.preflight(net)
        self.assertTrue(net.calls)
        mutation = {"add", "del", "delete", "set", "change", "newlink", "replace",
                    "tunnel", "addr", "address", "flush"}
        for argv in net.calls:
            self.assertEqual("ip", argv[0])
            self.assertIn("-j", argv)
            self.assertIn("show", argv)
            self.assertEqual(set(), mutation & set(argv))
        # link show, IPv4 default route, IPv6 default route: three reads only
        self.assertEqual(3, len(net.calls))
        self.assertEqual([["ip", "-j", "link", "show"],
                          ["ip", "-j", "route", "show", "default"],
                          ["ip", "-j", "-6", "route", "show", "default"]], net.calls)


# ------------------------------------------------------------------- stop()


class DeadProcess:
    def __init__(self, exit_code=0, wait_raises=None, pid=4242):
        self.exit_code = exit_code
        self.wait_raises = wait_raises or []
        self.wait_calls = []
        self.pid = pid
        self.returncode = exit_code

    def poll(self):
        return self.exit_code

    def wait(self, timeout=None):
        self.wait_calls.append(timeout)
        if self.wait_raises:
            raise self.wait_raises.pop(0)
        return self.exit_code


class AliveProcess(DeadProcess):
    def poll(self):
        return None


class StopTests(unittest.TestCase):
    def kill_calls(self, process, killpg_raises=None):
        calls = []

        def killpg(pid, sig):
            calls.append((pid, sig))
            if killpg_raises:
                raise killpg_raises

        fake = types.SimpleNamespace(killpg=killpg)
        with unittest.mock.patch.object(session, "os", fake):
            session.stop(process)
        return calls

    def test_none_is_not_an_error(self):
        self.assertEqual([], self.kill_calls(None))
        self.assertIsNone(session.stop(None))

    def test_an_already_exited_process_is_not_signalled(self):
        process = DeadProcess(exit_code=0)
        self.assertEqual([], self.kill_calls(process))
        self.assertEqual([], process.wait_calls)

    def test_a_live_process_is_sent_SIGTERM_once_with_a_bounded_wait(self):
        process = AliveProcess()
        calls = self.kill_calls(process)
        self.assertEqual([(4242, signal.SIGTERM)], calls)
        self.assertEqual([5], process.wait_calls)

    def test_a_process_that_ignores_SIGTERM_is_escalated_to_SIGKILL(self):
        if not hasattr(signal, "SIGKILL"):
            self.skipTest("this host has no SIGKILL; escalation path is Linux-only")
        process = AliveProcess(wait_raises=[subprocess.TimeoutExpired(cmd="x", timeout=5)])
        calls = self.kill_calls(process)
        self.assertEqual([(4242, signal.SIGTERM), (4242, signal.SIGKILL)], calls)
        self.assertEqual([5, 5], process.wait_calls)

    def test_a_process_that_already_vanished_is_reaped_not_killed_again(self):
        process = AliveProcess()
        calls = self.kill_calls(process, killpg_raises=ProcessLookupError())
        self.assertEqual([(4242, signal.SIGTERM)], calls)
        self.assertEqual([5], process.wait_calls)


class EmitTests(unittest.TestCase):
    def capture(self, record):
        buffer = io.StringIO()
        with unittest.mock.patch.object(sys, "stdout", buffer):
            session.emit(record)
        return buffer.getvalue()

    def test_emits_exactly_one_sorted_json_line(self):
        line = self.capture({"z": 1, "a": 2})
        self.assertEqual('{"a": 2, "z": 1}\n', line)
        self.assertEqual(1, line.count("\n"))

    def test_refuses_to_emit_non_finite_numbers(self):
        """allow_nan=False: an unobserved/NaN measurement can never be
        serialised into the evidence stream, it raises instead."""
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.capture({"health": bad})

    def test_refuses_to_emit_a_value_json_cannot_represent(self):
        with self.assertRaises(TypeError):
            self.capture({"value": {1, 2}})


# ---------------------------------------------------------------------- run()


class RunDouble:
    """Stands in for the two host processes. Records monitor dispatches."""

    def __init__(self, commands, renode_dead=False):
        self.commands = list(commands)
        self.dispatched = []
        self.renode_dead = renode_dead
        self.reads = 0
        self.hpc = None
        self.renode = None
        self.spawned = []

    def pinned_executable(self, path, sha_value):
        return str(path)

    def network_preflight(self, *a):
        self.preflight_calls = getattr(self, "preflight_calls", 0) + 1

    def generate(self, source, artifacts, output, renode_tap, qemu_tap):
        self.generate_calls = getattr(self, "generate_calls", 0) + 1
        output = Path(output)
        output.mkdir(parents=True, exist_ok=True)
        (output / "qemu-argv.json").write_text(
            json.dumps(["qemu-system-aarch64", "-display", "none"]), encoding="utf-8")

    def monitor_path(self, path):
        return "@" + re.sub(r"^[A-Za-z]:", "", str(path).replace("\\", "/"))

    def popen(self, argv, **kwargs):
        proc = AliveProcess(pid=len(self.dispatched) + 100)
        proc.stdin = _RecordingStdin(self.dispatched)
        self.spawned.append(list(argv))
        if len(self.spawned) == 1:
            self.hpc = proc
        else:
            self.renode = proc
            if self.renode_dead:
                proc.poll = lambda: 1
        return proc

    def read(self, fd, size):
        if not self.commands:
            return b""
        return self.commands.pop(0)


class _RecordingStdin:
    def __init__(self, sink):
        self.sink = sink
        self.flushes = 0

    def write(self, raw):
        self.sink.append(raw.decode("ascii").rstrip("\n"))
        return len(raw)

    def flush(self):
        self.flushes += 1


@contextmanager
def driving(double, stdin_chunks=None):
    """Swap every host seam in ``genesis_network_session.run`` for a double."""
    queue = list(double.commands if stdin_chunks is None else stdin_chunks)

    def read(fd, size):
        if not queue:
            return b""
        return queue.pop(0)

    double.read = read
    os_double = types.SimpleNamespace(
        read=read, killpg=lambda pid, sig: double.killpg.append((pid, sig)),
        access=lambda *a: True, stat=lambda p: os.stat(p))
    double.killpg = []
    subprocess_double = types.SimpleNamespace(
        Popen=double.popen, DEVNULL=subprocess.DEVNULL, STDOUT=subprocess.STDOUT,
        PIPE=subprocess.PIPE, SubprocessError=subprocess.SubprocessError,
        TimeoutExpired=subprocess.TimeoutExpired)
    selectors_double = types.SimpleNamespace(
        DefaultSelector=FakeSelector, EVENT_READ=1)
    stdin = open(os.devnull, "rb")
    try:
        with unittest.mock.patch.object(session, "pinned_executable",
                                        double.pinned_executable), \
                unittest.mock.patch.object(session, "network_preflight",
                                           double.network_preflight), \
                unittest.mock.patch.object(session, "generate", double.generate), \
                unittest.mock.patch.object(session, "monitor_path", double.monitor_path), \
                unittest.mock.patch.object(session, "subprocess", subprocess_double), \
                unittest.mock.patch.object(session, "selectors", selectors_double), \
                unittest.mock.patch.object(session, "os", os_double), \
                unittest.mock.patch.object(session, "sys",
                                           types.SimpleNamespace(
                                               platform="linux", stdin=stdin)):
            yield double
    finally:
        stdin.close()


class FakeSelector:
    def __init__(self):
        self.registered = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def register(self, fileno, events):
        self.registered.append(fileno)

    def select(self, timeout=None):
        return [types.SimpleNamespace(events=1)]


def line(record):
    return (json.dumps(record, sort_keys=True) + "\n").encode("ascii")


class RunSessionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.args = argparse.Namespace(
            source=self.base / "repo", artifacts=self.base / "artifacts",
            output=self.base / "launch", renode=self.base / "renode",
            qemu=self.base / "qemu", renode_sha256=HEX64, qemu_sha256=HEX64,
            bridge="br0", renode_tap="gntap0", qemu_tap="gqtap0", duration=20)

    def drive(self, commands, **kwargs):
        double = RunDouble(commands, **kwargs)
        out = io.StringIO()
        with unittest.mock.patch.object(sys, "stdout", out):
            with driving(double):
                session.run(self.args)
        return double, [json.loads(l) for l in out.getvalue().splitlines() if l.strip()]

    def test_bad_executable_pin_stops_the_session_before_anything_is_prepared(self):
        """Docstring: "Only trusted pinned tools on an operator-provisioned
        isolated Linux network are admitted." An unverified tool must abort
        before the interface check, before the launch tree is generated and
        before any process object exists."""
        double = RunDouble([line({"action": "stop"})])

        def pinned(path, sha_value):
            raise ValueError("executable pin mismatch")

        with unittest.mock.patch.object(sys, "stdout", io.StringIO()):
            with driving(double):
                with unittest.mock.patch.object(session, "pinned_executable", pinned):
                    with self.assertRaises(ValueError) as ctx:
                        session.run(self.args)
        self.assertIn("executable pin mismatch", str(ctx.exception))
        self.assertEqual(0, getattr(double, "preflight_calls", 0))
        self.assertEqual(0, getattr(double, "generate_calls", 0))
        self.assertEqual([], double.spawned)
        self.assertEqual([], double.dispatched)
        self.assertEqual([], double.killpg)

    def test_admission_order_is_pin_then_namespace_then_generation(self):
        order = []
        double = RunDouble([line({"action": "stop"})])

        def pinned(path, sha_value):
            order.append("pin")
            return str(path)

        def preflight(*a):
            order.append("preflight")

        def generate(source, artifacts, output, renode_tap, qemu_tap):
            order.append("generate")
            double.generate(source, artifacts, output, renode_tap, qemu_tap)

        with unittest.mock.patch.object(sys, "stdout", io.StringIO()):
            with driving(double):
                with unittest.mock.patch.object(session, "pinned_executable", pinned), \
                        unittest.mock.patch.object(session, "network_preflight", preflight), \
                        unittest.mock.patch.object(session, "generate", generate):
                    session.run(self.args)
        # admission is monotone: every tool pin is checked first, the namespace
        # check precedes generation, and nothing is spawned until both pass
        self.assertEqual(["pin", "pin"], order[:2])
        self.assertLess(order.index("preflight"), order.index("generate"))
        self.assertEqual(2, len(double.spawned))

    def test_the_only_external_actions_are_two_pinned_launches_and_fixed_dispatches(self):
        double, records = self.drive([line({"action": "run-renode"}),
                                      line({"action": "stop"})])
        self.assertEqual(1, double.generate_calls)
        self.assertEqual(1, double.preflight_calls)
        self.assertEqual(2, len(double.killpg))
        self.assertIn("include ", double.dispatched[0])
        self.assertEqual("start", double.dispatched[1])
        self.assertEqual(2, len(double.spawned))
        # the operator cannot steer the spawn lines: only the two pinned
        # executables vary, the flags are the fixed virtual-only dispatch set
        self.assertEqual([str(self.args.qemu), "-display", "none"], double.spawned[0])
        self.assertEqual([str(self.args.renode), "--disable-xwt", "--plain", "--console"],
                         double.spawned[1])
        states = [r["state"] for r in records]
        self.assertEqual(["PROCESSES_STARTED", "DISPATCHED_NOT_OBSERVED", "STOPPED"], states)

    def test_button_requests_map_to_the_fixed_monitor_dispatches(self):
        double, records = self.drive([
            line({"action": "set-button", "zone": "cabin", "pressed": True}),
            line({"action": "set-button", "zone": "front-left", "pressed": False}),
            line({"action": "stop"})])
        self.assertIn('mach set "cabin"', double.dispatched)
        self.assertIn("sysbus.gpioPortC.button Press", double.dispatched)
        self.assertIn('mach set "front-left"', double.dispatched)
        self.assertIn("sysbus.gpioPortC.button Release", double.dispatched)
        dispatched = [r for r in records if r["state"] == "DISPATCHED_NOT_OBSERVED"]
        self.assertEqual(2, len(dispatched))
        for record in dispatched:
            self.assertEqual("RENODE_MONITOR", record["scope"])
            self.assertEqual("NOT RUN", record["acceptance"])

    def test_unsafe_or_malformed_commands_are_refused_without_ending_the_session(self):
        bad = [
            (b'{"action": "set-button", "zone": "attic", "pressed": true}\n',
             "invalid virtual button request"),
            (b'{"action": "set-button", "zone": "cabin", "pressed": "yes"}\n',
             "invalid virtual button request"),
            (b'{"action": "set-button", "zone": "cabin", "pressed": true, "hold": 1}\n',
             "invalid virtual button request"),
            (b'{"action": "status", "extra": 1}\n', "unexpected command fields"),
            (b'{"action": "run-renode", "zone": "cabin"}\n', "unexpected command fields"),
            (b'{"action": "teleport"}\n', "unsupported operation"),
            (b'{"action": 7}\n', "invalid command"),
            (b'[1, 2]\n', "invalid command"),
            (b'not json\n', None),
            (b'{"action": "stop", "action": "stop"}\n', "duplicate command key"),
        ]
        double = RunDouble([raw for raw, _ in bad] + [line({"action": "stop"})])
        out = io.StringIO()
        with unittest.mock.patch.object(sys, "stdout", out):
            with driving(double):
                session.run(self.args)
        records = [json.loads(l) for l in out.getvalue().splitlines() if l.strip()]
        refused = [r["reason"] for r in records if r["state"] == "REFUSED"]
        self.assertEqual(len(bad), len(refused))
        for reason, (_, expected) in zip(refused, bad):
            if expected:
                self.assertIn(expected, reason)
        # the "stop" line still terminated the loop cleanly afterwards
        self.assertEqual("STOPPED", records[-1]["state"])
        # nothing but the initial include reached the monitor: a refused command
        # must never be dispatched under any part of its rejected text
        self.assertEqual(1, len(double.dispatched))
        for text in double.dispatched:
            for needle in ("attic", "teleport", "extra", "hold", "Press", "Release"):
                self.assertNotIn(needle, text)

    def test_status_reports_liveness_without_claiming_observed_health(self):
        _, records = self.drive([line({"action": "status"}), line({"action": "stop"})])
        status = [r for r in records if r["state"] == "PROCESS_STATUS"]
        self.assertEqual(1, len(status))
        self.assertEqual("NOT_OBSERVED", status[0]["health"])
        self.assertEqual([True, True],
                         [status[0]["renode_alive"], status[0]["hpc_alive"]])
        self.assertNotIn("DISPATCHED_NOT_OBSERVED",
                         [r["state"] for r in records if r.get("action") == "status"])

    def test_session_result_records_digests_of_what_was_captured(self):
        double, records = self.drive([line({"action": "stop"})])
        launch_dir = self.args.output
        final = json.loads((launch_dir / "session-result.json")
                           .read_text(encoding="utf-8"))
        self.assertEqual(final, records[-1])
        self.assertEqual("STOPPED", final["state"])
        self.assertEqual("NOT RUN", final["acceptance"])
        empty = sha(b"")
        self.assertEqual(empty, final["hpc_capture_sha256"])
        self.assertEqual(empty, final["renode_monitor_sha256"])
        self.assertEqual(set(ROLES), set(final["zone_uart_sha256"]))
        self.assertEqual({r: None for r in ROLES}, final["zone_uart_sha256"])
        self.assertEqual(HEX64, final["renode_sha256"])
        self.assertEqual(HEX64, final["qemu_sha256"])
        self.assertTrue((launch_dir / "hpc-uart.log").is_file())

    def test_captured_zone_uart_bytes_are_reported_by_digest_not_inlined(self):
        double = RunDouble([line({"action": "stop"})])
        original_generate = double.generate

        def generate_with_uart(source, artifacts, output, renode_tap, qemu_tap):
            original_generate(source, artifacts, output, renode_tap, qemu_tap)
            payload = b"zone uart traffic\n"
            (Path(output) / (ROLES[0] + ".uart")).write_bytes(payload)
            double.uart_payload = payload

        double.generate = generate_with_uart
        with unittest.mock.patch.object(sys, "stdout", io.StringIO()):
            with driving(double):
                session.run(self.args)
        final = json.loads((self.args.output / "session-result.json")
                           .read_text(encoding="utf-8"))
        self.assertEqual(sha(double.uart_payload), final["zone_uart_sha256"][ROLES[0]])
        self.assertIsNone(final["zone_uart_sha256"][ROLES[1]])

    def test_a_monitor_that_died_before_the_first_command_is_fatal_not_swallowed(self):
        double = RunDouble([line({"action": "stop"})], renode_dead=True)
        with self.assertRaises(ValueError) as ctx:
            with unittest.mock.patch.object(sys, "stdout", io.StringIO()):
                with driving(double):
                    session.run(self.args)
        self.assertIn("Renode monitor unavailable", str(ctx.exception))
        # cleanup still runs, but only for the process that is actually alive
        self.assertEqual(1, len(double.killpg))

    def test_an_unterminated_or_oversized_command_line_aborts_the_session(self):
        double = RunDouble([b"x" * 5000])
        with self.assertRaises(ValueError) as ctx:
            with unittest.mock.patch.object(sys, "stdout", io.StringIO()):
                with driving(double):
                    session.run(self.args)
        self.assertIn("unterminated or oversized command", str(ctx.exception))
        self.assertTrue(len(double.dispatched) <= 1)


class MainTests(unittest.TestCase):
    def invoke(self, argv, **patches):
        saved = list(sys.argv)
        sys.argv = ["genesis_network_session", *argv]
        err = io.StringIO()
        try:
            with unittest.mock.patch.object(sys, "stderr", err):
                for name, value in patches.items():
                    self_patch = unittest.mock.patch.object(session, name, value)
                    self_patch.start()
                    self.addCleanup(self_patch.stop)
                return session.main(), err.getvalue()
        finally:
            sys.argv = saved

    BASE = ["--source", "/srv/repo", "--artifacts", "/srv/art", "--output", "/srv/out",
            "--renode", "/srv/renode", "--qemu", "/srv/qemu",
            "--renode-sha256", HEX64, "--qemu-sha256", HEX64,
            "--bridge", "br0", "--renode-tap", "gntap0", "--qemu-tap", "gqtap0"]

    def test_session_duration_is_bounded_on_both_ends(self):
        for duration in ("0", "-1", "3601", "99999"):
            with self.subTest(duration=duration):
                code, err = self.invoke(self.BASE + ["--duration", duration])
                self.assertEqual(2, code)
                self.assertIn("session duration outside bound", err)

    def test_default_duration_is_within_the_admitted_window(self):
        calls = []
        code, _ = self.invoke(self.BASE, run=lambda args: calls.append(args.duration))
        self.assertEqual(0, code)
        self.assertEqual([300], calls)
        self.assertTrue(1 <= calls[0] <= 3600)

    def test_a_refusal_from_the_session_layer_is_reported_as_exit_two(self):
        code, err = self.invoke(self.BASE + ["--duration", "30"],
                                run=lambda args: (_ for _ in ()).throw(
                                    ValueError("executable pin mismatch")))
        self.assertEqual(2, code)
        self.assertTrue(err.startswith("Genesis session refused or failed: "))

    def test_interrupt_is_reported_as_the_conventional_signal_exit_code(self):
        code, err = self.invoke(self.BASE + ["--duration", "30"],
                                run=lambda args: (_ for _ in ()).throw(KeyboardInterrupt()))
        self.assertEqual(130, code)
        self.assertEqual("", err)

    def test_a_crash_outside_the_admitted_error_types_is_not_swallowed(self):
        with self.assertRaises(RuntimeError):
            self.invoke(self.BASE + ["--duration", "30"],
                        run=lambda args: (_ for _ in ()).throw(RuntimeError("boom")))


if __name__ == "__main__":
    unittest.main()
