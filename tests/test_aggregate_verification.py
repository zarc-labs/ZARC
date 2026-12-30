"""Check exact-commit selection and incomplete CI verdicts."""
# SPDX-License-Identifier: Apache-2.0
import shutil
import tempfile
import unittest
import io
import json
import re
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import engineering.tooling.verification.aggregate_verification as module
from engineering.tooling.verification.aggregate_verification import (
    CONSOLIDATED_FILE,
    CONSOLIDATED_NAME,
    MANUAL_ONLY_WORKFLOWS,
    VERDICT_JOB_NAME,
    NESTED_GATE_WORKFLOWS,
    OAIF200_MIN_SUITES,
    OAIF200_STEP_RE,
    PREMERGE_FILE,
    PREMERGE_MAX_GATE_TIMEOUT,
    PREMERGE_MAX_TOTAL_TIMEOUT,
    PREMERGE_GATES,
    PREMERGE_NAME,
    PREMERGE_VERDICT_JOB_NAME,
    EXPECTED,
    PROMOTION_CONTEXT,
    PROMOTION_READ_ONLY_COMMANDS,
    aggregate_consolidated,
    consolidated_call_jobs,
    consolidated_gate_inventory,
    fetch_run_jobs,
    GATE_WORKFLOWS,
    _job_blocks,
    collect_promotion_surface,
    _READ_ONLY_PREFIXES,
    _runnable_lines,
    _workflow_name,
    read_only_command,
    absent_gate_workflows,
    aggregate,
    fetch_runs,
    heavy_gate_findings,
    manual_only_gate_workflows,
    oaif200_suites,
    premerge_admissibility_findings,
    premerge_oaif200_steps,
    premerge_selection_findings,
    probe_suite,
    promotion_audit,
    premerge_budget,
    push_triggered_gate_workflows,
    required_context_state,
    unresolved_workflows,
    verdict_inventory_findings,
)

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

# Floor on the admitted gate count, measured when the inventory was completed (audit M-05:
# the recorded inventory held 27 entries while the consolidated workflow admitted 47). It is
# a floor, not a restatement: adding a gate deliberately raises the real count and only this
# floor needs a reason to move. Lowering it below the admitted set is what the derived checks
# in `verdict_inventory_findings` refuse.
MINIMUM_ADMITTED_GATES = 47

# The declaration-pin class of defect (residual M14): stdlib-only suites that recompute a
# revision-bound digest printed inside a declaration document. Each one must be named by a gate
# the pre-merge subset actually calls, so the class is measured before merge and not only by the
# consolidated Python discovery job.
DECLARATION_CLASS_SUITES = ("tests.test_independence_declaration_pin",)

# Residual M32: the dated every-file review register carries a digest row per tracked path, so a change
# that edits a tracked path without re-publishing it leaves the branch carrying a register that
# misdescribes the tree underneath it. Measured instance: PR #1569 landed four workflow edits, two test
# files and a new script, and `review-register --check` at the resulting tip `9bd75c22` reported 1
# TRACKED_PATH_WITHOUT_ROW, 8 RECORDED_DIGEST_STALE and 7 RECORDED_SHAPE_STALE - every row one of that
# PR's own files - while the pre-merge subset reported success. The detecting suite existed but was
# reachable only through full-python-campaign.sh, which the estate calls from native-review.yml: after
# merge, on `main`. Nothing in `.github/workflows/` invoked `review-register` at all.
REGISTER_CURRENCY_CLASS_SUITES = ("tests.test_review_register_currency",)

# Residuals M34 and M36: the OAIF 2.0.0 candidate contract guards. Nothing here restates which of them
# belong on the fast path. The denominator is the tree (`oaif200_suites`), the wiring is read from
# executed command lines of the gates the subset calls (`premerge_oaif200_steps`), and the partition
# between them is established by running each suite in a child interpreter with PyYAML withdrawn
# (`premerge_admissibility_findings`) - see test_oaif200_contract_guards_are_partitioned_by_execution.
# A hand-maintained list of the admissible suites is precisely the fourth-vocabulary drift that owner
# decision D1 reconciled, and a comment or step name mentioning a module must not count as running it.

# A gate is deferred when its defining workflow file is not in the tree. The set is
# measured from the tree, never remembered by hand: a hand-written tuple went empty in the
# 2026-12 restoration and the test that looped over it kept passing while asserting nothing
# (audit L-02). `test_deferred_gates_keep_the_verdict_incomplete` now also proves the
# property on a synthetic deferred gate, so it cannot run zero cases.
DEFERRED_GATES = tuple(absent_gate_workflows(ROOT))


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

    def test_the_published_gate_count_matches_the_derived_inventory(self):
        # The prose carried "27 named gates" while EXPECTED held 50, and the suite cannot close that
        # gap with a count assertion of its own: test_gate_inventory_records_the_current_automation_
        # surface deliberately pins the invariant instead of a number so gate restoration stays
        # incremental. So the check lands on the sentence that makes the claim instead: documentation
        # that states a count must state the derived one. A failure here means a gate was added or
        # removed and docs/verification/integration-status.md still describes the old surface.
        text = (Path(__file__).resolve().parents[1] / "docs" / "verification"
                / "integration-status.md").read_text(encoding="utf-8")
        stated = re.findall(r"(\d+) named gates at this revision", text)
        self.assertEqual(len(stated), 1,
                         "the gate-inventory prose no longer states exactly one count where this "
                         "check can find it, so the claim has become unverifiable rather than wrong")
        self.assertEqual(int(stated[0]), len(EXPECTED),
                         "docs/verification/integration-status.md states %s named gates while the "
                         "derived inventory holds %s" % (stated[0], len(EXPECTED)))

    def test_declared_gate_workflows_use_the_expected_gate_name(self):
        root = Path(__file__).resolve().parents[1] / ".github" / "workflows"
        named = set(GATE_WORKFLOWS) - set(DEFERRED_GATES)
        # 50 of 50 declared gates are active at this revision. The guard exists because the walk is
        # a set difference: making `absent_gate_workflows` report every gate deferred left this leg
        # printing `Ran 1 test ... OK` having checked no workflow `name:` at all.
        self.assertGreater(len(named), 1,
                           "no declared gate is outside the deferred set, so this leg checks no "
                           "workflow file's `name:` field")
        for name in named:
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
        # L-02: this loop used to walk a hand-written empty tuple and so passed unconditionally.
        # Two changes make that impossible: DEFERRED_GATES is measured from the tree, and the
        # property is proven on a synthetic deferred gate whenever nothing is deferred, so the
        # test can never execute zero assertions and still report success.
        root = ROOT / ".github" / "workflows"
        deferred = tuple(absent_gate_workflows(ROOT))
        self.assertEqual(DEFERRED_GATES, deferred,
                         "the declared deferred set no longer matches the tree")
        proven = 0
        for name in deferred:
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
                proven += 1
        # The mechanism, proven independently of whether any gate is currently deferred.
        synthetic = EXPECTED[0]
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / ".github" / "workflows"
            shutil.copytree(root, copy)
            (copy / GATE_WORKFLOWS[synthetic]).unlink()
            self.assertEqual(absent_gate_workflows(directory), [synthetic])
            complete = self.runs()
            run = next(r for r in complete if r["name"] == synthetic)
            remaining = [r for r in complete if r["name"] != synthetic]
            self.assertEqual(aggregate("a", remaining)["verdict"], "INCOMPLETE")
            self.assertFalse(aggregate("a", remaining)["terminal"])
            self.assertEqual(aggregate("a", remaining + [
                {**run, "event": "pull_request"}])["verdict"], "INCOMPLETE")
            self.assertEqual(aggregate("a", remaining + [
                {**run, "conclusion": "failure"}])["verdict"], "FAIL")
            self.assertEqual(aggregate("a", complete)["verdict"], "PASS")
            # A consolidated run cannot be certified over a gate whose file is gone.
            fixture_run, job, _ = self.consolidated_fixture()
            reduced = set(GATE_WORKFLOWS.values()) - {GATE_WORKFLOWS[synthetic]}
            self.assertEqual(aggregate_consolidated("a", [fixture_run], [job],
                                                   reduced)["verdict"], "INCOMPLETE")
            self.assertEqual(aggregate_consolidated("a", [fixture_run], [job],
                                                   set(GATE_WORKFLOWS.values()))["verdict"], "PASS")
            with self.assertRaisesRegex(ValueError, "missing or manual-only call"):
                consolidated_gate_inventory(directory)
            proven += 1
        self.assertGreater(proven, 0, "the deferred-gate property was never exercised")

    def workflow_files(self):
        return sorted(path.name for path in WORKFLOWS.glob("*.y*ml"))

    def test_every_workflow_file_is_discovered_and_classified(self):
        # H-03(a): a workflow can only be ignored if it is unclassified. Every file must be
        # exactly one of the five known roles, so a new file cannot drift in unnoticed and an
        # existing one cannot lose its classification silently.
        direct = set(consolidated_call_jobs(ROOT).values())
        nested = set(NESTED_GATE_WORKFLOWS.values())
        discovered = ({CONSOLIDATED_FILE, PREMERGE_FILE} | direct | nested
                      | set(MANUAL_ONLY_WORKFLOWS))
        self.assertEqual(self.workflow_files(), sorted(discovered))
        self.assertEqual(direct & nested, set())
        self.assertNotIn(PREMERGE_FILE, direct)
        self.assertEqual(direct, set(GATE_WORKFLOWS.values()) - nested)

    def test_premerge_subset_selects_real_gates_and_stays_a_subset(self):
        # H-03: the pre-merge file must exist, be named as a subset, and call exactly the
        # documented selection. It must never claim to be the consolidated verdict.
        self.assertTrue((WORKFLOWS / PREMERGE_FILE).is_file())
        self.assertEqual(premerge_selection_findings(ROOT), [])
        self.assertTrue(PREMERGE_GATES, "the pre-merge selection is empty")
        direct = set(consolidated_call_jobs(ROOT).values())
        for name in PREMERGE_GATES:
            self.assertIn(name, GATE_WORKFLOWS, name)
            self.assertIn(GATE_WORKFLOWS[name], direct, name)
        self.assertLess(len(PREMERGE_GATES), len(direct),
                        "the pre-merge subset is the whole estate, which defeats its purpose")
        source = (WORKFLOWS / PREMERGE_FILE).read_text(encoding="utf-8")
        self.assertEqual(_workflow_name(source), PREMERGE_NAME)
        self.assertNotEqual(PREMERGE_VERDICT_JOB_NAME, VERDICT_JOB_NAME)
        # No job of the pre-merge workflow may publish the consolidated context name, so the
        # subset can never be required, or read, as though it were the consolidated verdict.
        for lines in _job_blocks(source).values():
            self.assertNotIn("    name: " + VERDICT_JOB_NAME, lines)
        self.assertIn("NOT RUN", source)
        self.assertEqual(len(consolidated_call_jobs(ROOT, PREMERGE_FILE)), len(PREMERGE_GATES))

    def test_premerge_selection_cannot_silently_become_empty(self):
        # H-03(b): the three ways the subset could quietly stop gating are each refused.
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / ".github" / "workflows"
            shutil.copytree(WORKFLOWS, copy)
            premerge = copy / PREMERGE_FILE
            source = premerge.read_text(encoding="utf-8")
            # 1. The pre-merge file disappears.
            premerge.unlink()
            self.assertIn("pre-merge workflow is absent: " + PREMERGE_FILE,
                          premerge_selection_findings(directory))
            shutil.copyfile(WORKFLOWS / PREMERGE_FILE, premerge)
            # 2. A gate is dropped from the calls but not from the declared selection.
            stripped = source.replace("  verify-clause-review:\n    uses: "
                                      "./.github/workflows/verify-clause-review.yml\n", "")
            self.assertNotEqual(stripped, source)
            premerge.write_text(stripped, encoding="utf-8")
            self.assertTrue(any("pre-merge calls" in finding
                                for finding in premerge_selection_findings(directory)),
                            premerge_selection_findings(directory))
            # 3. The declared selection itself becomes empty.
            premerge.write_text(source, encoding="utf-8")
            with patch.object(module, "PREMERGE_GATES", ()):
                self.assertIn("pre-merge gate selection is empty",
                              premerge_selection_findings(directory))
            # 4. A gate that needs provisioning is substituted in.
            with patch.object(module, "PREMERGE_GATES",
                              ("Verify parallel Renode peripherals",)):
                findings = premerge_selection_findings(directory)
            self.assertTrue(any("needs provisioning" in finding or "pre-merge calls" in finding
                                for finding in findings), findings)

    def test_premerge_budget_survives_an_empty_gate_selection(self):
        # A pre-merge workflow file with no consolidated `uses:` calls must not
        # crash the budget measurement; the selection findings stay fail-closed.
        with tempfile.TemporaryDirectory() as directory:
            workflows = Path(directory) / ".github" / "workflows"
            workflows.mkdir(parents=True)
            (workflows / PREMERGE_FILE).write_text(
                "name: Pre-merge verification subset\n"
                "on:\n  pull_request:\n    branches: [pre-main]\n"
                "jobs:\n  probe:\n    runs-on: ubuntu-latest\n"
                "    steps:\n      - run: exit 0\n",
                encoding="utf-8")
            budget = premerge_budget(directory)
            self.assertEqual(budget["total_minutes"], 0)
            self.assertEqual(budget["longest_chain_minutes"], 0)
            self.assertEqual(budget["per_gate"], {})

    def test_premerge_budget_is_measured_and_bounded(self):
        # "Minutes, not hours" has to be a number someone checks, or the subset quietly grows
        # into the consolidated run and the estate pays for it twice on every pull request.
        budget = premerge_budget(ROOT)
        self.assertTrue(budget["per_gate"], "the pre-merge budget measured nothing")
        self.assertLessEqual(budget["total_minutes"], PREMERGE_MAX_TOTAL_TIMEOUT)
        self.assertLessEqual(budget["longest_chain_minutes"], PREMERGE_MAX_GATE_TIMEOUT)
        self.assertEqual(sorted(budget["per_gate"]),
                         sorted(set(consolidated_call_jobs(ROOT, PREMERGE_FILE).values())))
        # A nested gate's cost is counted with its parent rather than lost.
        self.assertIn("verify-approval-vocabulary.yml",
                      json.dumps(budget["per_gate"]["verify-package-layering.yml"]))
        # Each bound actually refuses: inert limits would let the subset grow anyway.
        for attribute, value, marker in (("PREMERGE_MAX_GATE_TIMEOUT", 5,
                                         "above the 5 minute limit"),
                                         ("PREMERGE_MAX_TOTAL_TIMEOUT", 10,
                                          "above the 10 minute budget")):
            with self.subTest(limit=attribute):
                with patch.object(module, attribute, value):
                    self.assertIn(marker, " ".join(premerge_selection_findings(ROOT)))
        # Swapping a provisioned gate into the calls is refused on two counts at once.
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / ".github" / "workflows"
            shutil.copytree(WORKFLOWS, copy)
            premerge = copy / PREMERGE_FILE
            swapped = premerge.read_text(encoding="utf-8").replace(
                "  verify-clause-review:\n    uses: "
                "./.github/workflows/verify-clause-review.yml\n",
                "  smoke-test:\n    uses: ./.github/workflows/smoke-test.yml\n")
            self.assertNotEqual(swapped, premerge.read_text(encoding="utf-8"))
            premerge.write_text(swapped, encoding="utf-8")
            findings = premerge_selection_findings(directory)
            self.assertTrue(any("needs provisioning" in finding for finding in findings),
                            findings)
            self.assertTrue(any("pre-merge calls" in finding for finding in findings), findings)
            # Make the substitution legal on every count except cost: the selection declares the
            # heavy gate too, so the only refusal left is the budget. A limit nothing can breach
            # is a comment, not a bound.
            selection = (tuple(name for name in PREMERGE_GATES
                               if name != "Verify architecture clause review inventory")
                         + ("ZARC Smoke Test",))
            with patch.object(module, "PREMERGE_GATES", selection):
                findings = premerge_selection_findings(directory)
            self.assertTrue(any("declared minutes" in finding
                                and "above the %d minute budget" % PREMERGE_MAX_TOTAL_TIMEOUT
                                in finding for finding in findings), findings)

    def test_heavy_gate_detection_actually_rejects_a_toolchain_gate(self):
        # Without a positive case, `heavy_gate_findings` could be an empty predicate that
        # admits every gate and the subset would silently become the full estate.
        heavy = [name for name in EXPECTED
                 if heavy_gate_findings((WORKFLOWS / GATE_WORKFLOWS[name]).read_text(encoding="utf-8"))]
        self.assertTrue(heavy, "no gate is recognised as heavy; the screen is inert")
        for name in ("Verify parallel Renode peripherals", "Verify Renode virtual prototype",
                     "Check repository terminology", "Verify virtual Zephyr runtime"):
            self.assertIn(name, heavy, name)
        for name in PREMERGE_GATES:
            self.assertNotIn(name, heavy, name)

    def test_a_gate_provisioned_only_through_a_shared_script_is_still_heavy(self):
        # The screen reads workflow *text*, so a routing refactor must not be able to make a
        # package-installing gate look light. Measured defect: routing apt through
        # `.github/scripts/apt-run.sh` removed the literal `apt-get` token from
        # `terminology-check.yml` and `verify.yml`, and run 52697365436 step 20 failed on
        # 'Check repository terminology' missing from the heavy set - i.e. the change that
        # bounded a transport had quietly widened the pre-merge fast path.
        carriers = []
        for path in sorted(WORKFLOWS.glob("*.yml")):
            source = path.read_text(encoding="utf-8")
            if "apt-run.sh" in source or "install-native-host-tools.sh" in source:
                carriers.append(path.name)
                self.assertTrue(heavy_gate_findings(source),
                                "%s provisions packages through a shared script but is not "
                                "recognised as heavy" % path.name)
        self.assertIn("terminology-check.yml", carriers, carriers)
        self.assertIn("verify.yml", carriers, carriers)
        # The wrapper token alone must carry the classification, not the other heuristics in
        # the same file: `Check repository terminology` is heavy *only* because of it.
        terminology = heavy_gate_findings(
            (WORKFLOWS / GATE_WORKFLOWS["Check repository terminology"]).read_text(encoding="utf-8"))
        self.assertEqual(terminology, ["apt-run.sh"], terminology)
        # A gate whose sole provisioning line is the wrapper is refused on that line alone.
        fixture = ("name: Synthetic\non: [workflow_call]\njobs:\n  build:\n    runs-on: ubuntu-latest\n"
                   "    steps:\n      - uses: actions/checkout@v4\n"
                   "      - run: bash \"$GITHUB_WORKSPACE/.github/scripts/apt-run.sh\" install -y jq\n")
        self.assertEqual(heavy_gate_findings(fixture), ["apt-run.sh"],
                         "a wrapper-only gate would be admitted to the pre-merge subset")

    def test_declaration_class_suites_run_on_the_pre_merge_fast_path(self):
        # Residual M14. A declaration document prints revision-bound digests for the object it
        # describes; amending that object leaves the document asserting an identity the revision
        # does not have. That class turned two consolidated runs red (commits e94f6a1d and
        # e939e901) and both were found by the full Python discovery leg, after the change had
        # landed. The suites are stdlib-only, so there is no provisioning reason to defer them.
        # The assertion is about reachability through the pre-merge calls, not about a step
        # existing somewhere in .github/workflows: a module named only by a heavy gate, or by an
        # orphan workflow, would still run after merge and still let the PR through.
        called = set(consolidated_call_jobs(ROOT, PREMERGE_FILE).values())
        self.assertTrue(called, "the pre-merge subset declares no gate calls")
        for suite in DECLARATION_CLASS_SUITES:
            with self.subTest(suite=suite):
                named = {filename for filename in called
                         if suite in (WORKFLOWS / filename).read_text(encoding="utf-8")}
                self.assertTrue(named,
                                "%s is not asserted by any pre-merge gate, so a pull request "
                                "merges with the stale-pin class unmeasured" % suite)
        # Dropping the step must be caught, not merely recorded: the same scan over a tree where
        # the call site was deleted reports the class as absent.
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / ".github" / "workflows"
            shutil.copytree(WORKFLOWS, copy)
            target = copy / "verify-architecture.yml"
            stripped = "\n".join(line for line in target.read_text(encoding="utf-8").splitlines()
                                 if "test_independence_declaration_pin" not in line)
            self.assertLess(len(stripped), len(target.read_text(encoding="utf-8")))
            target.write_text(stripped + "\n", encoding="utf-8")
            names = {filename for filename in set(consolidated_call_jobs(directory,
                                                                         PREMERGE_FILE).values())
                     if any(suite in (copy / filename).read_text(encoding="utf-8")
                            for suite in DECLARATION_CLASS_SUITES)}
            self.assertEqual(names, set(),
                             "the reachability scan matches something other than the call site")

    def test_register_currency_suite_runs_on_the_pre_merge_fast_path(self):
        # Residual M32. Same shape as the declaration-class assertion above, for the register class:
        # the requirement is reachability through the workflow files the pre-merge subset actually
        # calls, not the existence of a step somewhere in .github/workflows.
        called = set(consolidated_call_jobs(ROOT, PREMERGE_FILE).values())
        self.assertTrue(called, "the pre-merge subset declares no gate calls")
        for suite in REGISTER_CURRENCY_CLASS_SUITES:
            with self.subTest(suite=suite):
                named = {filename for filename in called
                         if suite in (WORKFLOWS / filename).read_text(encoding="utf-8")}
                self.assertTrue(named,
                                "%s is not asserted by any pre-merge gate, so a pull request can land a "
                                "tracked-path change and leave the dated register misdescribing the tree"
                                % suite)
        # Non-vacuity: with the call site deleted, the same scan reports the class absent rather than
        # matching an unrelated line.
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / ".github" / "workflows"
            shutil.copytree(WORKFLOWS, copy)
            host = {filename for filename in called
                    if any(suite in (WORKFLOWS / filename).read_text(encoding="utf-8")
                           for suite in REGISTER_CURRENCY_CLASS_SUITES)}
            self.assertTrue(host, "no called workflow names the class, so there is nothing to strip")
            for filename in host:
                path = copy / filename
                text = path.read_text(encoding="utf-8")
                stripped = "\n".join(line for line in text.splitlines()
                                     if not any(suite in line
                                                for suite in REGISTER_CURRENCY_CLASS_SUITES))
                self.assertLess(len(stripped), len(text), filename)
                path.write_text(stripped + "\n", encoding="utf-8")
            names = {filename for filename in set(consolidated_call_jobs(directory,
                                                                         PREMERGE_FILE).values())
                     if any(suite in (copy / filename).read_text(encoding="utf-8")
                            for suite in REGISTER_CURRENCY_CLASS_SUITES)}
            self.assertEqual(names, set(),
                             "the reachability scan matches something other than the call site")

    def test_oaif200_contract_guards_are_partitioned_by_execution(self):
        # Residuals M34 and M36. Ten owner-decision guards exist; six of them run with nothing beyond
        # setup-python, so M34 requires them to be asserted before merge. Four read controlled YAML
        # sources through the candidate reader, which refuses rather than substituting a parser, and
        # cannot be admitted without provisioning the gate - which the estate's own rule forbids: a
        # `pip install` step makes `heavy_gate_findings` report `pip install` and would drop all 141
        # pre-merge tests of this gate to after merge. So the partition must be measured, restated
        # nowhere, and defended in both directions; a claim in a comment is what let M34 sit unnoticed.
        suites = oaif200_suites(ROOT)
        self.assertGreaterEqual(len(suites), OAIF200_MIN_SUITES, sorted(suites))
        wired = premerge_oaif200_steps(ROOT)
        self.assertTrue(wired, "no gate called by the subset executes any oaif200 suite")
        self.assertTrue(wired <= suites,
                        "the fast path runs a suite that is not in the tree: %s" % sorted(wired - suites))
        # The probe that decides the partition must itself be on the fast path. A guard that lives only
        # in a test file reached through the campaign is the exact defect M34 records, and the
        # register-currency gate (M32) is the precedent for catching that here rather than on `main`.
        marker = module.MODULE_DOTTED + " premerge-admissibility"
        called = set(consolidated_call_jobs(ROOT, PREMERGE_FILE).values())
        hosts = {filename for filename in called
                 if any(marker in line for line in
                        _runnable_lines((WORKFLOWS / filename).read_text(encoding="utf-8")))}
        self.assertTrue(hosts, "the admissibility probe is executed by no pre-merge gate, so the "
                               "partition would be certified only after merge")
        # Both directions, on synthetic probe results, so the comparison is proved to refuse rather
        # than merely observed to be quiet on the current tree.
        admissible = {suite: (0, "PROBE ok", "") for suite in suites}
        findings = premerge_admissibility_findings(ROOT, probes=admissible)
        self.assertEqual(len(findings), len(suites - wired), findings)
        for suite in sorted(suites - wired):
            self.assertTrue(any(f.startswith(suite + " ") for f in findings),
                            "an admissible suite is missing from the findings: " + suite)
        gapped = {suite: (1, "PROBE tests=1 errors=1", "SourceToolUnavailable: pyyaml is not installed")
                  for suite in suites}
        findings = premerge_admissibility_findings(ROOT, probes=gapped)
        # One row per wired suite, plus the zero-guard floor: nothing on the fast path is guarded.
        self.assertEqual(len(findings), len(wired) + 1, findings)
        for suite in sorted(wired):
            self.assertTrue(any(f.startswith(suite + " ") for f in findings),
                            "a wired suite that cannot run is missing from the findings: " + suite)
        # An empty measurement is not a pass: every suite must be probed or the finding says so.
        findings = premerge_admissibility_findings(ROOT, probes={})
        self.assertEqual(len(findings), len(suites) + 1, findings)
        unprobed = [f for f in findings if "was not probed" in f]
        self.assertEqual(len(unprobed), len(suites), findings)
        self.assertTrue(any("zero OAIF 2.0.0 contract guards" in f for f in findings), findings)
        # H2's class: a suite that is neither wired nor admissible raises no finding of its own, so
        # the tree where probing is impossible and nothing is wired used to return the empty list.
        # The floor must refuse that state rather than certify it.
        with patch.object(module, "premerge_oaif200_steps", return_value=set()):
            degenerate = premerge_admissibility_findings(
                ROOT, probes={suite: (1, "PROBE invalid: cannot launch", "") for suite in suites})
            self.assertTrue(degenerate, "an unwired, wholly inadmissible tree reported no findings")
            self.assertTrue(any("zero OAIF 2.0.0 contract guards" in f for f in degenerate), degenerate)

    def test_a_comment_cannot_put_a_suite_on_the_pre_merge_fast_path(self):
        # M35's class, applied to the wiring scan itself: this workflow carries prose naming
        # tests.test_oaif200_* modules, and none of it may count as execution. Deleting the executed
        # lines must empty the derived set even though the same words remain in the file as comments.
        suites = oaif200_suites(ROOT)
        wired = premerge_oaif200_steps(ROOT)
        self.assertTrue(wired, "nothing is wired, so the strip proves nothing")
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / ".github" / "workflows"
            shutil.copytree(WORKFLOWS, copy)
            hosts = set()
            for filename in sorted(set(consolidated_call_jobs(ROOT, PREMERGE_FILE).values())):
                path = copy / filename
                text = path.read_text(encoding="utf-8")
                kept, dropped = [], 0
                for line in text.splitlines():
                    if OAIF200_STEP_RE.search(line) and not line.strip().startswith("#"):
                        dropped += 1
                        continue
                    kept.append(line)
                if dropped:
                    hosts.add(filename)
                    # The words stay behind as comments, which is what a prose-satisfiable scan would
                    # still report; the un-wired yaml-dependent suites are named there already.
                    kept.append("      # prose only: %s" % " ".join(sorted(suites)))
                    path.write_text("\\n".join(kept) + "\\n", encoding="utf-8")
            self.assertTrue(hosts, "no called gate names an oaif200 suite")
            self.assertEqual(premerge_oaif200_steps(directory), set(),
                             "the wiring scan matches something other than an executed command line")

    def test_the_probe_reports_the_dependency_profile_it_claims(self):
        # The block must actually withdraw the import, or every suite looks admissible. PyYAML is
        # installed wherever this test runs, so a YAML-dependent suite reporting non-zero here is
        # proof the child saw the withdrawn profile and not the ambient one. The control is
        # `tests.test_gate_restoration`, which imports yaml at module scope (line 23) and collects
        # 32 tests: after the 5.0.0 retirement no `test_oaif200_*` suite consumes the reader any
        # more, and a probe tested only against admissible modules would pass even if the block were
        # a no-op -- which is the whole thing this method exists to refuse.
        code, verdict, detail = probe_suite("tests.test_gate_restoration")
        self.assertNotEqual(code, 0, "a YAML-dependent suite reported admissible: " + detail[-500:])
        self.assertIn("yaml", (verdict + detail).lower())
        # And a guard that genuinely needs nothing is admissible in that same profile. This is one of
        # the two suites the retirement left in the tree, and the one the fast path wires.
        code, verdict, detail = probe_suite("tests.test_oaif200_binding_catalog_accounting")
        self.assertEqual(code, 0, detail[-500:])
        self.assertTrue(verdict.startswith("PROBE tests.test_oaif200_binding_catalog_accounting tests="),
                        verdict)
        self.assertNotIn("tests=0", verdict, verdict)

    def test_consolidated_verdict_inventory_agrees_with_the_recorded_gates(self):
        # H-04: the needs list, the admitted uses set, the recorded inventory and the
        # pre-merge selection must agree, and no numeric inventory size may be restated.
        self.assertEqual(verdict_inventory_findings(ROOT), [])
        self.assertEqual(set(EXPECTED), set(GATE_WORKFLOWS))
        self.assertEqual(len(EXPECTED), len(GATE_WORKFLOWS))
        direct = set(consolidated_call_jobs(ROOT).values())
        self.assertEqual(direct, set(GATE_WORKFLOWS.values()) - set(NESTED_GATE_WORKFLOWS.values()))
        self.assertGreaterEqual(len(direct), MINIMUM_ADMITTED_GATES)
        self.assertGreaterEqual(len(GATE_WORKFLOWS), MINIMUM_ADMITTED_GATES)
        self.assertEqual(len(direct), len(consolidated_call_jobs(ROOT)))

    def test_inventory_drift_is_refused_in_four_directions(self):
        for mutate, marker in (
            (lambda text: text.replace("      - verify-architecture\n", "", 1), "needs"),
            (lambda text: text.replace("- verify-architecture\n", "- verify-architecture-renamed\n", 1),
             "needs"),
            (lambda text: text.replace("  verify-architecture:\n    uses: "
                                       "./.github/workflows/verify-architecture.yml",
                                       "  verify-architecture:\n    uses: "
                                       "./.github/workflows/verify-clause-review.yml", 1),
             "inventory"),
            (lambda text: text.replace("if result.get(\"result\") != \"success\"",
                                       "if False", 1), "success"),
            (lambda text: text.replace("    if: always()", "    if: success()", 1), "always"),
        ):
            with self.subTest(marker=marker):
                with tempfile.TemporaryDirectory() as directory:
                    copy = Path(directory) / ".github" / "workflows"
                    shutil.copytree(WORKFLOWS, copy)
                    caller = copy / CONSOLIDATED_FILE
                    text = caller.read_text(encoding="utf-8")
                    changed = mutate(text)
                    self.assertNotEqual(changed, text, "the mutation stopped being a mutation")
                    caller.write_text(changed, encoding="utf-8")
                    findings = verdict_inventory_findings(directory)
                    self.assertTrue(findings, marker)
                    self.assertTrue(any(marker in finding for finding in findings),
                                    (marker, findings))

    def test_a_restated_numeric_inventory_is_refused(self):
        # The removed defect: `len(results) != 47` had to be edited in lockstep with the
        # needs list. Any numeric restatement is now a finding, so it cannot come back.
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / ".github" / "workflows"
            shutil.copytree(WORKFLOWS, copy)
            caller = copy / CONSOLIDATED_FILE
            text = caller.read_text(encoding="utf-8")
            self.assertNotIn("len(results) != 47", text)
            restored = text.replace("if len(results) != len(expected)", "if len(results) != 50")
            self.assertNotEqual(restored, text)
            caller.write_text(restored, encoding="utf-8")
            self.assertIn("verdict restates a numeric gate count instead of deriving it",
                          verdict_inventory_findings(directory))

    def test_gate_names_match_their_workflow_files(self):
        # Completeness of the inventory is not enough if a name drifted from its file.
        for name in EXPECTED:
            with self.subTest(gate=name):
                source = (WORKFLOWS / GATE_WORKFLOWS[name]).read_text(encoding="utf-8")
                self.assertEqual(_workflow_name(source), name)

    def test_nested_gates_are_reached_through_exactly_one_admitted_parent(self):
        for name, filename in sorted(NESTED_GATE_WORKFLOWS.items()):
            with self.subTest(gate=name):
                self.assertIn(name, EXPECTED)
                self.assertNotIn(filename, set(consolidated_call_jobs(ROOT).values()))
                parents = sorted(other for other in set(consolidated_call_jobs(ROOT).values())
                                 if filename in set(consolidated_call_jobs(
                                     ROOT, other).values()))
                self.assertEqual(len(parents), 1, (filename, parents))


class PromotionAuditTests(unittest.TestCase):
    """B-04: a promotion must not outrun the verdict it is supposed to require."""

    def context(self, conclusion, identifier=7, status="completed", run=50313619516):
        return {"name": PROMOTION_CONTEXT, "id": identifier, "status": status,
                "conclusion": conclusion,
                "html_url": "https://github.com/zarc-labs/ZARC/actions/runs/%d/job/1" % run}

    def audit(self, ancestry, by_commit, **kwargs):
        return promotion_audit("c" * 40, ancestry, lambda sha: by_commit.get(sha, []), **kwargs)

    def test_every_green_ancestry_is_promotable(self):
        ancestry = ["1" * 40, "2" * 40]
        report = self.audit(ancestry, {sha: [self.context("success")] for sha in ancestry},
                            minimum=2)
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["offenders"], [])
        self.assertEqual(report["audited"], 2)
        self.assertFalse(report["promotes"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_a_failed_context_blocks_even_when_a_later_commit_is_green(self):
        # The measured shape of 963d1cf8: the required context is completed/failure on a
        # commit that main later advanced past.
        bad, good = "a" * 40, "b" * 40
        report = self.audit([good, bad], {bad: [self.context("failure", run=50313619516)],
                                          good: [self.context("success")]}, minimum=2)
        self.assertEqual(report["verdict"], "BLOCK")
        self.assertEqual([offender["commit"] for offender in report["offenders"]], [bad])
        self.assertEqual(report["offenders"][0]["run_id"], 50313619516)
        self.assertTrue(report["offenders"][0]["check_run_id"])

    def test_a_cancelled_run_is_not_a_pass(self):
        for conclusion in ("cancelled", "skipped", "neutral", None):
            with self.subTest(conclusion=conclusion):
                report = self.audit(["c" * 40], {"c" * 40: [self.context(conclusion)]},
                                    minimum=1)
                self.assertEqual(report["verdict"], "BLOCK")
                self.assertTrue(report["offenders"][0]["state"].startswith("NOT_SUCCESS"))

    def test_an_absent_context_blocks_rather_than_passing(self):
        report = self.audit(["d" * 40], {"d" * 40: [{"name": "Other check", "id": 1,
                                                    "status": "completed",
                                                    "conclusion": "success"}]}, minimum=1)
        self.assertEqual(report["verdict"], "BLOCK")
        self.assertEqual(report["offenders"][0]["state"], "MISSING_CONTEXT")
        # The report must say what an absent context cannot distinguish, instead of implying
        # the tool proved the verdict never happened.
        self.assertTrue(any("retention" in note for note in report["notes"]), report["notes"])

    def test_a_pending_context_blocks(self):
        report = self.audit(["e" * 40], {"e" * 40: [self.context(None, status="in_progress")]},
                            minimum=1)
        self.assertEqual(report["verdict"], "BLOCK")
        self.assertEqual(report["offenders"][0]["state"], "PENDING")

    def test_an_empty_ancestry_cannot_prove_anything(self):
        # A vacuous PASS is the same failure class as the empty DEFERRED_GATES tuple.
        report = self.audit([], {}, minimum=15)
        self.assertEqual(report["verdict"], "BLOCK")
        self.assertEqual(report["audited"], 0)
        self.assertTrue(report["notes"])

    def test_a_partially_enumerated_ancestry_blocks(self):
        green = {sha: [self.context("success")] for sha in ("1" * 40, "2" * 40)}
        report = self.audit(["1" * 40, "2" * 40], green, minimum=3)
        self.assertEqual(report["verdict"], "BLOCK")
        self.assertTrue(any("ancestors could be enumerated" in note
                            for note in report["notes"]))

    def test_the_latest_attempt_decides_when_a_context_ran_twice(self):
        first = self.context("failure", identifier=1, run=11)
        second = self.context("success", identifier=2, run=12)
        self.assertEqual(required_context_state([first, second])[0], "PASS")
        self.assertEqual(required_context_state([second, first])[0], "PASS")
        self.assertEqual(required_context_state([first])[0], "FAILED:failure")

    def test_the_tool_only_reads(self):
        # Every command the promotion check issues is allow-listed and read-only, and a
        # mutating one is refused before it can reach a subprocess.
        for argv in (["git", "push", "origin", "main"], ["git", "merge", "--ff-only", "x"],
                     ["git", "update-ref", "refs/heads/main", "x"], ["git", "tag", "v1"],
                     ["git", "commit", "-m", "x"], ["gh", "workflow", "run", "x"],
                     ["gh", "api", "repos/x/y", "-X", "POST"],
                     ["gh", "api", "repos/x/y", "-X", "GET", "--method", "DELETE"],
                     ["rm", "-rf", "build"], ["sh", "-c", "git push"]):
            with self.subTest(argv=argv), self.assertRaises(ValueError):
                read_only_command(argv)
        for argv in (["git", "merge-base", "origin/main", "c" * 40],
                     ["git", "rev-list", "--first-parent", "--max-count", "15", "HEAD"],
                     ["gh", "api", "-X", "GET", "--paginate", "repos/x/y/commits/z/check-runs"]):
            with self.subTest(allowed=argv):
                self.assertEqual(read_only_command(argv), argv)
        # The allow-list is exhaustive: every declared command form is accepted, and no
        # declared entry carries a mutating token.
        for command in PROMOTION_READ_ONLY_COMMANDS:
            self.assertIn(tuple(command[:2]), _READ_ONLY_PREFIXES)
            self.assertNotIn("push", command)
            self.assertNotIn("merge", command)
            self.assertNotIn("workflow", command)
        self.assertEqual({tuple(command[:2]) for command in PROMOTION_READ_ONLY_COMMANDS},
                         set(_READ_ONLY_PREFIXES),
                         "the declared read-only allow-list and the enforced one disagree")
        self.assertTrue(_READ_ONLY_PREFIXES, "the read-only allow-list is empty")

    def test_the_collector_issues_only_allow_listed_queries(self):
        # The real code path, not just the guard: every command the auditor builds must pass
        # the allow-list, and it must never build one that writes.
        issued = []

        def fake_run(argv, cwd=None):
            read_only_command(list(argv))
            issued.append(list(argv))
            if argv[:2] == ["gh", "api"]:
                return ""
            return "f" * 40 if argv[1] == "merge-base" else "a" * 40 + "\n" + "b" * 40

        ancestry, check_runs_for = collect_promotion_surface("c" * 40, "origin/main", 2,
                                                            "zarc-labs/ZARC", fake_run)
        self.assertEqual(ancestry, ["a" * 40, "b" * 40])
        self.assertEqual(check_runs_for("a" * 40), [])
        self.assertEqual([command[:2] for command in issued],
                         [["git", "merge-base"], ["git", "rev-list"], ["gh", "api"]])
        self.assertTrue(all(command[2:5] != ["repos"] or "-X" in command for command in issued))


class CIInputRefusalTests(unittest.TestCase):
    """Outside the runner the command must refuse by name, not crash or fake a verdict.

    `main()` read `os.environ["GITHUB_SHA"]` unconditionally, so the documented discovery route
    `python -m engineering verification aggregate-verification --out ...` ended in a KeyError
    traceback. A refusal names the missing inputs, states where the command does run, and exits
    with a code that cannot be mistaken for a gate result.
    """

    def run_main(self, environment, out):
        # `--wait-minutes 0` keeps the probe honest without a long poll: a refusal returns before
        # the deadline is computed, and a non-refusing main() exits after one pass.
        argv = ["aggregate-verification", "--out", str(out), "--wait-minutes", "0"]
        with patch.object(module.sys, "argv", argv), \
                patch.dict("os.environ", environment, clear=True):
            stream = io.StringIO()
            with redirect_stdout(stream):
                code = module.main()
        return code, stream.getvalue()

    def test_cleared_environment_refuses_by_name(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root) / "report.json"
            code, text = self.run_main({}, out)
            self.assertEqual(module.ENVIRONMENT_REFUSAL_EXIT, code)
            self.assertNotIn(code, (0, 1), "a refusal must not look like a verdict")
            for name in module.CI_INPUTS:
                self.assertIn(name, text, "the refusal must name every missing input")
            self.assertIn("REFUSED", text)
            self.assertFalse(out.exists(), "a refused run must not write a report")

    def test_partial_environment_names_only_the_missing_inputs(self):
        with tempfile.TemporaryDirectory() as root:
            out = Path(root) / "report.json"
            code, text = self.run_main(
                {"GITHUB_SHA": "0" * 40, "GITHUB_REPOSITORY": "zarc-labs/ZARC"}, out)
            self.assertEqual(module.ENVIRONMENT_REFUSAL_EXIT, code)
            self.assertIn("Missing CI inputs: GITHUB_TOKEN", text)
            self.assertNotIn("Missing CI inputs: GITHUB_SHA", text)
            self.assertFalse(out.exists())

    def test_complete_environment_is_not_refused(self):
        # Positive control: the refusal branch is reachable but does not fire when the inputs
        # exist, so a real runner invocation keeps aggregating.
        environment = dict(zip(module.CI_INPUTS, ("0" * 40, "zarc-labs/ZARC", "t")))
        self.assertIsNone(module.environment_refusal(environment))

    def test_help_states_the_environment_requirement(self):
        stream = io.StringIO()
        with patch.object(module.sys, "argv", ["aggregate-verification", "--help"]), \
                redirect_stdout(stream):
            with self.assertRaises(SystemExit) as raised:
                module.main()
        self.assertEqual(0, raised.exception.code)
        usage = stream.getvalue()
        self.assertIn("GITHUB_SHA", usage)
        self.assertIn(str(module.ENVIRONMENT_REFUSAL_EXIT), usage)

    def test_empty_and_whitespace_values_count_as_absent(self):
        # `GITHUB_TOKEN: ""` is exported by a job that forgot its permissions block; treating it
        # as present would return to the unhandled-failure behaviour this row removed.
        refusal = module.environment_refusal(
            {"GITHUB_SHA": " ", "GITHUB_REPOSITORY": "zarc-labs/ZARC", "GITHUB_TOKEN": ""})
        self.assertIsNotNone(refusal)
        self.assertIn("GITHUB_SHA", refusal)
        self.assertIn("GITHUB_TOKEN", refusal)
        self.assertNotIn("GITHUB_REPOSITORY:", refusal or "")


if __name__ == "__main__":
    unittest.main()
