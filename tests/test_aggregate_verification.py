"""Check exact-commit selection and incomplete CI verdicts."""
# SPDX-License-Identifier: MIT
import unittest
from pathlib import Path
from engineering.tooling.verification.aggregate_verification import (EXPECTED, GATE_WORKFLOWS, absent_gate_workflows,
                                          aggregate, gate_states, manual_only_gate_workflows,
                                          push_state, trigger_block, unattainable_gates,
                                          unresolved_workflows)

# Gates whose defining workflow file was withdrawn from the tree. Restoring one is a
# deliberate act: remove it from this tuple in the same change that adds the file back.
DEFERRED_GATES = (
    "Check repository terminology",
    "Prepare implementation register",
    "Prepare independent architecture review inputs",
    "Verify 5.0.0 requirements",
    "Verify architecture package",
    "Verify architecture clause review inventory",
    "Verify requirement semantic review",
    "Verify engineering services",
    "Verify local engineering workflow",
    "Verify native alpha CAN FD binding",
    "Verify candidate native core",
    "Verify virtual Zephyr runtime",
    "Verify Renode host evidence tooling",
    "Verify parallel Renode peripherals",
    "Verify signed records and update validation",
    "Verify portable simulator checks",
    "Verify isolated Renode SIL Kit clock bridge",
    "Verify integrated virtual vehicle demonstrator",
    "Verify priority host and virtual regressions",
    "Verify isolated native CANopen",
    "Verify isolated native CAN XL",
    "Verify isolated native FlexRay SIL Kit event path",
    "Verify isolated native ISOBUS gateway",
    "Verify isolated native ISO-TP",
    "Verify isolated native J1939",
    "Verify isolated native TAPRIO",
)


class AggregateVerificationTests(unittest.TestCase):
    def runs(self):
        return [{"name": name, "path": ".github/workflows/" + GATE_WORKFLOWS[name]
                                        + "@refs/heads/main",
                 "head_sha": "a", "head_branch": "main", "event": "push",
                 "status": "completed", "conclusion": "success", "id": index,
                 "run_number": 1, "html_url": "https://github.com/zarc-labs/ZARC/actions"}
                for index, name in enumerate(EXPECTED)]

    def test_display_names_alone_are_not_workflow_identity(self):
        runs = [{**run, "path": ".github/workflows/other.yml@refs/heads/main"} for run in self.runs()]
        result = aggregate("a", runs)
        self.assertEqual(result["verdict"], "INCOMPLETE")
        self.assertTrue(all(row["state"] == "MISSING" for row in result["workflows"]))

    def test_trigger_section_is_interpreted_not_pattern_matched(self):
        self.assertEqual(trigger_block("on:\n  push:\n    branches: [main]\n"),
                         {"push": {"branches": ["main"]}})
        self.assertEqual(trigger_block('"on": [push, pull_request]\n'), ["push", "pull_request"])
        self.assertEqual(trigger_block("on:\n  workflow_dispatch:\n"), {"workflow_dispatch": None})
        with self.assertRaisesRegex(ValueError, "no trigger section"):
            trigger_block("jobs:\n  build:\n")

    def test_push_trigger_filters_are_evaluated(self):
        import tempfile

        def state(text):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "workflow.yml"
                path.write_text(text, encoding="utf-8")
                return push_state(path)["state"]

        self.assertEqual(state("on:\n  push:\n"), "MAIN_PUSH")
        self.assertEqual(state("on:\n  push:\n    branches: [main]\n"), "MAIN_PUSH")
        self.assertEqual(state("on:\n  push:\n    branches: [release]\n"), "BRANCHES_EXCLUDE_MAIN")
        self.assertEqual(state("on:\n  push:\n    branches: [release]\n    branches-ignore: [main]\n"),
                         "BRANCHES_EXCLUDE_MAIN")
        self.assertEqual(state("on:\n  pull_request:\n"), "NO_PUSH_TRIGGER")
        self.assertEqual(state("on: push\n"), "MAIN_PUSH")

    def test_gate_state_distinguishes_absent_from_manual(self):
        root = Path(__file__).resolve().parents[1]
        states = gate_states(root)
        self.assertEqual(sorted(states), sorted(EXPECTED))
        self.assertEqual(states["Verify Renode virtual prototype"]["state"], "NO_PUSH_TRIGGER")
        self.assertEqual(sorted(unattainable_gates(root)),
                         sorted(absent_gate_workflows(root) + manual_only_gate_workflows(root)))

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

    def test_every_expected_gate_names_a_workflow_file(self):
        self.assertEqual(set(GATE_WORKFLOWS), set(EXPECTED))

    def test_gate_inventory_records_the_current_automation_surface(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(absent_gate_workflows(root), sorted(DEFERRED_GATES))
        self.assertEqual(manual_only_gate_workflows(root), ["Verify Renode virtual prototype"])
        self.assertEqual(len(EXPECTED), len(DEFERRED_GATES) + 1)

    def test_declared_gate_workflows_use_the_expected_gate_name(self):
        root = Path(__file__).resolve().parents[1] / ".github" / "workflows"
        for name in set(GATE_WORKFLOWS) - set(DEFERRED_GATES):
            with self.subTest(workflow=name):
                self.assertIn(f"\nname: {name}\n", (root / GATE_WORKFLOWS[name]).read_text(
                    encoding="utf-8"))

    def test_deferred_gates_keep_the_verdict_incomplete(self):
        root = Path(__file__).resolve().parents[1] / ".github" / "workflows"
        for name in DEFERRED_GATES:
            with self.subTest(workflow=name):
                self.assertIn(name, EXPECTED)
                self.assertFalse((root / GATE_WORKFLOWS[name]).exists())
                complete = self.runs()
                run = next(r for r in complete if r["name"] == name)
                remaining = [r for r in complete if r["name"] != name]
                self.assertEqual(aggregate("a", remaining)["verdict"], "INCOMPLETE")
                self.assertEqual(aggregate("a", remaining + [
                    {**run, "event": "pull_request"}])["verdict"], "INCOMPLETE")
                self.assertEqual(aggregate("a", remaining + [
                    {**run, "conclusion": "failure"}])["verdict"], "FAIL")
                self.assertEqual(aggregate("a", complete)["verdict"], "PASS")
