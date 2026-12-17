"""Check exact-commit selection and incomplete CI verdicts."""
# SPDX-License-Identifier: Apache-2.0
import unittest
import io
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from engineering.tooling.verification.aggregate_verification import (
    CONSOLIDATED_FILE,
    CONSOLIDATED_NAME,
    VERDICT_JOB_NAME,
    EXPECTED,
    aggregate_consolidated,
    consolidated_gate_inventory,
    fetch_run_jobs,
    GATE_WORKFLOWS,
    absent_gate_workflows,
    aggregate,
    fetch_runs,
    manual_only_gate_workflows,
    push_triggered_gate_workflows,
    unresolved_workflows,
)

# Gates whose defining workflow file was withdrawn from the tree. Restoring one is a
# deliberate act: remove it from this tuple in the same change that adds the file back.
#
# Empty since the 2026-12 restoration: all 27 gates have a workflow file that triggers
# on a main push. Two of them needed reconciliation rather than a verbatim re-add.
#   Verify 5.0.0 requirements       restored as a focused gate (register, rendered
#                                   publications, rebuilt portal); the umbrella
#                                   workflow's portable-host matrix and source-quality
#                                   jobs already live in native-review.yml.
#   Verify requirement semantic      the retired tools/verify_requirement_review.py was
#   review                          ported to engineering.tooling.verification so the
#                                   bounded candidate review records stay checked.
DEFERRED_GATES = ()


class AggregateVerificationTests(unittest.TestCase):
    def runs(self):
        return [{"name": name, "path": ".github/workflows/" + GATE_WORKFLOWS[name], "head_sha": "a", "head_branch": "main", "event": "push",
                 "status": "completed", "conclusion": "success", "id": index,
                 "run_number": 1, "html_url": "https://github.com/zarc-labs/ZARC/actions"}
                for index, name in enumerate(EXPECTED)]


    def consolidated_fixture(self):
        run = {"name": CONSOLIDATED_NAME, "path": ".github/workflows/" + CONSOLIDATED_FILE,
               "head_sha": "a", "head_branch": "main", "event": "push",
               "status": "completed", "conclusion": "success", "id": 41,
               "run_number": 1, "run_attempt": 2, "html_url": "https://github.com/zarc-labs/ZARC/actions/runs/41"}
        job = {"name": VERDICT_JOB_NAME, "id": 42, "run_id": 41, "run_attempt": 2,
               "head_sha": "a", "status": "completed", "conclusion": "success"}
        return run, job, set(GATE_WORKFLOWS.values())

    def test_consolidated_verdict_requires_exact_successful_run_and_actual_verdict_job(self):
        run, job, coverage = self.consolidated_fixture()
        report = aggregate_consolidated("a", [run], [job], coverage)
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["consolidated_run"]["required_verdict_job_id"], 42)
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertTrue(all(row["state"] == "PASS" for row in report["workflows"]))
        for changed in ({"head_sha": "b"}, {"event": "workflow_dispatch"},
                        {"head_branch": "pre-main"}, {"path": ".github/workflows/other.yml"}):
            self.assertEqual(aggregate_consolidated("a", [{**run, **changed}], [job], coverage)["verdict"],
                             "INCOMPLETE")
        for changed in ({"head_sha": "b"}, {"run_attempt": 1}, {"run_id": 40},
                        {"conclusion": "skipped"}, {"status": "queued"}, {"name": "other"}):
            self.assertEqual(aggregate_consolidated("a", [run], [{**job, **changed}], coverage)["verdict"],
                             "INCOMPLETE")
        for jobs in ([], [job, {**job, "id": 43}]):
            self.assertEqual(aggregate_consolidated("a", [run], jobs, coverage)["verdict"], "INCOMPLETE")
        self.assertEqual(aggregate_consolidated("a", [run], [job], set())["verdict"], "INCOMPLETE")

    def test_consolidated_failure_is_not_attributed_as_individual_gate_failures(self):
        run, job, coverage = self.consolidated_fixture()
        failed = aggregate_consolidated("a", [{**run, "conclusion": "failure"}], [job], coverage)
        self.assertEqual(failed["verdict"], "FAIL")
        self.assertTrue(all(row["state"] == "INCOMPLETE" for row in failed["workflows"]))
        queued = aggregate_consolidated("a", [{**run, "status": "queued", "conclusion": None}], [], coverage)
        self.assertEqual(queued["verdict"], "INCOMPLETE")
        self.assertFalse(queued["terminal"])
        retry = aggregate_consolidated("a", [run, {**run, "run_attempt": 3}], [job], coverage)
        self.assertEqual(retry["verdict"], "INCOMPLETE")

    def test_consolidated_job_pagination_is_bound_to_attempt(self):
        run, job, _ = self.consolidated_fixture()
        payloads = [{"total_count": 2, "jobs": [job]},
                    {"total_count": 2, "jobs": [{**job, "id": 43}]}]
        with patch("engineering.tooling.verification.aggregate_verification.urlopen",
                   side_effect=[io.BytesIO(json.dumps(p).encode()) for p in payloads]) as call:
            self.assertEqual(len(fetch_run_jobs("owner/repo", run, "fixture")), 2)
        urls = [args.args[0].full_url for args in call.call_args_list]
        self.assertTrue(all("/actions/runs/41/attempts/2/jobs?" in url for url in urls))
        self.assertEqual([parse_qs(urlsplit(url).query)["page"] for url in urls], [["1"], ["2"]])
        with self.assertRaises(ValueError):
            fetch_run_jobs("owner/repo", {**run, "id": "41/other"}, "fixture")

    def test_consolidated_graph_rejects_missing_call_and_extra_automatic_trigger(self):
        import shutil
        import tempfile
        root = Path(__file__).resolve().parents[1]
        source = root / ".github" / "workflows"
        if not (source / CONSOLIDATED_FILE).exists():
            self.skipTest("legacy trigger layout")
        self.assertLessEqual(len(consolidated_gate_inventory(root)), 50)
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / ".github" / "workflows"
            shutil.copytree(source, copy)
            caller = copy / CONSOLIDATED_FILE
            text = caller.read_text(encoding="utf-8")
            self.assertIn("      - verify-architecture\n", text)
            caller.write_text(text.replace("      - verify-architecture\n", ""), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "verdict"):
                consolidated_gate_inventory(directory)
            # Successor mutation for the 2026-12-17 CI-model pivot: the canonical
            # caller is push[main] + workflow_dispatch; dropping the push coverage
            # (dispatch-only) must still be rejected as a non-unconditional trigger.
            caller.write_text(text.replace("  push:\n    branches: [main]\n", ""), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "trigger"):
                consolidated_gate_inventory(directory)
            caller.write_text(text, encoding="utf-8")
            leaf = copy / "verify-architecture.yml"
            leaf.write_text(leaf.read_text(encoding="utf-8").replace(
                "on: [workflow_call, workflow_dispatch]", "on: [push, workflow_call, workflow_dispatch]"),
                encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "additional automatic workflow"):
                consolidated_gate_inventory(directory)

    def test_display_name_cannot_substitute_for_workflow_identity(self):
        for wrong in ("other/" + GATE_WORKFLOWS[EXPECTED[0]],
                      ".github/workflows/other.yml",
                      ".github/workflows/" + GATE_WORKFLOWS[EXPECTED[0]] + "@refs/heads/other", None):
            runs = self.runs()
            runs[0]["path"] = wrong
            self.assertEqual(aggregate("a", runs)["verdict"], "INCOMPLETE")
        runs = self.runs()
        runs[0]["path"] += "@refs/heads/main"
        self.assertEqual(aggregate("a", runs)["verdict"], "PASS")

    def test_pagination_requests_one_page_parameter_and_retains_all_ids(self):
        payloads = [{"total_count": 101, "workflow_runs": [{"id": i} for i in range(100)]},
                    {"total_count": 101, "workflow_runs": [{"id": 100}]}]
        with patch("engineering.tooling.verification.aggregate_verification.urlopen",
                   side_effect=[io.BytesIO(json.dumps(p).encode()) for p in payloads]) as call:
            self.assertEqual(len(fetch_runs("owner/repo", "a", "fixture")), 101)
        pages = [parse_qs(urlsplit(args.args[0].full_url).query)["page"] for args in call.call_args_list]
        self.assertEqual(pages, [["1"], ["2"]])

    def test_pagination_refuses_changing_inventory_and_accepts_empty(self):
        for count, first, second in ((2, [{"id": 0}], {"total_count": 3, "workflow_runs": [{"id": 1}]}),
                                     (2, [{"id": 0}], {"total_count": 2, "workflow_runs": [{"id": 0}]})):
            payloads = [{"total_count": count, "workflow_runs": first}, second]
            with patch("engineering.tooling.verification.aggregate_verification.urlopen",
                       side_effect=[io.BytesIO(json.dumps(p).encode()) for p in payloads]):
                with self.assertRaisesRegex(ValueError, "inventory changed"):
                    fetch_runs("owner/repo", "a", "fixture")
        with patch("engineering.tooling.verification.aggregate_verification.urlopen",
                   return_value=io.BytesIO(b'{"total_count":0,"workflow_runs":[]}')):
            self.assertEqual(fetch_runs("owner/repo", "a", "fixture"), [])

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
        self.assertEqual(manual_only_gate_workflows(root), [])
        # Restoration is incremental, so the invariant is "every active gate has its
        # file and the surface is push-triggered", not a fixed count or a named
        # dispatch-only gate. 63f3d542 put verify-renode.yml back on main pushes and
        # left this assertion behind, which made the suite fail on main itself.
        active = set(EXPECTED) - set(DEFERRED_GATES)
        self.assertTrue(active, "no gate has an active workflow file")
        for name in active:
            self.assertTrue((root / ".github" / "workflows" / GATE_WORKFLOWS[name]).exists(), name)
        triggered = set(push_triggered_gate_workflows(root))
        self.assertEqual(triggered, active - set(manual_only_gate_workflows(root)))
        self.assertTrue(triggered, "no gate triggers on a main push")

    def test_declared_gate_workflows_use_the_expected_gate_name(self):
        root = Path(__file__).resolve().parents[1] / ".github" / "workflows"
        for name in set(GATE_WORKFLOWS) - set(DEFERRED_GATES):
            with self.subTest(workflow=name):
                self.assertIn(f"\nname: {name}\n", (root / GATE_WORKFLOWS[name]).read_text(
                    encoding="utf-8"))

    def test_main_trigger_requires_unconditional_push_coverage(self):
        import tempfile
        from engineering.tooling.verification.aggregate_verification import workflow_push_state
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "gate.yml"
            self.assertEqual(workflow_push_state(path), "NO_WORKFLOW_FILE")
            for source in ("on: push\n", "on: [push, pull_request]\n",
                           "on:\n  push:\n    branches: [main]\n",
                           "'on':\n  push:\n    branches:\n      - 'main'\n",
                           "on:\n  pull_request:\n    paths: [src/**]\n  push:\n    branches: [main]\n"):
                path.write_text(source, encoding="utf-8")
                with self.subTest(source=source):
                    self.assertEqual(workflow_push_state(path), "MAIN_PUSH")
            for source in ("on:\n  push:\n    branches: [release]\n",
                           "on:\n  push:\n    branches: [main]\n    paths: [src/**]\n",
                           "on:\n  push:\n    branches: [main]\n    paths-ignore: [docs/**]\n",
                           "on:\n  push:\n    tags: ['v*']\n",
                           "on:\n  push:\n    branches: ['**', '!main']\n",
                           "on:\n  push:\n  push:\n",
                           "on:\n  pull_request:\nworkflow_dispatch:\n",
                           "jobs:\n  push:\n"):
                path.write_text(source, encoding="utf-8")
                with self.subTest(source=source):
                    self.assertNotEqual(workflow_push_state(path), "MAIN_PUSH")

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

if __name__ == "__main__":
    unittest.main()
