# SPDX-License-Identifier: Apache-2.0
"""Advisory provider failure never blocks the independently allocated deterministic function."""
from copy import deepcopy
import unittest

from engineering.platform.advisory_provider_availability import evaluate_advisory_boundary

POLICY = {"schema": "zarc.advisory-boundary-policy/1", "policy_ref": "policy-a",
          "admitted_kinds": ["PREDICTIVE_MAINTENANCE", "SENSOR_ANOMALY"], "max_age_ms": 10,
          "deterministic_budget": {"cpu_ns": 1000, "ram_bytes": 2048, "deadline_ms": 50}}


def advisory(**kwargs):
    return dict({"schema": "zarc.advisory-observation/1", "advisory_ref": "adv-1",
                 "provider_ref": "provider-a", "kind": "PREDICTIVE_MAINTENANCE",
                 "observed_state": "AVAILABLE", "observed_at": 95, "expires_at": 101,
                 "output_sha256": "c" * 64}, **kwargs)


def deterministic(**kwargs):
    return dict({"schema": "zarc.deterministic-function/1", "function_ref": "det-a",
                 "allocation": {"cpu_ns": 400, "ram_bytes": 512, "deadline_ms": 20}}, **kwargs)


class AdvisoryProviderAvailabilityTests(unittest.TestCase):
    def assess(self, **kwargs):
        return evaluate_advisory_boundary(advisory(**kwargs.get("advisory", {})),
                                          deterministic(**kwargs.get("deterministic", {})),
                                          policy=kwargs.get("policy", POLICY), now_ms=100)

    def test_healthy_advisory_path_is_advisory_only(self):
        original = deepcopy((POLICY, advisory(), deterministic()))
        report = self.assess()
        self.assertEqual(report["state"], "ADVISORY_ONLY")
        self.assertTrue(report["advisory_usable"])
        self.assertEqual(report["advisory_refusal_reasons"], [])
        self.assertTrue(report["deterministic_continues"])
        self.assertTrue(report["deterministic_within_allocation"])
        self.assertEqual(report["execution_authority"], False)
        self.assertEqual(report["acceptance_authority"], False)
        self.assertEqual(report["physical_authority"], False)
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["target_measurement"], "NOT RUN")
        self.assertEqual((POLICY, advisory(), deterministic()), original)

    def test_provider_timeout_overload_unavailable_and_reset_never_block_deterministic_work(self):
        for state in ("TIMEOUT", "OVERLOAD", "UNAVAILABLE", "RESET"):
            with self.subTest(state=state):
                report = self.assess(advisory={"observed_state": state})
                self.assertFalse(report["advisory_usable"])
                self.assertIn("PROVIDER_" + state, report["advisory_refusal_reasons"])
                self.assertEqual(report["state"], "ADVISORY_UNAVAILABLE_DETERMINISTIC_CONTINUES")
                self.assertTrue(report["deterministic_continues"])
                self.assertTrue(report["deterministic_within_allocation"])
                self.assertFalse(report["physical_authority"])

    def test_expired_stale_and_unadmitted_kind_are_refused_as_unusable(self):
        expired = self.assess(advisory={"expires_at": 90})
        self.assertIn("EXPIRED", expired["advisory_refusal_reasons"])
        stale = self.assess(advisory={"observed_at": 50})
        self.assertIn("STALE", stale["advisory_refusal_reasons"])
        unadmitted = self.assess(advisory={"kind": "SENSOR_ANOMALY"},
                                 policy=dict(POLICY, admitted_kinds=["PREDICTIVE_MAINTENANCE"]))
        self.assertIn("KIND_NOT_ADMITTED", unadmitted["advisory_refusal_reasons"])
        self.assertFalse(unadmitted["advisory_usable"])

    def test_deterministic_over_allocation_is_reported_without_blocking(self):
        report = self.assess(deterministic={"allocation": {"cpu_ns": 4000, "ram_bytes": 512,
                                                           "deadline_ms": 20}})
        self.assertEqual(report["state"], "DETERMINISTIC_OVER_ALLOCATION")
        self.assertEqual(report["deterministic_over_allocation_dimensions"], ["cpu_ns"])
        self.assertFalse(report["deterministic_within_allocation"])
        self.assertTrue(report["deterministic_continues"])
        self.assertFalse(report["execution_authority"])

    def test_malformed_policy_and_observation_refused(self):
        for change in ({"admitted_kinds": []}, {"max_age_ms": -1},
                       {"deterministic_budget": {"cpu_ns": 1}}, {"policy_ref": ""}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                evaluate_advisory_boundary(advisory(), deterministic(),
                                           policy=dict(POLICY, **change), now_ms=100)
        for change in ({"observed_state": "MAYBE"}, {"kind": "ACTUATION"}, {"expires_at": True},
                       {"output_sha256": "short"}, {"observed_at": 101}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                evaluate_advisory_boundary(advisory(**change), deterministic(),
                                           policy=POLICY, now_ms=100)
        with self.assertRaises(ValueError):
            evaluate_advisory_boundary(advisory(), deterministic(allocation={"cpu_ns": 1}),
                                       policy=POLICY, now_ms=100)


if __name__ == "__main__":
    unittest.main()
