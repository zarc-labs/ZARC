# SPDX-License-Identifier: Apache-2.0
"""Regression tests for the RT-001 candidate build-source gate."""
from pathlib import Path
import tempfile
import unittest

from verify_execution_dependencies import APP_SOURCES, audit


class ExecutionDependenciesTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.repo = root / "repo"
        self.zephyr = root / "workspace/zephyr"
        self.build = self.repo / "build"
        self.modules = {"hal_stm32": root / "workspace/modules/hal/stm32"}
        self.entries = [self.entry(self.repo / name) for name in sorted(APP_SOURCES)]
        self.entries.extend([self.entry(self.zephyr / "kernel/sched.c"),
                             self.entry(self.modules["hal_stm32"] / "stm32.c"),
                             self.entry(self.build / "zephyr/isr_tables.c")])

    def entry(self, path):
        return {"directory": str(self.build), "file": str(path)}

    def run_audit(self):
        return audit(self.entries, repo=self.repo, zephyr=self.zephyr,
                     build=self.build, modules=self.modules)

    def test_native_build(self):
        report = self.run_audit()
        self.assertEqual("PASS", report["gate"])
        self.assertEqual("NOT RUN", report["acceptance"])

    def test_unknown_application_unit(self):
        self.entries.append(self.entry(self.repo / "src/scheduler.c"))
        self.assertEqual("HOLD", self.run_audit()["gate"])

    def test_parallel_os_within_approved_module(self):
        self.entries.append(self.entry(self.modules["hal_stm32"] / "FreeRTOS/tasks.c"))
        self.assertEqual("HOLD", self.run_audit()["gate"])

    def test_external_source(self):
        self.entries.append(self.entry(self.repo.parent / "other/driver.c"))
        self.assertEqual("HOLD", self.run_audit()["gate"])

    def test_missing_native_kernel(self):
        self.entries.pop(len(APP_SOURCES))
        self.assertEqual("HOLD", self.run_audit()["gate"])

    def test_missing_application_unit(self):
        self.entries.pop(0)
        self.assertEqual("HOLD", self.run_audit()["gate"])

    def test_unapproved_module(self):
        self.modules["unknown"] = self.repo.parent / "unknown"
        with self.assertRaises(ValueError):
            self.run_audit()

    def test_empty_database(self):
        self.entries.clear()
        with self.assertRaises(ValueError):
            self.run_audit()


if __name__ == "__main__":
    unittest.main()
