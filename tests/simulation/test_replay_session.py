"""Lifecycle and refusal cases for the recorded vehicle adapter."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from engineering.local_exchange.serialization import sha256_file, sha256_object
from engineering.simulation.provider import ROLES, VARIANTS
from engineering.simulation.replay_session import RecordedVehicleSession, run_replay

ROOT = Path(__file__).resolve().parents[2]


class ReplaySessionTests(unittest.TestCase):
    def setUp(self):
        folder = ROOT / "simulation" / "vehicle"
        self.topology = json.loads((folder / "topology-reference.json").read_text())
        self.coverage = json.loads((folder / "coverage-matrix.json").read_text())
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.capture = Path(self.tmp.name)
        self.session = RecordedVehicleSession()

    def configure(self, variant="baseline"):
        for role in ROLES:
            lines = [f"ZARC-VEH READY {role}"]
            if role == "gateway":
                lines.append("ZARC-VEH REJECT gateway malformed")
            for i, button in enumerate((0, 1, 0)):
                duty = VARIANTS[variant] if button and role == "body" else 0
                lines.append(f"ZARC-VEH {role} {i} {i+1} {button} {duty}")
            lines.append(f"ZARC-VEH DONE {role}")
            (self.capture / f"{role}.uart").write_text("\n".join(lines) + "\n")
        self.pins = {role: sha256_file(self.capture / f"{role}.uart") for role in ROLES}
        return self.session.configure(self.topology, self.coverage, self.capture,
                                      variant, self.pins)

    def test_lifecycle_and_completion(self):
        self.assertEqual(self.configure()["state"], "CONFIGURED")
        self.assertIsNone(self.session.start()["frame"])
        for i in range(3):
            state = self.session.step()
            self.assertEqual(state["frame"]["logical_sequence"], i)
            self.assertEqual(len(state["frame"]["observations"]), 4)
        self.assertEqual(state["state"], "COMPLETED")
        self.assertEqual(state["native_execution"], "NOT RUN")
        with self.assertRaises(ValueError):
            self.session.step()
        self.assertIsNone(self.session.reset()["frame"])

    def test_stop_resume_and_reset(self):
        self.configure()
        self.session.start()
        self.session.step()
        self.session.stop()
        with self.assertRaises(ValueError):
            self.session.step()
        self.session.start()
        self.assertEqual(self.session.step()["frames_consumed"], 2)
        self.session.stop()
        self.assertEqual(self.session.reset()["frames_consumed"], 0)

    def test_invalid_transitions(self):
        for operation in (self.session.start, self.session.stop,
                          self.session.step, self.session.reset):
            with self.assertRaises(ValueError):
                operation()
        self.configure()
        self.session.start()
        with self.assertRaises(ValueError):
            self.session.reset()
        with self.assertRaises(ValueError):
            self.session.start()

    def test_failed_configuration_preserves_previous_state(self):
        before = self.configure()
        self.pins["body"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.session.configure(self.topology, self.coverage, self.capture,
                                   "baseline", self.pins)
        self.assertEqual(self.session.observe(), before)

    def test_wrong_variant_refused(self):
        self.configure()
        with self.assertRaises(ValueError):
            self.session.configure(self.topology, self.coverage, self.capture,
                                   "revised", self.pins)

    def test_incomplete_capture_refused(self):
        self.configure()
        (self.capture / "observer.uart").unlink()
        with self.assertRaises(ValueError):
            self.session.configure(self.topology, self.coverage, self.capture,
                                   "baseline", self.pins)

    def test_observation_is_copy(self):
        self.configure()
        self.session.start()
        report = self.session.step()
        report["frame"]["observations"].clear()
        report["identity"]["capture_sha256"].clear()
        self.assertEqual(len(self.session.observe()["frame"]["observations"]), 4)
        self.assertEqual(len(self.session.observe()["identity"]["capture_sha256"]), 4)

    def test_campaign_digest_and_reproducibility(self):
        self.configure("revised")
        first = run_replay(self.session)
        self.session.reset()
        second = run_replay(self.session)
        self.assertEqual(first, second)
        self.assertEqual(first["record_sha256"], sha256_object(first["record"]))
        self.assertEqual(first["record"]["frames"][1]["observations"][2]["duty"], 25)
        self.assertEqual(first["record"]["acceptance"], "NOT RUN")

    def test_campaign_requires_fresh_state(self):
        self.configure()
        self.session.start()
        with self.assertRaises(ValueError):
            run_replay(self.session)

if __name__ == "__main__":
    unittest.main()
