# SPDX-License-Identifier: Apache-2.0
"""Operating-domain scenario reporting; unknown domains are reported, not assumed valid."""
from copy import deepcopy
import unittest

from engineering.platform.inference_domain_scenarios import evaluate_domain_scenarios
from engineering.platform.virtual_mobility import digest

MODEL = {"version": "1", "weights": [2, 3], "bias": 1}
GOOD = [{"input": [1, 2], "expected": 9}]
DRIFTED = [{"input": [1, 2], "expected": 100}]


class InferenceDomainScenarioTests(unittest.TestCase):
    def setUp(self):
        self.policy = {"schema": "zarc.domain-scenario-policy/1", "policy_ref": "policy-a",
                       "model_sha256": digest(MODEL), "approved_domains": ["domain-a"],
                       "fallback_ref": "fallback-1", "max_mean_absolute_error": 0.5,
                       "max_scenarios": 4}

    def scenario(self, **kwargs):
        return dict({"scenario_id": "s-1", "version": "1", "declared_domain": "INSIDE",
                     "sensor_degradation": 0.0, "distribution_shift": 0.0, "samples": GOOD}, **kwargs)

    def assess(self, *scenarios):
        return evaluate_domain_scenarios(MODEL, list(scenarios), policy=self.policy, now_ms=100)

    def test_declared_domain_states_and_fallback_need(self):
        report = self.assess(self.scenario(),
                          self.scenario(scenario_id="s-2", declared_domain="BOUNDARY"),
                          self.scenario(scenario_id="s-3", declared_domain="OUTSIDE"),
                          self.scenario(scenario_id="s-4", declared_domain="UNKNOWN"))
        verdicts = {row["scenario_id"]: row["domain_verdict"] for row in report["scenarios"]}
        self.assertEqual(verdicts, {"s-1": "INSIDE_DOMAIN", "s-2": "BOUNDARY_WITHIN_LIMIT",
                                    "s-3": "OUTSIDE_APPROVED_DOMAIN", "s-4": "REPORTED_UNKNOWN"})
        self.assertEqual(report["state"], "REPORTED_WITH_HOLD")
        self.assertEqual(sorted(report["holding_scenarios"]), ["s-3", "s-4"])
        activations = {row["scenario_id"]: row["fallback_activation"] for row in report["scenarios"]}
        self.assertEqual(activations["s-1"], "NOT_REQUIRED")
        self.assertEqual(activations["s-4"], "REQUIRED")
        self.assertTrue(all(row["fallback_execution"] == "NOT RUN" for row in report["scenarios"]))
        self.assertEqual(report["uncertainty"], "DECLARED_ONLY")
        self.assertEqual(report["subgroup_coverage"], "NOT DECLARED")
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")

    def test_performance_hold_and_clean_report(self):
        held = self.assess(self.scenario(samples=DRIFTED))
        self.assertEqual(held["scenarios"][0]["domain_verdict"], "PERFORMANCE_HOLD")
        self.assertEqual(held["scenarios"][0]["fallback_activation"], "REQUIRED")
        clean = self.assess(self.scenario())
        self.assertEqual(clean["state"], "REPORTED")
        self.assertEqual(clean["holding_scenarios"], [])
        self.assertEqual(clean["scenarios"][0]["mean_absolute_error"], 0)

    def test_unbound_and_malformed_scenarios_refused(self):
        for change in ({"declared_domain": "MAYBE"}, {"scenario_id": ""}, {"version": ""},
                       {"sensor_degradation": -1}, {"distribution_shift": True},
                       {"samples": [{"input": [1], "expected": 1}]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.assess(self.scenario(**change))
        with self.assertRaises(ValueError):
            self.assess(self.scenario(), self.scenario())
        with self.assertRaises(ValueError):
            self.assess(*[self.scenario(scenario_id="s-%d" % index) for index in range(5)])
        with self.assertRaises(ValueError):
            evaluate_domain_scenarios(MODEL, [self.scenario()],
                                      policy=dict(self.policy, model_sha256="f" * 64), now_ms=100)
        with self.assertRaises(ValueError):
            evaluate_domain_scenarios(MODEL, [self.scenario()], policy=self.policy, now_ms=True)
        untouched = deepcopy((MODEL, self.policy, GOOD))
        self.assess(self.scenario())
        self.assertEqual((MODEL, self.policy, GOOD), untouched)


if __name__ == "__main__":
    unittest.main()
