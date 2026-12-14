# SPDX-License-Identifier: MIT
"""Keep workflow test discovery resolving module names from the repository root."""
import re
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

DISCOVERY = re.compile(r"unittest\s+discover\b([^\n]*)")
START_DIR = re.compile(r"(?:^|\s)-{1,2}(?:s|start-directory)(?:=|\s+)(\S+)")
TOP_LEVEL = re.compile(r"(?:^|\s)-{1,2}(?:t|top-level-directory)(?:=|\s+)(\S+)")


def discovery_options(argument_text):
    """Return (start_dir, top_level_dir) for one discover invocation."""
    start = START_DIR.search(argument_text)
    top = TOP_LEVEL.search(argument_text)
    return (start.group(1) if start else None, top.group(1) if top else None)


def workflow_discoveries(path=None):
    """Yield (workflow, lineno, start_dir, top_level_dir) for every discovery command."""
    files = [path] if path and path.is_file() else sorted(WORKFLOWS.glob("*.yml"))
    for workflow in files:
        for number, line in enumerate(workflow.read_text(encoding="utf-8").splitlines(), 1):
            for match in DISCOVERY.finditer(line):
                start, top = discovery_options(match.group(1))
                yield (workflow.name, number, start, top)


def root_package_discoveries(discoveries):
    """Discoveries whose start directory sits inside the tests package need an explicit root."""
    offenders = []
    for workflow, number, start, top in discoveries:
        if start and (start == "tests" or start.startswith("tests/")) and top != ".":
            offenders.append((workflow, number, start, top))
    return offenders


class DiscoveryOptionParsingTests(unittest.TestCase):
    def test_reads_both_forms(self):
        self.assertEqual(discovery_options("-s tests -t . -p test_a.py -v"), ("tests", "."))
        self.assertEqual(discovery_options("-s tests/simulation -p test_a.py"),
                         ("tests/simulation", None))

    def test_accepts_long_forms(self):
        self.assertEqual(discovery_options("--start-directory tests --top-level-directory ."),
                         ("tests", "."))

    def test_flags_a_missing_root(self):
        discoveries = [("w.yml", 3, "tests", None), ("w.yml", 4, "tests/simulation", None),
                       ("w.yml", 5, "tests", "."), ("w.yml", 6, "simulation/virtual-lab", None)]
        self.assertEqual(root_package_discoveries(discoveries),
                         [("w.yml", 3, "tests", None), ("w.yml", 4, "tests/simulation", None)])

    def test_directories_outside_the_tests_package_are_not_constrained(self):
        # Standalone script suites import siblings from their own directory on purpose.
        self.assertEqual(root_package_discoveries([("w.yml", 9, "simulation/virtual-lab", None)]), [])

    def test_absent_start_directory_is_reported_not_crashed(self):
        self.assertEqual(root_package_discoveries([("w.yml", 1, None, None)]), [])


class WorkflowDiscoveryTests(unittest.TestCase):
    def test_tests_package_discoveries_run_from_the_repository_root(self):
        offenders = root_package_discoveries(list(workflow_discoveries()))
        self.assertEqual(
            offenders, [],
            "discovering inside the tests package without -t . puts that directory on sys.path[0], "
            "where tests/platform shadows the standard library platform module")

    def test_discoveries_are_actually_observed(self):
        # Guards the assertion above against passing because the scanner matched nothing.
        found = list(workflow_discoveries())
        self.assertGreater(len(found), 15, "no discovery commands were parsed from the workflows")

    def test_tests_is_a_package_so_root_relative_module_names_are_valid(self):
        self.assertTrue((ROOT / "tests" / "__init__.py").is_file())
        self.assertTrue((ROOT / "tests" / "platform" / "__init__.py").is_file())

    def test_stdlib_shadowing_package_would_break_a_rootless_discovery(self):
        # Documents the concrete hazard rather than an abstract preference.
        stdlib = {"platform"}
        shadowing = {path.name for path in (ROOT / "tests").iterdir() if path.is_dir()} & stdlib
        self.assertEqual(shadowing, {"platform"})


if __name__ == "__main__":
    unittest.main()
