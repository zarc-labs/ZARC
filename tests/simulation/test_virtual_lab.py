"""Host regression tests for the virtual hardware lab runner."""
# SPDX-License-Identifier: MIT
import tempfile
import unittest
from pathlib import Path

from simulation.renode.lab import CASES, case_plan, digest, robot_result


class VirtualLabTests(unittest.TestCase):
    def test_inventory_and_native_images(self):
        self.assertEqual(len(CASES), 18)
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
            self.assertEqual(len(digest(report)), 64)
            original = digest(report)
            report.write_text("changed")
            self.assertNotEqual(digest(report), original)
