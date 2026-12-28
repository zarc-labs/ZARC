"""Independent scenario-checkpoint fixtures; no simulated native execution claim."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import unittest

from engineering.simulation.genesis_scenario import evaluate


def encode(obj):
    raw = json.dumps(obj).encode("utf-8")
    return raw, hashlib.sha256(raw).hexdigest()


CAPTURE_SHA = "1" * 64


def capture():
    # Front-left is active, front-right and other zones inactive. The central
    # guest reports the cabin warning command (one), but it was not acknowledged.
    zones = [
        {"id": "front-left", "button": 1, "quality": "valid", "led": {"command": 1, "acknowledged": True}},
        {"id": "front-right", "button": 0, "quality": "valid", "led": {"command": 0, "acknowledged": True}},
        {"id": "rear-left", "button": 0, "quality": "valid", "led": {"command": 0, "acknowledged": True}},
        {"id": "rear-right", "button": 0, "quality": "valid", "led": {"command": 0, "acknowledged": True}},
        {"id": "cabin", "button": 0, "quality": "valid", "led": {"command": 1, "acknowledged": False}},
    ]
    return {"schema": "zarc.genesis-native-capture/1", "capture_sha256": CAPTURE_SHA,
            "rounds": [{"sequence": 1, "all_zones_observed": True, "warning": True, "zones": zones}],
            "completed_rounds": 1, "trailing_round_incomplete": False,
            "observed_scope": "CAPTURED_CENTRAL_UDP_REPORTS_NOT_INDEPENDENT_GPIO_READBACK",
            "producer_authenticity": "NOT_ESTABLISHED", "clock_order": "SEQUENCE_ONLY", "acceptance": "NOT RUN"}


def case(*checks):
    return {"schema": "zarc.genesis-scenario/1", "id": "front-warning", "checks": list(checks)}


def checkpoint(sequence, zone, field, expected):
    return {"sequence": sequence, "zone": zone, "field": field, "expected": expected}


def run(plan, report=None):
    return evaluate(*encode(plan), *encode(capture() if report is None else report), CAPTURE_SHA)


class GenesisScenarioTests(unittest.TestCase):
    def test_explicit_warning_and_failed_ack_observed(self):
        result = run(case(checkpoint(1, None, "warning", True),
                          checkpoint(1, "cabin", "led-command", 1),
                          checkpoint(1, "cabin", "led-acknowledged", False)))
        self.assertEqual(result["verdict"], "MATCH")
        self.assertEqual(result["counts"], {"MATCH": 3, "MISMATCH": 0, "NOT_OBSERVED": 0})
        self.assertEqual(result["checks"][2]["report_pointer"], "/rounds/0/zones/4/led/acknowledged")
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_mismatch_is_not_hidden_by_unobserved_round(self):
        result = run(case(checkpoint(1, "cabin", "led-acknowledged", True),
                          checkpoint(2, None, "warning", True)))
        self.assertEqual(result["verdict"], "MISMATCH")
        self.assertEqual(result["counts"]["NOT_OBSERVED"], 1)
        self.assertFalse(result["checks"][1]["observed"])

    def test_missing_round_cannot_match_expected_null(self):
        result = run(case(checkpoint(2, "cabin", "button", None)))
        self.assertEqual(result["verdict"], "INCOMPLETE")

    def test_observed_unavailable_is_distinct_from_missing(self):
        report = capture()
        row = report["rounds"][0]
        row.update(warning=False, all_zones_observed=False)
        row["zones"][0].update(button=None, quality="unavailable", led=None)
        row["zones"][4]["led"]["command"] = 0
        result = run(case(checkpoint(1, "front-left", "button", None),
                          checkpoint(1, "front-left", "quality", "unavailable")), report)
        self.assertEqual(result["verdict"], "MATCH")

    def test_digest_and_capture_identity_refusals(self):
        plan = case(checkpoint(1, None, "warning", True))
        raw, sha = encode(plan)
        report, report_sha = encode(capture())
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            evaluate(raw, "0" * 64, report, report_sha, CAPTURE_SHA)
        with self.assertRaisesRegex(ValueError, "identity"):
            evaluate(raw, sha, report, report_sha, "2" * 64)

    def test_duplicate_selector_and_boolean_integer_refused(self):
        check = checkpoint(1, "front-left", "button", 1)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            run(case(check, check))
        with self.assertRaisesRegex(ValueError, "expectation"):
            run(case(checkpoint(1, "front-left", "button", True)))

    def test_contradictory_summary_refused(self):
        report = capture()
        report["rounds"][0]["warning"] = False
        with self.assertRaisesRegex(ValueError, "contradictory"):
            run(case(checkpoint(1, None, "warning", False)), report)

    def test_duplicate_json_members_refused(self):
        raw = b'{"schema":"zarc.genesis-scenario/1","id":"one","id":"two","checks":[]}'
        with self.assertRaisesRegex(ValueError, "duplicate"):
            evaluate(raw, hashlib.sha256(raw).hexdigest(), *encode(capture()), CAPTURE_SHA)


if __name__ == "__main__":
    unittest.main()
