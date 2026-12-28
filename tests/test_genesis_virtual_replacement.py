# SPDX-License-Identifier: Apache-2.0
"""Refusal tests for the Genesis virtual replacement supervisor (PR #1737).

The PR title claims the module "require[s] actual image digest changes for
replacement". The contract under test is therefore:

* an image inventory is accepted only by sha256 identity of the manifest
  bytes against the operator pin (not by names, sizes or line shapes);
* a candidate image set is refused unless the name sets match AND at least
  one per-name digest actually differs -- a "replacement" whose image bytes
  are unchanged must refuse;
* health is judged from the last two fully acknowledged rounds only;
* observation files without the central boot marker yield no report, and a
  trailing concurrently-incomplete write is ignored, never invented into a
  round;
* slot status and the state machine (baseline -> candidate -> rollback)
  classify runs without claiming acceptance.

Expected values come from the documented contracts and recomputed hashes;
refusal cases are paired with accepted positive controls on the same
fixture.
"""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engineering.simulation import genesis_virtual_replacement as vr

PREFIX = "ZARC-GENESIS-HPC "


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def manifest_bytes(entries):
    return "".join("%s  %s\n" % (digest, name) for name, digest in sorted(entries.items())).encode("ascii")


BASELINE = {"renode/zephyr-fl.bin": sha(b"image-fl"),
            "renode/zephyr-cabin.bin": sha(b"image-cabin"),
            "qemu/linux-image.bin": sha(b"image-hpc")}

# TIMING-DEPENDENT: the template below IS the session process, and the pause after the capture is
# written is the emulated lifetime of that session. `run_slot` in
# engineering.simulation.genesis_virtual_replacement polls the capture only while the child is
# still running (`while ... and process.poll() is None`), so a stub that exited on the spot would
# let the supervisor race the exit and report no observation at all -- the failure this branch of
# the health contract exists to refuse. The suite calls `run_slot` synchronously from the test
# thread, so there is no in-test event the child could wait on; the only other channel is the
# supervisor's stdin stop line, which is sent from its teardown path and would turn the no-capture
# case into a full `timeout` wait. Registered in tests/test_timing_dependency.py.
STUB_SESSION = (
    "import sys, time\n"
    "from pathlib import Path\n"
    "a = sys.argv\n"
    "out = Path(a[a.index('--output') + 1])\n"
    "out.mkdir(parents=True, exist_ok=True)\n"
    "path = out / 'hpc-uart.log'\n"
    "%s\n"
    "time.sleep(1.5)\n"
    "sys.exit(%s)\n")


def zone(quality="valid", ack=True):
    return {"id": "front-left", "quality": quality,
            "led": None if quality != "valid" else {"command": 0, "acknowledged": ack}}


def slot_round(*zones_ok):
    zones = []
    for ok in zones_ok:
        if ok is True:
            zones.append(zone())
        elif ok is False:
            zones.append(zone(ack=False))
        else:
            zones.append(zone(quality=ok))
    return {"sequence": 1, "all_zones_observed": all(z["quality"] == "valid" for z in zones),
            "zones": zones}


class Fixture(unittest.TestCase):
    """Shared temp-tree builder for manifest_pin and main tests."""

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)
        self.addCleanup(self._temp.cleanup)

    def artifacts(self, name, entries, pin_bytes=None):
        directory = self.root / name
        directory.mkdir()
        path = directory / "images.sha256"
        path.write_bytes(manifest_bytes(entries) if pin_bytes is None else pin_bytes)
        return directory

    def session(self, raw=b"# operator session stub\n"):
        path = self.root / "session.py"
        path.write_bytes(raw)
        return path


class ManifestPinTests(Fixture):
    def test_accepts_and_parses_exact_manifest(self):
        directory = self.artifacts("baseline", BASELINE)
        pin = sha(manifest_bytes(BASELINE))
        self.assertEqual(vr.manifest_pin(directory, pin), BASELINE)

    def test_refuses_same_length_content_change(self):
        directory = self.artifacts("baseline", BASELINE)
        pin = sha(manifest_bytes(BASELINE))
        swapped = {name: (d[:30] + ("0" if d[30] != "0" else "1") + d[31:])
                   for name, d in BASELINE.items()}  # one hex digit: identical length
        self.assertEqual(len(manifest_bytes(swapped)), len(manifest_bytes(BASELINE)))
        directory2 = self.artifacts("candidate", swapped)
        with self.assertRaises(ValueError) as ctx:
            vr.manifest_pin(directory2, pin)
        self.assertEqual(str(ctx.exception), "image inventory identity mismatch")

    def test_refuses_reordered_equal_length_manifest(self):
        ordered = sorted(BASELINE.items(), reverse=True)
        directory = self.root / "reordered"
        directory.mkdir()
        text = "".join("%s  %s\n" % (d, n) for n, d in ordered)
        directory.joinpath("images.sha256").write_bytes(text.encode("ascii"))
        self.assertEqual(len(text), len(manifest_bytes(BASELINE).decode("ascii")))
        with self.assertRaises(ValueError) as ctx:
            vr.manifest_pin(directory, sha(manifest_bytes(BASELINE)))
        self.assertEqual(str(ctx.exception), "image inventory identity mismatch")

    def test_refuses_malformed_pin_shape(self):
        directory = self.artifacts("baseline", BASELINE)
        real = sha(manifest_bytes(BASELINE))
        for pin in (real.upper(), real[:63], real + "a", "z" * 64):
            with self.assertRaises(ValueError):
                vr.manifest_pin(directory, pin)

    def test_refuses_invalid_entry_format(self):
        text = "%s %s\n" % (sha(b"x"), "renode/a.bin")  # single space separator
        directory = self.artifacts("baseline", {}, text.encode("ascii"))
        with self.assertRaises(ValueError) as ctx:
            vr.manifest_pin(directory, sha(text.encode("ascii")))
        self.assertEqual(str(ctx.exception), "invalid image inventory entry")

    def test_refuses_duplicate_entry(self):
        text = ("%s  a.bin\n%s  a.bin\n" % (sha(b"x"), sha(b"y"))).encode("ascii")
        directory = self.artifacts("baseline", {}, text)
        with self.assertRaises(ValueError) as ctx:
            vr.manifest_pin(directory, sha(text))
        self.assertEqual(str(ctx.exception), "images.sha256 name a.bin: duplicate inventory entry; expected each image name once in the manifest")

    def test_refuses_empty_inventory(self):
        directory = self.artifacts("baseline", {})
        with self.assertRaises(ValueError) as ctx:
            vr.manifest_pin(directory, sha(b""))
        self.assertEqual(str(ctx.exception), "images.sha256 manifest: empty image inventory; expected at least one 64-hex sha256 and name pair")

    def test_refuses_unbounded_manifest(self):
        padded = dict((("img-%05d.bin" % i, sha(str(i).encode())) for i in range(200)))
        raw = manifest_bytes(padded)
        self.assertGreater(len(raw), 4096)
        directory = self.artifacts("baseline", padded)
        with self.assertRaises(ValueError) as ctx:
            vr.manifest_pin(directory, sha(raw))
        self.assertEqual(str(ctx.exception), "bounded image manifest required")

    def test_refuses_missing_manifest_file(self):
        directory = self.root / "nowhere"
        directory.mkdir()
        with self.assertRaises(ValueError) as ctx:
            vr.manifest_pin(directory, sha(b""))
        self.assertEqual(str(ctx.exception), "bounded image manifest required")


class HealthyTests(unittest.TestCase):
    def test_two_clean_rounds_are_healthy(self):
        report = {"rounds": [slot_round(True, True, True, True, True),
                             slot_round(True, True, True, True, True)]}
        self.assertTrue(vr.healthy(report))

    def test_single_round_is_not_healthy(self):
        self.assertFalse(vr.healthy({"rounds": [slot_round(True, True, True, True, True)]}))

    def test_missing_or_empty_report_is_not_healthy(self):
        self.assertFalse(vr.healthy(None))
        self.assertFalse(vr.healthy({"rounds": []}))

    def test_unacknowledged_led_in_latest_round_is_not_healthy(self):
        clean = slot_round(True, True, True, True, True)
        report = {"rounds": [clean, slot_round(False, True, True, True, True)]}
        self.assertFalse(vr.healthy(report))

    def test_unavailable_zone_is_not_healthy(self):
        clean = slot_round(True, True, True, True, True)
        report = {"rounds": [clean, slot_round(True, "unavailable", True, True, True)]}
        self.assertFalse(vr.healthy(report))

    def test_only_last_two_rounds_decide(self):
        bad = slot_round(True, True, False, True, True)
        good = slot_round(True, True, True, True, True)
        self.assertTrue(vr.healthy({"rounds": [bad, good, good]}))
        self.assertFalse(vr.healthy({"rounds": [good, good, bad]}))


class ReadObservationTests(Fixture):
    def test_missing_file_yields_none(self):
        self.assertIsNone(vr.read_observation(self.root / "absent.log"))

    def test_file_without_boot_marker_yields_none(self):
        path = self.root / "quiet.log"
        path.write_bytes(b"boot noise\nmore noise\n")
        self.assertIsNone(vr.read_observation(path))

    def test_valid_capture_returns_derived_report(self):
        raw = build_capture()
        path = self.root / "hpc-uart.log"
        path.write_bytes(raw)
        report = vr.read_observation(path)
        self.assertEqual(report["schema"], "zarc.genesis-native-capture/1")
        self.assertEqual(report["completed_rounds"], 1)
        self.assertEqual(report["capture_sha256"], sha(raw))

    def test_trailing_incomplete_write_is_ignored_not_invented(self):
        raw = build_capture() + b"ZARC-GENESIS-HPC SAMPLE seq=2 zone=1 value="
        self.assertFalse(raw.endswith(b"\n"))
        path = self.root / "partial.log"
        path.write_bytes(raw)
        report = vr.read_observation(path)  # must not raise; must not gain a round
        self.assertEqual(report["completed_rounds"], 1)
        self.assertFalse(report["trailing_round_incomplete"])

    def test_malformed_after_marker_raises(self):
        raw = build_capture() + b"ZARC-GENESIS-HPC GARBAGE\n"
        path = self.root / "garbage.log"
        path.write_bytes(raw)
        with self.assertRaises(ValueError):
            vr.read_observation(path)


def build_capture():
    lines = [PREFIX + "READY zones=5"]
    for seq in (1,):
        for zone_index in range(1, 6):
            lines.append(PREFIX + "SAMPLE seq=%d zone=%d value=0" % (seq, zone_index))
        for zone_index in range(1, 6):
            lines.append(PREFIX + "ACK seq=%d zone=%d led=0" % (seq, zone_index))
        lines.append(PREFIX + "ROUND seq=%d complete=1 warning=0" % seq)
    return ("\n".join(lines) + "\n").encode("ascii")


class MainGateTests(Fixture):
    """The PR #1737 guard: main() must refuse a replacement whose actual
    image digests did not change, and accept a genuine digest change."""

    def invoke(self, argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["genesis_virtual_replacement"] + argv):
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = vr.main()
        return code, stdout.getvalue(), stderr.getvalue()

    def base_argv(self, candidate=None, output_name="out", timeout="120", session_raw=None,
                  create_output=False, baseline=None):
        baseline_dir = self.artifacts("baseline", baseline or BASELINE)
        candidate_dir = self.artifacts("candidate", candidate or dict(BASELINE))
        session = self.session(session_raw) if session_raw is not None else self.session()
        output = self.root / output_name
        if create_output:
            output.mkdir()
        return ["--baseline-source", str(self.root / "bs"), "--baseline-artifacts", str(baseline_dir),
                "--candidate-source", str(self.root / "cs"), "--candidate-artifacts", str(candidate_dir),
                "--output", str(output), "--session-script", str(session),
                "--renode", str(self.root / "renode"), "--qemu", str(self.root / "qemu"),
                "--baseline-manifest-sha256", sha(manifest_bytes(baseline or BASELINE)),
                "--candidate-manifest-sha256", sha(manifest_bytes(candidate or dict(BASELINE))),
                "--session-script-sha256", sha(session.read_bytes()),
                "--renode-sha256", sha(b"renode"), "--qemu-sha256", sha(b"qemu"),
                "--bridge", "zarc-br0", "--renode-tap", "zarc-tn0", "--qemu-tap", "zarc-qn0",
                "--timeout", timeout]

    def slot(self, status, source=None, artifacts=None):
        return {"slot": status, "status": status, "failure": None if status == "HEALTH_OBSERVED" else "stub",
                "health_observation": None, "final_capture_sha256": None,
                "source": source, "artifacts": artifacts}

    def test_refuses_candidate_with_unchanged_image_digests(self):
        argv = self.base_argv()  # candidate identical to baseline
        code, out, err = self.invoke(argv)
        self.assertEqual(code, 2)
        self.assertIn("candidate must change at least one actual image digest", err)
        self.assertEqual(out, "")
        self.assertFalse((self.root / "out").exists())  # refused before any slot is provisioned

    def test_refuses_candidate_with_changed_name_set(self):
        changed = dict(BASELINE)
        changed["renode/extra.bin"] = sha(b"new")  # all shared digests identical
        argv = self.base_argv(candidate=changed)
        code, out, err = self.invoke(argv)
        self.assertEqual(code, 2)
        self.assertIn("candidate must change at least one actual image digest", err)

    def test_refuses_candidate_removal_even_if_others_differ(self):
        changed = {k: v for k, v in BASELINE.items() if k != "qemu/linux-image.bin"}
        changed["renode/zephyr-fl.bin"] = sha(b"different")
        argv = self.base_argv(candidate=changed)
        code, _, err = self.invoke(argv)
        self.assertEqual(code, 2)
        self.assertIn("candidate must change at least one actual image digest", err)

    def test_refuses_candidate_that_renames_images(self):
        changed = {k: v for k, v in BASELINE.items() if k != "renode/zephyr-cabin.bin"}
        changed["renode/zephyr-cabin-renamed.bin"] = sha(b"image-cabin")  # same bytes, new name
        changed["qemu/linux-image.bin"] = sha(b"new-kernel")  # one genuine digest change
        argv = self.base_argv(candidate=changed)
        code, _, err = self.invoke(argv)
        self.assertEqual(code, 2)
        self.assertIn("candidate must change at least one actual image digest", err)

    def test_accepts_one_actual_digest_change_and_completes(self):
        changed = dict(BASELINE)
        changed["renode/zephyr-fl.bin"] = sha(b"replacement-image")  # same length shape, new identity
        argv = self.base_argv(candidate=changed)
        calls = []

        def fake_run(args, name, source, artifacts, output):
            calls.append(name)
            return self.slot("HEALTH_OBSERVED", str(source), str(artifacts))

        with mock.patch.object(vr, "run_slot", fake_run):
            code, out, err = self.invoke(argv)
        self.assertEqual(code, 0)
        self.assertEqual(calls, ["baseline", "candidate"])
        result = json.loads(out)
        self.assertEqual(result["schema"], "zarc.genesis-virtual-replacement/1")
        self.assertEqual(result["state"], "CANDIDATE_HEALTH_OBSERVED")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result["baseline_manifest_sha256"], sha(manifest_bytes(BASELINE)))
        self.assertEqual(result["candidate_manifest_sha256"], sha(manifest_bytes(changed)))
        self.assertTrue((self.root / "out" / "replacement-result.json").is_file())
        # digest change was actually observed per shared name, not by name-set alone
        self.assertNotEqual(BASELINE["renode/zephyr-fl.bin"], changed["renode/zephyr-fl.bin"])

    def test_baseline_failure_skips_candidate_slot(self):
        argv = self.base_argv(candidate=dict((k, sha(b"x" * len(k))) for k in BASELINE))
        # careful: that candidate has DIFFERENT digests, so gate passes; baseline fails
        calls = []

        def fake_run(args, name, source, artifacts, output):
            calls.append(name)
            return self.slot("FAILED_OR_INCOMPLETE", str(source), str(artifacts))

        with mock.patch.object(vr, "run_slot", fake_run):
            code, out, err = self.invoke(argv)
        self.assertEqual(code, 2)
        self.assertEqual(calls, ["baseline"])
        self.assertEqual(json.loads(out)["state"], "BASELINE_NOT_HEALTHY")

    def test_candidate_failure_triggers_rollback_with_baseline_images(self):
        changed = dict(BASELINE)
        changed["qemu/linux-image.bin"] = sha(b"new-kernel")
        argv = self.base_argv(candidate=changed)
        seen = []

        def fake_run(args, name, source, artifacts, output):
            seen.append((name, str(artifacts)))
            return self.slot("FAILED_OR_INCOMPLETE" if name == "candidate" else "HEALTH_OBSERVED",
                             str(source), str(artifacts))

        with mock.patch.object(vr, "run_slot", fake_run):
            code, out, err = self.invoke(argv)
        self.assertEqual(code, 0)
        self.assertEqual([name for name, _ in seen], ["baseline", "candidate", "rollback"])
        self.assertEqual(seen[0][1], seen[2][1])  # rollback restores the baseline image set
        self.assertEqual(seen[1][1], str(self.root / "candidate"))
        self.assertEqual(json.loads(out)["state"], "BASELINE_HEALTH_RESTORED")

    def test_rollback_failure_reports_not_established(self):
        changed = dict(BASELINE)
        changed["qemu/linux-image.bin"] = sha(b"new-kernel")
        argv = self.base_argv(candidate=changed)

        def fake_run(args, name, source, artifacts, output):
            return self.slot("HEALTH_OBSERVED" if name == "baseline" else "FAILED_OR_INCOMPLETE",
                             str(source), str(artifacts))

        with mock.patch.object(vr, "run_slot", fake_run):
            code, out, err = self.invoke(argv)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["state"], "ROLLBACK_NOT_ESTABLISHED")

    def test_refuses_session_script_pin_mismatch(self):
        changed = dict(BASELINE)
        changed["qemu/linux-image.bin"] = sha(b"new-kernel")
        argv = self.base_argv(candidate=changed, session_raw=b"# different bytes\n")
        # base_argv pinned the sha of the file it wrote; break the pin instead
        index = argv.index("--session-script-sha256")
        argv[index + 1] = sha(b"# stale pin\n")
        code, _, err = self.invoke(argv)
        self.assertEqual(code, 2)
        self.assertIn("operator-pinned session implementation required", err)

    def test_refuses_existing_output(self):
        argv = self.base_argv(create_output=True)
        code, _, err = self.invoke(argv)
        self.assertEqual(code, 2)
        self.assertIn("new absolute output required", err)

    def test_refuses_timeout_below_floor(self):
        argv = self.base_argv(timeout="14")
        code, _, err = self.invoke(argv)
        self.assertEqual(code, 2)
        self.assertIn("invalid session timeout", err)


class RunSlotTests(Fixture):
    """Direct run_slot contract via a plain-python stub session (no toolchains)."""

    def args(self, session_body, timeout=40):
        session = self.root / "stub_session.py"
        session.write_text(session_body, encoding="utf-8")
        output = self.root / "slots"
        output.mkdir()
        return SimpleNamespace(session_script=session, renode=str(self.root / "renode"),
                               renode_sha256=sha(b"renode"), qemu=str(self.root / "qemu"),
                               qemu_sha256=sha(b"qemu"), bridge="zarc-br0",
                               renode_tap="zarc-tn0", qemu_tap="zarc-qn0", timeout=timeout), output

    def test_healthy_stub_session_is_observed(self):
        literal = repr(build_two_round_capture())
        body = STUB_SESSION % ("path.write_bytes(%s)" % literal, "0")
        args, output = self.args(body)
        result = vr.run_slot(args, "baseline", self.root / "src", self.root / "art", output)
        self.assertEqual(result["status"], "HEALTH_OBSERVED")
        self.assertIsNone(result["failure"])
        log = output / "baseline" / "hpc-uart.log"
        self.assertEqual(result["final_capture_sha256"], sha(log.read_bytes()))
        self.assertEqual(result["health_observation"]["completed_rounds"], 2)

    def test_session_without_health_is_failed_or_incomplete(self):
        body = STUB_SESSION % ("pass", "3")  # no capture written, exits non-zero
        args, output = self.args(body)
        result = vr.run_slot(args, "candidate", self.root / "src", self.root / "art", output)
        self.assertEqual(result["status"], "FAILED_OR_INCOMPLETE")
        self.assertIsNotNone(result["failure"])
        self.assertIsNone(result["final_capture_sha256"])  # no capture file exists
        self.assertTrue((output / "candidate-supervisor.log").is_file())


def build_two_round_capture():
    lines = [PREFIX + "READY zones=5"]
    for seq in (1, 2):
        for zone_index in range(1, 6):
            lines.append(PREFIX + "SAMPLE seq=%d zone=%d value=0" % (seq, zone_index))
        for zone_index in range(1, 6):
            lines.append(PREFIX + "ACK seq=%d zone=%d led=0" % (seq, zone_index))
        lines.append(PREFIX + "ROUND seq=%d complete=1 warning=0" % seq)
    return ("\n".join(lines) + "\n").encode("ascii")


if __name__ == "__main__":
    unittest.main()
