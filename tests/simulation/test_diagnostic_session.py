"""Independent local client cases over synthetic captures; no native run claim."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from engineering.local_exchange.serialization import sha256_file, sha256_object
from engineering.simulation.provider import ROLES
from engineering.simulation.diagnostic_session import DiagnosticSessions, DiagnosticRefusal

ROOT = Path(__file__).resolve().parents[2]


class DiagnosticSessionTests(unittest.TestCase):
    def setUp(self):
        folder = ROOT / "simulation" / "vehicle"
        self.topology = json.loads((folder / "topology-reference.json").read_text())
        self.coverage = json.loads((folder / "coverage-matrix.json").read_text())
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.capture = Path(tmp.name)
        for role in ROLES:
            lines = [f"ZARC-VEH READY {role}"]
            if role == "gateway":
                lines.append("ZARC-VEH REJECT gateway malformed")
            for i, button in enumerate((0, 1, 0)):
                duty = 50 if button and role == "body" else 0
                lines.append(f"ZARC-VEH {role} {i} {i+1} {button} {duty}")
            lines.append(f"ZARC-VEH DONE {role}")
            (self.capture / f"{role}.uart").write_text("\n".join(lines) + "\n")
        self.pins = {role: sha256_file(self.capture / f"{role}.uart") for role in ROLES}
        self.now = 0
        self.api = self.make_api()

    def make_api(self, **overrides):
        args = dict(grants={"alice": ["gateway", "body"], "bob": ["sensor"]},
                    max_sessions=2, idle_ms=10, lifetime_ms=25, clock=lambda: self.now)
        args.update(overrides)
        return DiagnosticSessions(self.topology, self.coverage, self.capture,
                                  "baseline", self.pins, **args)

    def test_role_scope_and_refusals(self):
        with self.assertRaisesRegex(DiagnosticRefusal, "UNAUTHORIZED"):
            self.api.open("bob", "body")
        with self.assertRaisesRegex(DiagnosticRefusal, "UNAUTHORIZED"):
            self.api.open("unknown", "sensor")
        token = self.api.open("alice", "body")
        with self.assertRaisesRegex(DiagnosticRefusal, "SESSION_UNAVAILABLE"):
            self.api.request("bob", token, "observations")
        for operation in ("write", "clear", "reset", "routine", "calibration", None):
            with self.assertRaisesRegex(DiagnosticRefusal, "UNSUPPORTED_OPERATION"):
                self.api.request("alice", token, operation)
        result = self.api.request("alice", token, "observations")
        self.assertEqual([x["duty_command_percent"] for x in result["payload"]], [0, 50, 0])
        self.assertTrue(all(x["source"] == "body" for x in result["payload"]))
        self.assertEqual(result["payload"][1]["monotonic_timestamp_ms"], 2)

    def test_expiration_and_concurrency(self):
        a = self.api.open("alice", "body")
        b = self.api.open("bob", "sensor")
        with self.assertRaisesRegex(DiagnosticRefusal, "SESSION_LIMIT"):
            self.api.open("alice", "gateway")
        self.now = 9
        self.api.request("alice", a, "catalog")
        self.now = 10
        with self.assertRaisesRegex(DiagnosticRefusal, "SESSION_UNAVAILABLE"):
            self.api.request("bob", b, "catalog")
        self.api.open("alice", "gateway")
        self.now = 18
        self.api.request("alice", a, "catalog")
        self.now = 25
        with self.assertRaisesRegex(DiagnosticRefusal, "SESSION_UNAVAILABLE"):
            self.api.request("alice", a, "catalog")

    def test_closed_and_clock_invalid(self):
        token = self.api.open("alice", "body")
        self.now = 1
        self.assertEqual(self.api.close("alice", token)["status"], "CLOSED")
        with self.assertRaisesRegex(DiagnosticRefusal, "SESSION_UNAVAILABLE"):
            self.api.request("alice", token, "catalog")
        self.now = 0
        with self.assertRaisesRegex(DiagnosticRefusal, "CLOCK_INVALID"):
            self.api.open("alice", "body")

    def test_event_and_export_provenance(self):
        token = self.api.open("alice", "gateway")
        events = self.api.request("alice", token, "events")["payload"]
        self.assertEqual(events[0]["event"], "FIXTURE_MALFORMED_INPUT_REJECTED")
        self.assertIsNone(events[0]["diagnostic_code"])
        self.assertIsNone(events[0]["monotonic_timestamp_ms"])
        self.assertIsNone(events[0]["freeze_frame"])
        availability = self.api.request("alice", token, "availability")["payload"]
        self.assertEqual(availability["current_health"], "UNKNOWN")
        self.assertEqual(availability["live_ecu"], "UNAVAILABLE")
        exported = self.api.request("alice", token, "export")
        self.assertEqual(exported["record_sha256"], sha256_object(exported["record"]))
        self.assertEqual(exported["record"]["acceptance"], "NOT RUN")
        self.assertEqual(exported["record"]["native_execution"], "NOT RUN")
        self.assertEqual(exported["record"]["identity"]["capture_sha256"], self.pins["gateway"])
        self.assertNotIn(token, json.dumps(exported))
        exported["record"]["observations"].clear()
        self.assertEqual(len(self.api.request("alice", token, "observations")["payload"]), 3)

    def test_empty_event_history_is_not_healthy(self):
        token = self.api.open("bob", "sensor")
        self.assertEqual(self.api.request("bob", token, "events")["payload"], [])
        self.assertEqual(self.api.request("bob", token, "availability")["payload"]["current_health"], "UNKNOWN")

    def test_selected_payload_does_not_build_unrequested_capture(self):
        token = self.api.open("alice", "body")
        with patch.object(self.api, "_records", side_effect=AssertionError("unexpected capture")):
            for operation in ("catalog", "inventory", "availability"):
                self.assertEqual(self.api.request("alice", token, operation)["operation"], operation)
        self.assertEqual(len(self.api.request("alice", token, "observations")["payload"]), 3)
        exported = self.api.request("alice", token, "export")["record"]
        self.assertEqual([row["operation"] for row in exported["audit"]],
                         ["catalog", "inventory", "availability", "observations", "export"])

    def test_audit_limit(self):
        token = self.api.open("alice", "body")
        for _ in range(63):
            self.api.request("alice", token, "catalog")
        record = self.api.request("alice", token, "export")["record"]
        self.assertEqual(len(record["audit"]), 64)
        with self.assertRaisesRegex(DiagnosticRefusal, "AUDIT_LIMIT"):
            self.api.request("alice", token, "catalog")

    def test_bad_pins_and_limits(self):
        self.pins["body"] = "0" * 64
        with self.assertRaisesRegex(DiagnosticRefusal, "CAPTURE_DIGEST_MISMATCH"):
            self.make_api()
        with self.assertRaisesRegex(DiagnosticRefusal, "INVALID_LIMIT"):
            self.make_api(max_sessions=0)
        with self.assertRaisesRegex(DiagnosticRefusal, "INVALID_LIMIT"):
            self.make_api(idle_ms=26)

if __name__ == "__main__":
    unittest.main()
