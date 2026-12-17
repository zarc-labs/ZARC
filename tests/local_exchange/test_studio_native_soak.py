"""Host-only sustained native profile and recorder integration regressions."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from engineering.simulation import p01_project

from engineering.local_exchange import studio_recording as rec
from engineering.local_exchange import studio_native_recording as native
from engineering.simulation import studio_native_soak as soak
from engineering.simulation.p01_vehicle_view import capture_frames, MAX_GRANTS, PendingCapture

ROOT = Path(__file__).resolve().parents[2]
REVISION = "a" * 40


def build_capture(root, count, model):
    """Explicit synthetic fixture text; no emulator result claimed."""
    logs = {role: ["ZARC-P01-NET " + role + " READY runtime=1"]
            for role in ("front", "rear", "body", "power")}
    guest = ["ZARC-P01-HPC READY runtime=1 zones=2"]
    rows = []
    plan = soak.scenario(count)
    for grant in model["scenario_grants"](plan):
        step, bits = grant["step"], grant["bits"]
        samples = []
        for zone, edge in (("front", "body"), ("rear", "power")):
            sample = grant["samples"][zone]
            logs[edge].append(f"ZARC-P01-CAN-TX {edge} epoch=1 seq={step} demand={sample['demand']}")
            logs[zone].append(f"ZARC-P01-CAN-RX {zone} epoch=1 tx_seq={step} rx_seq={step} demand={sample['demand']}")
            logs[zone].append(f"ZARC-P01-PLANT {zone} adc={sample['adc']} demand={sample['demand']} "
                              f"output={sample['output']} seq={step}")
            samples.append(dict(sample, role=zone, seq=step))
        guest.append(f"ZARC-P01-GRANT step={step} logical_ms={step*1000} front={step} rear={step} bits={bits}")
        rows.append({"step": step, "logical_ms": step * 1000, "hpc_ack": True,
                     "samples": samples, "next_voltage_uv": grant["next_voltage_uv"]})
    for role, lines in logs.items():
        (root / f"{role}.uart").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (root / "grants.jsonl").write_text("\n".join(map(json.dumps, rows)) + "\n", encoding="utf-8")
    path = root / "guest.uart"
    path.write_text("\n".join(guest) + "\n", encoding="utf-8")
    return path


class SustainedNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = runpy.run_path(str(ROOT / "simulation/virtual-lab/models/vehicle-plant/p01_thermal.py"))

    def test_host_usage_delta_keeps_lifetime_rss_separate(self):
        before = {"user_s": 1.0, "system_s": 2.0, "peak_rss_kib": 100,
                  "major_faults": 3, "minor_faults": 4}
        after = {"user_s": 4.0, "system_s": 4.5, "peak_rss_kib": 200,
                 "major_faults": 4, "minor_faults": 8}
        report = soak.usage_delta(
            {key: before for key in ("supervisor", "reaped_children")},
            {key: after for key in ("supervisor", "reaped_children")})
        self.assertEqual(report["supervisor"], {
            "user_s": 3.0, "system_s": 2.5, "peak_rss_kib": 200,
            "major_faults": 1, "minor_faults": 4})
        self.assertEqual(report["ecu_resources"], "NOT MEASURED")
        self.assertEqual(report["gpu_resources"], "NOT MEASURED")
        self.assertEqual(report["peak_rss_scope"], "PROCESS_LIFETIME_HIGH_WATER_NOT_AGGREGATE")
        with self.assertRaises(ValueError):
            soak.usage_delta(
                {key: after for key in ("supervisor", "reaped_children")},
                {key: before for key in ("supervisor", "reaped_children")})

    def test_progress_only_after_complete_grants(self):
        seen = []
        rows = [{"tick": (i // 19 + 1) * 1000} for i in range(38)]
        iterator = soak.with_progress(iter(rows), 2, lambda n, total: seen.append((n, total)))
        for _ in range(19):
            next(iterator)
        self.assertEqual(seen, [])
        next(iterator)
        self.assertEqual(seen, [(1, 2)])
        list(iterator)
        self.assertEqual(seen, [(1, 2), (2, 2)])
        with self.assertRaises(ValueError):
            list(soak.with_progress(iter(rows), 1, None))

    def test_sustained_scenario_bounds_and_original_short_limit(self):
        plan = soak.scenario(MAX_GRANTS)
        self.assertEqual(self.model["validate_scenario"](plan), plan)
        self.assertEqual(self.model["scenario_grants"](plan)[-1]["logical_ms"], 3600000)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "scenario.json"
            soak.write_new(path, plan)
            self.assertEqual(self.model["read_scenario"](path), plan)
        with self.assertRaises(ValueError):
            soak.scenario(MAX_GRANTS + 1)
        with self.assertRaises(ValueError):
            self.model["validate_scenario"](dict(plan, schema="zarc.p01-demand/1"))

    def test_select_campaign_reuses_revision_bound_native_project(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "project.json"
            selected = p01_project.create(ROOT, REVISION, "Exported P01")
            selected["scenario"] = {"schema": soak.SCHEMA, "demands": [{"front": 0, "rear": 1}]}
            path.write_text(json.dumps(selected))
            with patch.object(soak, "check_source") as check:
                plan, actual = soak.select_campaign(ROOT, REVISION, None, 10800, path)
                check.assert_called_once_with(ROOT, REVISION)
                self.assertEqual(actual, selected)
                self.assertEqual(plan, selected["scenario"])
                self.assertEqual(len(plan["demands"]), 1)
                with self.assertRaisesRegex(ValueError, "not both"):
                    soak.select_campaign(ROOT, REVISION, 1, 10800, path)
                with self.assertRaisesRegex(ValueError, "revision mismatch"):
                    soak.select_campaign(ROOT, "b" * 40, None, 10800, path)
                selected["scenario"]["schema"] = "zarc.p01-demand/1"
                path.write_text(json.dumps(selected))
                with self.assertRaisesRegex(ValueError, "Extended timeout"):
                    soak.select_campaign(ROOT, REVISION, None, 10800, path)
                self.assertEqual(soak.select_campaign(ROOT, REVISION, None, 900, path)[0],
                                 selected["scenario"])
                selected["scenario"] = None
                path.write_text(json.dumps(selected))
                with self.assertRaisesRegex(ValueError, "explicit project demand"):
                    soak.select_campaign(ROOT, REVISION, None, 900, path)

    def test_pinned_sustained_project_admits_exact_export_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "project.json"
            selected = p01_project.create(ROOT, REVISION, "Pinned sustained")
            selected["scenario"] = soak.scenario(3600)
            raw = json.dumps(selected).encode()
            path.write_bytes(raw)
            with patch.object(soak, "check_source"):
                plan, actual = soak.select_campaign(ROOT, REVISION, None, 10800, path, soak.digest(raw))
                self.assertEqual(len(plan["demands"]), 3600)
                self.assertEqual(actual, selected)
                path.write_bytes(raw + b" ")
                with self.assertRaisesRegex(ValueError, "digest mismatch"):
                    soak.select_campaign(ROOT, REVISION, None, 10800, path, soak.digest(raw))
                with self.assertRaisesRegex(ValueError, "Invalid project digest"):
                    soak.select_campaign(ROOT, REVISION, None, 10800, path, "bad")
                with self.assertRaisesRegex(ValueError, "requires an explicit project"):
                    soak.select_campaign(ROOT, REVISION, None, 10800, None, soak.digest(raw))

    def test_campaign_seal_requires_exact_retained_project_and_scenario(self):
        plan = soak.scenario(1)
        selected = p01_project.create(ROOT, REVISION, "Exported P01")
        selected["scenario"] = plan
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project_bytes = soak.canonical(selected) + b"\n"
            scenario_bytes = soak.canonical(plan) + b"\n"
            project_path = root / "project.json"
            scenario_path = root / "scenario.json"
            project_path.write_bytes(project_bytes)
            scenario_path.write_bytes(scenario_bytes)
            report = {"state": "COMPLETED", "native_execution": "PASS_SCOPED",
                      "network_cleanup": "LOOPBACK_ONLY", "acceptance": "NOT RUN",
                      "scenario_sha256": soak.digest(scenario_bytes),
                      "project_sha256": soak.digest(project_bytes)}
            soak.verify_campaign_inputs(root, report, plan, selected)
            for key, wrong in (("state", "CANCELLED"), ("native_execution", "FAILED"),
                               ("network_cleanup", "FAILED"), ("acceptance", "PASS"),
                               ("project_sha256", "0" * 64), ("scenario_sha256", "0" * 64)):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    soak.verify_campaign_inputs(root, dict(report, **{key: wrong}), plan, selected)
            for path, data in ((project_path, project_bytes), (scenario_path, scenario_bytes)):
                path.write_bytes(data + b" ")
                with self.assertRaisesRegex(ValueError, "Retained native input differs"):
                    soak.verify_campaign_inputs(root, report, plan, selected)
                path.write_bytes(data)
            no_project = dict(report, project_sha256=None)
            with self.assertRaisesRegex(ValueError, "Unexpected retained native project"):
                soak.verify_campaign_inputs(root, no_project, plan, None)
            project_path.unlink()
            soak.verify_campaign_inputs(root, no_project, plan, None)
            with self.assertRaisesRegex(ValueError, "Missing retained native input"):
                soak.verify_campaign_inputs(root, report, plan, selected)

    def test_generated_schedule_preserves_default_and_explicit_count(self):
        for count, expected in ((None, 3600), (1, 1), (32, 32)):
            plan, selected = soak.select_campaign(ROOT, REVISION, count, 10800, None)
            self.assertIsNone(selected)
            self.assertEqual(plan, soak.scenario(expected))
        with self.assertRaises(ValueError):
            soak.select_campaign(ROOT, REVISION, 0, 10800, None)

    def test_strict_endurance_requires_complete_native_wall_clock_evidence(self):
        timing = {"clock": "HOST_MONOTONIC_NS",
                  "scope": "AFTER_ECU_READY_TO_FINAL_COMMITTED_GRANT",
                  "grants": 3600, "elapsed_ns": 3600 * 10**9}
        report = {"integrity": "PASS_SCOPED", "native_execution": "PASS_SCOPED",
                  "requested_grants": 3600, "observed_grants": 3600,
                  "observed_application_ms": 3600000, "rows": 68400,
                  "one_hour_wall_clock_window": "PASS_SCOPED",
                  "grant_host_timing": timing, "acceptance": "NOT RUN"}
        self.assertEqual(soak.qualification_exit_code(report, True), 0)
        for key, wrong in (
            ("integrity", "FAILED"), ("native_execution", "FAILED"),
            ("requested_grants", 3599), ("observed_grants", 3599),
            ("observed_application_ms", 3599000), ("rows", 68381),
            ("one_hour_wall_clock_window", "INSUFFICIENT_DURATION"),
            ("grant_host_timing", None), ("acceptance", "PASS"),
        ):
            with self.subTest(key=key):
                self.assertEqual(soak.qualification_exit_code(dict(report, **{key: wrong}), True), 1)
        for key, wrong in (
            ("elapsed_ns", 3600 * 10**9 - 1), ("elapsed_ns", "3600000000000"),
            ("grants", 3599), ("clock", "LOGICAL_MS"), ("scope", "INCLUDING_BUILD"),
        ):
            with self.subTest(timing=key):
                altered = dict(report, grant_host_timing=dict(timing, **{key: wrong}))
                self.assertEqual(soak.qualification_exit_code(altered, True), 1)

    def test_scoped_recording_exit_remains_backward_compatible(self):
        report = {"integrity": "PASS_SCOPED", "native_execution": "PASS_SCOPED",
                  "one_hour_wall_clock_window": "INSUFFICIENT_DURATION"}
        self.assertEqual(soak.qualification_exit_code(report), 0)
        self.assertEqual(soak.qualification_exit_code(report, True), 1)
        self.assertEqual(soak.qualification_exit_code(dict(report, integrity="FAILED")), 1)

    def test_full_hour_logical_fixture_and_recording_integrity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            guest = build_capture(root, MAX_GRANTS, self.model)
            frames, _ = capture_frames(root, guest)
            self.assertEqual(len(frames), MAX_GRANTS)
            path = root / "recording.jsonl"
            sealed = rec.record(path, [native.source(root, guest, MAX_GRANTS)], REVISION, revision_state="MEASURED")
            self.assertEqual(sealed["rows"], MAX_GRANTS * 19)
            report = soak.verify_recording(path, frames, REVISION, root / "replay.jsonl")
            self.assertEqual(report["integrity"], "PASS_SCOPED")
            self.assertEqual(report["recording_sha256"], report["replay_sha256"])
            tail = rec.query(path, source="p01", domain="body.application-grant", signal="tx_seq",
                             start=3600000, end=3600000)
            self.assertEqual(tail["observations"][0]["value"], MAX_GRANTS)
            self.assertEqual(tail["matched"], 1)

    def test_pending_and_contradictory_evidence_are_distinct(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            guest = build_capture(root, 1, self.model)
            original = guest.read_text()
            guest.write_text(original.splitlines()[0] + "\n")
            with self.assertRaises(PendingCapture):
                capture_frames(root, guest)
            with self.assertRaises(PendingCapture):
                list(native.source(root, guest, 1))
            guest.write_text(original.replace("bits=3", "bits=0"))
            with self.assertRaises(ValueError) as error:
                capture_frames(root, guest)
            self.assertNotIsInstance(error.exception, PendingCapture)

    def test_replay_rejects_mismatched_values(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            guest = build_capture(root, 1, self.model)
            frames, _ = capture_frames(root, guest)
            path = root / "recording.jsonl"
            rec.record(path, [native.source(root, guest, 1)], REVISION, revision_state="MEASURED")
            frames[0]["outputs"]["front"]["adc"] += 1
            with self.assertRaises(ValueError):
                soak.verify_recording(path, frames, REVISION, root / "replay.jsonl")


if __name__ == "__main__":
    unittest.main()
