# SPDX-License-Identifier: Apache-2.0
"""Bounded smoke tests for the E06 end-to-end lifecycle campaign runner.

These tests cover stage registry integrity, a few locally executable stages,
the refusal paths (PENDING and NOT_RUN stages are never executed) and the
deviation/report plumbing. They stay bounded: only fast catalog checks run as
subprocesses and the full chained campaign is exercised through recorded
statuses, not by re-running every stage.
"""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from engineering.integration import e06_lifecycle_campaign as campaign
from engineering.tooling.catalog import ALIASES, TOOLS

ROOT = Path(__file__).resolve().parents[1]


class RegistryIntegrityTests(unittest.TestCase):
    def test_registry_matches_declared_scope(self):
        campaign.validate_registry()
        self.assertEqual(len(campaign.STAGES), campaign.REGISTERED_STAGE_COUNT)
        self.assertEqual(campaign.PLAN_STAGE_TARGET, 21)
        self.assertIn("21", campaign.STAGE_COUNT_GAP_NOTE)
        numbers = [stage.number for stage in campaign.STAGES]
        self.assertEqual(numbers, sorted(numbers))
        keys = [stage.key for stage in campaign.STAGES]
        self.assertEqual(len(set(keys)), len(keys))

    def test_all_three_mappings_are_used_and_justified(self):
        classes = {stage.classification for stage in campaign.STAGES}
        self.assertEqual(classes, {campaign.CLASS_EXECUTABLE_LOCAL,
                                   campaign.CLASS_PENDING,
                                   campaign.CLASS_NOT_RUN})
        for stage in campaign.STAGES:
            if stage.classification == campaign.CLASS_PENDING:
                self.assertTrue(stage.prerequisite, stage.key)
                self.assertFalse(stage.checks, stage.key)
            if stage.classification == campaign.CLASS_NOT_RUN:
                self.assertTrue(stage.gate, stage.key)
                self.assertFalse(stage.checks, stage.key)

    def test_executable_checks_point_at_real_capabilities(self):
        for stage in campaign.STAGES:
            if stage.classification != campaign.CLASS_EXECUTABLE_LOCAL:
                continue
            for check in stage.checks:
                with self.subTest(stage=stage.key, check=check.label):
                    command = check.command
                    head = command[0]
                    if head == "exchange":
                        self.assertTrue((ROOT / "src" / "engineering" / "local_exchange").is_dir())
                        continue
                    if (head, command[1]) == ("requirements", "verify"):
                        self.assertTrue((ROOT / "docs" / "verify_requirements_5.py").is_file())
                        continue
                    name = ALIASES.get((head, command[1]), command[1].replace("-", "_"))
                    self.assertIn(name, TOOLS)
                    tool = TOOLS[name]
                    self.assertEqual(tool.domain, head)
                    self.assertTrue(tool.executable)
                    self.assertTrue((ROOT / "src" / (tool.module.replace(".", "/") + ".py")).is_file())
                    for argument in command[2:]:
                        if argument.startswith("docs/") and "{" not in argument:
                            self.assertTrue((ROOT / argument).is_file(), argument)

    def test_command_resolution_substitutes_placeholders(self):
        check = campaign.StageCheck(label="t",
                                    command=("evidence", "configuration-snapshot",
                                             "--revision", "{revision}",
                                             "--output", "{run_dir}/snapshot.json"),
                                    expected_exit=0)
        resolved = campaign.resolve_command(check, ROOT, Path("work"), "abc123")
        self.assertEqual(resolved[0].lower().endswith("python.exe") or "python" in resolved[0], True)
        self.assertEqual(resolved[1:3], ["-m", "engineering"])
        self.assertIn("abc123", resolved)
        self.assertTrue(resolved[-1].endswith("snapshot.json"))


class ExecutableStageTests(unittest.TestCase):
    def _run_stage(self, key: str) -> campaign.StageResult:
        with tempfile.TemporaryDirectory() as temporary:
            revision = campaign.current_revision(ROOT)
            self.assertNotEqual(revision, "UNKNOWN")
            return campaign.run_stage(campaign.get_stage(key), ROOT, Path(temporary),
                                      revision, timeout=180)

    def test_requirements_definition_stage_executes_and_records_verbatim(self):
        result = self._run_stage("requirements-definition")
        self.assertEqual(result.status, campaign.STATUS_EXECUTED)
        self.assertEqual(len(result.checks), 1)
        check = result.checks[0]
        self.assertEqual(check.outcome, campaign.OUTCOME_MATCH)
        self.assertEqual(check.exit_code, 0)
        self.assertIn("PASS", check.stdout)

    def test_architecture_stage_executes_and_records_verbatim(self):
        result = self._run_stage("architecture-interface-allocation")
        self.assertEqual(result.status, campaign.STATUS_EXECUTED)
        check = result.checks[0]
        self.assertEqual(check.outcome, campaign.OUTCOME_MATCH)
        self.assertIn("PASS", check.stdout)

    def test_validation_plan_stage_writes_into_run_directory(self):
        result = self._run_stage("requirements-verification")
        self.assertEqual(result.status, campaign.STATUS_EXECUTED)
        check = result.checks[0]
        self.assertEqual(check.outcome, campaign.OUTCOME_MATCH)
        payload = json.loads(check.stdout)
        self.assertEqual(payload["independently_accepted"], 0)
        self.assertGreater(payload["needs"], 0)
        self.assertIn("no stakeholder confirmation or qualification execution",
                      payload["limitations"])


class RefusalPathTests(unittest.TestCase):
    def test_pending_stage_is_refused_and_names_its_prerequisite(self):
        stage = campaign.get_stage("oaif-interface-selection")
        result = campaign.run_stage(stage, ROOT, Path(campaign.REPO_ROOT / "build" / "e06-test-refusal"),
                                    "UNKNOWN")
        self.assertEqual(result.status, campaign.STATUS_PENDING)
        self.assertEqual(result.checks, [])
        self.assertIn("E08", result.reason)

    def test_not_run_stage_is_refused_and_names_its_gate(self):
        stage = campaign.get_stage("reproducible-software-release")
        result = campaign.run_stage(stage, ROOT, Path(campaign.REPO_ROOT / "build" / "e06-test-refusal"),
                                    "UNKNOWN")
        self.assertEqual(result.status, campaign.STATUS_NOT_RUN)
        self.assertEqual(result.checks, [])
        self.assertIn("Owner-gated", result.reason)

    def test_unknown_stage_is_a_usage_error(self):
        with self.assertRaises(campaign.StageLookupError):
            campaign.get_stage("no-such-stage")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(campaign.main(["run", "--stage", "no-such-stage"]), 2)

    def test_chain_records_pending_stages_without_executing_them(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = campaign.run_chain(repo_root=ROOT, work_dir=Path(temporary) / "chain",
                                        stage_keys=["architecture-interface-allocation",
                                                    "oaif-interface-selection",
                                                    "reproducible-software-release"],
                                        mode="integrated")
            statuses = [item.status for item in result.stage_results]
            self.assertEqual(statuses, [campaign.STATUS_EXECUTED,
                                        campaign.STATUS_PENDING,
                                        campaign.STATUS_NOT_RUN])
            summary = result.summary()
            self.assertEqual(summary["executed_stages"], 1)
            self.assertEqual(summary["pending_stages"], 1)
            self.assertEqual(summary["not_run_stages"], 1)
            self.assertEqual(summary["mode"], "integrated")


class DeviationAndReportTests(unittest.TestCase):
    def test_unexpected_exit_is_flagged_as_deviation(self):
        check = campaign.StageCheck(label="deviation-probe",
                                    command=("requirements", "verify"),
                                    expected_exit=7)
        result = campaign.run_check(check, ROOT, ROOT / "build" / "e06-test-deviation",
                                    campaign.current_revision(ROOT), timeout=180)
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.outcome, campaign.OUTCOME_DEVIATION)

    def test_reports_store_verbatim_output(self):
        stage = campaign.get_stage("requirements-definition")
        stage_result = campaign.StageResult(
            stage=stage, status=campaign.STATUS_EXECUTED, reason="test",
            checks=[campaign.CheckResult(label="probe", command=["python", "-m", "engineering",
                                                                 "requirements", "verify"],
                                         exit_code=0, outcome=campaign.OUTCOME_MATCH,
                                         duration_seconds=1.0,
                                         stdout="PASS: verbatim probe line\n", stderr="")])
        result = campaign.CampaignResult(mode="individual", repo_root=str(ROOT),
                                         revision="deadbeef", started_utc="2026-12-16T00:00:00+00:00",
                                         finished_utc="2026-12-16T00:00:01+00:00",
                                         work_dir=".", stage_results=[stage_result])
        with tempfile.TemporaryDirectory() as temporary:
            json_path, md_path = campaign.write_reports(result, Path(temporary))
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["schema"], "zarc.e06-lifecycle-campaign/1")
            self.assertEqual(payload["registered_stage_count"], campaign.REGISTERED_STAGE_COUNT)
            stored = payload["stages"][0]["checks"][0]["stdout_verbatim"]
            self.assertEqual(stored, "PASS: verbatim probe line\n")
            markdown = md_path.read_text(encoding="utf-8")
            self.assertIn("PASS: verbatim probe line", markdown)
            self.assertIn("requirements-definition", markdown)


class ListCommandTests(unittest.TestCase):
    def test_list_prints_every_registered_stage(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            exit_code = campaign.main(["list"])
        self.assertEqual(exit_code, 0)
        output = stream.getvalue()
        for stage in campaign.STAGES:
            self.assertIn(stage.key, output)
        self.assertIn(f"Registered stages: {campaign.REGISTERED_STAGE_COUNT}", output)


if __name__ == "__main__":
    unittest.main()