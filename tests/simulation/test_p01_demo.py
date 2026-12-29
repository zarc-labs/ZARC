"""Host contract tests for the Studio P01 native demo; no emulator substitution."""
# SPDX-License-Identifier: Apache-2.0
import sys
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.request import urlopen

from engineering.simulation import p01_demo as demo


class P01DemoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.output = self.root / "run"
        self.commit = "a" * 40

    def candidate(self):
        return demo.P01Demo(self.source, self.commit, self.output, 60)

    def test_fresh_output_and_exact_commit(self):
        for output in (self.source, self.source / "child", self.root):
            with self.assertRaises(ValueError):
                demo.configuration(self.source, self.commit, output)
        with self.assertRaises(ValueError):
            demo.configuration(self.source, "main", self.output)
        self.output.mkdir()
        with self.assertRaises(ValueError):
            self.candidate()

    @unittest.skipIf(sys.platform == 'win32', 'Renode fixture requires POSIX path')
    def test_preflight_failure_never_launches(self):
        candidate = self.candidate()
        with patch.object(demo, "preflight", side_effect=ValueError("not provisioned")), \
                patch.object(demo.subprocess, "Popen") as launch:
            result = candidate.run()
        launch.assert_not_called()
        self.assertEqual(result["state"], "FAILED")
        self.assertEqual(result["native_execution"], "NOT RUN")
        self.assertFalse(self.output.exists())
        self.assertEqual(candidate.snapshot()["quality"], "HISTORICAL_INCOMPLETE")

    @unittest.skipIf(sys.platform == 'win32', 'Renode fixture requires POSIX path')
    def test_prelaunch_cancel_never_executes(self):
        candidate = self.candidate()
        candidate.cancel()
        with patch.object(demo, "preflight") as preflight:
            result = candidate.run()
        preflight.assert_not_called()
        self.assertEqual(result["state"], "CANCELLED")
        self.assertEqual(result["native_execution"], "NOT RUN")

    @unittest.skipIf(sys.platform == 'win32', 'Renode fixture requires POSIX path')
    def test_report_and_fresh_run_contract(self):
        candidate = self.candidate()
        process = Mock(returncode=0)
        process.poll.return_value = 0
        selected = {"inputs": {"fixture": "digest"}, "tools": {}}
        observations = {"logical_observations": [{"sequence": 1}]}
        with patch.object(demo, "preflight", return_value=selected), \
                patch.object(demo.subprocess, "Popen", return_value=process) as launch, \
                patch.object(demo, "verify_output", return_value=observations), \
                patch.object(demo, "require_loopback"), patch.object(demo, "stop_process") as stop:
            result = candidate.run()
        self.assertEqual(result["state"], "COMPLETED")
        self.assertEqual(result["native_execution"], "PASS_SCOPED")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(json.loads((self.output / "campaign.json").read_text()), result)
        self.assertEqual(launch.call_args.args[0][-2:], ["--output", str(self.output / "native")])
        stop.assert_called_once_with(process)
        mutated = candidate.report()
        mutated["state"] = "bogus"
        self.assertEqual(candidate.report()["state"], "COMPLETED")
        with self.assertRaises(ValueError):
            candidate.run()

    @unittest.skipIf(sys.platform == 'win32', 'Renode fixture requires POSIX path')
    def test_runner_failure_and_cleanup_failure(self):
        candidate = self.candidate()
        process = Mock(returncode=3)
        process.poll.return_value = 3
        with patch.object(demo, "preflight", return_value={}), \
                patch.object(demo.subprocess, "Popen", return_value=process), \
                patch.object(demo, "verify_output") as verify, \
                patch.object(demo, "require_loopback", side_effect=ValueError("cleanup failed")), \
                patch.object(demo, "stop_process"):
            result = candidate.run()
        verify.assert_not_called()
        self.assertEqual(result["native_execution"], "FAILED")
        self.assertIn("cleanup_error", result)
        self.assertEqual(result["acceptance"], "NOT RUN")

    @unittest.skipIf(sys.platform == 'win32', 'Renode fixture requires POSIX path')
    def test_cancel_during_oracle_or_cleanup_never_publishes_success(self):
        for boundary in ("oracle", "cleanup"):
            with self.subTest(boundary=boundary):
                self.output = self.root / ("run-" + boundary)
                candidate = self.candidate()
                process = Mock(returncode=0)
                process.poll.return_value = 0

                def observe(*_):
                    if boundary == "oracle":
                        self.assertTrue(candidate.cancel())
                    return {"logical_observations": [{"sequence": 1}]}

                def stop(*_):
                    if boundary == "cleanup":
                        self.assertTrue(candidate.cancel())

                with patch.object(demo, "preflight", return_value={}), \
                        patch.object(demo.subprocess, "Popen", return_value=process), \
                        patch.object(demo, "verify_output", side_effect=observe), \
                        patch.object(demo, "require_loopback"), \
                        patch.object(demo, "stop_process", side_effect=stop):
                    result = candidate.run()
                self.assertEqual(result["state"], "CANCELLED")
                self.assertEqual(result["native_execution"], "CANCELLED")
                self.assertEqual(json.loads((self.output / "campaign.json").read_text()), result)
                self.assertFalse(candidate.cancel())
                self.assertEqual(candidate.report()["state"], "CANCELLED")

    def test_grant_host_timing_separate_from_logical_duration(self):
        path = self.root / "grant-host-timing.json"
        value = {"schema": "zarc.p01-grant-host-timing/1", "clock": "HOST_MONOTONIC_NS",
                 "grant_elapsed_ns": [500000000, 900000000, 1500000000]}
        path.write_text(json.dumps(value))
        result = demo.read_grant_host_timing(path, 3)
        self.assertEqual(result["elapsed_ns"], 1500000000)
        self.assertEqual(result["max_grant_interval_ns"], 600000000)
        self.assertEqual(result["physical_timing"], "NOT ASSERTED")
        for bad in ([1, 1, 2], [1, True, 3], [1, 0, 3], [1, 2], [1, 2, 14400*10**9+1]):
            path.write_text(json.dumps(dict(value, grant_elapsed_ns=bad)))
            with self.assertRaises(ValueError):
                demo.read_grant_host_timing(path, 3)

    def test_compare_requires_distinct_matching_native_runs(self):
        first = {"state": "COMPLETED", "run_id": "first", "source_commit": self.commit,
                 "native_execution": "PASS_SCOPED", "network_cleanup": "LOOPBACK_ONLY",
                 "acceptance": "NOT RUN", "selected": {},
                 "observations": {"logical_observations": [{"sequence": 1}]}}
        second = deepcopy(first)
        second["run_id"] = "second"
        self.assertEqual(demo.compare(first, second)["logical_replay"], "MATCH")
        for changed in (first, dict(second, state="FAILED"),
                        dict(second, native_execution="NOT RUN"),
                        dict(second, network_cleanup="FAILED"),
                        dict(second, acceptance="PASS"), dict(second, source_commit="main"),
                        dict(second, selected=None), dict(second, observations=None),
                        dict(second, observations={"logical_observations": []})):
            with self.assertRaises(ValueError):
                demo.compare(first, changed)

    @unittest.skipIf(sys.platform == 'win32', 'Renode fixture requires POSIX path')
    def test_viewer_routes_to_run_before_execution(self):
        candidate = self.candidate()
        url = candidate.viewer_url()
        self.addCleanup(candidate.close_viewer)
        self.assertEqual(candidate.viewer_url(), url)
        with urlopen(url + "state", timeout=3) as response:
            state = json.load(response)
        self.assertEqual(state["demo_run_id"], candidate.run_id)
        self.assertEqual(state["state"], "CONFIGURED")
        self.assertEqual(state["frames"], [])
        self.assertFalse(state["reverse_authority"])
        self.assertEqual(state["acceptance"], "NOT RUN")


class P01RobotVerdictTests(unittest.TestCase):
    """The P01 demo reports through the campaign helper, so it inherits its verdict.

    p01_demo.verify_output calls robot_pass for both the network and the plant report.
    A second parser here would be a second place for the <msg level="FAIL"> scan to go
    missing, so these assert the shared implementation is the one in play.
    """

    REPORT = ('<robot><suite><test name="{case}"><status status="PASS"/></test>'
              '<status status="PASS"/></suite>')

    def report(self, case, body):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "robot_output.xml"
        path.write_text(self.REPORT.format(case=case) + body + "</robot>", encoding="utf-8")
        return path

    def test_shared_helper_is_not_reimplemented_here(self):
        from engineering.simulation import lockstep_native_campaign as campaign
        self.assertIs(demo.robot_pass, campaign.robot_pass)

    def test_clean_plant_report_is_accepted(self):
        # Positive control for the plant case name actually used by verify_output.
        path = self.report(demo.PLANT_CASE, "")
        self.assertEqual(demo.robot_pass(path, demo.PLANT_CASE),
                         hashlib.sha256(path.read_bytes()).hexdigest())

    def test_network_teardown_failure_is_refused(self):
        for fragment in ('<errors><msg level="FAIL">teardown</msg></errors>',
                         '<errors><msg level="ERROR">teardown</msg></errors>'):
            with self.subTest(message=fragment), self.assertRaisesRegex(
                    ValueError, "setup or teardown failure"):
                demo.robot_pass(self.report(demo.NETWORK_CASE, fragment), demo.NETWORK_CASE)


if __name__ == "__main__":
    unittest.main()
