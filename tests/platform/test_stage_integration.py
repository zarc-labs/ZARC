# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.platform.stage_integration import reconcile_stages


class StageIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.plan = [dict(stage="base", owner="maker", component="base-ecu",
                          component_sha256="a"*64, update_owner="maker"),
                     dict(stage="retrofit", owner="integrator", component="added-ecu",
                          component_sha256="b"*64, update_owner="integrator")]
        self.observed = [dict(row, upstream_sha256=None if i == 0 else "a"*64,
                              compatibility="COMPATIBLE", approval_holder="vehicle-owner",
                              authorization_ref="review-"+str(i)) for i, row in enumerate(self.plan)]

    def check(self):
        return reconcile_stages(self.plan, self.observed, approval_holder="vehicle-owner")

    def test_distinct_stage_identity_and_responsibility(self):
        result = self.check()
        self.assertEqual(result["result"], "READY_FOR_EXTERNAL_REVIEW")
        self.assertEqual([x["expected"] for x in result["stages"]], self.plan)
        self.assertFalse(result["authorization_verified"])
        self.assertFalse(result["deployment_authority"])
        self.assertEqual(result["acceptance"], "NOT RUN")
        result["stages"][0]["expected"]["owner"] = "changed"
        self.assertEqual(self.plan[0]["owner"], "maker")

    def test_incompatible_and_missing_authorization_hold(self):
        self.observed[1].update(compatibility="INCOMPATIBLE", authorization_ref=None)
        result = self.check()
        self.assertEqual(result["result"], "HOLD")
        self.assertEqual({x["code"] for x in result["findings"]},
                         {"COMPATIBILITY_UNRESOLVED", "AUTHORIZATION_UNRESOLVED"})

    def test_wrong_identity_owner_and_upstream_hold(self):
        self.observed[1].update(update_owner="maker", upstream_sha256="c"*64,
                                approval_holder="other")
        self.assertEqual({x["code"] for x in self.check()["findings"]},
                         {"IDENTITY_OR_RESPONSIBILITY_MISMATCH", "UPSTREAM_IDENTITY_MISMATCH",
                          "AUTHORIZATION_UNRESOLVED"})

    def test_missing_unexpected_and_duplicate_stage(self):
        self.observed[1]["stage"] = "other"
        self.assertEqual({x["code"] for x in self.check()["findings"]},
                         {"MISSING_STAGE", "UNEXPECTED_STAGE"})
        self.observed.append(deepcopy(self.observed[0]))
        with self.assertRaises(ValueError):
            self.check()

    def test_malformed_and_non_distinct_plan_refused(self):
        self.plan[1]["owner"] = self.plan[0]["owner"]
        with self.assertRaises(ValueError):
            self.check()
        self.plan[1]["owner"] = "integrator"
        self.observed[0]["component_sha256"] = "bad"
        with self.assertRaises(ValueError):
            self.check()

if __name__ == "__main__":
    unittest.main()
