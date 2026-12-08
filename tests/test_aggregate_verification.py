"""Check exact-commit selection and incomplete CI verdicts."""
# SPDX-License-Identifier: MIT
import unittest
from pathlib import Path
from tools.aggregate_verification import EXPECTED, aggregate, unresolved_workflows


class AggregateVerificationTests(unittest.TestCase):
    def runs(self):
        return [{"name": name, "head_sha": "a", "head_branch": "main", "event": "push",
                 "status": "completed", "conclusion": "success", "id": index,
                 "run_number": 1, "html_url": "https://github.com/zarc-labs/ZARC/actions"}
                for index, name in enumerate(EXPECTED)]

    def test_complete(self):
        self.assertEqual(aggregate("a", self.runs())["verdict"], "PASS")

    def test_missing_or_wrong_revision(self):
        self.assertEqual(aggregate("b", self.runs())["verdict"], "INCOMPLETE")
        self.assertFalse(aggregate("a", self.runs()[:-1])["terminal"])

    def test_diagnostics_name_missing_priority_and_queued_workflow(self):
        name = "Verify priority host and virtual regressions"
        runs = [r for r in self.runs() if r["name"] != name]
        runs[0].update(status="queued", conclusion=None)
        result = aggregate("a", runs)
        self.assertIn(name + ": MISSING", unresolved_workflows(result))
        self.assertIn(runs[0]["name"] + ": RUNNING", unresolved_workflows(result))
        self.assertEqual(result["verdict"], "INCOMPLETE")

    def test_cancelled_is_not_success(self):
        runs = self.runs()
        runs[0]["conclusion"] = "cancelled"
        self.assertEqual(aggregate("a", runs)["verdict"], "INCOMPLETE")

    def test_failure_and_retry(self):
        runs = self.runs()
        runs[0]["conclusion"] = "failure"
        self.assertEqual(aggregate("a", runs)["verdict"], "FAIL")
        runs.append({**runs[0], "run_attempt": 2, "conclusion": "success"})
        self.assertEqual(aggregate("a", runs)["verdict"], "PASS")

    def test_pr_is_not_main_evidence(self):
        runs = self.runs()
        runs[0]["event"] = "pull_request"
        self.assertEqual(aggregate("a", runs)["verdict"], "INCOMPLETE")

    def test_virtual_runtime_is_mandatory(self):
        name = "Verify virtual Zephyr runtime"
        self.assertIn(name, EXPECTED)
        runs = [r for r in self.runs() if r["name"] != name]
        result = aggregate("a", runs)
        self.assertEqual(result["verdict"], "INCOMPLETE")
        self.assertFalse(result["terminal"])
        self.assertIn({"name": name, "state": "MISSING"}, result["workflows"])
        runtime = next(r for r in self.runs() if r["name"] == name)
        for fields, verdict in [
            ({"head_sha": "b"}, "INCOMPLETE"),
            ({"event": "pull_request"}, "INCOMPLETE"),
            ({"status": "queued", "conclusion": None}, "INCOMPLETE"),
            ({"conclusion": "failure"}, "FAIL"),
            ({"conclusion": "cancelled"}, "INCOMPLETE"),
            ({}, "PASS"),
        ]:
            with self.subTest(fields=fields):
                result = aggregate("a", runs + [{**runtime, **fields}])
                self.assertEqual(result["verdict"], verdict)
                self.assertEqual(result["acceptance"], "NOT RUN")

    def test_new_native_and_priority_workflows_are_mandatory(self):
        workflows = {
            "verify-priority-batch.yml": "Verify priority host and virtual regressions",
            "verify-canopen-virtual.yml": "Verify isolated native CANopen",
            "verify-canxl-virtual.yml": "Verify isolated native CAN XL",
            "verify-flexray-silkit.yml": "Verify isolated native FlexRay SIL Kit event path",
            "verify-isobus-virtual.yml": "Verify isolated native ISOBUS gateway",
            "verify-isotp-virtual.yml": "Verify isolated native ISO-TP",
            "verify-j1939-virtual.yml": "Verify isolated native J1939",
            "verify-tsn-taprio.yml": "Verify isolated native TAPRIO",
        }
        directory = Path(__file__).resolve().parents[1] / ".github" / "workflows"
        for filename, name in workflows.items():
            with self.subTest(workflow=name):
                self.assertIn(name, EXPECTED)
                source = (directory / filename).read_text(encoding="utf-8")
                self.assertIn(f"name: {name}\n", source)
                self.assertIn("\n  workflow_call:\n", source)
                master = (directory / "zarc-ci.yml").read_text(encoding="utf-8")
                self.assertTrue(f"uses: ./.github/workflows/{filename}" in master
                                or f"# Source: .github/workflows/{filename}" in master)
                complete = self.runs()
                run = next(r for r in complete if r["name"] == name)
                remaining = [r for r in complete if r["name"] != name]
                self.assertEqual(aggregate("a", remaining)["verdict"], "INCOMPLETE")
                self.assertEqual(aggregate("a", remaining + [
                    {**run, "event": "pull_request"}])["verdict"], "INCOMPLETE")
                self.assertEqual(aggregate("a", remaining + [
                    {**run, "conclusion": "failure"}])["verdict"], "FAIL")
                self.assertEqual(aggregate("a", complete)["verdict"], "PASS")
