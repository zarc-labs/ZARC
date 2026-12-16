"""Joining a native run to its declared selectors must not invent a passing result."""
# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
import unittest
from pathlib import Path

from engineering.tooling.verification.check_ctest_scope import check, main as check_scope

from engineering.tooling.evidence.native_evidence import (
    declared,
    inventory,
    join,
    render,
    resolve,
    results,
    run,
    targets,
)

REVISION = "a" * 40
SOURCE = "/repo/src/runtime/core/tests/test_native_queue.c"
COMPILE_COMMANDS = [
    {"directory": "/build", "file": SOURCE,
     "command": "cc -o CMakeFiles/test_native_queue.dir/test_native_queue.c.o -c " + SOURCE},
    {"directory": "/build", "file": "/repo/src/runtime/core/tests/test_redundant_replica.c",
     "command": "cc -o CMakeFiles/test_redundant_replica.dir/test_redundant_replica.c.o -c x.c"},
]
CTEST = {"tests": [{"name": "host_queue", "command": ["/build/test_native_queue"]},
                   {"name": "host_replica", "command": ["/build/test_redundant_replica"]}]}


def junit(*cases):
    body = "".join(cases)
    return (f'<?xml version="1.0"?><testsuites><testsuite name="ctest">{body}</testsuite></testsuites>')


PASSING = junit('<testcase name="host_queue" status="run"/>',
                '<testcase name="host_replica" status="run"/>')


def link(requirement_id, *paths):
    return {"requirement_id": requirement_id,
            "workflow_test_refs": [{"job": "host", "test_path": path, "selector": "ZARC_TEST_CHECK(1);"}
                                   for path in paths]}


def build(passing=PASSING):
    directory = tempfile.TemporaryDirectory()
    root = Path(directory.name)
    (root / "compile_commands.json").write_text(json.dumps(COMPILE_COMMANDS), encoding="utf-8")
    (root / "ctest-tests.json").write_text(json.dumps(CTEST), encoding="utf-8")
    (root / "junit.xml").write_text(passing, encoding="utf-8")
    return directory, root


class NativeEvidenceTests(unittest.TestCase):
    def test_targets_come_from_the_compiled_object_path(self):
        self.assertEqual(targets(COMPILE_COMMANDS),
                         {"test_native_queue": {SOURCE},
                          "test_redundant_replica": {"/repo/src/runtime/core/tests/test_redundant_replica.c"}})

    def test_a_selector_is_joined_to_the_test_that_runs_its_file(self):
        directory, root = build()
        self.addCleanup(directory.cleanup)
        executables = inventory(root / "ctest-tests.json")
        outcomes = results(root / "junit.xml")
        self.assertEqual(resolve({"test_path": "src/runtime/core/tests/test_native_queue.c"},
                                 targets(COMPILE_COMMANDS), executables, outcomes),
                         ("PASS", "host_queue"))

    def test_a_file_no_target_compiles_is_reported_rather_than_assumed(self):
        directory, root = build()
        self.addCleanup(directory.cleanup)
        state, tests = resolve({"test_path": "src/runtime/core/tests/test_core.c"},
                               targets(COMPILE_COMMANDS), inventory(root / "ctest-tests.json"),
                               results(root / "junit.xml"))
        self.assertEqual((state, tests), ("NO HOST TARGET", ""))

    def test_a_failing_test_fails_the_route_and_is_named(self):
        directory, root = build(junit('<testcase name="host_queue"><failure/></testcase>',
                                      '<testcase name="host_replica" status="run"/>'))
        self.addCleanup(directory.cleanup)
        links = [link("ZARC-A-001", "src/runtime/core/tests/test_native_queue.c"),
                 link("ZARC-A-002", "src/runtime/core/tests/test_redundant_replica.c")]
        self.assertEqual(run(root, REVISION, links=links), 1)

    def test_a_run_that_omits_a_declared_test_is_not_a_pass(self):
        directory, root = build(junit('<testcase name="host_replica" status="run"/>'))
        self.addCleanup(directory.cleanup)
        rows = join({"ZARC-A-001": [{"test_path": "src/runtime/core/tests/test_native_queue.c"}]},
                    targets(COMPILE_COMMANDS), inventory(root / "ctest-tests.json"),
                    results(root / "junit.xml"))
        self.assertEqual(rows["ZARC-A-001"][0]["state"], "NOT RUN")

    def test_python_selectors_and_obligations_without_selectors_are_not_joined(self):
        directory, root = build()
        self.addCleanup(directory.cleanup)
        links = [{"requirement_id": "ZARC-B-001",
                  "workflow_test_refs": [{"job": "host", "test_path": "tests/test_a.py",
                                          "selector": "Case.test_one"}]},
                 {"requirement_id": "ZARC-B-002", "workflow_test_refs": []}]
        self.assertEqual(run(root, REVISION, links=links), 0)
        self.assertEqual(declared(links), {})

    def test_the_report_names_every_declared_selector(self):
        rows = {"ZARC-A-001": [{"test_path": "src/a.c", "state": "PASS", "tests": "host_a"}]}
        text = render(REVISION, rows, 2)
        self.assertIn("Obligations whose every declared native selector passed: 1 of 1.", text)
        self.assertIn("| ZARC-A-001 | `src/a.c` | PASS | host_a |", text)
        self.assertIn("Native host execution is not target execution", text)

    def test_an_empty_native_report_is_refused(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "ctest-tests.json")
        path.write_text(json.dumps({"tests": []}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "empty native test inventory"):
            inventory(path)

    def test_duplicate_outcomes_keep_worst_state(self):
        for cases in (('<testcase name="host_queue"><skipped/></testcase>',
                       '<testcase name="host_queue" status="run"/>'),
                      ('<testcase name="host_queue" status="notrun"/>',
                       '<testcase name="host_queue" status="run"/>')):
            directory, root = build(junit(*cases))
            self.addCleanup(directory.cleanup)
            self.assertEqual(results(root / "junit.xml")["host_queue"], "SKIP")

    def test_registered_ctest_scope_cannot_shrink_or_skip(self):
        required = ["host_queue"]
        registered = {"host_queue": "q", "host_replica": "r"}
        observed = {"host_queue": "PASS", "host_replica": "PASS"}
        self.assertEqual(check(registered, observed, required)["scope_verdict"], "PASS")
        for reg, obs in (({"host_replica": "r"}, {"host_replica": "PASS"}),
                         (registered, {"host_queue": "PASS"}),
                         (registered, {**observed, "host_replica": "SKIP"}),
                         (registered, {**observed, "host_replica": "FAIL"}),
                         (registered, {**observed, "extra": "PASS"})):
            with self.subTest(reg=reg, obs=obs):
                self.assertEqual(check(reg, obs, required)["scope_verdict"], "FAIL")
                self.assertEqual(check(reg, obs, required)["acceptance"], "NOT RUN")

    def test_scope_command_rejects_duplicate_report_names(self):
        directory, root = build(junit('<testcase name="host_queue" status="run"/>',
                                      '<testcase name="host_queue" status="run"/>'))
        self.addCleanup(directory.cleanup)
        with self.assertRaisesRegex(ValueError, "duplicate JUnit test identity"):
            check_scope(["--inventory", str(root / "ctest-tests.json"),
                         "--junit", str(root / "junit.xml"), "--require", "host_queue"])

    def test_a_build_that_did_not_record_its_run_is_refused(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        (root / "compile_commands.json").write_text(json.dumps(COMPILE_COMMANDS), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "no ctest-tests.json"):
            run(root, REVISION, links=[])

    def test_the_native_route_runs_in_the_native_review_workflow(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" /
                    "native-review.yml").read_text(encoding="utf-8")
        for fragment in ("-DCMAKE_EXPORT_COMPILE_COMMANDS=ON", "--show-only=json-v1",
                         "--output-junit", "evidence native-evidence"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, workflow)


if __name__ == "__main__":
    unittest.main()
