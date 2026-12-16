"""Host regression tests for the virtual hardware lab runner."""
# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
import unittest
from pathlib import Path

from simulation.renode.lab import (
    CASES, case_plan, digest, exchange_state, native_test_command, robot_case_names, robot_result,
)
from simulation.vehicle.lab_replay import replay
from engineering.simulation.provider import ROLES
from tests.simulation.test_provider import synthetic


class VirtualLabTests(unittest.TestCase):
    def test_inventory_and_native_images(self):
        self.assertEqual(len(CASES), 19)
        self.assertEqual(len(CASES), len(set(CASES)))
        for case in CASES:
            with self.subTest(case=case):
                commands, suite, variables, images, directory = case_plan(case)
                self.assertTrue(commands and images and directory)
                self.assertTrue(suite.endswith(".robot"))
                self.assertTrue(all(path.endswith("zephyr.elf") for path in images))
        self.assertEqual(len(case_plan("ethernet")[3]), 2)
        self.assertEqual(len(case_plan("vehicle-revised")[3]), 4)
        self.assertIn("DUTY:25", case_plan("vehicle-revised")[2])
        self.assertIn("DUTY:50", case_plan("vehicle-baseline")[2])

    def test_native_vehicle_execution_uses_shared_live_capture(self):
        for case in CASES:
            with self.subTest(case=case):
                _, suite, variables, _, _ = case_plan(case)
                # The root is passed through verbatim; its separators are the host's.
                renode = Path("/opt/renode")
                command = native_test_command(case, suite, variables, renode)
                if case.startswith("vehicle-"):
                    self.assertEqual(command, [
                        "bash", "simulation/vehicle/run-native.sh",
                        case.removeprefix("vehicle-"), str(renode), sys.executable,
                    ])
                else:
                    self.assertEqual(command, [
                        "renode-test", "--results-dir", "build/lab-results", *variables, suite,
                    ])

    def test_exchange_requires_both_passing_same_revision_cases(self):
        cases = ("vehicle-baseline", "vehicle-revised")
        commit = "a" * 40
        results = [{"case": case, "status": "PASS", "source_commit": commit}
                   for case in cases]
        self.assertEqual(exchange_state(cases[:1], results[:1], commit), "NOT RUN")
        self.assertEqual(exchange_state(cases, results[:1], commit), "BLOCKED")
        self.assertEqual(exchange_state(cases, results, commit), "READY")
        results[1]["status"] = "FAIL"
        self.assertEqual(exchange_state(cases, results, commit), "BLOCKED")
        results[1]["status"] = "PASS"
        results[1]["source_commit"] = "b" * 40
        self.assertEqual(exchange_state(cases, results, commit), "BLOCKED")

    def test_unknown_and_external_network_cases_rejected(self):
        for case in ("../smoke", "silkit", "physical"):
            with self.subTest(case=case), self.assertRaises(ValueError):
                case_plan(case)

    def test_native_report_must_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "robot.xml"
            with self.assertRaises(ValueError):
                robot_result(report)
            report.write_text('<robot><suite><status status="PASS"/></suite></robot>')
            with self.assertRaises(ValueError):
                robot_result(report)
            report.write_text('<robot><suite><test><status status="FAIL"/></test><status status="PASS"/></suite></robot>')
            with self.assertRaises(ValueError):
                robot_result(report)
            report.write_text('<robot><suite><test><status status="PASS"/></test><status status="PASS"/></suite></robot>')
            self.assertEqual(robot_result(report), 1)
            # A native report carries an encoding declaration, so the bytes are
            # parsed rather than decoded into a string first.
            report.write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                              '<robot><suite><test><status status="PASS"/></test>'
                              '<status status="PASS"/></suite></robot>', encoding="utf-8")
            self.assertEqual(robot_result(report), 1)
            self.assertEqual(len(digest(report)), 64)
            original = digest(report)
            report.write_text("changed")
            self.assertNotEqual(digest(report), original)

    def test_native_report_refuses_entity_declarations(self):
        # xml.etree expands internal DTD entities, so a report that declares one
        # is refused before parsing instead of being expanded.
        body = '<robot><suite><test><status status="PASS"/></test><status status="PASS"/></suite></robot>'
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "robot.xml"
            for prefix in ('<!DOCTYPE robot [<!ENTITY boom "' + "x" * 4096 + '">]>',
                           '<!ENTITY x "y">',
                           '<?xml version="1.0"?><!DOCTYPE robot [<!ENTITY e SYSTEM "file:///x">]>'):
                with self.subTest(prefix=prefix[:30]):
                    report.write_text(prefix + body, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        robot_result(report)

    def test_vehicle_replay_requires_both_native_capture_sets(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for run in ("a", "b"):
                (folder / run).mkdir()
                for role in ROLES:
                    (folder / run / f"{role}.uart").write_bytes(synthetic(role))
            report = replay(folder, "baseline")
            self.assertEqual(report["comparison"]["logical_state"], "MATCH")
            self.assertEqual(report["acceptance"], "NOT RUN")
            (folder / "b" / "body.uart").write_bytes(synthetic("body", duty=25))
            with self.assertRaises(ValueError):
                replay(folder, "baseline")

    def test_native_report_must_cover_declared_tests(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            suite = folder / "test.robot"
            suite.write_text("*** Settings ***\n*** Test Cases ***\nFirst Case\n    No Operation\nSecond Case\n    No Operation\n")
            names = robot_case_names(suite)
            self.assertEqual(names, ["First Case", "Second Case"])
            report = folder / "robot.xml"
            report.write_text('<robot><suite><test name="First Case"><status status="PASS"/></test><status status="PASS"/></suite></robot>')
            with self.assertRaises(ValueError):
                robot_result(report, names)
            report.write_text('<robot><suite><test name="First Case"><status status="PASS"/></test><test name="Second Case"><status status="PASS"/></test><status status="PASS"/></suite></robot>')
            self.assertEqual(robot_result(report, names), 2)
            with self.assertRaises(ValueError):
                robot_result(report, list(reversed(names)))

if __name__ == "__main__":
    unittest.main()
