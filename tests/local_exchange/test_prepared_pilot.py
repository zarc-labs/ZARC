# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from hashlib import sha256
import json
import unittest

from engineering.local_exchange.prepared_pilot import evaluate, PHASES
from engineering.local_exchange.serialization import sha256_object


class PreparedPilotTests(unittest.TestCase):
    def setUp(self):
        self.plan = {"schema": "zarc.prepared-pilot-plan/1", "pilot_id": "fixture",
                     "task_sha256": "a" * 64, "staffing_model_sha256": "b" * 64,
                     "expected_outputs": {phase: "c" * 64 for phase in PHASES},
                     "trials": 1, "staffing": {"engineer": 2},
                     "environments": {"INCUMBENT": "d" * 64, "ZARC": "e" * 64},
                     "equivalence_review_sha256": "f" * 64}
        self.items = [self.observation("INCUMBENT", 2000, 900),
                      self.observation("ZARC", 1800, 600)]

    def observation(self, workflow, build_time, port_labor):
        phases = {}
        start = 0
        for phase, duration, labor in (("first_build", build_time, 120),
                                      ("porting", 500, port_labor),
                                      ("diagnosis", 100, 30),
                                      ("reverification", 200, 80)):
            end = start + duration
            phases[phase] = {"outcome": "COMPLETED", "reason": "",
                             "start_seconds": start, "end_seconds": end,
                             "person_seconds": {"engineer": labor}, "manual_actions": 3,
                             "failed_attempts": 0, "output_sha256": "c" * 64,
                             "artifact_sha256": "1" * 64,
                             "build_attempts": [{"end_seconds": end, "outcome": "SUCCESS",
                                                "log_sha256": "2" * 64}] if phase == "first_build" else None}
            start = end
        return {"schema": "zarc.prepared-pilot-observation/1",
                "plan_sha256": sha256_object(self.plan), "workflow": workflow, "trial": 1,
                "environment_sha256": self.plan["environments"][workflow],
                "participant": workflow.lower(), "organization": "fixture-org",
                "independence_declaration_sha256": "3" * 64, "phases": phases}

    def run_evaluation(self, items=None):
        items = self.items if items is None else items
        raw = [json.dumps(i).encode() for i in items]
        result = evaluate(self.plan, raw, expected_plan_sha256=sha256_object(self.plan),
                          expected_observation_sha256=[sha256(i).hexdigest() for i in raw])
        self.assertEqual(result["sha256"], sha256_object(result["record"]))
        self.assertEqual(result["record"]["acceptance"], "NOT RUN")
        return result["record"]["rows"][0]

    def test_exact_target_and_distinct_phase_labor(self):
        row = self.run_evaluation()
        self.assertEqual(row["first_build_target"], "MET")
        self.assertEqual(row["porting_comparison"]["porting_person_seconds_difference"], -300)
        self.assertEqual(row["zarc"]["phases"]["diagnosis"]["person_seconds"], 30)
        self.assertEqual(row["zarc"]["phases"]["reverification"]["person_seconds"], 80)

    def test_missed_first_build_and_retained_failed_attempt(self):
        self.items[1] = self.observation("ZARC", 1801, 600)
        phase = self.items[1]["phases"]["first_build"]
        phase["build_attempts"].insert(0, {"end_seconds": 50, "outcome": "FAILURE",
                                          "log_sha256": "4" * 64})
        phase["failed_attempts"] = 1
        row = self.run_evaluation()
        self.assertEqual(row["first_build_target"], "MISSED")
        self.assertEqual(row["zarc"]["phases"]["first_build"]["failed_attempts"], 1)

    def test_failed_build_is_not_success(self):
        phase = self.items[1]["phases"]["first_build"]
        phase.update(outcome="FAILED", reason="compiler failed", output_sha256=None,
                     failed_attempts=1)
        phase["build_attempts"][0]["outcome"] = "FAILURE"
        self.assertEqual(self.run_evaluation()["first_build_target"], "NO SUCCESSFUL BUILD")

    def test_missing_baseline_or_equivalence_no_comparison(self):
        self.assertEqual(self.run_evaluation(self.items[1:])["porting_comparison"]["status"], "UNAVAILABLE")
        self.plan["equivalence_review_sha256"] = None
        for item in self.items:
            item["plan_sha256"] = sha256_object(self.plan)
        self.assertEqual(self.run_evaluation()["porting_comparison"]["status"], "UNAVAILABLE")

    def test_unavailable_porting_no_comparison(self):
        self.items[1]["phases"]["porting"] = {
            "outcome": "UNAVAILABLE", "reason": "No licensed dependency",
            **dict.fromkeys(("start_seconds", "end_seconds", "person_seconds", "manual_actions",
                             "failed_attempts", "output_sha256", "artifact_sha256", "build_attempts"))}
        row = self.run_evaluation()
        self.assertEqual(row["first_build_target"], "MET")
        self.assertIsNone(row["porting_comparison"]["porting_person_seconds_difference"])

    def test_unmatched_output_staffing_and_overlap_refused(self):
        for mutation in (
                lambda i: i["phases"]["porting"].update(output_sha256="9" * 64),
                lambda i: i["phases"]["porting"].update(person_seconds={"engineer": 1001}),
                lambda i: i["phases"]["diagnosis"].update(start_seconds=10),
                lambda i: i.update(environment_sha256="9" * 64)):
            items = deepcopy(self.items)
            mutation(items[1])
            with self.assertRaises(ValueError):
                self.run_evaluation(items)

    def test_duplicate_and_changed_observation_pin_refused(self):
        with self.assertRaises(ValueError):
            self.run_evaluation([self.items[0], self.items[0]])
        raw = json.dumps(self.items[0]).encode()
        with self.assertRaises(ValueError):
            evaluate(self.plan, [raw], expected_plan_sha256=sha256_object(self.plan),
                     expected_observation_sha256=["0" * 64])

    def test_first_success_cannot_be_followed_by_more_attempts(self):
        phase = self.items[1]["phases"]["first_build"]
        phase["build_attempts"].insert(0, {"end_seconds": 10, "outcome": "SUCCESS",
                                          "log_sha256": "4" * 64})
        with self.assertRaises(ValueError):
            self.run_evaluation()

if __name__ == "__main__":
    unittest.main()
