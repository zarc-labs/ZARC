# SPDX-License-Identifier: Apache-2.0
"""Executes the tracked ZARC-RT-001 audit suite that the selector grammar cannot name.

``ZARC-RT-001`` requires the native Zephyr reference to use native kernel and driver facilities with no
parallel generic RTOS, and its register row already names a real, tracked, CI-executed Python suite:
``src/runtime/core/zephyr/test_verify_execution_dependencies.py``, discovered by
``.github/workflows/verify-native-core.yml:56`` and by ``.github/scripts/full-python-campaign.sh``. What it
could not have is a ``unit_test_ids`` selector, because
``src/engineering/pipeline/generate_implementation_register.py:37-62`` requires the first dotted part to be
``tests`` -- so the one gap row whose executor is Python stays unlinked for a path-shape reason, not an
evidence reason. Measured on this branch: 41 of the 42 path-bearing gap rows name only non-``.py`` files, and
this is the only row whose test path is Python.

This carrier does not re-implement that audit. It loads the tracked module by file path, asserts the eight
cases it advertises are really collected, runs them, and refuses the link if any of them skips -- because a
suite that goes green by skipping would make this row's evidence a lie. The positive control in the same test
proves the collector returns zero for a directory that does not hold the module, so the count of eight is a
measurement and not a constant.

Scope, stated so no reader over-credits it: this executes ZARC's own dependency-source audit over synthetic
file entries in a temporary directory. It does not build Zephyr, does not touch a toolchain or ``west``, and
runs no hardware. ``Evidence`` for ``ZARC-RT-001`` stays ``NOT RUN`` and its status stays ``DRAFT``; a unit
selector records that behaviour executes, not that a baseline was accepted.
"""
import importlib.util
import io
import pathlib
import shutil
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SUITE_DIR = ROOT / "src" / "runtime" / "core" / "zephyr"
SUITE_PATH = SUITE_DIR / "test_verify_execution_dependencies.py"
SUITE_NAME = "test_verify_execution_dependencies"

#: The refusal cases RT-001's acceptance text turns on, pinned by name so a rename cannot pass silently.
REQUIRED_CASES = ("test_parallel_os_within_approved_module", "test_missing_native_kernel",
                  "test_unapproved_module", "test_external_source", "test_native_build")


def load_suite_module(directory):
    """Import the tracked module the way its own CI leg does, with the directory on ``sys.path``."""
    spec = importlib.util.spec_from_file_location(SUITE_NAME, directory / (SUITE_NAME + ".py"))
    if spec is None or spec.loader is None:
        raise AssertionError(f"no importable spec for {SUITE_NAME} under {directory}")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(directory))
    previous = sys.modules.get(SUITE_NAME)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        try:
            sys.path.remove(str(directory))
        except ValueError:
            pass
        if previous is None:
            sys.modules.pop(spec.name, None)
        else:
            sys.modules[spec.name] = previous
    return module


class Rt001AuditCarrierTests(unittest.TestCase):
    def test_the_tracked_rt001_suite_is_loaded_and_all_eight_cases_pass(self):
        module = load_suite_module(SUITE_DIR)
        case = module.ExecutionDependenciesTest
        collected = sorted(name for name in dir(case) if name.startswith("test_"))
        self.assertEqual(len(collected), 8,
                         f"RT-001 carrier: the tracked suite advertises 8 cases, collected {len(collected)}: "
                         f"{collected}")
        for name in REQUIRED_CASES:
            self.assertIn(name, collected,
                          f"RT-001 carrier: {name} is no longer in the tracked suite, so the row this "
                          "selector evidences has lost the refusal it describes")
        suite = unittest.TestSuite(case(name) for name in collected)
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        self.assertEqual(result.testsRun, 8,
                         f"RT-001 carrier: only {result.testsRun} of 8 cases executed")
        self.assertFalse(result.skipped,
                         f"RT-001 carrier: the suite skipped {result.skipped}, so this selector would "
                         "evidence a run that did not happen")
        self.assertTrue(result.wasSuccessful(),
                        f"RT-001 carrier: the tracked suite failed or errored: "
                        f"{[(str(t[0]), str(t[1])[:200]) for t in result.failures + result.errors]}")

    def test_the_carrier_is_not_vacuous_a_directory_without_the_suite_collects_nothing(self):
        empty = pathlib.Path(tempfile.mkdtemp(prefix="rt001-absent-"))
        self.addCleanup(shutil.rmtree, empty, True)
        with self.assertRaises((AssertionError, FileNotFoundError)):
            load_suite_module(empty)
        self.assertTrue(SUITE_PATH.is_file(),
                        "positive control: the suite this carrier executes is not on disk, so the refusal "
                        "above proves only that my path is wrong")


if __name__ == "__main__":
    unittest.main()
