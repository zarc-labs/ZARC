"""Retained P01 projection review; explicit fixtures, not a native execution."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engineering.simulation import p01_retained as retained


COMMIT = "a" * 40


class RetainedP01Tests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.output = self.root / "campaign"
        self.output.mkdir()
        self.native = self.output / "native"
        self.native.mkdir()
        captures = {}
        for relative in retained.CAPTURES:
            path = self.native / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            data = ("fixture " + relative).encode()
            path.write_bytes(data)
            captures[relative] = retained.digest(data)
        robot = {}
        for case, relative in retained.ROBOT_PATHS.items():
            path = self.native / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(case.encode())
            robot[case] = retained.digest(case.encode())
        self.observed = {"captures": captures, "robot": robot, "frame_count": 7,
                         "projection": {"frames": ["explicit fixture"]}}
        self.report = {"schema": retained.SCHEMA, "source_commit": COMMIT, "run_id": "b" * 32,
                       "scenario": "P01_NETWORK_AND_THERMAL_FIXED", "state": "COMPLETED",
                       "native_execution": "PASS_SCOPED", "network_cleanup": "LOOPBACK_ONLY",
                       "acceptance": "NOT RUN", "physical_timing": "NOT ASSERTED",
                       "source_authentication": "NOT VERIFIED", "observations": deepcopy(self.observed)}
        check = patch.object(retained, "check_source")
        derive = patch.object(retained, "verify_output", return_value=self.observed)
        self.check = check.start()
        self.addCleanup(check.stop)
        self.derive = derive.start()
        self.addCleanup(derive.stop)

    def publish(self):
        raw = retained.canonical(self.report) + b"\n"
        (self.output / "campaign.json").write_bytes(raw)
        return retained.digest(raw)

    def verify(self, pin=None):
        return retained.verify_retained(self.output, self.source, COMMIT, pin or self.publish())

    def test_exact_pins_raw_inventory_and_projection(self):
        pin = self.publish()
        review = self.verify(pin)
        self.assertEqual(review["campaign_sha256"], pin)
        self.assertEqual(review["observed_grants"], 7)
        self.assertEqual(review["retained_projection"], "MATCH_SCOPED")
        self.assertEqual(review["raw_capture_inventory"], "MATCH_SCOPED")
        self.assertEqual(review["acceptance"], "NOT RUN")
        self.assertEqual(review["original_oracle_execution"], "NOT RUN")
        self.derive.assert_called_once_with(self.native, 7)
        self.assertEqual(self.check.call_count, 2)

    def test_refuses_changed_artifacts_or_inconsistent_projection(self):
        pin = self.publish()
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.verify("0" * 64)
        for relative in (retained.CAPTURES[0], "plant-evidence/hpc/grant-host-timing.json", retained.ROBOT_PATHS["plant"]):
            path = self.native / relative
            raw = path.read_bytes()
            path.write_bytes(raw + b"changed")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                self.verify(pin)
            path.write_bytes(raw)
        self.derive.assert_not_called()
        self.report["observations"]["projection"] = {"frames": ["different"]}
        with self.assertRaisesRegex(ValueError, "projection mismatch"):
            self.verify()

    def test_refuses_wrong_state_count_and_unexpected_inputs(self):
        for key, wrong in (("source_commit", "f" * 40), ("state", "CANCELLED"),
                           ("acceptance", "PASS"), ("network_cleanup", "FAILED")):
            before = self.report[key]
            self.report[key] = wrong
            with self.assertRaisesRegex(ValueError, "terminal state"):
                self.verify()
            self.report[key] = before
        self.report["observations"]["frame_count"] = 6
        with self.assertRaisesRegex(ValueError, "grant count mismatch"):
            self.verify()
        self.report["observations"]["frame_count"] = 7
        (self.output / "scenario.json").write_bytes(b"unexpected")
        with self.assertRaisesRegex(ValueError, "unexpected retained scenario"):
            self.verify()
        self.derive.assert_not_called()

    def test_configured_project_binding_and_retained_scenario(self):
        plan = {"schema": "zarc.p01-demand/1", "demands": [{"front": 1, "rear": 0}]}
        project = {"name": "P01", "scenario": plan}
        for name, value in (("scenario", plan), ("project", project)):
            raw = retained.canonical(value) + b"\n"
            (self.output / (name + ".json")).write_bytes(raw)
            self.report[name + "_sha256"] = retained.digest(raw)
        self.report.update(scenario="P01_NETWORK_AND_CONFIGURED_DEMAND", project_name="P01")
        self.observed["frame_count"] = self.report["observations"]["frame_count"] = 1
        with patch.object(retained, "model", return_value={"validate_scenario": lambda value: value}), \
                patch.object(retained, "read_project", return_value=project):
            self.assertEqual(self.verify()["observed_grants"], 1)
            self.report["project_name"] = "Wrong"
            with self.assertRaisesRegex(ValueError, "project/scenario binding"):
                self.verify()

    def test_refuses_observed_capture_mutation_during_projection(self):
        def changed(*_):
            path = self.native / retained.CAPTURES[0]
            path.write_bytes(b"changed")
            return self.observed
        self.derive.side_effect = changed
        with self.assertRaisesRegex(ValueError, "capture digest mismatch"):
            self.verify()


if __name__ == "__main__":
    unittest.main()
