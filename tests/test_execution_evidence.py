"""Reading a unit execution record back must refuse a flattering or foreign one."""
# SPDX-License-Identifier: Apache-2.0
import json
import re
import tempfile
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path

from engineering.tooling.evidence.execution_evidence import (
    PASSING,
    blocked,
    main,
    read_record,
    render,
)

ROOT = Path(__file__).resolve().parents[1]
REVISION = "a" * 40
ROWS = [
    {"requirement_id": "ZARC-A-001", "kind": "requirement", "parent_id": "",
     "candidate_scope": "partial candidate",
     "test_execution": [{"test_id": "tests.test_a.Case.test_one", "execution": "PASS"}],
     "execution_state": PASSING, "acceptance": "NOT RUN"},
    {"requirement_id": "ZARC-A-002", "kind": "requirement", "parent_id": "",
     "candidate_scope": "partial candidate",
     "test_execution": [{"test_id": "tests.test_a.Case.test_two", "execution": "FAIL"}],
     "execution_state": "LINKED UNIT TESTS NOT ALL PASSED", "acceptance": "NOT RUN"},
    {"requirement_id": "ZARC-A-003", "kind": "clause", "parent_id": "ZARC-A-002",
     "candidate_scope": "partial candidate", "test_execution": [],
     "execution_state": "NO EXPLICIT UNIT SELECTOR", "acceptance": "NOT RUN"},
]


def record(verdict="FAIL"):
    """A record whose every identity field agrees with the others.

    The linked outcomes carry one FAIL, so an honest record built from these
    rows recomputes to a FAIL development verdict.
    """
    return {"schema": "zarc.unit-execution/1", "source_commit": REVISION,
            "requirements_manifest_sha256": "b" * 64,
            "host": {"system": "Linux", "machine": "x86_64", "python_version": "3.12.0"},
            "test_count_discovered": 2, "test_count_run": 2,
            "test_summary": {"PASS": 1, "FAIL": 1},
            "test_outcomes": {"tests.test_a.Case.test_one": "PASS",
                              "tests.test_a.Case.test_two": "FAIL"},
            "trace": {"schema": "zarc.requirement-unit-execution/1", "source_commit": REVISION,
                      "requirements_manifest_sha256": "b" * 64,
                      "summary": dict(Counter(row["execution_state"] for row in ROWS)),
                      "rows": [dict(row) for row in ROWS], "acceptance": "NOT RUN"},
            "development_verdict": verdict, "acceptance": "NOT RUN"}


def passing_record(verdict="PASS"):
    """A record whose every linked selector passed; it honestly recomputes to PASS."""
    content = record(verdict)
    rows = deepcopy(ROWS)
    for row in rows:
        for item in row["test_execution"]:
            item["execution"] = "PASS"
            row["execution_state"] = PASSING
    outcomes = {item["test_id"]: "PASS" for row in rows for item in row["test_execution"]}
    content["trace"]["rows"] = rows
    content["trace"]["summary"] = dict(Counter(row["execution_state"] for row in rows))
    content["test_outcomes"] = outcomes
    content["test_summary"] = dict(Counter(outcomes.values()))
    return content


class ExecutionEvidenceTests(unittest.TestCase):
    def written(self, content):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "unit-execution.json")
        path.write_text(json.dumps(content), encoding="utf-8")
        return path

    def test_reports_the_obligations_that_carry_passing_evidence(self):
        path = self.written(record())
        loaded, rows = read_record(path)
        text = render(loaded, rows, loaded["test_outcomes"], REVISION)
        self.assertIn("| " + PASSING + " | 1 | 33.3% |", text)
        self.assertIn("| NO EXPLICIT UNIT SELECTOR | 1 | 33.3% |", text)
        self.assertIn("Obligations carrying a passing linked unit result: 1 of 3.", text)
        self.assertIn("Linux x86_64 Python 3.12.0", text)
        self.assertIn("`tests.test_a.Case.test_two` | FAIL | ZARC-A-002", text)
        self.assertIn("Acceptance: NOT RUN", text)

    def test_a_recorded_failure_exits_one_and_an_honest_pass_exits_zero(self):
        for content, expected in ((record("FAIL"), 1), (passing_record("PASS"), 0)):
            with self.subTest(verdict=content["development_verdict"]):
                path = self.written(content)
                with tempfile.TemporaryDirectory() as directory:
                    summary = Path(directory, "summary.md")
                    self.assertEqual(main(["--record", str(path), "--commit", REVISION,
                                           "--summary", str(summary)]), expected)
                    self.assertIn("**" + content["development_verdict"] + "**",
                                  summary.read_text(encoding="utf-8"))

    def test_a_declared_verdict_contradicting_the_outcomes_is_refused(self):
        # MD-D2A-01 regression: the verdict is recomputed, never trusted. A stale
        # or flattering declared verdict must be refused (exit 2), not reported.
        for content in (record("PASS"), passing_record("FAIL")):
            with self.subTest(declared=content["development_verdict"]):
                path = self.written(content)
                with self.assertRaisesRegex(ValueError, "contradicts"):
                    read_record(path)
                self.assertEqual(main(["--record", str(path), "--commit", REVISION]), 2)

    def test_a_record_bound_to_another_revision_is_refused_and_not_reported(self):
        path = self.written(record())
        self.assertEqual(main(["--record", str(path), "--commit", "c" * 40]), 2)

    def test_a_missing_record_is_refused_rather_than_read_as_a_failure(self):
        absent = Path(tempfile.gettempdir(), "absent-unit-execution.json")
        self.assertEqual(main(["--record", str(absent), "--commit", REVISION]), 2)

    def test_an_edited_summary_is_refused(self):
        content = record()
        content["trace"]["summary"] = {PASSING: 3}
        with self.assertRaisesRegex(ValueError, "summary does not match"):
            read_record(self.written(content))

    def test_acceptance_cannot_be_read_out_of_a_unit_record(self):
        for mutation in ("record", "trace", "row"):
            with self.subTest(mutation=mutation):
                content = record()
                target = {"record": content, "trace": content["trace"],
                          "row": content["trace"]["rows"][0]}[mutation]
                target["acceptance"] = "ACCEPTED"
                with self.assertRaisesRegex(ValueError, "claims acceptance"):
                    read_record(self.written(content))

    def test_unresolved_selector_keeps_its_obligations(self):
        rows = [dict(ROWS[0]), dict(ROWS[1], test_execution=[
            {"test_id": "tests.test_a.Case.test_two", "execution": "NOT RUN"}])]
        # A selector the run never reached is reported as not run, not as failing.
        self.assertEqual(blocked(rows, {}),
                         {"tests.test_a.Case.test_two":
                          {"outcome": "NOT RUN", "obligations": ["ZARC-A-002"]}})


class ExecutionEvidenceRouteTests(unittest.TestCase):
    """The recorded route must keep producing, reading and retaining the record."""

    def setUp(self):
        self.workflow = (ROOT / ".github" / "workflows" /
                         "record-requirement-execution.yml").read_text(encoding="utf-8")

    def test_the_workflow_records_and_reads_the_same_artifact(self):
        self.assertIn("pipeline record-unit-execution --linked-only --output "
                      "build/execution/unit-execution.json", self.workflow)
        self.assertIn("evidence execution-evidence --record build/execution/unit-execution.json",
                      self.workflow)
        self.assertIn("path: |\n            build/execution/", self.workflow)

    def test_the_workflow_installs_the_declared_verification_runtime(self):
        self.assertIn(".github/dependencies/platform-verification-requirements.txt", self.workflow)
        self.assertIn("torch==2.13.0+cpu", self.workflow)

    def test_the_workflow_reports_a_recorded_failure_but_not_a_refused_record(self):
        self.assertIn('if [ "$status" -eq 2 ]; then', self.workflow)
        self.assertIn('if [ "$status" -eq 1 ]; then', self.workflow)

    def test_the_workflow_pins_every_action(self):
        for reference in re.findall(r"uses:\s*(\S+)", self.workflow):
            with self.subTest(action=reference):
                self.assertRegex(reference, r"@[a-f0-9]{40}$")


if __name__ == "__main__":
    unittest.main()
