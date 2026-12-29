# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import os
import re
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.simulation import lockstep_native_campaign as campaign


# The fixture scripts rely on shebang execution, process groups and an isolated
# network namespace, so the campaign itself refuses any host but POSIX.
POSIX_ONLY = unittest.skipUnless(
    os.name == "posix", "native campaign fixtures are POSIX executables")


@POSIX_ONLY
class CampaignTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.renode = self.root / "renode"
        self.renode.mkdir()
        self.registry = self.root / "silkit" / "registry"
        self.output = self.root / "output"
        # The registry fixture stays alive until the campaign's own group shutdown
        # signals it; the previous fixed 120-second pause put a wall-clock ceiling on
        # the run and could expire mid-campaign on a loaded host. signal.pause blocks
        # unbounded and dies on the SIGTERM the campaign already sends (POSIX host
        # is enforced above).
        self.script(self.registry, "import signal\nsignal.pause()\n")
        self.script(self.renode / "renode", "raise SystemExit(0)\n")
        self.script(self.source / campaign.BRIDGE, "raise SystemExit(0)\n")
        elf = bytearray(52)
        elf[:7] = b"\x7fELF\x01\x01\x01"
        struct.pack_into("<HHI", elf, 16, 2, 40, 1)
        struct.pack_into("<H", elf, 40, 52)
        self.write(self.source / campaign.IMAGE, elf)
        self.write(self.source / campaign.SUITE, b"synthetic suite")
        self.write(self.source / "simulation/renode/nucleo_h743zi.repl", b"board")
        self.write(self.renode / "platforms/cpus/stm32h743.repl", b"cpu")
        self.write(self.renode / "platforms/cpus/stm32h7.repl", b"common")
        self.worker()
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture")
        self.commit = self.git("rev-parse", "HEAD").strip()
        self.args = (self.source, self.commit, self.renode, self.registry, self.output)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.source, text=True)

    def write(self, path, raw):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)

    def script(self, path, source):
        self.write(path, (f"#!{sys.executable}\n" + source).encode())
        path.chmod(0o700)

    def worker(self, status="PASS", corrupt=False):
        # Actual host process with a synthetic fixture; never a simulator test.
        text = f'''import sys
from pathlib import Path
out = Path(sys.argv[sys.argv.index("--variable") + 1].split(":", 1)[1])
step = 50000000
lines = [f"ZARC-DATA GRANT {{i}} {{i*step}} {{(i+1)*step}} {{i*step}}" for i in range(10)]
lines += ["ZARC-DATA REQUEST 1 0 50000000 321 12345678", "ZARC-DATA RESPONSE 50000000 100000000 322 34567800", "ZARC-DATA EXCHANGE PASS"]
(out / "data-grants.txt").write_text("\\n".join(lines))
(out / "data-native.uart").write_text({('bad' if corrupt else 'ZARC-SILKIT ECHO MATCHED')!r})
Path("robot_output.xml").write_text('<robot><suite><test name="{campaign.CASE}"><status status="{status}"/></test><status status="{status}"/></suite></robot>')
'''
        self.script(self.renode / "renode-test", text)

    def execute(self):
        # Only the actual host's namespace admission and startup delay are
        # bypassed; subprocess creation, Git checks, parser and artifacts are real.
        with patch.object(campaign, "require_loopback"), patch.object(campaign.time, "sleep"):
            return campaign.run(*self.args)

    def test_real_host_process_and_replay(self):
        report = self.execute()
        self.assertEqual(report["replay"]["logical_replay"], "MATCH")
        self.assertEqual(len(report["robot_results"]), 2)
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(json.loads((self.output / "campaign.json").read_text()), report)
        for name in ("run-01", "run-02"):
            self.assertTrue((self.output / name / "robot_output.xml").is_file())
            self.assertTrue((self.output / name / "registry.log").is_file())
            self.assertTrue((self.output / "evidence" / name / "firmware.elf").is_file())

    def test_failed_native_report_retains_logs_without_completion(self):
        self.worker(status="FAIL")
        with self.assertRaisesRegex(ValueError, "Robot test did not pass"):
            self.execute()
        self.assertTrue((self.output / "run-01/robot_output.xml").is_file())
        self.assertFalse((self.output / "campaign.json").exists())

    def test_capture_oracle_rejects_resealed_invalid_data(self):
        self.worker(corrupt=True)
        with self.assertRaisesRegex(ValueError, "native ECU did not verify"):
            self.execute()
        self.assertFalse((self.output / "campaign.json").exists())

    def test_source_drift_refused(self):
        (self.source / campaign.SUITE).write_text("changed")
        with self.assertRaisesRegex(ValueError, "tracked source is not clean"):
            self.execute()
        self.assertFalse(self.output.exists())

    def test_invalid_bounds_and_missing_executable(self):
        with self.assertRaisesRegex(ValueError, "two to four"):
            campaign.run(*self.args, repeats=True)
        self.registry.unlink()
        with self.assertRaisesRegex(ValueError, "executable unavailable"):
            self.execute()
        self.assertFalse(self.output.exists())

    def test_selected_identity_drift_after_first_run(self):
        original = campaign.execute
        def changed(*args):
            result = original(*args)
            (self.renode / "platforms/cpus/stm32h7.repl").write_text("changed")
            return result
        with patch.object(campaign, "execute", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "artifact changed"):
                self.execute()
        self.assertFalse((self.output / "campaign.json").exists())


class RobotReportVerdictTests(unittest.TestCase):
    """A passing status inventory is not proof of a passing run; the <msg> scan is.

    Robot records a failure raised outside a test body, such as a teardown error, only
    as a <msg level="FAIL"> or <msg level="ERROR"> element, so every suite and test
    status in the report can read PASS while the run failed. These exercise the
    campaign's own entry point rather than the lab parser's tests, because this is the
    function that writes a verdict into evidence the workflow retains for 90 days.
    """

    CLEAN = ('<robot><suite><test name="{case}"><status status="{status}"/></test>'
             '<status status="{status}"/></suite>')

    def report(self, body, case=campaign.CASE, status="PASS"):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "robot_output.xml"
        path.write_text(self.CLEAN.format(case=case, status=status) + body + "</robot>",
                        encoding="utf-8")
        return path

    def test_clean_report_is_accepted_and_digests_the_retained_bytes(self):
        # Positive control, so the refusals below cannot be satisfied by always failing.
        path = self.report("")
        self.assertEqual(campaign.robot_pass(path),
                         hashlib.sha256(path.read_bytes()).hexdigest())

    def test_warning_message_does_not_contradict_the_recorded_statuses(self):
        # A retained warning is not a failure; only FAIL and ERROR levels are.
        path = self.report('<errors><msg level="WARN">slow</msg></errors>')
        self.assertEqual(campaign.robot_pass(path),
                         hashlib.sha256(path.read_bytes()).hexdigest())

    def test_teardown_failure_message_is_refused(self):
        for fragment in ('<errors><msg level="FAIL">teardown</msg></errors>',
                         '<errors><msg level="ERROR">teardown</msg></errors>',
                         '<errors><msg level="fail">lowercase level</msg></errors>',
                         '<kw><msg level="FAIL">inside a passing test</msg></kw>'):
            with self.subTest(message=fragment), self.assertRaisesRegex(
                    ValueError, "setup or teardown failure"):
                campaign.robot_pass(self.report(fragment))

    def test_non_passing_status_still_names_the_status_refusal(self):
        # The pre-existing refusal is not displaced by the delegated verdict.
        with self.assertRaisesRegex(ValueError, "Robot test did not pass"):
            campaign.robot_pass(self.report("", status="FAIL"))

    def test_declared_inventory_mismatch_is_refused(self):
        with self.assertRaisesRegex(ValueError, "unexpected native test inventory"):
            campaign.robot_pass(self.report("", case="Some other case"))

    def test_verdict_delegates_to_the_single_lab_parser(self):
        # Reuse, not a restated scan: the campaign asks simulation/renode/lab.py for the
        # report verdict. If it ever grows its own message scan again, the delegate is
        # no longer called and this fails.
        import simulation.renode.lab as lab
        calls = []

        def delegate(report, expected=None):
            calls.append((report, expected))
            return 1

        path = self.report('<errors><msg level="FAIL">teardown</msg></errors>')
        with patch.object(lab, "robot_result", delegate):
            campaign.robot_pass(path)
        self.assertEqual(calls, [(path, [campaign.CASE])])


class HostRequirementTests(unittest.TestCase):
    def test_non_posix_host_is_refused_by_name(self):
        # Built outside the patch: CPython selects the path flavour from `os.name` at call time
        # below 3.12, so `Path(...)` written inside the patched scope became a WindowsPath and the
        # test proved a pathlib detail instead of reaching the host requirement it asserts.
        root, commit = Path("."), "a" * 40
        with patch.object(campaign.os, "name", "nt"):
            with self.assertRaisesRegex(ValueError, "requires a POSIX host"):
                campaign.run(root, commit, root, root, root)


class NamespaceAdmissionTests(unittest.TestCase):
    """Namespace admission reads command output; it is independent of the host."""

    def test_namespace_refusal(self):
        extra = json.dumps([{"ifname": "lo", "flags": ["LOOPBACK", "UP"]}, {"ifname": "eth0"}])
        with patch.object(campaign, "command", return_value=extra):
            with self.assertRaisesRegex(ValueError, "isolated namespace"):
                campaign.require_loopback(Path("."))
        loopback = json.dumps([{"ifname": "lo", "flags": ["LOOPBACK", "UP"]}])
        with patch.object(campaign, "command", side_effect=[loopback, "default via 192.0.2.1"]):
            with self.assertRaisesRegex(ValueError, "route table"):
                campaign.require_loopback(Path("."))
        with patch.object(campaign, "command", side_effect=[loopback, "", ""]):
            campaign.require_loopback(Path("."))


class LockstepSuiteTests(unittest.TestCase):
    """The shipped suite must bind each marker to the line form it declares."""
    SUITE = Path(__file__).resolve().parents[2] / "simulation/providers/lockstep/lockstep.robot"
    MARKERS = ("ZARC-LOCKSTEP CLOCK PASS", "ZARC-SIL BOOT", "ZARC-SIL CODEC ROUNDTRIP OK",
               "ZARC-SIL TRUNCATED REJECTED", "ZARC-SIL WAKE 3", "ZARC-SIL SMOKE DONE")

    def test_no_whole_log_substring_expectation(self):
        body = self.SUITE.read_text(encoding="utf-8").split("*** Test Cases ***", 1)[1]
        # Should Contain is satisfied by a marker quoted inside any other message.
        self.assertNotIn("Should Contain", body)
        for marker in self.MARKERS:
            self.assertIn(marker, body)

    def test_expectations_are_counted_per_retained_line(self):
        body = self.SUITE.read_text(encoding="utf-8")
        lines = [line.strip() for line in body.splitlines()]
        for line in ("${grant_text}=    Get File    ${OUT}/grants.txt",
                     "${uart_text}=    Get File    ${OUT}/native.uart",
                     "${grant_lines}=    Split To Lines    ${grant_text}",
                     "${uart_lines}=    Split To Lines    ${uart_text}",
                     "${count}=    Count Values In List    ${grant_lines}    ZARC-LOCKSTEP CLOCK PASS",
                     "${count}=    Count Values In List    ${uart_lines}    ${marker}"):
            self.assertIn(line, lines)
        for library in ("Collections", "OperatingSystem", "Process", "String"):
            self.assertIn(f"Library    {library}", body)
        self.assertNotIn("Get File Lines", body)
        # Any FAIL token contradicts the run, matching the Python capture oracles.
        self.assertIn("(?<![A-Za-z0-9])FAIL(?![A-Za-z0-9])", body)
        self.assertIn("Should Not Match Regexp    ${line}    ${FAIL_TOKEN}", body)

    def test_every_count_is_bound_and_compared_against_one(self):
        # Count Values In List returns a count and its third argument is the start
        # index, so an unbound call, or a trailing number, asserts nothing.
        lines = [line.strip() for line in self.SUITE.read_text(encoding="utf-8").splitlines()]
        for marker in ("${grant_lines}    ZARC-LOCKSTEP CLOCK PASS",
                       "${uart_lines}    ${marker}"):
            # The keyword returns a count, so the call has to be bound to assert.
            with self.subTest(marker=marker):
                self.assertIn(f"${{count}}=    Count Values In List    {marker}", lines)
        self.assertEqual(lines.count("Should Be Equal As Integers    ${count}    1"), 2)
        calls = [line for line in lines
                 if "Count Values In List" in line and not line.startswith("#")]
        self.assertEqual(len(calls), 2)
        for line in calls:
            self.assertTrue(line.startswith("${count}="), f"unbound marker count: {line}")
            self.assertIsNone(re.search(r"\s\d+$", line),
                              f"a numeric argument is a start index, not a count: {line}")

    def test_marker_rule_counts_whole_lines_only(self):
        # The suite retains lines, so a marker quoted inside a longer message is a
        # different line and does not satisfy the one-occurrence expectation.
        captured = ["boot ok", "ZARC-SIL BOOT", "echo ZARC-SIL BOOT within a message"]
        self.assertEqual(captured.count("ZARC-SIL BOOT"), 1)
        duplicated = ["ZARC-SIL BOOT", "ZARC-SIL BOOT"]
        self.assertNotEqual(duplicated.count("ZARC-SIL BOOT"), 1)


if __name__ == "__main__":
    unittest.main()
