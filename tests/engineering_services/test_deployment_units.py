# SPDX-License-Identifier: Apache-2.0
import copy
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.services.deployment import reconcile_deployment_units


class DeploymentUnitTests(unittest.TestCase):
    def setUp(self):
        self.inventory = dict(schema="zarc.release-artifacts/1", release="r1", artifacts=[
            dict(id="app", kind="firmware", sha256="a"*64, target="ecu"),
            dict(id="boot", kind="bootloader", sha256="b"*64, target="ecu"),
            dict(id="config", kind="configuration", sha256="c"*64, target="ecu"),
            dict(id="cal", kind="calibration", sha256="d"*64, target="ecu"),
            dict(id="model", kind="model", sha256="e"*64, target="ecu"),
            dict(id="provider", kind="provider", sha256="f"*64, target="host"),
        ])
        self.policy = dict(schema="zarc.deployment-units/1", release="r1",
                           inventory_sha256=sha256_object(self.inventory), units=[
            self.unit("images", ["app", "boot"], "multi-image", "boot", "known-good-image"),
            self.unit("data", ["config", "cal", "model"], "data-only", "maintenance", "restore-data"),
            self.unit("vendor", ["provider"], "vendor-service", "service", "vendor-recovery", "host"),
        ])

    def unit(self, name, members, replacement, activation, recovery, target="ecu"):
        return dict(id=name, owner="owner-"+name, target=target, artifacts=members,
                    replacement=replacement, activation=activation, recovery=recovery,
                    constraints=["selected-profile"], decision_ref="review-"+name)

    def check(self, **pins):
        self.policy["inventory_sha256"] = sha256_object(self.inventory)
        args = dict(expected_inventory_sha256=sha256_object(self.inventory),
                    expected_policy_sha256=sha256_object(self.policy))
        return reconcile_deployment_units(self.inventory, self.policy, **{**args, **pins})

    def test_complete_inventory_and_stable_report(self):
        result = self.check()
        self.assertEqual(len(result["artifacts"]), 6)
        self.assertEqual(result["artifacts"][0]["deployment_unit"], "images")
        self.assertFalse(result["deployment_authority"])
        self.assertFalse(result["dynamic_loading_authority"])
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result, self.check())
        self.assertEqual(result["report_sha256"], sha256_object(
            {k:v for k,v in result.items() if k != "report_sha256"}))
        result["units"][0]["owner"] = "changed"
        self.assertNotEqual(result, self.check())

    def test_missing_unknown_and_duplicate_artifact(self):
        original = copy.deepcopy(self.policy)
        for members, reason in ((["config", "cal"], "unassigned"),
                                (["config", "cal", "model", "unknown"], "unknown"),
                                (["config", "cal", "model", "app"], "assigned twice"),
                                (["config", "cal", "model", "model"], "membership")):
            self.policy = copy.deepcopy(original)
            self.policy["units"][1]["artifacts"] = members
            with self.subTest(members=members), self.assertRaisesRegex(ValueError, reason):
                self.check()
        self.policy = original
        self.inventory["artifacts"].append(copy.deepcopy(self.inventory["artifacts"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate artifact"):
            self.check()

    def test_missing_owner_policy_and_constraints(self):
        original = copy.deepcopy(self.policy)
        for key in ("owner", "activation", "replacement", "recovery", "decision_ref"):
            self.policy = copy.deepcopy(original)
            del self.policy["units"][0][key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check()
        self.policy = original
        self.policy["units"][0]["constraints"] = []
        with self.assertRaisesRegex(ValueError, "constraints"):
            self.check()

    def test_replacement_and_target_constraints(self):
        original = copy.deepcopy(self.policy)
        for index, key, value in ((0, "replacement", "whole-image"),
                                  (0, "replacement", "data-only"),
                                  (1, "activation", "boot"),
                                  (1, "recovery", "previous-version"),
                                  (2, "recovery", "restore-data"),
                                  (2, "target", "ecu")):
            self.policy = copy.deepcopy(original)
            self.policy["units"][index][key] = value
            with self.subTest(key=key,value=value), self.assertRaises(ValueError):
                self.check()
        self.policy = original
        self.policy["units"][0]["artifacts"] = ["app"]
        self.policy["units"][0]["replacement"] = "whole-image"
        self.policy["units"].append(self.unit("boot", ["boot"], "whole-image", "boot", "known-good-image"))
        self.assertEqual(len(self.check()["units"]), 4)

    def test_pins_and_release_identity(self):
        with self.assertRaises(ValueError):
            self.check(expected_inventory_sha256="0"*64)
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.check(expected_policy_sha256="0"*64)
        self.policy["release"] = "other"
        with self.assertRaisesRegex(ValueError, "invalid deployment policy"):
            self.check()

    def test_isolated_module_is_declaration_not_loading(self):
        self.policy["units"][2].update(replacement="isolated-module", activation="maintenance",
                                      recovery="previous-version", constraints=["isolated-provider"])
        result = self.check()
        self.assertFalse(result["dynamic_loading_authority"])
        self.assertFalse(result["deployment_authority"])

    def test_invalid_schema_bounds_and_unit_identity(self):
        original = copy.deepcopy(self.inventory)
        self.inventory["artifacts"] = []
        with self.assertRaisesRegex(ValueError, "inventory size"):
            self.check()
        self.inventory = original
        self.inventory["artifacts"][0]["sha256"] = "not-a-digest"
        with self.assertRaisesRegex(ValueError, "artifact declaration"):
            self.check()
        self.inventory["artifacts"][0]["sha256"] = "a"*64
        self.policy["units"][2]["id"] = self.policy["units"][0]["id"]
        with self.assertRaisesRegex(ValueError, "duplicate deployment unit"):
            self.check()

if __name__ == "__main__":
    unittest.main()
