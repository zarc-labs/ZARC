"""Seconds-scale bounded smoke checks for the E07 reference-host harness."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from engineering.integration import e07_reference_host as harness

ROOT = Path(__file__).resolve().parents[1]


class MeasurementRecordShapeTests(unittest.TestCase):
    def test_record_metric_has_exactly_four_fields(self):
        record = harness.record_metric("metric", 1, "scope", ["limit"])
        self.assertEqual(set(record), {"metric", "value", "scope", "limitations"})
        self.assertEqual(record["limitations"], ["limit"])

    def test_host_facts_are_discovered_not_estimated(self):
        facts = harness.host_facts()
        for key in ("os", "cpu_logical_cores", "ram_total_bytes",
                    "python_version", "python_implementation", "node"):
            self.assertIn(key, facts)
        self.assertGreater(facts["cpu_logical_cores"], 0)

    def test_host_facts_disclose_revision_state_alongside_revision(self):
        facts = harness.host_facts()
        self.assertIn(facts["source_revision_state"], ("MEASURED", "PLACEHOLDER"))
        revision = facts["measured_source_revision"]
        if facts["source_revision_state"] == "MEASURED":
            self.assertRegex(revision, r"^[0-9a-f]{40}$")
            self.assertNotEqual(revision, "0" * 40)
        else:
            self.assertEqual(revision, "0" * 40)

    def test_source_revision_falls_back_to_disclosed_placeholder(self):
        with patch.object(harness.subprocess, "run", side_effect=OSError("git missing")):
            self.assertEqual(harness._source_revision(),
                             (harness.PLACEHOLDER_REVISION, "PLACEHOLDER"))
        unusable = subprocess.CompletedProcess([], 0, stdout=b"not-a-revision\n")
        with patch.object(harness.subprocess, "run", return_value=unusable):
            self.assertEqual(harness._source_revision(),
                             (harness.PLACEHOLDER_REVISION, "PLACEHOLDER"))
        measured = subprocess.CompletedProcess(
            [], 0, stdout=("a" * 40 + "\n").encode("ascii"))
        with patch.object(harness.subprocess, "run", return_value=measured):
            self.assertEqual(harness._source_revision(), ("a" * 40, "MEASURED"))


class BoundedMeasurementTests(unittest.TestCase):
    def test_single_startup_shutdown_cycle(self):
        record = harness.startup_shutdown_cycles(cycles=1)
        self.assertEqual(record["metric"], "startup_shutdown_cycle_seconds")
        self.assertEqual(record["value"]["cycles_completed"], 1)
        self.assertEqual(record["value"]["failures"], 0)
        self.assertGreater(record["value"]["max_seconds"], 0)
        self.assertTrue(record["limitations"])

    def test_small_recording_volume_and_throughput(self):
        with tempfile.TemporaryDirectory(prefix="e07-test-") as workdir:
            record = harness.recording_volume_record(500, workdir)
            sealed_header = json.loads((Path(workdir) / "volume.jsonl")
                                       .read_bytes().splitlines()[0])
        value = record["value"]
        self.assertEqual(value["rows"], 500)
        self.assertGreater(value["bytes"], 0)
        self.assertGreater(value["write_rows_per_second"], 0)
        self.assertGreater(value["seal_validation_rows_per_second"], 0)
        self.assertEqual(value["state"], "SEALED")
        self.assertTrue(record["limitations"])
        self.assertIn(value["source_revision_state"], ("MEASURED", "PLACEHOLDER"))
        self.assertEqual(sealed_header["source_revision_state"],
                         value["source_revision_state"])
        self.assertEqual(sealed_header["source_commit"],
                         harness._source_revision()[0])

    def test_interruption_and_recovery_single_trial(self):
        with tempfile.TemporaryDirectory(prefix="e07-interrupt-") as workdir:
            record = harness.interruption_recovery(
                trials=1, workdir=workdir, paced_rows=1500,
                pace_seconds=0.003, kill_after_seconds=0.6,
                recovery_rows=500)
        value = record["value"]
        self.assertEqual(value["trials"], 1)
        self.assertIs(type(value["trials"]), int)
        self.assertEqual(value["recovered"], 1)
        self.assertEqual(value["interrupted_files_rejected"], 1)
        self.assertEqual(value["source_revision_state"], harness._source_revision()[1])
        self.assertIs(type(value["results"]), list)
        self.assertEqual(len(value["results"]), value["trials"])
        trial = value["results"][0]
        self.assertGreaterEqual(trial["surviving_complete_rows"], 0)
        self.assertTrue(record["limitations"])

    def test_rejects_unbounded_profiles(self):
        with self.assertRaises(ValueError):
            harness.startup_shutdown_cycles(cycles=harness.MAX_CYCLES + 1)
        with self.assertRaises(ValueError):
            harness.recording_volume_record(harness.MAX_ROWS + 1, ".")


class InterruptionRejectionEvidenceTests(unittest.TestCase):
    """PRD-188: only the documented seal refusal counts as a correct rejection.

    The handler around `studio_recording.query(interrupted)` was `except Exception:
    rejected = True`, so anything the reader raised - a TypeError from a changed
    signature, an OSError from a wrong workdir, a bug inside the reader - was booked
    as H0 interruption-recovery evidence. These three cases pin the boundary from
    both sides: an unexpected type and an unexpected refusal reason must abort the
    campaign, and only the measured seal refusal may record a rejection.
    """

    def _campaign_with_injected_query(self, error):
        from engineering.local_exchange import studio_recording

        def refusing(path, **kwargs):
            raise error

        with tempfile.TemporaryDirectory(prefix="e07-injected-") as workdir:
            with patch.object(studio_recording, "query", side_effect=refusing):
                return harness.interruption_recovery(
                    trials=1, workdir=workdir, paced_rows=1500,
                    pace_seconds=0.003, kill_after_seconds=0.6, recovery_rows=500)

    def test_unexpected_exception_type_aborts_instead_of_recording_rejection(self):
        with self.assertRaises(TypeError):
            self._campaign_with_injected_query(TypeError("query() signature changed"))

    def test_unexpected_refusal_reason_aborts_instead_of_recording_rejection(self):
        with self.assertRaises(AssertionError):
            self._campaign_with_injected_query(ValueError("Invalid recording file"))

    def test_documented_seal_refusal_records_the_rejection(self):
        record = self._campaign_with_injected_query(
            ValueError(harness.INCOMPLETE_RECORDING_REFUSAL))
        self.assertEqual(record["value"]["interrupted_files_rejected"], 1)
        self.assertIs(record["value"]["results"][0]["interrupted_file_rejected"], True)


class ModuleEntryPointSmokeTests(unittest.TestCase):
    def test_module_emits_structured_jsonl_records(self):
        environment = dict(os.environ)
        environment["PYTHONPATH"] = os.pathsep.join(
            (str(ROOT / "src"), environment.get("PYTHONPATH", "")))
        completed = subprocess.run(
            [sys.executable, "-m", "engineering.integration.e07_reference_host",
             "--cycles", "1", "--rows", "300", "--sustained-rows", "0",
             "--trials", "0"],
            cwd=str(ROOT), env=environment, capture_output=True,
            timeout=120, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr.decode())
        lines = [line for line in completed.stdout.decode().splitlines() if line]
        self.assertGreaterEqual(len(lines), 2)
        metrics = set()
        for line in lines:
            record = json.loads(line)
            self.assertEqual(set(record), {"metric", "value", "scope", "limitations"})
            metrics.add(record["metric"])
            if record["metric"] == "host_facts":
                self.assertIn(record["value"]["source_revision_state"],
                              ("MEASURED", "PLACEHOLDER"))
        self.assertEqual(metrics, {"host_facts", "startup_shutdown_cycle_seconds",
                                   "recording_volume"})


if __name__ == "__main__":
    unittest.main()