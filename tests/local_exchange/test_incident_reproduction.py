# SPDX-License-Identifier: Apache-2.0
import copy
import json
import unittest

from engineering.local_exchange.incident_reproduction import build_reproduction, link_regression
from engineering.local_exchange.observation_replay import replay
from engineering.local_exchange.serialization import sha256_object


class IncidentReproductionTests(unittest.TestCase):
    def setUp(self):
        self.record = {
            "schema": "zarc.incident-observations/1", "incident_id": "INC-1",
            "recorder": {"id": "REC-1", "version": "2", "record_ref": "R-1",
                         "record_sha256": "a" * 64},
            "clock": {"id": "clock-1", "ticks_per_second": 1000},
            "observations": [
                {"id": "private", "image": "not-approved"},
                {"id": "switch", "tick": 1000, "valid": True, "value": True},
                {"id": "private2", "tick": 1001, "value": "private-text"},
                {"id": "sample", "tick": 1010, "valid": True, "value": 20},
                {"id": "invalid", "tick": 1012, "valid": False, "value": None},
            ],
        }
        self.policy = {
            "schema": "zarc.incident-disclosure/1", "id": "DIS-1",
            "purpose": "regression", "record_sha256": sha256_object(self.record),
            "approved_stimuli": ["switch", "sample", "invalid"],
            "model": {"id": "benign", "version": "1", "sha256": "b" * 64,
                      "limitations": ["Synthetic model; no physical correlation."]},
        }
        self.scenario = {
            "status": "LINKED", "scenario_id": "SC-1", "scenario_version": "1",
            "scenario_sha256": "c" * 64, "source_commit": "d" * 40,
            "fixture_sha256": "e" * 64, "verdict": "PASS",
        }

    def build(self):
        self.policy["record_sha256"] = sha256_object(self.record)
        return build_reproduction(self.record, self.policy,
                                  authorized_policy_sha256=sha256_object(self.policy))

    def test_scoped_relative_stimulus_and_provenance(self):
        before = copy.deepcopy((self.record, self.policy))
        export = self.build()
        body = export["body"]
        self.assertEqual(export, self.build())
        self.assertEqual(before, (self.record, self.policy))
        self.assertEqual(export["sha256"], sha256_object(body))
        self.assertEqual(body["authoritative_recorder"], self.record["recorder"])
        self.assertEqual(body["stimuli"], [
            {"id": "switch", "relative_tick": 0, "valid": True, "value": True},
            {"id": "sample", "relative_tick": 10, "valid": True, "value": 20},
            {"id": "invalid", "relative_tick": 12, "valid": False, "value": None},
        ])
        self.assertEqual(body["redacted_count"], 2)
        self.assertEqual(body["time_basis"], {"kind": "relative-to-first-approved-observation",
                                               "clock_id": "clock-1", "ticks_per_second": 1000})
        self.assertEqual(body["missing_stimuli"], [])
        self.assertEqual(body["acceptance"], "NOT RUN")
        rendered = json.dumps(export)
        for hidden in ("private", "not-approved", "private-text"):
            self.assertNotIn(hidden, rendered)
        self.assertNotIn("tick", body["stimuli"][0])
        self.assertIn("not the authoritative recorder", body["limitations"][0])

    def test_missing_stimulus_requires_open_disposition(self):
        self.policy["approved_stimuli"].append("absent")
        package = self.build()
        self.assertEqual(package["body"]["missing_stimuli"], ["absent"])
        with self.assertRaises(ValueError):
            link_regression(package, self.scenario, expected_package_sha256=package["sha256"])
        result = link_regression(package, {"status": "UNRESOLVED", "reason": "Missing sample",
                                           "owner": "integrator"},
                                 expected_package_sha256=package["sha256"])
        self.assertEqual(result["body"]["disposition"]["status"], "UNRESOLVED")
        self.assertEqual(result["body"]["acceptance"], "NOT RUN")

    def test_policy_and_record_pins(self):
        pin = sha256_object(self.policy)
        self.record["observations"][1]["value"] = False
        with self.assertRaises(ValueError):
            build_reproduction(self.record, self.policy, authorized_policy_sha256=pin)
        self.policy["record_sha256"] = sha256_object(self.record)
        with self.assertRaises(ValueError):
            build_reproduction(self.record, self.policy, authorized_policy_sha256=pin)

    def test_selected_invalid_and_duplicate_observation_refusal(self):
        baseline = copy.deepcopy(self.record)
        cases = [
            lambda r: r["clock"].update(ticks_per_second=0),
            lambda r: r["clock"].update(ticks_per_second=True),
            lambda r: r["observations"][3].update(tick=999),
            lambda r: r["observations"][3].update(value="unapproved raw payload"),
            lambda r: r["observations"][3].update(raw="unapproved"),
            lambda r: r["observations"][4].update(value=1),
            lambda r: r["observations"][4].update(valid=1),
            lambda r: r["observations"].append(copy.deepcopy(r["observations"][1])),
        ]
        for change in cases:
            with self.subTest(change=change):
                self.record = copy.deepcopy(baseline)
                change(self.record)
                with self.assertRaises(ValueError):
                    self.build()

    def test_regression_exact_versions_and_verdict_preservation(self):
        package = self.build()
        result = link_regression(package, self.scenario, expected_package_sha256=package["sha256"])
        self.assertEqual(result["body"]["disposition"], self.scenario)
        self.assertEqual(result["body"]["reproduction_sha256"], package["sha256"])
        self.assertEqual(result["body"]["acceptance"], "NOT RUN")
        self.assertEqual(result["sha256"], sha256_object(result["body"]))
        package["body"]["stimuli"][0]["value"] = False
        with self.assertRaises(ValueError):
            link_regression(package, self.scenario, expected_package_sha256=package["sha256"])

    def test_regression_refuses_invalid_identity_and_fabricated_status(self):
        package = self.build()
        for field, value in [("scenario_version", ""), ("scenario_sha256", "invalid"),
                             ("source_commit", "main"), ("verdict", "ACCEPTED")]:
            with self.subTest(field=field):
                scenario = dict(self.scenario, **{field: value})
                with self.assertRaises(ValueError):
                    link_regression(package, scenario, expected_package_sha256=package["sha256"])
        with self.assertRaises(ValueError):
            link_regression(package, {"status": "UNRESOLVED", "reason": "", "owner": "owner"},
                            expected_package_sha256=package["sha256"])

    def integer_fixture(self):
        record = {
            "schema": "zarc.incident-observations/1", "incident_id": "INC-2",
            "recorder": {"id": "REC-2", "version": "1", "record_ref": "R-2",
                         "record_sha256": "a" * 64},
            "clock": {"id": "clock-2", "ticks_per_second": 1000},
            "observations": [
                {"id": "sample", "tick": 10, "valid": True, "value": 20},
                {"id": "invalid", "tick": 12, "valid": False, "value": None},
                {"id": "private", "image": "not-approved"},
            ],
        }
        policy = {
            "schema": "zarc.incident-disclosure/1", "id": "DIS-2",
            "purpose": "regression", "record_sha256": sha256_object(record),
            "approved_stimuli": ["sample", "invalid"],
            "model": {"id": "benign", "version": "1", "sha256": "b" * 64,
                      "limitations": ["Synthetic model; no physical correlation."]},
        }
        package = build_reproduction(record, policy,
                                     authorized_policy_sha256=sha256_object(policy))
        report = replay(record, policy, authorized_policy_sha256=sha256_object(policy),
                        binding="json", max_age=2)
        return package, report

    def test_replay_report_is_digest_bound_to_the_linked_export(self):
        package, report = self.integer_fixture()
        result = link_regression(package, self.scenario,
                                 expected_package_sha256=package["sha256"], replay=report)
        self.assertEqual(result["body"]["replay_sha256"], report["sha256"])
        self.assertEqual(result["body"]["replay_binding"], "DIGEST_BOUND")
        self.assertEqual(result["body"]["replay_scope"], "SYNTHETIC_HOST_LOGICAL_TIME")
        self.assertEqual(result["body"]["acceptance"], "NOT RUN")
        self.assertEqual(result["sha256"], sha256_object(result["body"]))
        self.assertEqual(result, link_regression(package, self.scenario,
                                                 expected_package_sha256=package["sha256"],
                                                 replay=report))

    def test_replay_binding_refusals(self):
        package, report = self.integer_fixture()
        # A replay bound to a different export cannot bind to this link.
        foreign = dict(report["body"], reproduction_sha256="0" * 64)
        with self.assertRaisesRegex(ValueError, "does not bind"):
            link_regression(package, self.scenario,
                            expected_package_sha256=package["sha256"],
                            replay={"body": foreign, "sha256": sha256_object(foreign)})
        with self.assertRaisesRegex(ValueError, "replay digest"):
            link_regression(package, self.scenario,
                            expected_package_sha256=package["sha256"],
                            replay={"body": report["body"], "sha256": "0" * 64})
        truncated = dict(report["body"], outputs=report["body"]["outputs"][:1])
        with self.assertRaisesRegex(ValueError, "do not cover"):
            link_regression(package, self.scenario,
                            expected_package_sha256=package["sha256"],
                            replay={"body": truncated, "sha256": sha256_object(truncated)})
        # An unresolved link may still carry the bound replay observation.
        unresolved = link_regression(package, {"status": "UNRESOLVED", "reason": "held",
                                               "owner": "integrator"},
                                     expected_package_sha256=package["sha256"], replay=report)
        self.assertEqual(unresolved["body"]["replay_binding"], "DIGEST_BOUND")

if __name__ == "__main__":
    unittest.main()
