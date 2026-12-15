# SPDX-License-Identifier: Apache-2.0
import copy
import unittest
from engineering.platform.lifecycle_authority import PHASES, validate_lifecycle_authority


class LifecycleAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.digest = "a" * 64
        self.row = {"id": "device", "authority": dict.fromkeys(PHASES, "local"), "handoffs": []}
        self.matrix = {"schema": "zarc.lifecycle-authority/1", "configuration_sha256": self.digest,
                       "owners": ["local", "boot-owner"], "resources": [self.row]}

    def check(self):
        return validate_lifecycle_authority(self.matrix, expected_resources=["device"],
                                            expected_configuration_sha256=self.digest)

    def test_all_phases_and_scope(self):
        before = copy.deepcopy(self.matrix)
        result = self.check()
        self.assertEqual(result["validation"], "VALID")
        self.assertEqual(result["physical_enforcement"], "NOT RUN")
        self.assertEqual(before, self.matrix)

    def test_reset_handoffs(self):
        self.row["authority"]["reset"] = "boot-owner"
        pairs = [("reset","boot"), ("reset","shutdown"), ("operation","reset"),
                 ("shutdown","reset"), ("boot","reset"), ("maintenance","reset"), ("admission","reset")]
        self.row["handoffs"] = [
            {"from_phase": a, "to_phase": b, "release_owner": self.row["authority"][a],
             "acquire_owner": self.row["authority"][b], "decision_ref": "decision"}
            for a,b in pairs]
        self.assertEqual(self.check()["resources"][0]["handoff_count"], len(pairs))
        self.row["handoffs"].pop()
        with self.assertRaises(ValueError):
            self.check()

    def test_missing_phase_and_competing_owner(self):
        self.row["authority"].pop("maintenance")
        with self.assertRaises(ValueError):
            self.check()
        self.row["authority"]["maintenance"] = ["local", "boot-owner"]
        with self.assertRaises(ValueError):
            self.check()

    def test_unknown_resource_and_owner(self):
        self.row["id"] = "other"
        with self.assertRaises(ValueError):
            self.check()
        self.row["id"] = "device"
        self.row["authority"]["operation"] = "other"
        with self.assertRaises(ValueError):
            self.check()

    def test_duplicate_and_configuration_mismatch(self):
        self.matrix["owners"].append("local")
        with self.assertRaises(ValueError):
            self.check()
        self.matrix["owners"].pop()
        self.matrix["configuration_sha256"] = "b" * 64
        with self.assertRaises(ValueError):
            self.check()

if __name__ == "__main__":
    unittest.main()
