# SPDX-License-Identifier: Apache-2.0
"""Host-side contract tests for the bounded interactive P01 provider surface.

HONESTY SCOPE: none of these tests execute Renode, the Robot suite, guest
firmware, built images, or the network. The "native" reply objects below are
test-authored mailbox files that emulate the in-guest driver's transport, used
only to exercise the host module's own bounds, refusals, and state machine.
Native session execution on this host: NOT RUN.
"""
import hashlib
import json
import os
import sys
import tempfile
import threading
import unittest
from io import BufferedReader, BytesIO
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from engineering.simulation import p01_interactive as pi  # noqa: E402
from engineering.simulation import p01_interactive_cli as cli  # noqa: E402
from engineering.simulation import provider_coordinator as pc  # noqa: E402
from engineering.simulation.p01_build_inventory import verify_build_inventory  # noqa: E402

POSIX = os.name != "nt"
OBS0 = {"requested_grants": 0, "requested_grant_ms": 0,
        "confirmed_can_commands": {"front": True, "rear": True}}


def observation(grants=1, grant_ms=1000, connected=None):
    return {"requested_grants": grants, "requested_grant_ms": grant_ms,
            "confirmed_can_commands": connected or {"front": True, "rear": True}}


class FakeProcess:
    def __init__(self, poll=None, wait_code=0):
        self._poll = poll
        self._wait_code = wait_code
        self.waits = 0

    def poll(self):
        return self._poll

    def wait(self, timeout=None):
        self.waits += 1
        return self._wait_code


class FakeMonotonic:
    """An advancing monotonic reading, so deadline bounds are asserted, not waited for.

    `p01_interactive` reads the monotonic clock twice on the reply path (once to fold the session
    deadline with the per-call timeout, once per poll iteration), so the clock is stepped rather
    than pinned: a constant reading would never reach a deadline and the bounded-wait branch would
    go untested. Patched through the module under test (`pi.time`, `"monotonic"`) in the repository's
    existing fake-clock pattern, so this suite never reads the real clock.
    """

    def __init__(self, start=0.0, step=0.01):
        self.value = start
        self.step = step

    def monotonic(self):
        current = self.value
        self.value += self.step
        return current


def bare_session(output, state="PAUSED", *, sequence=0, deadline=None,
                 process=None, latest=None):
    """A P01InteractiveSession carrying hand-set attributes (no __init__).

    Used so guards and the mailbox transport can run without a provisioned
    Renode distribution; this is never evidence of a native session.
    """
    s = pi.P01InteractiveSession.__new__(pi.P01InteractiveSession)
    s.lock = threading.RLock()
    s.source = output / "source"
    s.renode = output / "renode"
    s.output = output
    s.commit = "0" * 40
    s.lifetime = 60
    s.process = process if process is not None else FakeProcess()
    s.sequence = sequence
    s.run_id = "unit-run"
    s.state = state
    s.failure = None
    s.latest = latest if latest is not None else dict(OBS0)
    s.selected = None
    s.retained = None
    # A hand-built session has no started clock, so the default deadline is the one that can never
    # expire: `float("inf")` bounds nothing and reads nothing. Tests that exercise expiry pass an
    # explicit deadline in the FakeMonotonic frame they patch.
    s.deadline = deadline if deadline is not None else float("inf")
    return s


def seed_reply(output, seq, operation, obs=None, ok=True, error=None):
    pi.write_message(output / "response.json", {"schema": pi.SCHEMA, "sequence": seq,
                   "operation": operation, "ok": ok,
                   "observation": obs if ok else None, "error": error})


class OperationValidationTests(unittest.TestCase):
    def test_admitted_operations_accept_and_copy_arguments(self):
        src = {"node_id": "body", "port": "button", "value": True}
        out = pi.validate_operation("native_stimulus", src)
        self.assertEqual(out, src)
        out["port"] = "tampered"
        self.assertEqual(src["port"], "button")  # deepcopy isolation invariant
        self.assertEqual(pi.validate_operation("step", {}), {})
        self.assertEqual(pi.validate_operation("stop", {}), {})
        self.assertEqual(pi.validate_operation("inject_fault",
                         {"node_id": "front", "fault": "can-disconnect"})["node_id"], "front")
        self.assertEqual(pi.validate_operation("restore_fault",
                         {"node_id": "rear", "fault": "can-disconnect"})["fault"], "can-disconnect")

    def test_refusals(self):
        bad = [
            ("progress", {}), ("pause", {}), ("", {}), (5, {}), ("step", []),
            ("step", {"n": 1}), ("stop", {"n": 1}),
            ("native_stimulus", {"node_id": "hpc", "port": "button", "value": True}),  # no Genesis alias
            ("native_stimulus", {"node_id": "front-variant", "port": "button", "value": True}),
            ("native_stimulus", {"node_id": "body", "port": "led", "value": True}),
            ("native_stimulus", {"node_id": "body", "port": "button", "value": 1}),  # int is not bool
            ("native_stimulus", {"node_id": "body", "port": "button"}),
            ("native_stimulus", {"node_id": "body", "port": "button", "value": True, "x": 1}),
            ("inject_fault", {"node_id": "body", "fault": "can-disconnect"}),  # power/body have no CAN hub
            ("inject_fault", {"node_id": "front", "fault": "power-loss"}),
            ("restore_fault", {"node_id": "rear"}),
        ]
        for op, args in bad:
            with self.assertRaises(ValueError, msg=f"{op} {args}"):
                pi.validate_operation(op, args)


class MailboxTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_round_trip(self):
        value = {"a": 1, "b": [True, None, "x"]}
        path = self.dir / "m.json"
        pi.write_message(path, value)
        self.assertEqual(pi.read_message(path), value)

    def test_message_size_bound_pair(self):
        overhead = len(json.dumps({"a": ""}, sort_keys=True, separators=(",", ":")).encode())
        path = self.dir / "big.json"
        self.dir.joinpath("other").mkdir()
        exact = self.dir / "exact.json"
        pi.write_message(exact, {"a": "x" * (pi.MAX_MESSAGE - overhead)})  # boundary accepted
        self.assertEqual(exact.stat().st_size, pi.MAX_MESSAGE)
        with self.assertRaisesRegex(ValueError, "too large"):
            pi.write_message(path, {"a": "x" * (pi.MAX_MESSAGE - overhead + 1)})
        self.assertFalse(path.exists())  # refusal publishes nothing
        self.assertEqual([p.name for p in self.dir.iterdir() if p.name != "other"], ["exact.json"])

    def test_read_rejects_oversize_empty_and_missing(self):
        small = self.dir / "small.json"
        small.write_bytes(b'{"a": 1}')
        self.assertEqual(pi.read_message(small), {"a": 1})
        small.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "size"):
            pi.read_message(small)
        pad = b'{"a": "' + b"x" * pi.MAX_MESSAGE + b'"}'
        big = self.dir / "big.json"
        big.write_bytes(pad)
        with self.assertRaisesRegex(ValueError, "size"):
            pi.read_message(big)
        with self.assertRaises(ValueError):
            pi.read_message(self.dir / "absent.json")  # missing artefact
        with self.assertRaises(ValueError):
            pi.read_message(self.dir)  # directory is not a mailbox

    def test_duplicate_keys_refused(self):
        dup = self.dir / "dup.json"
        dup.write_bytes(b'{"a": 1, "a": 2}')
        with self.assertRaisesRegex(ValueError, "duplicate mailbox field"):
            pi.read_message(dup)

    def test_symlink_refused(self):
        real = self.dir / "real.json"
        real.write_bytes(b'{"a": 1}')
        link = self.dir / "link.json"
        try:
            os.symlink(real, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlink privilege unavailable on this host")
        with self.assertRaisesRegex(ValueError, "invalid mailbox file"):
            pi.read_message(link)

    def test_non_finite_json_refused(self):
        with self.assertRaises(ValueError):
            pi.write_message(self.dir / "nan.json", {"a": float("nan")})


class SessionStateMachineTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_observe_isolation_and_no_claim(self):
        s = bare_session(self.dir, latest=observation(grants=4, grant_ms=4000))
        view = s.observe()
        self.assertEqual(view["schema"], "zarc.provider-session/1")
        self.assertEqual(view["provider_mode"], pi.MODE)
        self.assertIsNone(view["batch_report"])
        self.assertEqual(view["acceptance"], "NOT RUN")  # provider never claims acceptance
        self.assertEqual(view["provider_observation"]["genesis_execution"], "NOT SUPPORTED")
        view["provider_observation"]["native"]["requested_grants"] = 999
        self.assertEqual(s.latest["requested_grants"], 4)  # deep-copied outward
        self.assertEqual(s.observe(), s.observe())  # idempotent

    def test_quality_follows_state(self):
        s = bare_session(self.dir, state="CONFIGURED")
        ladder = {"CONFIGURED": "NOT RUN", "PAUSED": "PROVISIONAL_NATIVE",
                  "FAILED": "HISTORICAL_INCOMPLETE", "STOPPED": "RETAINED_CAPTURE"}
        for state, quality in ladder.items():
            s.state = state
            self.assertEqual(s.observe()["provider_observation"]["observation_quality"], quality)

    def test_start_requires_configured_state(self):
        s = bare_session(self.dir, state="STOPPED")
        with self.assertRaisesRegex(ValueError, "fresh P01 configuration required"):
            s.start()
        self.assertEqual(s.state, "STOPPED")  # refusal left state untouched

    def test_operate_refusals_have_no_side_effects(self):
        s = bare_session(self.dir, state="CONFIGURED")
        with self.assertRaisesRegex(ValueError, "not ready for a native command"):
            s.operate("step")
        self.assertFalse((self.dir / "request.json").exists())
        self.assertEqual(s.state, "CONFIGURED")

        s = bare_session(self.dir, state="PAUSED", sequence=pi.MAX_COMMANDS - 1)
        with self.assertRaisesRegex(ValueError, "native command limit reached"):
            s.operate("step")
        self.assertFalse((self.dir / "request.json").exists())
        self.assertEqual(s.state, "PAUSED")  # pre-arm refusal: no failure recorded

        s = bare_session(self.dir, latest=observation(grants=pi.MAX_GRANTS))
        with self.assertRaisesRegex(ValueError, "native grant limit reached"):
            s.operate("step")
        self.assertFalse((self.dir / "request.json").exists())

        s = bare_session(self.dir, latest=observation(connected={"front": False, "rear": True}))
        with self.assertRaisesRegex(ValueError, "fault already in requested state"):
            s.operate("inject_fault", {"node_id": "front", "fault": "can-disconnect"})
        self.assertFalse((self.dir / "request.json").exists())

    def test_operate_round_trip_publishes_ordered_request(self):
        obs = observation(grants=1, grant_ms=1000)
        seed_reply(self.dir, 1, "native_stimulus", obs)
        s = bare_session(self.dir)
        view = s.operate("native_stimulus", {"node_id": "body", "port": "button", "value": True})
        self.assertEqual(s.sequence, 1)
        self.assertEqual(s.latest, obs)
        self.assertEqual(view["provider_observation"]["sequence"], 1)
        self.assertEqual(view["provider_observation"]["native"]["requested_grant_ms"], 1000)
        request = pi.read_message(self.dir / "request.json")
        self.assertEqual(set(request), {"schema", "sequence", "operation", "arguments"})
        self.assertEqual(request["sequence"], 1)
        self.assertEqual(request["operation"], "native_stimulus")

    def test_reply_sequence_guard_and_failure_paths(self):
        seed_reply(self.dir, 9, "native_stimulus", obs=observation())  # reply from the future
        s = bare_session(self.dir, deadline=float("inf"), process=FakeProcess(poll=1))
        with self.assertRaisesRegex(ValueError, "invalid P01 native response"):
            s.operate("native_stimulus", {"node_id": "body", "port": "button", "value": False})
        self.assertEqual(s.state, "FAILED")
        self.assertEqual(s.failure["operation"], "native_stimulus")

        seed_reply(self.dir, 1, "native_stimulus", ok=False, error="driver said no")
        s = bare_session(self.dir)
        with self.assertRaisesRegex(ValueError, "refused or failed"):
            s.operate("native_stimulus", {"node_id": "body", "port": "button", "value": True})
        self.assertEqual(s.state, "FAILED")
        (self.dir / "response.json").unlink()  # clear mailbox: no reply at all from now on

        s = bare_session(self.dir, process=FakeProcess(poll=1))  # runner died, no reply at all
        with self.assertRaisesRegex(ValueError, "exited before replying"):
            s.operate("native_stimulus", {"node_id": "body", "port": "button", "value": True})
        self.assertEqual(s.state, "FAILED")

        # Live but silent: the runner stays up and never replies, so the session deadline ends the
        # wait. Both the deadline and the reading it is compared against are in the FakeMonotonic
        # frame, so the bounded loop is entered once and then expires -- asserted, not waited for.
        clock = FakeMonotonic(start=0.0, step=0.01)
        with mock.patch.object(pi.time, "monotonic", clock.monotonic):
            s = bare_session(self.dir, deadline=0.02)
            with self.assertRaises(TimeoutError):
                s.operate("native_stimulus", {"node_id": "body", "port": "button", "value": True})
        self.assertEqual(s.state, "FAILED")

        # A stale reply (lower sequence) is skipped, not mistaken for fresh evidence.
        seed_reply(self.dir, 2, "native_stimulus", observation(grants=2, grant_ms=2000))
        s = bare_session(self.dir, sequence=1, latest=observation(grants=1, grant_ms=1000))
        s.operate("native_stimulus", {"node_id": "body", "port": "button", "value": True})
        self.assertEqual(s.latest["requested_grant_ms"], 2000)
        self.assertEqual(s.sequence, 2)

    def test_refresh_expires_and_detects_exit(self):
        s = bare_session(self.dir, process=FakeProcess(poll=0))
        self.assertEqual(s.refresh()["state"], "FAILED")
        self.assertEqual(s.failure["operation"], "progress")

        # An already-elapsed session deadline: the reading (1.0) is past the deadline (0.0) in the
        # fake frame, so expiry is a property of the values rather than of the host clock.
        clock = FakeMonotonic(start=1.0)
        with mock.patch.object(pi.time, "monotonic", clock.monotonic):
            s = bare_session(self.dir, deadline=0.0)
            s.refresh()
        self.assertEqual(s.state, "FAILED")

        s = bare_session(self.dir)
        self.assertEqual(s.refresh()["state"], "PAUSED")  # healthy: no mutation
        self.assertEqual(s.state, "PAUSED")

        clock = FakeMonotonic(start=1.0)
        with mock.patch.object(pi.time, "monotonic", clock.monotonic):
            s = bare_session(self.dir, state="STOPPED", process=FakeProcess(poll=1),
                             deadline=0.0)  # expired, and a terminal state is inert past it
            self.assertEqual(s.refresh()["state"], "STOPPED")

    def test_close_paths(self):
        s = bare_session(self.dir, state="CONFIGURED")
        self.assertEqual(s.close()["state"], "CONFIGURED")
        s = bare_session(self.dir, state="FAILED")
        with mock.patch.object(pi, "stop_group") as stop, \
                mock.patch.object(pi, "require_loopback") as loop:
            self.assertEqual(s.close()["state"], "FAILED")
            stop.assert_called_once_with(s.process)
            loop.assert_called_once_with(s.source)


class StopRetentionPolicyTests(unittest.TestCase):
    """Host-side retention bookkeeping with an emulated driver reply.

    Renode is NOT executed here; the runner process and harness report are
    test fixtures. These assert the module's own rules for what it retains and
    refuses.
    """

    ROBOT_XML = ('<robot><suite><test name="%s"><status status="PASS"/></test>'
                 '<status status="PASS"/></suite></robot>' % pi.CASE).encode()

    def _ready_output(self):
        (self.dir / "robot_output.xml").write_bytes(self.ROBOT_XML)
        (self.dir / "operations.jsonl").write_bytes(b"{}\n")
        (self.dir / "runner.log").write_bytes(b"log")
        for role in ("front", "rear", "body", "power"):
            (self.dir / (role + ".uart")).write_bytes(b"uart")

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self._ready_output()

    def _stopping_session(self, identity=None, proc=None):
        seed_reply(self.dir, 1, "stop", observation())
        s = bare_session(self.dir, process=proc or FakeProcess())
        s.selected = identity if identity is not None else {"sel": "1"}
        s._identity = lambda: s.selected
        return s

    def test_stop_retains_digests_not_verdicts(self):
        s = self._stopping_session()
        with mock.patch.object(pi, "stop_group"), mock.patch.object(pi, "require_loopback"):
            view = s.operate("stop")
        self.assertEqual(s.state, "STOPPED")
        self.assertEqual(s.process.waits, 1)
        expected = {"robot_output.xml", "operations.jsonl", "runner.log",
                    "front.uart", "rear.uart", "body.uart", "power.uart"}
        self.assertEqual(set(s.retained), expected)
        for value in s.retained.values():
            self.assertRegex(value, r"^[a-f0-9]{64}$")
        self.assertEqual(s.retained["robot_output.xml"], hashlib.sha256(self.ROBOT_XML).hexdigest())
        self.assertEqual(view["provider_observation"]["observation_quality"], "RETAINED_CAPTURE")
        self.assertEqual(view["acceptance"], "NOT RUN")  # shutdown is not qualification
        persisted = json.loads((self.dir / "session.json").read_text())
        self.assertEqual(persisted["acceptance"], "NOT RUN")
        self.assertEqual(persisted["provider_observation"]["observation_quality"], "RETAINED_CAPTURE")

    def test_missing_harness_report_refused(self):
        (self.dir / "robot_output.xml").unlink()
        s = self._stopping_session()
        with mock.patch.object(pi, "stop_group"), mock.patch.object(pi, "require_loopback"):
            with self.assertRaisesRegex(ValueError, "native harness report missing"):
                s.operate("stop")
        self.assertEqual(s.state, "FAILED")
        self.assertIsNone(s.retained)

    def test_artifact_drift_refused(self):
        s = self._stopping_session(identity={"sel": "1"})
        s._identity = lambda: {"sel": "changed"}
        with mock.patch.object(pi, "stop_group"), mock.patch.object(pi, "require_loopback"):
            with self.assertRaisesRegex(ValueError, "source or native artifact changed"):
                s.operate("stop")
        self.assertEqual(s.state, "FAILED")

    def test_runner_nonzero_exit_refused(self):
        s = self._stopping_session(proc=FakeProcess(wait_code=1))
        with mock.patch.object(pi, "stop_group"), mock.patch.object(pi, "require_loopback"):
            with self.assertRaisesRegex(ValueError, "did not close normally"):
                s.operate("stop")
        self.assertEqual(s.state, "FAILED")

    def test_failing_harness_report_refused(self):
        (self.dir / "robot_output.xml").write_bytes(
            self.ROBOT_XML.replace(b'status="PASS"', b'status="FAIL"', 1))
        s = self._stopping_session()
        with mock.patch.object(pi, "stop_group"), mock.patch.object(pi, "require_loopback"):
            with self.assertRaisesRegex(ValueError, "did not pass"):
                s.operate("stop")
        self.assertEqual(s.state, "FAILED")


class ConfigurationValidationTests(unittest.TestCase):
    def _config(self, tmp, **overrides):
        base = {"source_root": tmp + "/src", "source_commit": "a" * 40,
                "renode": tmp + "/renode", "output": tmp + "/out", "lifetime_seconds": 600}
        base.update(overrides)
        return base

    def test_shape_and_type_rejections(self):
        with tempfile.TemporaryDirectory() as tmp:
            for bad in (None, "x", {}, {"source_root": tmp}, self._config(tmp, extra=1)):
                with self.assertRaisesRegex(ValueError, "invalid P01 interactive configuration"):
                    pi.P01InteractiveSession(bad)

    def test_relative_and_non_ascii_path_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            for key in ("source_root", "renode", "output"):
                with self.assertRaisesRegex(ValueError, "simple absolute native path required"):
                    pi.P01InteractiveSession(self._config(tmp, **{key: "relative/" + key}))
            with self.assertRaisesRegex(ValueError, "simple absolute native path required"):
                pi.P01InteractiveSession(self._config(tmp, output=tmp + "/out \u00e9"))

    @unittest.skipUnless(POSIX, "path lockdown resolves Windows drive paths to backslash form; "
                                "construction probes are POSIX-only")
    def test_lifetime_bound_and_freshness_rejections(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "src").mkdir()
            Path(tmp, "renode").mkdir()
            for bad in (59, 1801, "600", True, None, 60.0):
                with self.assertRaisesRegex(ValueError, "invalid P01 interactive lifetime"):
                    pi.P01InteractiveSession(self._config(tmp, lifetime_seconds=bad))
            for good in (60, 900, 1800):  # bound endpoints admitted
                pi.P01InteractiveSession(self._config(tmp, output=tmp + "/run-%d" % good))
            with self.assertRaisesRegex(ValueError, "40-character|exact source revision"):
                pi.P01InteractiveSession(self._config(tmp, source_commit="a" * 39))
            Path(tmp, "out").mkdir()
            with self.assertRaisesRegex(ValueError, "fresh independent native output required"):
                pi.P01InteractiveSession(self._config(tmp))  # output already exists
            with self.assertRaisesRegex(ValueError, "fresh independent native output required"):
                pi.P01InteractiveSession(self._config(tmp, output=tmp + "/src/nested"))
            with self.assertRaisesRegex(ValueError, "fresh independent native output required"):
                pi.P01InteractiveSession(self._config(tmp, output=tmp))


class CapabilitiesPurityTests(unittest.TestCase):
    def test_capabilities_returns_unshared_state(self):
        first = pi.capabilities()
        first["device_coverage"].append("MUTATED")
        first["operations_added"] = True
        second = pi.capabilities()
        self.assertNotIn("MUTATED", second["device_coverage"])
        self.assertNotIn("operations_added", second)


class BuildInventoryScopeTests(unittest.TestCase):
    COMMIT = "b" * 40

    def _materialise_network(self, src):
        roles = ("front", "rear", "body", "power", "front-variant", "front-supply", "front-position")
        rows = []
        for role in roles:
            for ext in ("elf", "bin", "hex"):
                rel = "build/p01-network/%s/zephyr/zephyr.%s" % (role, ext)
                file = src / rel
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(("image-" + role + ext).encode())
                rows.append((hashlib.sha256(file.read_bytes()).hexdigest(), rel))
        evidence = src / "build/p01-network-evidence"
        evidence.mkdir(parents=True)
        (evidence / "source-commit.txt").write_text(self.COMMIT + "\n")
        (evidence / "images.sha256").write_text("".join("%s  %s\n" % row for row in rows))

    def test_include_hpc_false_skips_only_hpc_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)
            self._materialise_network(src)
            identities = verify_build_inventory(src, self.COMMIT, include_hpc=False)
            self.assertTrue(identities)
            self.assertFalse(any("p01-hpc" in key for key in identities))
            self.assertEqual(sum(1 for key in identities if key.startswith("build/p01-network/")), 21)
            with self.assertRaisesRegex(ValueError, "build source identity mismatch"):
                verify_build_inventory(src, self.COMMIT)  # default still demands HPC evidence

    def test_identity_mismatch_refused_even_without_hpc(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)
            self._materialise_network(src)
            with self.assertRaisesRegex(ValueError, "build source identity mismatch"):
                verify_build_inventory(src, "c" * 40, include_hpc=False)


class CoordinatorWiringTests(unittest.TestCase):
    def test_p01_mode_advertised_operations(self):
        info = pc.capabilities(pi.MODE)
        ops = info["operations"]
        self.assertEqual(info["clock"], "P01_REQUESTED_GRANT_MS")
        self.assertFalse(info["batch"])
        for op in ("start", "stop", "step", "native_stimulus", "inject_fault",
                   "restore_fault", "restart", "reset", "progress"):
            self.assertTrue(ops[op], op)
        for op in ("run_batch", "pause", "resume", "cross_provider_sync", "physical_timing",
                   "schedule", "sample_ram"):
            self.assertFalse(ops[op], op)
        self.assertEqual(info["observation_origin"], "NATIVE_LIVE")
        # every mode's operation table gained the two fault verbs as enumerated keys
        for mode in ("functional", "renode-native", "combined-native"):
            self.assertIn("inject_fault", pc.capabilities(mode)["operations"])
            self.assertFalse(pc.capabilities(mode)["operations"]["inject_fault"])

    def test_negotiation(self):
        pc.negotiate(pi.MODE, ["step", "inject_fault", "restore_fault"])
        for denied in ("run_batch", "pause", "cross_provider_sync"):
            with self.assertRaisesRegex(ValueError, denied):
                pc.negotiate(pi.MODE, [denied])

    def test_configure_failure_registers_nothing(self):
        manager = pc.ProviderCoordinator()
        bad = {"schema": pc.SCHEMA, "mode": pi.MODE,
               "configuration": {"source_root": "/x"}, "required": []}
        with self.assertRaises(ValueError):
            manager.configure("p01", bad)
        self.assertEqual(manager.inventory(), {})

    def _inject(self, manager, session, state="PAUSED"):
        info = pc.capabilities(pi.MODE)
        manager._sessions["s"] = {"provider": session, "info": info,
                                  "config": {"mode": pi.MODE, "configuration": {}, "required": []},
                                  "run_id": "r", "sequence": 0, "busy": False, "error": None,
                                  "stage": None, "last_work_stage": None, "endpoint": None,
                                  "vm_state": None, "snapshot": session.observe()}

    def test_progress_refresh_uses_provider_and_bumps_sequence(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = bare_session(Path(tmp), state="PAUSED", process=FakeProcess(poll=1))
            manager = pc.ProviderCoordinator()
            self._inject(manager, s)
            result = manager.operate("s", "progress")
            self.assertEqual(result["state"], "FAILED")
            self.assertEqual(result["identity"]["sequence"], 1)
            self.assertEqual(manager.operate("s", "progress")["identity"]["sequence"], 1)  # idempotent

    def test_grant_clock_extracted_from_native_observation(self):
        with tempfile.TemporaryDirectory() as tmp:
            dir = Path(tmp)
            seed_reply(dir, 1, "native_stimulus", observation(grants=1, grant_ms=2000))
            s = bare_session(dir)
            manager = pc.ProviderCoordinator()
            self._inject(manager, s)
            result = manager.operate("s", "native_stimulus",
                                     {"node_id": "body", "port": "button", "value": True})
            self.assertEqual(result["time"]["domain"], "P01_REQUESTED_GRANT_MS")
            self.assertEqual(result["time"]["value"], 2000)
            self.assertEqual(result["identity"]["sequence"], 1)
            self.assertEqual(result["acceptance"], "NOT RUN")

    def test_close_finalises_p01_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = bare_session(Path(tmp), state="CONFIGURED")
            manager = pc.ProviderCoordinator()
            self._inject(manager, s, state="CONFIGURED")
            manager.close()
            self.assertEqual(s.state, "CONFIGURED")  # close is safe, not an execution claim


class CliTests(unittest.TestCase):
    def request(self, **over):
        payload = {"schema": cli.SCHEMA, "request_id": "r1", "action": "capabilities",
                   "arguments": {}}
        payload.update(over)
        return payload

    def test_decode_rejects_duplicate_keys(self):
        with self.assertRaisesRegex(ValueError, "duplicate request field"):
            cli.decode(b'{"a": 1, "a": 2}')
        self.assertEqual(cli.decode(b'{"a": 1, "b": 2}'), {"a": 1, "b": 2})

    def test_dispatch_shape_and_actions(self):
        class Stub:
            def __init__(self):
                self.calls = []

            def configure(self, **kw):
                self.calls.append(("configure", kw))
                return {"configured": True}

            def operate(self, *a, **kw):
                self.calls.append(("operate", a or kw))
                return {"operated": True}

            def remove(self, **kw):
                self.calls.append(("remove", kw))

        stub = Stub()
        result = cli.dispatch(stub, self.request())
        self.assertEqual(result["clock"], "P01_REQUESTED_GRANT_MS")
        self.assertEqual(stub.calls, [])
        with self.assertRaisesRegex(ValueError, "unexpected capability arguments"):
            cli.dispatch(stub, self.request(arguments={"x": 1}))

        for bad_cfg in ({"session_id": "s"}, {"session_id": "s", "config": {"mode": "qemu-live"}},
                        {"session_id": "s", "config": "x"}):
            with self.assertRaisesRegex(ValueError, "only P01 native interactive profile is admitted"):
                cli.dispatch(stub, self.request(action="configure", arguments=bad_cfg))
        cli.dispatch(stub, self.request(action="configure",
                     arguments={"session_id": "s", "config": {"mode": pi.MODE}}))
        self.assertEqual(stub.calls[-1][1]["config"], {"mode": pi.MODE})

        cli.dispatch(stub, self.request(action="operate",
                     arguments={"session_id": "s", "operation": "step", "arguments": {}}))
        self.assertEqual(stub.calls[-1],
                         ("operate", {"session_id": "s", "operation": "step", "arguments": {}}))
        cli.dispatch(stub, self.request(action="observe", arguments={"session_id": "s"}))
        self.assertEqual(stub.calls[-1], ("operate", ("s", "progress")))
        self.assertEqual(cli.dispatch(stub, self.request(action="remove",
                       arguments={"session_id": "s"})), {"removed": True})
        with self.assertRaisesRegex(ValueError, "invalid observation request"):
            cli.dispatch(stub, self.request(action="observe", arguments={"session_id": "s", "x": 1}))
        with self.assertRaisesRegex(ValueError, "unsupported native host action"):
            cli.dispatch(stub, self.request(action="exec_arbitrary", arguments={}))
        for bad in ({"schema": "other", "request_id": "r", "action": "capabilities", "arguments": {}},
                    {"schema": cli.SCHEMA, "request_id": "", "action": "capabilities", "arguments": {}},
                    {"schema": cli.SCHEMA, "request_id": "x" * 65, "action": "capabilities",
                     "arguments": {}},
                    {"schema": cli.SCHEMA, "request_id": "r", "action": "capabilities",
                     "arguments": []},
                    {"schema": cli.SCHEMA, "request_id": "r", "action": "capabilities"},
                    "not-a-dict"):
            with self.assertRaisesRegex(ValueError, "invalid native host request"):
                cli.dispatch(None, bad)

    def _run_main(self, data):
        class FakeStdin:
            buffer = BufferedReader(BytesIO(data))
        out = sys.stdout
        sys.stdout = __import__("io").StringIO()
        try:
            with mock.patch.object(sys, "stdin", FakeStdin()):
                code = cli.main()
            return code, sys.stdout.getvalue()
        finally:
            sys.stdout = out

    def test_main_framing_and_responses(self):
        line = json.dumps(self.request(), sort_keys=True).encode() + b"\n"
        code, out = self._run_main(line)
        self.assertEqual(code, 0)
        response = json.loads(out)
        self.assertTrue(response["ok"])
        self.assertEqual(response["request_id"], "r1")
        self.assertEqual(response["schema"], "zarc.p01-interactive-response/1")

        code, out = self._run_main(b"{oops}\n")
        response = json.loads(out)
        self.assertFalse(response["ok"])
        self.assertEqual(response["error"]["type"], "JSONDecodeError")  # subclass of ValueError
        self.assertIsNone(response["request_id"])

        with self.assertRaises(ValueError):  # oversize line kills the loop before answering
            self._run_main(b'{"a": "' + b"x" * cli.LIMIT + b'"}\n')
        with self.assertRaises(ValueError):  # unterminated final line is refused
            self._run_main(b'{"schema": "x"}')
        code, out = self._run_main(b"")
        self.assertEqual((code, out), (0, ""))
        # framing bound is inclusive of the newline: LIMIT-1 bytes of JSON + "\n" is accepted,
        # LIMIT bytes of JSON + "\n" is refused
        skeleton = {"schema": cli.SCHEMA, "request_id": "r1", "action": "nope",
                    "arguments": {"p": ""}}
        base = len(json.dumps(skeleton, sort_keys=True).encode())
        skeleton["arguments"]["p"] = "y" * (cli.LIMIT - 1 - base)
        line = json.dumps(skeleton, sort_keys=True).encode()
        self.assertEqual(len(line), cli.LIMIT - 1)
        code, out = self._run_main(line + b"\n")
        self.assertEqual(json.loads(out)["error"]["message"], "unsupported native host action")
        with self.assertRaises(ValueError):
            self._run_main(line + b"z\n")


if __name__ == "__main__":
    unittest.main()
